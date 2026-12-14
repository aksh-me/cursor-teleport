# Cursor Teleport Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Windows tray app that melts the mouse cursor into manga ink at one monitor's edge and re-forms it on the next monitor, without ever leaving the user with an invisible cursor.

**Architecture:** A Qt tray app polls the cursor in real pixels, detects monitor crossings with pure (Qt-free) maths, and plays pre-made PNG frames in small click-through windows. One class (`CursorGuard`) is the only code allowed to hide the cursor, and a separate guardian process ends the app if it freezes mid-hide. The art is generated offline by numpy scripts that are never shipped in the app.

**Tech Stack:** Python 3.11, PySide6-Essentials 6.12.1, ctypes. Dev only: numpy 2.4.6, opencv-python-headless 5.1.0.95, pillow 13.0.0, pytest 9.2.0, pyinstaller 6.22.3.

**Spec:** [`SPEC.md`](../../../SPEC.md) (section numbers below refer to it) and [`reference/storyboard.jpg`](../../../reference/storyboard.jpg)

## Global Constraints

- **Tell the user and wait for a yes before running anything that hides the real cursor.** Automated tests must never hide it: they use a fake backend.
- Only `safety.CursorGuard` and the guardian/rescue code may call `cursor_hide`. Never use `SetSystemCursor`.
- Positions are real pixels from Win32. "Logical px" = real px / monitor scale. Never use `QCursor.pos()`, `QScreen.geometry()` or `screenAt()` for crossings or placement.
- No admin rights, no network access at runtime.
- Idle CPU < 1%, memory < 150 MB, startup < 2 s.
- Overlays never take focus, block clicks, or show in Alt-Tab or the taskbar.
- The arrow always points up-left, whatever the direction of travel. Monochrome only.
- Commits and pull requests carry no "Co-Authored-By: Claude" or "Generated with Claude Code" lines.
- Ask the user before creating the GitHub repo, pushing, opening or merging a pull request, or publishing a download.
- Claude's desktop app redirects writes to `%APPDATA%` and `HKCU` into a private copy. The user must start the app from their own terminal whenever the log, Start Menu shortcut or autostart entry matters.

## Review Focus

1. **The PC sleeps while the cursor is hidden:** on wake the cursor is visible and the guardian hasn't killed a healthy app. (Task 2)
2. **The user clicks mid-effect:** the real cursor shows at once. (Task 9)
3. **A monitor is unplugged or rearranged mid-effect:** the cursor shows, the windows are rebuilt, nothing crashes. (Task 9)
4. **`config.json` is damaged or has a wrong value:** the app starts with defaults and keeps the bad file as `config.json.bad`. (Task 10)
5. **Only one monitor is connected, or the app is started twice:** with one monitor it sits idle; a second copy exits quietly. (Tasks 3 and 9)

## File Structure

| File | Responsibility |
|---|---|
| `src/cursor_teleport/win32.py` | All ctypes declarations and thin wrappers |
| `src/cursor_teleport/cursor_hide.py` | `hide()` / `show()` through `Magnification.dll` |
| `src/cursor_teleport/guardian.py` | Shared memory between processes, and the guardian loop |
| `src/cursor_teleport/safety.py` | `CursorGuard`: the only way to hide the cursor; watchdog and exit hooks |
| `src/cursor_teleport/rescue.py` | End the app, show the cursor, create the rescue shortcut |
| `src/cursor_teleport/screens.py` | Monitor rectangles and crossing maths (pure) |
| `src/cursor_teleport/tracker.py` | Sample history, speed, trigger rules (pure) |
| `src/cursor_teleport/frames.py` | Manifest, which sets are needed, sprite loading |
| `src/cursor_teleport/overlay.py` | Click-through sprite windows, debug overlay |
| `src/cursor_teleport/player.py` | Timeline maths and the effect player |
| `src/cursor_teleport/config.py`, `tray.py`, `__main__.py` | Settings, tray menu, startup and command-line switches |
| `tools/inkart/shapes.py`, `render.py`, `poses.py` | Distance fields, ink rendering, animation |
| `tools/generate_frames.py`, `contact_sheet.py`, `preview.py` | Art command-line tools |
| `tools/safety_drill.py` | Guided tests that hide the real cursor |
| `restore_cursor.bat` | Double-click rescue (in `tools/`; copied next to the exe in the build) |

