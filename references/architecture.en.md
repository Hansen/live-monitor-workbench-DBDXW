# Maintenance and validation

[简体中文](architecture.md) | **English**

Author: 张怀森｜大冰的小屋

Built through the author's ongoing iterations and improvements to the live capture workflow.

[Documentation home](../README.en.md) · [Operations](operations.en.md)

Application source is in `assets/workbench/`; no frontend build is required. `server.py` provides stdlib HTTP, SQLite state, polling, and FFmpeg segmented recording. `static/` contains vanilla JS/CSS. `resolver.py` resolves streams in an isolated subprocess so a timeout does not block the monitor loop. `supervisor.py` enforces a single instance and recovers crashes; caffeinate prevents idle sleep on macOS.

`browser_collector.py` uses local Chrome through Playwright with sandboxing enabled. It reads visible comments, metrics, and heartbeats. `browser_probe.py` performs fresh normal navigations in Kuaishou's dedicated context. `kuaishou_resolver.py` parses complete initial room state and distinguishes offline, rate-limited, and verification-blocked responses. Unknown structures must remain errors; never select another recommended stream.

Fresh defaults are 60-second polling, 90-second stalled-write threshold, and 3 GB free-space reserve. Minimum polling is 30 seconds for Douyin and 60 for Kuaishou. Files are organized by account, date, and session. FFmpeg writes fragmented MP4 segments and an actual segment-time list. Comment offsets use local receive time relative to recording startup and can be calibrated.

Run `python -m unittest discover -s tests -v` from the application source directory. Tests cover live triggers, Douyin window recovery, paused Kuaishou isolation, comment-launch failures without video interruption, real local FFmpeg output, deduplication and timing, recovery, deletion, and path protection. Tests use temporary data and isolated services, not live platform access.

Regenerate the SHA-256 map in `MANIFEST.json` after changing distributed files, excluding the manifest itself. CI validates source and isolated tests on Linux; macOS is the primary runtime and Windows is unsupported. No real platform credentials belong in CI.

`static/i18n.js` translates controlled UI text and static template chunks while leaving interpolated user content unchanged. Backend messages use exact known-message matches; other diagnostics retain their original text. `static/language-ui.js` updates labels and the active view without submitting forms or resetting unsaved inputs. The local guide, `static/help.html`, does not request account or session APIs. Both pages use `live-monitor-language`, storing only zh / en, with a fallback read of the legacy `live-monitor-help-language` key. Storage events synchronize same-origin pages. Switching works when storage is blocked, but persistence does not. Date, time, and number formatting follows the display language; stored data and export formats do not change.
