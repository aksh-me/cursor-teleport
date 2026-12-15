# Acceptance checklist (SPEC.md §12)

Checked on 2026-12-14 on one Windows 11 PC: main monitor 1920×1080 at 125% scaling, with a second monitor 1920×1080 at 100% to its left and 281 px higher.

**Who checked:** "Tests" means automated tests. "Me" means Claude, using the code, logs and rendered frames, never real eyes on the screen. "You" means you, on your real monitors.

| # | Requirement | How it was checked | Result |
|---|---|---|---|
| 1 | Moving fast left→right, right→left and (if stacked) up/down plays the correct direction set | Tests (stacked and side by side); you, left↔right | ✅ Passed |
| 2 | Exit and entry sit exactly on the monitor edges where the cursor actually crossed | Tests (crossing maths, gaps between monitors, mixed scaling); you, debug overlay | ✅ Passed |
| 3 | The splash never shows on the neighbouring monitor | Tests (windows cut at the monitor edge at 10 sizes); you | ✅ Passed |
| 4 | On a fast flick the blob catches the cursor; on a slower crossing the stream stays joined | Tests; you | ✅ Passed |
| 5 | The re-formed arrow lands exactly on the real cursor, with no jump when the real cursor reappears | Tests (last frame sits on the live position); you | ✅ Passed |
| 6 | Slow drift across a boundary does **not** trigger | Tests; you (milestone 5) | ✅ Passed |
| 7 | Dragging a window across monitors does **not** hide the cursor | Tests; you (milestone 5) | ✅ Passed |
| 8 | No effect while a full-screen game or video is in front | Tests; you (milestone 5, video) | ✅ Passed |
| 9 | Clicks and typing are never blocked; focus is never stolen; nothing in Alt-Tab or the taskbar | Tests (window styles); you | ✅ Passed |
| 10 | Sharp at 100%, 125%, 150% and 200% scaling, including mixed-DPI pairs | Tests (sizes per scaling); you at 100% and 125% only | ✅ Passed at 100% and 125% (150% and 200%: tests only) |
| 11 | Readable on white and dark backgrounds | Me (light and dark contact sheets); you | ✅ Passed |
| 12 | Killing the app at any moment brings the cursor back by itself within 1 second, without a restart | Safety drill (milestone 1); you, built app | ✅ Passed |
| 13 | Freezing the app while the cursor is hidden brings it back within 2 seconds at normal speed | Safety drill (milestone 1) | ✅ Passed in the milestone 1 safety drill |
| 14 | The rescue key and the .bat both work, with the app running and closed | Safety drill (milestone 1); you, built app | ✅ Passed |
| 15 | Idle CPU < 1%, memory < 150 MB, startup < 2 s | Me, from your running copy | ✅ CPU 0.5% of the PC when idle; memory 87 MB (app 58 + guardian 28); ready under 2 s |

Also checked on the finished app: locking the PC (Win+L) and signing back in, the rescue key and `restore_cursor.bat` with the app running and closed, and Start with Windows turned on and off.

Not checked: 150% and 200% scaling on real monitors, other Windows versions, and running the app as administrator.
