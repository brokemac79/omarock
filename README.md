# OmaRock

**A native Roborock plugin for Omarchy.** The bar widget and application launcher open a separate, resizable, theme-aware native QML app window hosted by Omarchy’s Quickshell process. **No browser, WebView or web server.** Independent community project, not affiliated with Roborock. MIT licensed; early alpha. Start in read-only mode.

## Features

- Native bar status and a keyboard-accessible native app with Overview / History / Maintenance / Connection.
- Three-floor browsing, named room selection, current floor map and robot-reported cleaning route.
- Rooms / whole-floor / rectangular-zone cleaning plans; vacuum, mop or both; repeat passes for rooms/zones.
- Battery, washing/drying flags, clean/dirty tank flags (not fill levels), consumable hours and recent runs.
- Explicit read-only safety lock by default. Confirmation and physical-floor guard before any action.
- Snapshot timestamps and stale-state warnings. Unknown room history remains unknown.

## Install

Omarchy 4 / Quickshell, system Python 3 and uv are required. This guide describes 0.2.0. Check that upstream contains this version before using the command: it fetches current HEAD, not a pinned marketplace snapshot.

```sh
omarchy plugin add https://github.com/brokemac79/omarock.git --enable
```

1. Choose a bar position and open **OmaRock**. A working existing environment skips setup.
2. Choose **Install components** or **Not now**. Only approval starts package downloads. Closing after approval does not cancel installation.
3. Open **Connection** to sign in with an email code. A saved vendor session may reconnect automatically. Control stays locked by default; existing commissioning settings are preserved.

The installer uses uv pip install with required hashes and wheels only (see runtime.lock). It can download Python 3.12 via uv and installs python-roborock 7.23.2 and dependencies in a private environment outside the plugin tree. No root access, service installation or system Python changes. The optional launcher is available by copying omarock.desktop to ~/.local/share/applications/.

New installs use the core SDK (20 pinned packages), not the optional CLI. Existing working CLI environments are reused without uninstalling anything. The shared session format stays the same.

### Recovery

If uv is missing, install it through Omarchy and select **Check again**. For download failures check network access and disk space before retrying. For an incompatible environment, close OmaRock and rename the venv folder or link under ~/.local/share/omarock (or $XDG_DATA_HOME/omarock) to a unique backup name. Keep any runtime-* directories intact. Reopen and check again. Do not remove ~/.roborock to repair Python.

## Remove

Run `omarchy plugin remove io.github.brokemac79.omarock`. If you copied the desktop launcher, remove `~/.local/share/applications/omarock.desktop` as well. If you manually enabled the optional scheduler, disable and stop its user timer before removing the plugin. The Python environment, configuration and local map/history cache are separate; you can retain them for a reinstall or back up the venv, its runtime-* target if linked, and the two private directories below. The vendor credential cache (`~/.roborock`) may be shared with other Roborock tools and is not removed by the plugin manager.

## Account and private data

**Sign in inside the app:** open OmaRock → Connection, enter your Roborock account email, click **Send email code**, then enter the six-digit code and click **Sign in**. The app refreshes automatically. No terminal or password needed. Cancel or close the window to cancel an unfinished sign-in. Codes are passed over a private stdin pipe, kept only in memory, never logged, stored or put in command-line arguments. Request errors, invalid codes and expiry are shown in the form. Successful credentials replace the vendor cache atomically with mode 0600; an unsuccessful attempt preserves any existing session.

Email-code login uses the vendor library’s credential cache in `~/.roborock`. Never put credentials in the repository or issues. If several devices exist, set `device_id` in private `~/.config/io.github.brokemac79.omarock/config.json` (0600). Private snapshots and maps are under `~/.local/state/io.github.brokemac79.omarock/` (0700). Robot traffic may use Roborock’s cloud; the native interface itself has no web service or analytics.

## Safety / commissioning

A short, supervised room-vacuum run verified path capture on one Saros 20. That does not commission all robot controls or models. Leave the default lock on until your own supervised test. To explicitly commission, set `{"allow_control": true}` in the private config above and refresh the panel. The default is false. No configuration file or token is shipped in the repo.

Cleaning requires confirming the robot’s physical floor, valid current map and room IDs, battery >=20%, no reported errors and no active cleaning/returning task. The plugin does not switch maps automatically. Move the robot and select its floor using the official app first. Whole-floor repeats are not implemented; select rooms for repeats.

A request is **submitted**, never assumed complete. Mode setting and starting are separate API operations: failure in between may leave settings changed. Timeouts are uncertain; check the official app before retrying. Zone coordinate transformation uses the parsed map’s three-point calibration but needs a physical supervised test. Pause/dock are also gated until commissioning.

## Honest limitations

Other floors can display cached images after an explicit idle import; browsing those images does not switch the robot. Under Overview, use **Path age** above the map to see the age of captured path cells. It shows where the robot passed, not swept area, cleaning mode or room completion. Missing history remains unknown. Use pinch or +/− to zoom; in Zone mode select a draft zone to resize or delete it. The scrollbar is on the right.

Only the tested Omarchy/Quickshell setup is currently supported. The optional scheduler units are not installed or enabled by the plugin. Report issues with redacted logs only; do not attach snapshots, floor maps, or credential files.