One branch per milestone: `m1-safety`, `m2-crossing`, `m3-art`, `m4-effect`, `m5-rules`, `m6-build`. Each ends with the user's test, then a pull request once the user says yes.

---

## Milestone 1: Skeleton and safety

### Task 1: Project skeleton and the hide switch

**Files:**
- Create: `.gitignore`, `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `src/cursor_teleport/__init__.py`, `win32.py`, `cursor_hide.py`
- Test: `tests/test_win32.py`

**Interfaces:**
- Produces: `win32.cursor_pos() -> tuple[int, int]`; `win32.awake_ms() -> int` (from `QueryUnbiasedInterruptTime`, so it doesn't count sleep); `cursor_hide.hide() -> bool`; `cursor_hide.show() -> bool`

- [ ] **Step 1:** `git init -b main`. Commit `SPEC.md`, `reference/`, `docs/` and `.gitignore` (`.venv/`, `build/`, `dist/`, `__pycache__/`, `*.egg-info/`) as `docs: add spec, storyboard and plan`. Then `git switch -c m1-safety`.
- [ ] **Step 2:** Write `pyproject.toml` (package `cursor-teleport`, src layout, Python >= 3.11, pytest `testpaths = ["tests"]`). `requirements.txt`: PySide6-Essentials and `-e .`. `requirements-dev.txt`: `-r requirements.txt` plus the dev packages. Use the pinned versions above. Create `.venv` and install the dev file.
- [ ] **Step 3: Write the failing tests**

```python
def test_cursor_pos_is_on_the_virtual_desktop():
    x, y = win32.cursor_pos()
    assert isinstance(x, int) and isinstance(y, int)

def test_awake_ms_moves_forward():
    a = win32.awake_ms(); time.sleep(0.05); b = win32.awake_ms()
    assert 30 <= b - a <= 500
```

- [ ] **Step 4:** Run `.venv/Scripts/python -m pytest -v`. Expected: FAIL, module not found.
- [ ] **Step 5:** Implement `win32.py` and `cursor_hide.py`. `cursor_hide` calls `MagInitialize` once, on first use, and returns `False` instead of raising if the DLL or a call fails.
- [ ] **Step 6:** Run the tests. Expected: PASS. `hide()` is not called by any test. Commit `feat: add project skeleton and cursor hide switch`.

### Task 2: Guardian process

**Files:**
- Create: `src/cursor_teleport/guardian.py`, `src/cursor_teleport/__main__.py`
- Test: `tests/test_guardian.py`

**Interfaces:**
- Consumes: `win32.awake_ms`, `cursor_hide.show`
- Produces:
  - `class SharedState(name: str = "CursorTeleport")` with int properties `app_pid` and `deadline_ms` (0 = not hidden). Named `mmap`, 16 bytes, so Windows removes it when the last process closes.
  - `GRACE_MS = 400`
  - `run(app_pid: int, state: SharedState, show: Callable[[], bool], poll_ms: int = 100) -> str`, returning `"app_gone"` or `"app_frozen"`
  - `start(app_pid: int) -> subprocess.Popen`, which runs `python -m cursor_teleport --guardian <pid>` (or `CursorTeleport.exe --guardian <pid>` when frozen), with no console window

- [ ] **Step 1: Write the failing tests.** A harmless `python -c "time.sleep(60)"` child stands in for the app; `pid` is the value the child prints from `os.getpid()`, because a venv's `python.exe` is only a launcher.

```python
def test_shows_cursor_when_app_dies(child, state):
    kill_after(child, 0.2)
    assert run(child.real_pid, state, show=spy) == "app_gone"
    assert spy.calls == 1

