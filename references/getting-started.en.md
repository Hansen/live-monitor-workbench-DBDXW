# Getting started: your first recording

[简体中文](getting-started.md) | **English**

Author: 张怀森｜大冰的小屋

Built through the author's ongoing iterations and improvements to the live capture workflow.

[Documentation home](../README.en.md) · [Daily operations](operations.en.md) · [Troubleshooting](troubleshooting.en.md)

## 1. Understand the two components

The Skill instructs the assistant; the workbench is the program that records video. Install the repository in the skills directory, then install the application into a separate runtime directory. Do not generate login sessions inside the repository.

Follow the [README installation steps](../README.en.md#step-1-install-the-skill). If a destination exists, identify the previous installation before proceeding. Do not overwrite or delete it blindly.

## 2. Start for the first time

Run in Terminal:

```sh
/bin/zsh "$HOME/Applications/LiveMonitorWorkbench/启动工作台.command"
```

Your browser should open `http://localhost:8765/` and display **直播监控工作台** (Live Monitor Workbench). The account list starts empty. Use **语言 / Language** at the top right to select 简体中文 / English. The UI and local **User guide** share the choice and remember it in the same browser.

## 3. Add one account first

1. Click **添加监控** (Add monitor).
2. Enter a recognizable label and the URL of an account you are authorized to capture.
3. Click **添加并启用监控** (Add and enable). The account should appear in the list.
4. Open **监控账号** (Monitored accounts) and confirm **自动录制** shows **已开启** (Enabled).
5. Inspect the latest check. Offline means waiting; a failed check needs investigation.

If login is needed, click **打开采集浏览器** (Open collector browser) and sign in manually in its dedicated window. Its profile is separate from everyday Chrome. Pause the account for a verification challenge or rate limit and follow [troubleshooting](troubleshooting.en.md); avoid repeated attempts.

## 4. Verify the first live session

| What to verify | Evidence |
| --- | --- |
| Live detection | Live status and a new last-check timestamp. |
| Video writes | Writing status and last-write time keep updating; a video file appears. |
| Comments saved | Last-comment time updates and new comments appear on the comment timeline. |
| Usable media | After stopping, play a segment and check picture and sound; absent source audio cannot be reconstructed. |

An offline account allows checks of settings, connectivity, and detection only. It does not prove real recording or comment capture. Only page-visible comments are collected; comments during recovery may be missed.

## 5. Finish

To pause one account, click **暂停监控**. To stop all capture, run **停止工作台.command**. Closing the webpage does not stop the service. See [backup and upgrades](backup-upgrade.en.md) before preserving or moving your data.