## Development

```sh
python3 -m unittest discover -s tests -v
python3 -m py_compile omarock.py
omarchy plugin validate .
```

Read-only helper: `~/.local/share/omarock/venv/bin/python omarock.py snapshot`. The pure-stdlib `cached` command reads private state without connecting. All device code uses python-roborock 7.23.2.

## Credits and licensing

Connectivity and parsing: [python-roborock](https://github.com/Python-roborock/python-roborock), under its own license. Design research: [roborock-web](https://github.com/sakerrr/roborock-web) and [saros-dashboard](https://github.com/datori/saros-dashboard). No dashboard source copied. Native UI uses Omarchy’s existing `Ui.BarWidget`, `Ui.Panel` and `Ui.KeyboardPanel` contracts. MIT license covers this project, not third-party dependencies. See `docs/VERIFICATION.md` for exact evidence and outstanding tests.

### Cleaning rhythm (Timeline)
Native floor-grouped timeline: whole-floor rows plus each room, with independent
vacuum and mop lanes. Filter by floor; Edit saves a local repeat interval (Off or
1/2/3/7/14/30 days). Dates are anchored when the plan is saved. A due marker is a
plan, **not evidence of completed cleaning**. Plans do not automatically dispatch
or create Roborock timers. `Clean now` opens the Overview selection for review;
it never bypasses the active-floor/physical-floor checks or control lock.

Imported history currently lacks trustworthy room-and-cleaning-mode attribution;
last-clean dates therefore remain unknown. Existing floor activity remains under
History. A future scheduler needs explicit commissioning, sleep/offline recovery,
physical-floor availability and reliable completion tracking before automation
can be enabled. Local plans are private (`~/.local/state/io.github.brokemac79.omarock/plans.json`).


### Timed desktop schedules
Schedules is separate from local Timeline reminders. Choose floor/room, vacuum
or mop, time and weekdays. Timezone is Europe/London including GMT/BST. Disabled
jobs can be saved before commissioning. Enabling requires explicit physical-floor
confirmation and the existing private allow_control safety gate; this release
does not unlock untested cleaning controls.

Enabled schedules are bound to the Roborock account and selected robot at confirmation.
Refresh the robot status before saving an enabled schedule. Old unbound jobs and
jobs for another account or robot cannot dispatch. Delete and recreate a job
with explicit confirmation to schedule it for a different target.

The optional systemd timer is distributed separately from the core candidate. When installed it checks once per minute. Surface must be awake,
signed in and online: these are **not Roborock cloud/device timers**. Missed jobs
are skipped (no surprise catch-up). No map switching. Current map, battery, errors
and busy status are checked again before dispatch. Keeping the robot physically
on the correct floor remains the user's responsibility; map selection alone
cannot establish its physical location. Attempt reservations survive restarts;
uncertain outcomes are never automatically retried. Outcomes appear in Schedules.
Other due jobs may be skipped if the robot is busy: no cleaning queue is implied.

No live scheduled cleaning has been commissioned/tested yet. Automated starts
remain locked. Use the official Roborock app for commissioned device schedules.

### Upgrading shared storage

**If using the optional scheduler, before updating or launching any new helper:**

1. Run `systemctl --user stop omarock-scheduler.timer`. Wait for
   `systemctl --user is-active omarock-scheduler.service` to report
   `inactive` and let any manually started old helpers finish. Do not
   kill a running clean request or start another old helper.
2. Update the plugin and run the offline command below. A busy or unsafe
   legacy device lock or an ambiguous journal blocks migration. Resolve
   errors before continuing. The lock only protects the copy: it cannot
   stop an old timer firing later.
3. Check stderr and compare schedules and reservations locally. For a
   first migration, set `root="${XDG_STATE_HOME:-$HOME/.local/state}"`
   and for each existing legacy file (`f=schedules.json`, then
   `f=schedule-journal.json`) run
   `cmp -s "$root/omarock/$f" "$root/io.github.brokemac79.omarock/$f" && echo match`.
   A journal may be absent before the first reservation. If files differ
   or expected records are missing, keep the timer stopped and reconcile
   reservations manually; never overwrite newer state or clear the journal.
4. Only once verified, run `systemctl --user start omarock-scheduler.timer`
   if it was running before.

Before removing the unrelated music player, run `python3 omarock.py cached`
from the updated plugin directory (offline). Check stderr for skipped files.
All commands first check the old `omarock/` folders under XDG_CONFIG_HOME
(default `~/.config`) and XDG_STATE_HOME (default `~/.local/state`).
New writes use `io.github.brokemac79.omarock/` under those same roots.

Only recognised Roborock config.json (device_id or allow_control, optionally
desktop_notifications) and state records are copied: snapshot.json,
floor-maps.json, history.json, path-captures.json, alerts.json, plans.json,
room-preferences.json, schedules.json, schedule-journal.json and requests.jsonl.
Directories are 0700 and copies 0600. Existing files win; missing copies can
be reimported on subsequent starts. Empty, malformed or ambiguous candidates
are reported by name only. Links, locks, temporary files and unrelated data
are not imported. Legacy copies remain private data: do not delete entire
shared directories. The venv and vendor login cache have not moved.
