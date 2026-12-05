# Daily operations and local runtime

[简体中文](operations.md) | **English**

Author: 张怀森｜大冰的小屋

Built through the author's ongoing iterations and improvements to the live capture workflow.

[Documentation home](../README.en.md) · [Getting started](getting-started.en.md) · [Troubleshooting](troubleshooting.en.md)

`<APP>` means the runtime directory, normally `~/Applications/LiveMonitorWorkbench`. Do not start the application in `assets/workbench`, which is the clean source template. The service is local; it is not a public hosting endpoint.

## Start, stop, and identify an existing instance

Check `<APP>/data/supervisor.pid` and the process command to confirm ownership of an installation. A healthy port 8765 does not identify which installation owns it. Reuse an existing instance. Check active recordings and back up data before upgrades.

Start with `<APP>/.venv/bin/python <APP>/service_control.py start`; use `stop` instead of `start` to stop. Stop is asynchronous: wait for the old supervisor to exit before restarting. Closing the webpage does not stop capture. Production startup uses `supervisor.py`; running `server.py` directly omits recovery and idle-sleep prevention.

A desktop `.command` shortcut should call the installed startup script using the user's actual path. Optional login startup is in settings and is disabled by default. Closing the lid, manual sleep, and shutdown can interrupt capture.

## Accounts and local API

Use the UI to add the URLs the user provides; do not preconfigure real accounts. Supported forms include Douyin live rooms and search links containing a live room ID, and Kuaishou profile / live room URLs.

For controlled local API use, GET `/api/state`, keep its `token` in memory, and send JSON POST requests with `X-Workbench-Token`. Do not print or publish tokens, cookies, or signed stream URLs.

- POST `/api/accounts`: `{"name":"label","url":"user-provided URL"}`.
- POST `/api/account/action`: `{"id":"account ID","action":"pause"}`. Other actions: `resume`, `check`, `auto_record` (toggle), `browser`, `browser_background`, `browser_stop`, `delete`.
- `check` requires an enabled account and continues normal polling. It is not a single paused check. For an explicitly requested single Kuaishou check, keep the account paused, open its browser, and read the fresh `data/browser_probes/<ID>/startup.json` startup result. Verify its timestamp without resuming or creating another probe.
- Removing a monitor keeps history. `/api/session/delete` with confirmation permanently deletes that session's files; active recordings cannot be deleted.

## Know what each action means

| Action / status | Meaning |
| --- | --- |
| Close the workbench webpage | Monitoring and recording continue. |
| Close a Douyin comment window | During recording, reopening is usually attempted within 5–7 seconds; video continues. Startup has a 120-second grace period. |
| Pause monitoring | Stops that account's recorder and browser; no automatic reopening. Other accounts continue. |
| Stop the workbench | Stops all accounts and exits the supervisor. |
| Connected | A browser heartbeat, not proof of new saved comments. |
| Writing | Recent growth of a recording file; inspect the timestamp too. |
| Check failed | Current live status is unknown, not confirmed offline. |

## Comments, media, and settings

Comments come from visible page DOM in a dedicated Chrome profile. Inspect the last saved comment, not just connection status. An offline account may have no comment window; live recording starts one and restores it if needed.

Kuaishou checks use a reusable dedicated probe tab and match new request IDs to new replies. Do not reuse stale offline snapshots. Pause before manual login / security verification; avoid refreshes or mode changes during verification. Explicit verification blocks automatic reopening and headless switching. Do not copy everyday Chrome credentials.

The recording library supports search, date filters, favorites, notes, markers, playback, and downloads. The comment timeline supports search and CSV export. Video offsets use local receive time and can be calibrated in the player. Exports may contain private operational data.

Fresh defaults: 60-second polling, 30-minute segments, 3 GB disk reserve, 90-second stalled-write threshold. Quality and segmentation affect new recordings. Changing the storage location affects new material only; existing files are not moved. Click **保存设置** (Save settings) after editing.

## Language and data locations

The top-right **Language** selector switches the main UI between 简体中文 / English. **User guide** opens `/help.html` with the same preference. The UI and guide share local browser storage, synchronize open pages on the same origin, and retain the choice after reload or reopening. Choose again in a different browser, at a different address, or after clearing site data. Switching does not submit forms or change monitoring, recording, or unsaved inputs. Account names, comments, notes, and raw platform diagnostics stay unchanged. Repository guides have language links at the top.

Private runtime data includes `data/workbench.sqlite3`, `data/profiles/`, `data/browser_sessions/`, and `data/browser_probes/`. Recordings default to `recordings/`. Keep them outside GitHub uploads. See [backup and upgrades](backup-upgrade.en.md).
