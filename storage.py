"""Copy recognised Roborock records from shared Linux storage, never move them."""
from contextlib import ExitStack
import fcntl
import json
import os
import re
import stat
import sys
import tempfile


def settings(value):
    return (isinstance(value, dict) and bool(value)
            and value.keys() <= {'device_id', 'allow_control', 'desktop_notifications'}
            and ('device_id' in value or 'allow_control' in value)
            and all(isinstance(v, str) and v.strip() if k == 'device_id'
                    else type(v) is bool for k, v in value.items()))


def cleaning(row):
    return (isinstance(row, dict) and type(row.get('floor')) is int
            and row.get('mode') in ('vacuum', 'mop', 'vacuum_and_mop'))


def mapping(check):
    return lambda data: (isinstance(data, dict) and bool(data)
                         and all(isinstance(v, dict) and check(k, v) for k, v in data.items()))


def rows(check):
    return lambda data: (isinstance(data, list) and bool(data)
                         and all(isinstance(v, dict) and check(v) for v in data))


STATE = {
    'snapshot.json': lambda v: isinstance(v, dict) and 'activeFloor' in v and (
        isinstance(v.get('maps'), list) or {'battery', 'dockError'} <= v.keys()),
    'floor-maps.json': mapping(lambda k, v: k.isdecimal() and
                               str(v.get('mapImage')).startswith('data:image/png;base64,')),
    'history.json': rows(lambda v: type(v.get('begin')) in (int, float)
                         and 'map_flag' in v and ('area' in v or 'area_ids' in v)),
    'path-captures.json': rows(lambda v: {'floor', 'calibration', 'paths', 'digest', 'at'} <= v.keys()),
    'alerts.json': mapping(lambda k, v: (k in ('cleanWater', 'dirtyWater', 'dockError', 'robotError')
                                         or k.startswith('maintenance:'))
                           and {'message', 'sent', 'attempt'} <= v.keys()),
    'plans.json': mapping(lambda k, v: cleaning(v) and 'days' in v
                          and k == f"{v['floor']}:{v['room']}:{v['mode']}"),
    'room-preferences.json': mapping(lambda k, v: cleaning(v) and 'alias' in v
                                     and k == f"{v['floor']}:{v['room']}"),
    'schedule-journal.json': mapping(lambda k, v: re.fullmatch(r'[a-f0-9]{32}:\d{4}-\d\d-\d\dT\d\d:\d\d', k)
                                     and 'at' in v and v['status'].startswith(
                                         ('reserved;', 'submitted;', 'skipped or uncertain:'))),
    'schedules.json': mapping(lambda k, v: re.fullmatch('[a-f0-9]{32}', k) and cleaning(v)
                              and {'room', 'hour', 'minute', 'weekdays', 'timezone', 'enabled'} <= v.keys()),
    'requests.jsonl': rows(lambda v: cleaning(v.get('plan')) and 'at' in v
                           and v.get('result') == 'submitted, completion unverified'),
}


def warn(name):
    print(f'OmaRock: skipped ambiguous or unsafe legacy {name}', file=sys.stderr)


def unique_keys(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError
    return value


def read_verified(directory, name, check):
    try:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(name, flags, dir_fd=directory), 'rb') as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
                raise ValueError
            raw = source.read()
        data = ([json.loads(line, object_pairs_hook=unique_keys) for line in raw.splitlines()]
                if name.endswith('.jsonl') else json.loads(raw, object_pairs_hook=unique_keys))
        if check(data):
            return raw
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        pass
    warn(name)


def legacy_dir(stack, folder, *, required_safe=False):
    try:
        directory = os.open(folder.parent / 'omarock', os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    except OSError:
        warn('omarock directory')
        if required_safe:
            raise
        return None
    stack.callback(os.close, directory)
    return directory


def lock_legacy(stack, directory):
    try:
        fd = os.open('device.lock', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=directory)
    except FileNotFoundError:
        return  # Never create a lock in shared storage.
    stack.callback(os.close, fd)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
        raise ValueError('Unsafe legacy device.lock')
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise ValueError('Legacy OmaRock helper busy; stop timer and retry after it finishes') from None


def migrate(directory, folder, checks):
    if directory is not None:
        for name, check in checks.items():
            destination = folder / name
            if os.path.lexists(destination):
                continue
            if name == 'schedule-journal.json':
                try:
                    os.stat(name, dir_fd=directory, follow_symlinks=False)
                except FileNotFoundError:
                    continue  # No reservations yet.
            raw = read_verified(directory, name, check)
            if raw is None and name == 'schedule-journal.json':
                raise ValueError('Cannot safely import schedule-journal.json')
            if raw is None:
                continue
            # Publish complete 0600 files atomically, even with concurrent helpers.
            with tempfile.NamedTemporaryFile(dir=folder) as tmp:
                tmp.write(raw)
                tmp.flush()
                try:
                    os.link(tmp.name, destination)
                except FileExistsError:
                    pass


def prepare(config, state):
    for folder, checks in ((config, {'config.json': settings}), (state, STATE)):
        if '..' in folder.parts or any(p.is_symlink() for p in (*reversed(folder.parents), folder)):
            raise ValueError('Unsafe OmaRock storage directory')
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder.chmod(0o700)
        for name in checks.keys() | {'device.lock'}:
            if (folder / name).is_symlink():
                raise ValueError(f'Unsafe OmaRock destination: {name}')
    with ExitStack() as stack:
        old = legacy_dir(stack, state, required_safe=True)
        if old is not None:
            lock_legacy(stack, old)
        migrate(legacy_dir(stack, config), config, {'config.json': settings})
        # STATE publishes the journal before schedules.
        migrate(old, state, STATE)


def scheduler_journal(state):
    path = state / 'schedule-journal.json'
    try:
        data = json.loads(path.read_bytes(), object_pairs_hook=unique_keys)
    except FileNotFoundError:
        return {}
    if data != {} and not STATE[path.name](data):
        raise ValueError('Invalid schedule-journal.json')
    return data