def test_ends_a_frozen_app(child, state):
    state.deadline_ms = awake_ms() - GRACE_MS - 1
    assert run(child.real_pid, state, show=spy) == "app_frozen"
    assert not is_running(child.real_pid) and spy.calls == 1

def test_leaves_app_alone_within_grace(child, state):
    state.deadline_ms = awake_ms() + 300
    set_after(state, 0.5, 0)              # app showed the cursor 200 ms late
    kill_after(child, 1.2)
    assert run(child.real_pid, state, show=spy) == "app_gone"

def test_sleep_does_not_count_towards_the_deadline():
    # awake_ms must come from the clock that stops during sleep
    assert "QueryUnbiasedInterruptTime" in inspect.getsource(win32.awake_ms)
```

- [ ] **Step 2:** Run `pytest tests/test_guardian.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. The loop waits on the app's process handle with `WaitForSingleObject(handle, poll_ms)`, then checks the deadline. `__main__.py` checks `--guardian` before importing anything from Qt.
- [ ] **Step 4:** Run the tests. Expected: PASS. Also check the guardian imports no Qt: `python -X importtime -m cursor_teleport --guardian 999999` lists no `PySide6`. Commit `feat: add guardian process`.

### Task 3: CursorGuard and single instance

**Files:**
- Create: `src/cursor_teleport/safety.py`
- Test: `tests/test_safety.py`

**Interfaces:**
- Consumes: `SharedState`, `guardian.start`, `cursor_hide`
- Produces:
  - `class CursorGuard(state, backend=cursor_hide, start_guardian=guardian.start)` with `.hide(limit_ms: int) -> bool`, `.show(reason: str) -> None`, `.hidden: bool`, and `.hiding(limit_ms)` as a context manager
  - `install_hooks(guard) -> None` for `atexit`, `sys.excepthook` and `threading.excepthook`
  - `claim_single_instance() -> bool` (named mutex)

- [ ] **Step 1: Write the failing tests** (fake backend and fake guardian)

