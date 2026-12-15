import asyncio
import datetime as dt
import fcntl
from unittest.mock import AsyncMock

import scheduler
import storage
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

APP = 'io.github.brokemac79.omarock'
HELPER = Path(__file__).resolve().parents[1] / 'omarock.py'


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.config = self.home / 'cfg'
        self.state = self.home / 'data'
        self.env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.config),
                        XDG_STATE_HOME=str(self.state))

    def cli(self, command='cached'):
        return subprocess.run([sys.executable, str(HELPER), command], env=self.env,
                              capture_output=True, text=True, check=True)

    def test_fresh_defaults(self):
        for key in ('XDG_CONFIG_HOME', 'XDG_STATE_HOME'):
            del self.env[key]
        self.cli()
        for root in (self.home/'.config', self.home/'.local/state'):
            self.assertFalse((root/'omarock').exists())
            self.assertEqual((root/APP).stat().st_mode & 0o777, 0o700)

    def test_upgrade_repeat_and_removal(self):
        ident = 'a'*32
        plan = dict(floor=1, room=2, mode='vacuum')
        records = {
            'snapshot.json': dict(activeFloor=1, maps=[], battery=80),
            'floor-maps.json': {'1': dict(mapImage='data:image/png;base64,iVBORw0KGgo=')},
            'history.json': [dict(begin=123, map_flag=1, area=12)],
            'path-captures.json': [dict(floor=1, calibration={}, paths=[], digest='abc', at='now')],
            'alerts.json': {'dockError': dict(message='Dock', sent=1, attempt=1)},
            'plans.json': {'1:2:vacuum': dict(plan, days=7)},
            'room-preferences.json': {'1:2': dict(plan, alias='Hall', notes='')},
            'schedules.json': {ident: dict(plan, hour=8, minute=0, weekdays=[1],
                                          timezone='Europe/London', enabled=False)},
            'schedule-journal.json': {ident+':2026-01-01T08:00':
                                      dict(at='now', status='reserved; outcome unknown')},
            'requests.jsonl': dict(plan=plan, at='now', result='submitted, completion unverified'),
        }
        fixtures = [(self.config, {'config.json': dict(device_id='test', allow_control=True)}),
                    (self.state, records)]
        for root, files in fixtures:
            old = root/'omarock'
            old.mkdir(parents=True)
            for name, value in files.items():
                (old/name).write_text(json.dumps(value))
            (old/'playlist.db').write_bytes(b'music')
        self.assertEqual(self.cli().stderr, '')
        for root, files in fixtures:
            self.assertEqual(set(p.name for p in (root/APP).iterdir()), set(files))
            self.assertEqual((root/'omarock/playlist.db').read_bytes(), b'music')
            for name, value in files.items():
                new = root/APP/name
                self.assertEqual(new.stat().st_mode & 0o777, 0o600)
                self.assertEqual(new.read_text(), json.dumps(value))
                self.assertEqual((root/'omarock'/name).read_text(), new.read_text())
        records['snapshot.json']['battery'] = 42
        (self.state/APP/'snapshot.json').write_text(json.dumps(records['snapshot.json']))
        self.assertEqual(json.loads(self.cli().stdout)['battery'], 42)
        for root, _ in fixtures:
            shutil.rmtree(root/'omarock')
        self.assertEqual(json.loads(self.cli().stdout)['battery'], 42)
        self.assertTrue(json.loads(self.cli('schedules').stdout)['controlsEnabled'])
        for root, files in fixtures:
            self.assertFalse((root/'omarock').exists())
            for name, value in files.items():
                self.assertEqual(json.loads((root/APP/name).read_text()), value)

    def test_ambiguous_and_links(self):
        for root in (self.config, self.state):
            (root/'omarock').mkdir(parents=True)
        (self.config/'omarock/config.json').write_text('{"device_id":"SECRET","playlist":[]}')
        (self.state/'omarock/history.json').write_text('[{"track":"SECRET"}]')
        (self.state/'omarock/plans.json').write_text('SECRET')
        (self.home/'external').write_text('{"activeFloor":1,"maps":[]}')
        (self.state/'omarock/snapshot.json').symlink_to(self.home/'external')
        result = self.cli()
        for name in ('config.json', 'history.json', 'plans.json', 'snapshot.json'):
            self.assertIn(name, result.stderr)
        self.assertNotIn('SECRET', result.stderr + result.stdout)
        for root in (self.config, self.state):
            self.assertFalse(list((root/APP).iterdir()))

    def test_directory_link(self):
        self.config.mkdir()
        (self.config/'omarock').symlink_to(self.home)
        (self.home/'config.json').write_text('{"allow_control":true}')
        self.assertIn('skipped', self.cli().stderr)
        self.assertFalse((self.config/APP/'config.json').exists())

    def test_duplicate_keys(self):
        (self.config/'omarock').mkdir(parents=True)
        (self.config/'omarock/config.json').write_text('{"allow_control":false,"allow_control":true}')
        self.assertIn('config.json', self.cli().stderr)
        self.assertFalse((self.config/APP/'config.json').exists())

    def test_destination_link_fails_closed(self):
        old = self.state/'omarock'
        old.mkdir(parents=True)
        (old/'history.json').write_text('unchanged')
        (self.state/APP).symlink_to(old)
        with self.assertRaises(subprocess.CalledProcessError):
            self.cli()
        self.assertEqual((old/'history.json').read_text(), 'unchanged')

    def test_reserved_due_slot_never_dispatches(self):
        old = self.state/'omarock'
        old.mkdir(parents=True)
        clock = dt.datetime(2026, 1, 1, 8, tzinfo=dt.timezone.utc)
        ident = 'a'*32
        job = dict(floor=1, room=2, mode='vacuum', enabled=True, target='v1:'+'b'*64,
                   weekdays=[clock.weekday()], hour=8, minute=0, timezone='Europe/London')
        self.assertEqual(scheduler.slot(job, clock), '2026-01-01T08:00')
        journal = {ident+':2026-01-01T08:00':
                   dict(status='reserved; outcome unknown', at=clock.isoformat())}
        (old/'schedules.json').write_text(json.dumps({ident: job}))
        (old/'schedule-journal.json').write_text(json.dumps(journal))
        self.cli()
        new = self.state/APP
        jobs = json.loads((new/'schedules.json').read_text())
        self.assertEqual(jobs, {ident: job})
        robot = AsyncMock()
        self.assertEqual(asyncio.run(scheduler.tick(
            jobs, storage.scheduler_journal(new), clock, robot, self.fail)), [])
        robot.assert_not_called()

    def test_busy_lock_then_retry(self):
        old = self.state/'omarock'
        old.mkdir(parents=True)
        config = self.config/'omarock/config.json'
        config.parent.mkdir(parents=True)
        config.write_text('{"allow_control":false}')
        lock = old/'device.lock'
        lock.write_text('unchanged')
        with lock.open() as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            with self.assertRaises(subprocess.CalledProcessError) as caught:
                self.cli()
            self.assertIn('helper busy', caught.exception.stderr)
            self.assertFalse((self.config/APP/'config.json').exists())
        self.cli()
        self.assertEqual((self.config/APP/'config.json').read_bytes(), config.read_bytes())
        self.assertEqual(lock.read_text(), 'unchanged')

    def test_unsafe_legacy_lock(self):
        old = self.state/'omarock'
        old.mkdir(parents=True)
        (old/'device.lock').symlink_to(self.home/'missing')
        with self.assertRaises(subprocess.CalledProcessError):
            self.cli()

    def test_bad_journal_blocks_upgrade_and_tick(self):
        old = self.state/'omarock'
        old.mkdir(parents=True)
        name = 'schedule-journal.json'
        (old/name).write_text('SECRET')
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            self.cli()
        self.assertNotIn('SECRET', caught.exception.stderr)
        self.assertFalse((self.state/APP/name).exists())
        (self.state/APP/name).write_text('broken')
        with self.assertRaises(ValueError):
            storage.scheduler_journal(self.state/APP)
