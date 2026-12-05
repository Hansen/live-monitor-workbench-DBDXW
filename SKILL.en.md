# Live Monitor Workbench: agent instructions

[简体中文](SKILL.md) | **English**

Author: 张怀森｜大冰的小屋

Built through the author's ongoing iterations and improvements to the live capture workflow.

This is the English companion to `SKILL.md`; the skill identifier remains `live-monitor-workbench`. Use the user's preferred documentation language. Preserve the author credit in usage documents.

The bundled local application is in `assets/workbench/`. It targets macOS, Python 3.11+, Google Chrome, and FFmpeg, with a first-time online dependency download. The default URL is `http://localhost:8765/`.

## Route the request

- First use: [getting started](references/getting-started.en.md).
- Installation, startup, accounts, API, and media: [operations](references/operations.en.md).
- Errors and platform challenges: [troubleshooting](references/troubleshooting.en.md).
- Data preservation, upgrades, and removal: [backup guide](references/backup-upgrade.en.md).
- Implementation and regression checks: [architecture](references/architecture.en.md).

Check for an existing installation before creating another instance. Install using `python3.11 scripts/install.py --target "$HOME/Applications/LiveMonitorWorkbench"`. The installer does not start the service or add accounts. Keep runtime data outside the skill directory. Use `scripts/doctor.py --target <installation>` to inspect dependencies.

## Runtime rules

Check active recordings before restarts or changes. A connected heartbeat is not evidence of new comments; distinguish successful offline checks, failed checks, verification blocks, file growth, and saved comments.

Live detection with automatic recording enabled starts FFmpeg and a comment browser. During Douyin recording a closed collector usually reopens within 5–7 seconds, with a 120-second startup grace period. Missed comments may be unrecoverable. Paused accounts must not reopen.

Kuaishou uses a dedicated browser profile. Manual login and background mode share that profile, not the user's everyday Chrome credentials. Avoid mode switches and refreshes during verification. Explicit challenges stop automated requests / reopening; rate limits back off. Keep user-paused accounts paused and make only bounded single checks when requested. The user completes CAPTCHAs; do not promise to bypass restrictions.

Deletion permanently removes session media. Show the exact session, file count, and size before an authorized deletion.

The top-right Language selector switches the workbench UI and local User guide between zh / en and remembers the preference in the current browser. It changes display only, without submitting forms or changing monitoring settings. Account names, comments, notes, and raw platform diagnostics retain their original text.

## Validation limits

Inspect `/api/health`, enabled / automatic-recording states, check times and errors, browser heartbeats, last saved comments, and video growth. Run source tests in an isolated environment. An offline real account cannot verify actual live recording or comment capture. Visible-DOM capture is not complete comment access; network, sleep, platform changes, and restrictions can create gaps.