```python
def test_constructor_shows_the_cursor_unconditionally()      # backend.log == ["show"]
def test_hide_tells_guardian_before_hiding()                 # state.deadline_ms > 0 when backend.hide runs
def test_show_hides_nothing_and_clears_deadline()            # state.deadline_ms == 0, hidden is False
def test_watchdog_shows_after_limit()                        # hide(100); wait 0.3 s; backend.log[-1] == "show"
def test_watchdog_ignores_an_older_hide()                    # hide(100), show, hide(1000): still hidden after 0.3 s
def test_error_inside_hiding_still_shows()                   # raise in `with guard.hiding(600)`: log[-1] == "show"
def test_hide_refused_while_guardian_is_dead()               # returns False, backend.hide not called, guardian restarted
def test_failed_backend_hide_clears_deadline()               # backend.hide -> False: hide() is False, deadline_ms == 0
def test_second_instance_is_refused()                        # a child process holding the mutex: claim is False
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. The watchdog is a `threading.Timer`, so it still works if Qt's loop is busy. Protect hide/show with one `RLock`. If `show` ever returns `False`, log it and end the process with `os._exit(3)`, because process death is what makes Windows restore the cursor.
- [ ] **Step 4:** Run the tests. Expected: PASS. Commit `feat: add cursor guard with watchdog`.

### Task 4: Rescue, minimal tray and the safety drill

**Files:**
- Create: `src/cursor_teleport/rescue.py`, `src/cursor_teleport/tray.py`, `tools/restore_cursor.bat`, `tools/safety_drill.py`, `README.md`
- Modify: `src/cursor_teleport/__main__.py`
- Test: `tests/test_rescue.py`

**Interfaces:**
- Consumes: `SharedState`, `CursorGuard`
- Produces: `rescue.run(state, show=cursor_hide.show) -> bool` (True if an app was ended); `rescue.ensure_shortcut(start_menu: Path, target: list[str]) -> bool` (True if it wrote one); `tray.Tray(guard)`; switches `--guardian`, `--rescue`

- [ ] **Step 1: Write the failing tests**

```python
def test_rescue_ends_running_app_then_shows(child, state)    # state.app_pid = child: ended, spy.calls == 1
def test_rescue_works_with_no_app_running(state)             # returns False, spy.calls == 1
def test_shortcut_has_rescue_key(tmp_path)                   # .lnk read back: Hotkey == "Alt+Ctrl+Shift+C", "--rescue" in Arguments
def test_shortcut_not_rewritten_when_target_unchanged(tmp_path)
def test_shortcut_rewritten_when_app_folder_moved(tmp_path)
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. Make the `.lnk` through PowerShell's `WScript.Shell`, in the background, so it doesn't slow startup. Remember the last target in a small text file beside the config.
- [ ] **Step 4:** `__main__.py` starts in this order: claim single instance, `CursorGuard`, hooks, `QApplication`, tray. Show the cursor on `aboutToQuit`, and from a native event filter on `WM_DISPLAYCHANGE`, `WM_POWERBROADCAST` and `WM_WTSSESSION_CHANGE`. The tray has Test hide (500 ms), Restore cursor and Quit.
- [ ] **Step 5:** `safety_drill.py` shows a status window with Y/N questions and runs these drills, each from a separate process: normal hide; watchdog thread shows the cursor; kill mid-hide; freeze mid-hide (suspend the process with `NtSuspendProcess`); kill the guardian, then the app; rescue key with the app running and closed; hide over a program that draws its own cursor. `--dry` runs it all without hiding.
- [ ] **Step 6:** README starts with "Is your mouse invisible?": rescue key, Start menu "Restore cursor", the `.bat`, then signing out with `Ctrl+Alt+Del`.
- [ ] **Step 7:** Run all tests and `safety_drill.py --dry`. Expected: PASS. Commit `feat: add rescue key, tray and safety drill`.
- [ ] **Step 8: STOP. User test.** Ask first, because this hides the real cursor. The user runs the drill from their own terminal. Expected: the cursor returns in every drill, within 2 s for the freeze. Any failure blocks milestone 2. If the watchdog thread can't show the cursor, make it end the process instead.
- [ ] **Step 9:** Ask whether to create the public GitHub repo. Before publishing, show the user the parts of `SPEC.md` that describe them and their PC, and ask whether to trim them. Then push and open the pull request.

---

## Milestone 2: Crossing detection

### Task 5: Monitors and crossing maths

**Files:**
- Create: `src/cursor_teleport/screens.py`
- Modify: `src/cursor_teleport/win32.py`
- Test: `tests/test_screens.py`

**Interfaces:**
- Produces:
  - `Rect(left, top, right, bottom)` (right and bottom exclusive); `Monitor(name: str, rect: Rect, scale: float)`; both frozen dataclasses
  - `Crossing(src: Monitor, dst: Monitor, exit_edge: str, exit_point: tuple[int,int], entry_edge: str, entry_point: tuple[int,int])`
  - `monitor_at(monitors, x, y) -> Monitor | None`
  - `find_crossing(src, dst, p0, p1) -> Crossing`
  - `facing_edges(monitors) -> set[tuple[Monitor, str, Monitor, str]]` (source, exit edge, destination, entry edge)
  - `win32.list_monitors() -> list[Monitor]`

- [ ] **Step 1: Write the failing tests.** `SECOND = Rect(-1920,-281,0,799)` at 1.0 and `MAIN = Rect(0,0,1920,1080)` at 1.25 are the user's real monitors.

