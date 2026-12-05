# Live Monitor Workbench · Codex Skill

[简体中文](README.md) | **English**

**Author: 张怀森｜大冰的小屋**

Built through the author's ongoing iterations and improvements to the live capture workflow.

Monitor selected Douyin and Kuaishou accounts on your Mac. When a successful check detects a live stream, the workbench can record it automatically and collect comments and metrics visible on the page. This repository includes an installable Codex Skill and the complete local application source. No cloud server is required.

[Download a release](https://github.com/Hansen/live-monitor-workbench-DBDXW/releases/latest) · [Automated tests](https://github.com/Hansen/live-monitor-workbench-DBDXW/actions/workflows/test.yml) · [Report an issue](https://github.com/Hansen/live-monitor-workbench-DBDXW/issues)

> Currently supports **macOS**. The workbench UI and guides support Simplified Chinese / English and remember the choice in the current browser. Login requirements, CAPTCHAs, and rate limits can prevent capture. Complete recordings and a complete comment history are not guaranteed.

## Guides and onboarding

Every usage document includes Chinese / English links and the credit “张怀森｜大冰的小屋”.

| Task | Guide |
| --- | --- |
| First installation, account, and recording verification | [Getting started](references/getting-started.en.md) |
| Status meanings, start / stop, comments, media, settings, and API | [Daily operations](references/operations.en.md) |
| Login, rate limits, missing comments, or video problems | [Troubleshooting](references/troubleshooting.en.md) |
| Preserve history, move, upgrade, or remove | [Backup and upgrades](references/backup-upgrade.en.md) |
| Implementation and test boundaries | [Maintenance](references/architecture.en.md) |

Use **Language** at the top right to switch between 简体中文 / English. The UI and local **User guide** share the preference across reloads and reopened pages; open pages on the same origin synchronize. Account names, comments, notes, and raw platform diagnostics keep their original text. Switching does not change monitoring, recording, or unsaved form values. Choose again after clearing site data, changing browsers, or using a different address. First-time users should verify a real session using the getting-started guide.

## Features

| Feature | What it does |
| --- | --- |
| Account monitoring | Add Douyin live room links or Kuaishou profile / live room links. Pause, resume, or remove accounts. A fresh installation has no preconfigured accounts. |
| Automatic recording | With automatic recording enabled, a successful live check starts FFmpeg recording. Files are segmented and organized by account, date, and session. |
| Comments and metrics | Collect comments visible on the live page and available audience / like metrics, with update timestamps. Unavailable values remain blank. |
| Comment navigation | Search comments, export CSV, jump to associated recording times, and calibrate timing offsets. |
| Recording library | Search and filter by date; add favorites, notes, and markers; play or download segments; delete a recording session. |
| Recovery | A supervisor restarts a crashed service; stalled recordings are retried. During a Douyin recording, a closed comment window is usually reopened in about 5–7 seconds. |
| Local controls | Inspect check times, comment connections, metric freshness, and video writes. Configure storage, reserved disk space, and optional login startup. |

Kuaishou checks use a dedicated browser session. An explicit security challenge stops automatic requests and window reopening for manual handling; rate limits use backoff. Chrome sandboxing is explicitly enabled.

## Requirements

You need:

- A Mac. Windows is not supported; Linux is used only for some automated tests.
- **Python 3.11 or later**. Commands below use `python3.11`; replace it with another installed compatible version if needed.
- [Google Chrome](https://www.google.com/chrome/), installed at `/Applications/Google Chrome.app`.
- FFmpeg, including both `ffmpeg` and `ffprobe`, available in your terminal's PATH.
- Git to download the repository, and Codex to load and invoke the Skill. You can also run the local workbench without invoking the Skill.
- An internet connection and enough disk space for recordings. The first installation downloads Python dependencies and Node.js.

If you already have [Homebrew](https://brew.sh/), run:

```sh
brew install python@3.11 ffmpeg git
```

Then run these commands individually in Terminal:

```sh
python3.11 --version
ffmpeg -version
ffprobe -version
git --version
```

Each should print version information. If a command is not found, install that tool and configure PATH before continuing.

## Step 1: Install the Skill

Run in Terminal:

```sh
mkdir -p "$HOME/.codex/skills"
git clone https://github.com/Hansen/live-monitor-workbench-DBDXW.git "$HOME/.codex/skills/live-monitor-workbench"
```

This file should now exist:

```text
~/.codex/skills/live-monitor-workbench/SKILL.md
```

If you customized `CODEX_HOME`, use `skills/live-monitor-workbench` inside that directory instead. If the destination already exists, check whether the Skill is already installed; do not overwrite it.

**Without Git:** download the ZIP from the [release page](https://github.com/Hansen/live-monitor-workbench-DBDXW/releases/latest), extract it, and place the `live-monitor-workbench` folder inside `~/.codex/skills/`. Avoid an extra nested folder with the same name. The `.skill` file contains the same files as the release ZIP; Codex can use the extraction method above, so your OS does not need a file association for `.skill`.

## Step 2: Install the workbench

The Skill provides instructions for the assistant. The workbench is the local application that records video and collects data. They use separate directories:

| Directory | Purpose |
| --- | --- |
| `~/.codex/skills/live-monitor-workbench/` | The Skill and clean source files, suitable for updates. |
| `~/Applications/LiveMonitorWorkbench/` | Runtime installation, dependencies, login sessions, account database, and recordings. |

You can open a new Codex conversation and ask:

```text
Use $live-monitor-workbench to install Live Monitor Workbench on my Mac. Check for an existing instance first, then explain how to add an account.
```

Or install it yourself in Terminal:

```sh
cd "$HOME/.codex/skills/live-monitor-workbench"
python3.11 scripts/install.py --target "$HOME/Applications/LiveMonitorWorkbench"
python3.11 scripts/doctor.py --target "$HOME/Applications/LiveMonitorWorkbench"
```

The installer copies the application source, creates a separate Python environment, and installs pinned dependencies and Node.js. **It does not start the service or add accounts.** Continue after you see `安装完成` (“Installation complete”).

`doctor.py` prints local dependency checks. Before startup, `service_healthy: false` is expected. The diagnostic does not prove that platform login, recording, or comment capture works.

The installer refuses to overwrite a nonempty directory. If installation fails, keep the directory while investigating the error. For another attempt, choose a different empty directory; do not delete a directory that may contain recordings or login sessions. A full first-time online installation still needs verification in your own environment.

## Step 3: Start and add an account

Start the workbench:

```sh
/bin/zsh "$HOME/Applications/LiveMonitorWorkbench/启动工作台.command"
```

Your browser should open **[http://localhost:8765/](http://localhost:8765/)** and show `直播监控工作台` (“Live Monitor Workbench”). The account list is initially empty.

1. Click **添加监控** (“Add monitor”) and enter an account label and its profile / live room URL.
2. Click **添加并启用监控** (“Add and enable monitoring”). The account appears in the monitor list.
3. On **监控账号** (“Monitored accounts”), confirm **自动录制** (“Automatic recording”) shows **已开启** (“Enabled”).
4. Check **最近检测** (“Last check”) and any error message. A successful **未开播** (“Offline”) result means the workbench waits for the next check. Detecting a live stream starts recording and opens the comment collector.

Supported URL forms are shown below. Replace the angle-bracket placeholders with the actual room or account ID; do not paste these examples unchanged:

```text
https://live.douyin.com/<room-id>
https://www.douyin.com/jingxuan/search/...?live_web_rid=<room-id>
https://www.kuaishou.com/profile/<account-id>
https://live.kuaishou.com/u/<account-id>
```

If login is required, click **打开采集浏览器** (“Open collector browser”) for that account and sign in manually in its dedicated Chrome window. This window uses a separate profile from your everyday Chrome; you do not need to copy your regular Chrome cookies.

## Everyday use

| Task | Action / expected behavior |
| --- | --- |
| Confirm video is being saved | Check **视频最后写入** (“Last video write”) and **正在写入** (“Writing”). A “Live” status alone does not prove a file is growing. |
| Confirm comments are arriving | Check **最近评论入库** (“Last comment saved”). A connected browser status only indicates a heartbeat. |
| Pause one account | Click **暂停监控** (“Pause monitoring”). Its recording and collector window stop and will not reopen automatically. Other accounts continue. |
| Resume an account | Click **恢复监控** (“Resume monitoring”). Checks resume, and recording starts when a live stream is detected and automatic recording is enabled. |
| Request another check | For an enabled account, click **检测** (“Check”). Normal monitoring continues afterward; this is not a single check while paused. |
| Browse recordings | Open **录制素材** (“Recordings”) to search, filter, play / download segments, and add favorites, notes, or markers. |
| Browse comments | Open **评论时间轴** (“Comment timeline”) to search or export CSV. Comments associated with a recording can navigate to that video time. |
| Remove an account | Click **删除监控** (“Remove monitor”). Monitoring stops and historical recordings remain. |
| Delete a recording | In the library, click **删除素材** (“Delete recording”), verify the account, time, and segment count, then confirm. Session files are permanently deleted; active recordings cannot be deleted. |
| Change storage settings | Open **采集设置** (“Capture settings”) to change the destination for new recordings, segment duration, or reserved disk space. Existing recordings keep their original locations. |

**Closing the workbench webpage does not stop background capture.** Keep the Mac powered on and connected. Closing the lid, sleeping the Mac manually, or shutting down can cause gaps. The default check interval is 60 seconds; settings allow a minimum of 30 seconds for Douyin and 60 seconds for Kuaishou.

During Douyin recording, the workbench attempts to restore an exited comment window while video recording continues. A starting page gets a 120-second loading grace period. If the account is offline and no recording is active, closing its comment window does not trigger reopening. Comments missed while the window was closed may not be recoverable.

### Stop the entire workbench

```sh
/bin/zsh "$HOME/Applications/LiveMonitorWorkbench/停止工作台.command"
```

Stopping may take a moment. Wait for the service and its windows to exit before starting again; avoid repeated clicks. You can also open the runtime directory in Finder and double-click its start / stop `.command` files. See [operations](references/operations.en.md) for desktop shortcuts and optional login startup.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| Skill is not found | Confirm `SKILL.md` is directly inside `~/.codex/skills/live-monitor-workbench/`, then open a new Codex conversation. |
| Installer reports a nonempty directory | Reuse an existing installation, or choose an empty directory for a new one. Do not overwrite runtime data. |
| Page does not open, or shows another workbench | The default port, 8765, is intended for one instance. Identify the existing service before starting another copy. |
| No comments arrive | Confirm the account is live, its collector page shows comments, and any required login is complete. A heartbeat alone does not prove comments were saved. |
| Kuaishou requires a slider or security check | Pause the account and complete the challenge manually in the dedicated window. Avoid repeated refreshes, restarts, or switches to headless mode. Resume only after verification and inspect a fresh check result. |
| “Requests too frequent” or risk-control error | Keep the account paused and stop repeated attempts. The platform determines when restrictions end; this Skill cannot guarantee removal of rate limits or recovery of missing recordings. |
| Updating the Skill | Check local changes before updating its directory. Updating the Skill does not automatically update the application copied into the runtime directory. Check active recordings and back up data before a separate application upgrade. |

## Local data and privacy

Important files in the runtime directory:

```text
LiveMonitorWorkbench/
├── .venv/                       Python environment
├── data/workbench.sqlite3       Accounts, recordings, comments, metrics, settings
├── data/profiles/               Dedicated browser profiles and login state
├── data/browser_sessions/       Local session synchronization files
├── data/browser_probes/         Local Kuaishou check requests and responses
└── recordings/                  Default recording directory (configurable)
```

The repository and release packages do not contain preconfigured real accounts, cookies, browser profiles, recordings, or historical screenshots. Data generated after installation belongs to your local environment. **Do not upload the runtime directory.** `.gitignore` is an additional precaution, not a replacement for reviewing upload contents.

Platform requests go directly to Douyin or Kuaishou; this project does not provide a cloud capture service. Comments are collected from the visible page DOM, so fast scrolling, rerenders, network issues, and page changes may cause missed or duplicate comments. Comment timing uses local receive time and may need calibration. Capture only content you are authorized to use.

## Development and validation

These commands assume the workbench was installed at the default location:

```sh
cd "$HOME/.codex/skills/live-monitor-workbench"
"$HOME/Applications/LiveMonitorWorkbench/.venv/bin/python" scripts/validate_release.py
cd assets/workbench
PYTHONDONTWRITEBYTECODE=1 "$HOME/Applications/LiveMonitorWorkbench/.venv/bin/python" -m unittest discover -s tests -v
```

The 49 tests (including language preferences and user-content preservation) use temporary databases, mocked platform responses, and local video. They cover FFmpeg writes, comment deduplication and timing, Douyin window recovery, pause protection, and service recovery; they do not contact real live platforms. GitHub Actions runs the release check and these tests. See [the test page](https://github.com/Hansen/live-monitor-workbench-DBDXW/actions/workflows/test.yml) for the latest results. Passing tests does not prove that a real account has passed platform verification.

After changing repository files, update the SHA-256 file list in `MANIFEST.json` before running the release check. See [architecture](references/architecture.en.md) and [operations](references/operations.en.md) for maintenance details.

## License and feedback

Third-party dependencies, Chrome, FFmpeg, and Node.js are installed separately and retain their respective licenses. This project does not currently specify an open-source LICENSE; public visibility alone does not grant unrestricted redistribution rights.

When reporting an [issue](https://github.com/Hansen/live-monitor-workbench-DBDXW/issues), include your macOS version, installation stage, and a sanitized error message. Do not include cookies, verification codes, login QR codes, signed video stream URLs, or a complete account database.
