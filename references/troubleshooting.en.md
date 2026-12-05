# Troubleshooting and safe issue reports

[简体中文](troubleshooting.md) | **English**

Author: 张怀森｜大冰的小屋

Built through the author's ongoing iterations and improvements to the live capture workflow.

[Documentation home](../README.en.md) · [Getting started](getting-started.en.md) · [Backup and upgrades](backup-upgrade.en.md)

## Find the failing stage

Check dependencies, local service, platform detection, video writes, then saved comments. Use fresh timestamps or actual files at each stage instead of trusting stale status.

| Symptom | Next step |
| --- | --- |
| Command not found | Check Python, FFmpeg, ffprobe, and Git installation / PATH. Instructions use Python 3.11; a compatible version may be substituted. |
| Installation failed / nonempty destination | Keep the directory for investigation. Reuse an existing installation or select a new empty destination; do not repeatedly overwrite. |
| localhost does not open | Run the installed startup script and inspect that installation's `data/server.log`. Port 8765 is intended for one instance. |
| Page works but check time is stale | Inspect service connection, pause status, next retry time, and logs. Avoid repeatedly clicking Check. |
| Offline | Wait for the next check. No new video or comments is expected while offline. |
| Live without a video file | Check automatic recording, disk reserve, and last video write. Inspect that session's `ffmpeg.log`. |
| Video stops growing | Inspect logs and the stalled-write recovery threshold. Network or platform errors may leave a gap; preserve existing files. |
| Comment window closed | It reopens during Douyin recording. With no active recording it does not reopen. Login / verification may need manual attention. |
| Heartbeat without comments | Check whether the live page actually shows comments. Missing metrics must not be invented; changed page structure may require maintenance. |
| Comment timing is off | Use player offset calibration. It adjusts receive-time alignment, not missing video frames. |

## Kuaishou challenges and rate limits

1. Pause that account.
2. If verification is needed, open its dedicated collector window once and complete it yourself.
3. Avoid repeated refreshes, restarts, or headless mode switches during verification.
4. If requests are still too frequent, keep it paused and stop attempts. No fixed reset time is provided by the platform.
5. Resume when ready and inspect a fresh result. Without a new successful result, capture has not been confirmed restored.

Access in everyday Chrome does not prove a collector session works. Login success does not guarantee later requests are accepted. Do not evade verification using identity changes, rotating proxies, or aggressive retries.

## Report an issue safely

In [GitHub Issues](https://github.com/Hansen/live-monitor-workbench-DBDXW/issues), describe the OS version, failing step, expected / actual behavior, time, and bounded checks already performed. Share only a small relevant sanitized log excerpt.

Do not include cookies, tokens, verification codes, login QR codes, signed stream URLs, complete databases, browser profiles, private comments, or full personal paths. Crop account details, notifications, and unrelated windows from screenshots. When unsure, summarize the error in text instead of uploading your data directory.