```python
@pytest.mark.parametrize("src,dst,p0,p1,expected", [
    # (exit edge, exit point, entry edge, entry point)
    (SECOND, MAIN, (-100, 200), (100, 300), ("right", (0, 250), "left", (0, 250))),
    (MAIN, SECOND, (100, 300), (-100, 200), ("left", (0, 250), "right", (0, 250))),
    # jump from the part of SECOND that sits above MAIN: heights differ
    (SECOND, MAIN, (-50, -200), (30, 0), ("right", (0, -75), "left", (0, 0))),
    (TOP, BOTTOM, (500, 1000), (700, 1160), ("bottom", (600, 1080), "top", (600, 1080))),
    (BOTTOM, TOP, (700, 1160), (500, 1000), ("top", (600, 1080), "bottom", (600, 1080))),
])
def test_find_crossing(...)

def test_left_edge_belongs_to_the_monitor_and_right_edge_does_not()   # monitor_at(x=0) is MAIN, x=-1 is SECOND
def test_fast_flick_across_a_middle_monitor()                         # A -> C skipping B: each point is on its own monitor's edge
def test_diagonal_neighbours_use_the_side_the_path_leaves_through()
def test_facing_edges_for_one_monitor_is_empty()
def test_facing_edges_for_users_layout()                              # exactly the two left/right pairs
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. Pick the axis on which the rectangles are separated. If both are, use the side of `src` where the segment leaves. Interpolate the other coordinate at each boundary line, round, then clamp to that monitor.
- [ ] **Step 4:** Run the tests. Expected: PASS. Commit `feat: add crossing maths`.

### Task 6: Tracker, debug overlay and placeholder

**Files:**
- Create: `src/cursor_teleport/tracker.py`, `src/cursor_teleport/overlay.py`
- Modify: `__main__.py`, `tray.py`
- Test: `tests/test_tracker.py`

**Interfaces:**
- Consumes: `find_crossing`, `monitor_at`
- Produces:
  - `Event(crossing: Crossing, speed: float)`; `Tracker(monitors)` with `.sample(t_ms: float, pos) -> Event | None` and `.reset(monitors)`
  - `SpriteWindow(monitor)` with `.place(anchor_px, canvas_logical, clip: bool)`, `.draw(sprite, opacity)`, `.hide()`
  - `DebugOverlay(monitors)` with `.mark(crossing)`

- [ ] **Step 1: Write the failing tests**

```python
def test_no_event_while_on_one_monitor()
def test_event_on_crossing_has_the_right_edges()
def test_speed_is_logical_px_per_second_over_50_ms()   # 100 real px in 50 ms on a 1.25 monitor -> 1600
def test_first_sample_never_fires()
def test_position_off_every_monitor_is_ignored()       # can happen while monitors change
def test_reset_forgets_the_old_layout()
```

- [ ] **Step 2:** Run them. Expected: FAIL. Implement the tracker with a fixed-length `deque`. Run again. Expected: PASS.
- [ ] **Step 3:** Implement `SpriteWindow` with the Qt flags and Win32 styles of §5.4. Each window is created on its own monitor and placed with `SetWindowPos` in real pixels. With `clip=True` the window's rectangle is cut to the monitor's. Test on the real screens, without hiding the cursor: `GetWindowRect` equals the requested rectangle on both monitors, and the extended styles are all set.
- [ ] **Step 4:** Wire an 8 ms precise `QTimer` to the tracker. Show a placeholder circle at both points for 300 ms. Debug overlay: red exit dot, green entry dot, monitor rectangles with their scale. Log crossings to `%APPDATA%\CursorTeleport\log.txt` (`RotatingFileHandler`, 1 MB, one backup).
- [ ] **Step 5:** Run all tests. Measure idle CPU for 30 s. Expected: under 1%. Commit `feat: detect crossings and show debug overlay`.
- [ ] **Step 6: STOP. User test.** The cursor is not hidden. Cross both ways at several heights. Expected: a red and a green dot facing each other at the height you crossed, circles cut off exactly at the edge, and clicks passing through. Then the pull request, if the user says yes.

---

## Milestone 3: Art

### Task 7: Ink renderer and the left-to-right set

**Files:**
- Create: `tools/inkart/__init__.py`, `shapes.py`, `render.py`, `poses.py`, `tools/generate_frames.py`, `tools/contact_sheet.py`, `tools/preview.py`
- Output: `assets/frames/manifest.json`, `assets/frames/exit/right/**`, `assets/frames/entry/left/**`
- Test: `tests/test_art.py`, `tests/test_manifest.py`

**Interfaces:**
- Produces:
  - `shapes`: `arrow(p) -> sdf`, `circle`, `capsule`, `teardrop`, `smooth_union(a, b, k)`; arrays of logical px, negative inside
  - `render.ink(sdf, edge_dir) -> ndarray` (896×896×4, uint8, straight alpha)
  - `poses.frame(kind, edge, version, index, liquid_scale) -> dict[layer, ndarray]`
  - `manifest.json`: `{fps: 60, scale: 2, canvas: 448, liquid_scale, joined_reach, sets: {"exit/right/splash": [{file, anchor: [x, y], offset: [x, y], size: [w, h]}]}}`. `anchor` is in the untrimmed canvas; `offset` is where the trimmed image starts. `joined_reach` is in logical px.
  - Command: `python tools/generate_frames.py --edge right --liquid-scale 2.6 --out <dir>`

- [ ] **Step 1: Write the failing tests**

```python
def test_same_seed_gives_identical_bytes()
def test_arrow_matches_windows_polygon()           # tip at anchor; 12 x 20 logical px, within 1 px
def test_arrow_points_up_left_for_every_edge()
def test_frames_are_grey_only()                    # r == g == b everywhere
def test_outline_is_dark_and_has_a_light_halo()
def test_nothing_is_cut_off_at_the_canvas_border() # except on the side of the monitor edge
def test_motion_is_smooth()                        # silhouette overlap between neighbouring frames >= 0.5 while the body exists
def test_last_entry_arrow_equals_clean_arrow()     # frame 16, so the real cursor can take over
def test_trim_and_offset_rebuild_the_full_canvas()
def test_manifest_lists_every_file_and_no_extras()
def test_frame_counts()                            # exit 18, entry 20; "flying" has only 4..19
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement `shapes.py` and `render.py` following §7.4: ink outline heavier away from the top-left light, 1 px halo at alpha 0.6, 45° halftone about 4 px apart, 1–3 specular streaks, drawn at 2× supersampling and then reduced. Look at a still arrow, blob and droplet on white and `#1e1e1e` before animating.
- [ ] **Step 4:** Implement `poses.py` for exit `right` and entry `left`, both entry versions, with gravity pulling drips down. Write the two command-line tools and `preview.py` (1× and 0.25×; white, dark and checkerboard; real size and 4× zoom).
- [ ] **Step 5:** Run the tests. Expected: PASS. Open the contact sheet beside the storyboard and compare silhouette, amount of liquid, droplets, grain, outline and highlights, pose by pose. Repeat until each pose reads as its panel, on light and dark. Commit each round that improves it.
- [ ] **Step 6:** Render sizes 2.0, 2.6 and 3.2 to `build/art/`. Don't commit the two that lose.
- [ ] **Step 7: STOP. User approval of look and size.** Send the contact sheets and the preview command. Change the art until the user says yes. Commit the chosen set as `feat: add left-to-right ink frames`.

### Task 8: The other three directions

**Files:**
- Modify: `tools/inkart/poses.py`, `tools/generate_frames.py`
- Output: the remaining folders in `assets/frames/`
- Test: extend `tests/test_art.py` and `tests/test_manifest.py` to all four edges

- [ ] **Step 1:** Run the art tests with all four edges as parameters. Expected: FAIL for the missing ones.
- [ ] **Step 2:** Rotate the liquid's motion by the travel direction. Keep gravity pointing down, the light at top-left, and the arrow unrotated.
- [ ] **Step 3:** Run the tests. Expected: PASS. Check a contact sheet for each direction on light and dark.
- [ ] **Step 4: STOP. User check** of the three new sheets, then commit `feat: add remaining directions` and offer the pull request.

---

## Milestone 4: Real effect

### Task 9: Sprite loading and player

**Files:**
- Create: `src/cursor_teleport/frames.py`, `src/cursor_teleport/player.py`
- Modify: `__main__.py`, `tray.py`
- Test: `tests/test_frames.py`, `tests/test_timeline.py`, `tests/test_player.py`

**Interfaces:**
- Consumes: `facing_edges`, `CursorGuard`, `SpriteWindow`, `Event`, the manifest
- Produces:
  - `Sprite(pixmap: QPixmap, offset: tuple[float, float])`
  - `FrameStore(root: Path, monitors, cursor_ratio: float)` with `.get(kind, edge, layer, version, index, monitor) -> Sprite | None`
  - `exit_index(ms) -> int | None`, `entry_index(ms) -> int | None`, `arrow_anchor(ms, entry, live) -> tuple[float, float]`
  - `Player(guard, store, windows, clock)` with `.start(event)`, `.tick(live_pos, button_down)`, `.cancel(reason)`
  - Times at normal speed: entry starts at 60 ms, the real cursor returns at 300 ms, everything ends at 450 ms. Hide limit = `max(600, 450 * slow * 1.5)` ms, where `slow` is 1 or 4.

- [ ] **Step 1: Write the failing timeline tests**

```python
def test_exit_runs_18_frames_over_300_ms()     # exit_index(0)==0, (299)==17, (300) is None
def test_entry_waits_60_ms()                   # entry_index(59) is None, (60)==0
def test_clean_arrow_is_ready_at_300_ms()      # entry_index(299)==16, (300)==17, (449)==19, (450) is None
def test_arrow_starts_at_edge_and_ends_on_live_cursor()
    # arrow_anchor(60,(0,250),(600,300)) == (0,250); arrow_anchor(300, ...) == (600,300)
```

- [ ] **Step 2: Write the failing frame tests** (offscreen Qt): only sets for `facing_edges` are loaded; one monitor loads nothing; sprite size equals manifest size / 2 × monitor scale × cursor ratio.
- [ ] **Step 3: Write the failing player tests** (fake guard, windows and clock)

```python
def test_hides_at_start_and_shows_at_300_ms()
def test_exit_arrow_is_shifted_inward()              # right: by arrow width; bottom: by height; left/top: 0
def test_joined_when_near_and_flying_when_far()      # distance vs manifest joined_reach, measured when pose 02 starts
def test_click_shows_cursor_at_once()                # button_down at 150 ms: guard.show called in that tick
def test_recross_cancels_then_starts_fresh()
def test_monitor_change_mid_effect_shows_cursor()    # cancel("display") shows, hides all windows
def test_error_while_drawing_shows_cursor()
def test_no_effect_if_guard_refuses_to_hide()        # no window is drawn
def test_slow_mo_stretches_limit()                   # hide limit 2700
```

- [ ] **Step 4:** Run them. Expected: FAIL. Implement the entry index as two parts: frames 0–16 spread over 60–300 ms and 17–19 over 300–450 ms. Run again. Expected: PASS.
- [ ] **Step 5:** Connect tracker to player. Show the real cursor one tick before removing the effect's arrow so there's no blink. On a layout change, cancel, then rebuild the monitors, windows and frames. Add tray items Test effect now, Slow-mo demo and Speed lines.
- [ ] **Step 6:** Measure memory and startup on the user's two-monitor layout. Expected: < 150 MB and < 2 s. Commit `feat: play the ink effect on crossings`.
- [ ] **Step 7: STOP. User test.** Ask first, because it hides the cursor; warn that dragging windows across isn't protected until milestone 5. Expected: ink on both edges, stream joined on slower crossings, blob on flicks, and no jump when the real cursor returns. Then offer the pull request.

---

## Milestone 5: Trigger rules and tray

### Task 10: Rules, settings and full tray

**Files:**
- Create: `src/cursor_teleport/config.py`, `config.default.json`
- Modify: `tracker.py`, `win32.py`, `tray.py`, `frames.py`, `player.py`, `__main__.py`
- Test: `tests/test_rules.py`, `tests/test_config.py`, `tests/test_autostart.py`

**Interfaces:**
- Produces:
  - `Config` dataclass with the §5.3 names and defaults, plus `start_with_windows: bool = False`; `load(path) -> Config`; `save(path, cfg)`
  - `skip_reason(event, now_ms, last_ms, cfg, button_down: bool, fullscreen: list[Rect]) -> str | None`
  - `win32.fullscreen_rects() -> list[Rect]`; `win32.set_autostart(command: str | None, key: str)`

- [ ] **Step 1: Write the failing tests**

```python
def test_slow_crossing_is_skipped()           # 699 -> "slow"; 700 -> None
def test_cooldown()                           # 599 ms after -> "cooldown"; 600 -> None
def test_mouse_button_down_is_skipped()       # "dragging"
def test_fullscreen_on_either_monitor()       # "fullscreen" for src and for dst; None on a third monitor
def test_desktop_window_is_not_fullscreen()   # Progman, WorkerW, Shell_TrayWnd
def test_disabled()                           # "disabled"
def test_defaults_match_the_default_file()
def test_damaged_config_falls_back_and_is_kept()   # defaults returned, config.json.bad exists
def test_wrong_type_falls_back_for_that_value_only()
def test_unknown_keys_are_ignored()
def test_autostart_writes_and_removes()       # under a test key, never the real Run key
```

- [ ] **Step 2:** Run them. Expected: FAIL. Implement. Run again. Expected: PASS.
- [ ] **Step 3:** Finish the §8 menu. Effect sizes Small 0.75, Normal 1.0 and Large 1.35 scale only the splash and speed lines, never the arrow; changing the size reloads the `FrameStore` with a new `effect_scale: float = 1.0` argument. Register `Ctrl+Alt+T`; if another program owns it, log that and carry on. Log every skip reason.
- [ ] **Step 4:** Commit `feat: add trigger rules, settings and full tray menu`.
- [ ] **Step 5: STOP. User test.** Slow drift, dragging a window across, a full-screen video, `Ctrl+Alt+T`, and settings surviving a restart. Then offer the pull request.

---

## Milestone 6: Polish and build

### Task 11: Build, README and acceptance

**Files:**
- Create: `CursorTeleport.spec`, `tools/make_icon.py`, `assets/icon.ico`, `.github/workflows/tests.yml`
- Modify: `README.md`

- [ ] **Step 1:** Make the icon from the arrow plus a droplet. Build one folder, no console, with `assets/frames`, `config.default.json` and `restore_cursor.bat` included and the art packages excluded.
- [ ] **Step 2:** Check the built app: `--guardian` and `--rescue` work without a console, startup < 2 s, memory < 150 MB, and no numpy or OpenCV in the folder.
- [ ] **Step 3:** GitHub Actions runs the tests on `windows-latest` with Python 3.11. Tests that need a real desktop are marked `desktop` and skipped there.
- [ ] **Step 4:** Finish the README: rescue first, what it does, a short clip or contact sheet, how to run and build, how it works, known limits (§14), and the SmartScreen warning.
- [ ] **Step 5: STOP. User test.** Run the built app and the safety drill against it, then go through every line of §12 together and record the result.
- [ ] **Step 6:** Walk the user through the code: the problem, crossing maths, safety layers, and why the art is pre-made. Ask before publishing the zip as a release.
