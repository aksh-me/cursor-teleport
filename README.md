# Cursor Teleport

## Is your mouse invisible?

Try these in order. The first three close Cursor Teleport and bring the cursor back.

1. Press **Ctrl + Alt + Shift + C**. This works even if the app has crashed or is closed.
2. Press the **Windows key**, type **Restore cursor** and press **Enter**.
3. Double-click `restore_cursor.bat`. It's next to `CursorTeleport.exe`, or in the `tools` folder if you run from source.
4. Press **Ctrl + Alt + Del**, use **Tab** and **Enter** to choose **Sign out**, then sign back in. Unsaved work will be lost.

The key and the Start menu entry are created the first time the app runs.

## What it does

When the mouse moves from one monitor to another, the cursor melts into manga-style ink at the edge of the first monitor and splashes back together on the second.

![The cursor melting at the edge of one monitor and re-forming on the next, at half speed](docs/images/effect.gif)

*Half speed. The first crossing keeps a stream joined to the edge; the second is a fast flick, where a blob breaks off and flies to the cursor.*

The real cursor still moves instantly. The app hides it for about 0.3 seconds and draws the effect in its place, then shows the real cursor exactly where the drawn arrow ends.

The effect skips slow drifts, dragging, full-screen games and videos, and crossings less than 0.6 seconds after the last one. It works with monitors side by side or stacked, with different sizes and different display scaling.

## Use it

1. Download `CursorTeleport.zip` from the Releases page and unzip it anywhere.
2. Run `CursorTeleport.exe`. Windows may show "Windows protected your PC", because the app isn't signed. Choose **More info**, then **Run anyway**.
3. An arrow with an ink drop appears in the system tray (you may need the **^** arrow to see it). Move the mouse quickly from one monitor to the other.

Right-click the tray icon for:

| Menu item | What it does |
|---|---|
| Enabled | Turns the effect on or off. **Ctrl + Alt + T** does the same, and the icon fades while it's off |
| Speed lines | The burst of lines when the ink arrives |
| Effect size | Small, Normal or Large ink. The arrow always ends at your real cursor's size |
| Slow-mo demo | Plays at a quarter of the speed |
| Test effect now | Plays the effect from the monitor the mouse is on |
| Restore cursor | Shows the cursor, and the app keeps running |
| Start with Windows | Starts the app when you sign in |
| Debug overlay | Red and green dots where each crossing left and arrived, and every monitor's outline and scaling |
| Open log folder | The log and settings, in `%APPDATA%\CursorTeleport` |

Settings are saved in `%APPDATA%\CursorTeleport\config.json`. `config.default.json` lists every setting with its default. A damaged settings file is set aside as `config.json.bad`, and the app starts with the defaults.

## How it works

- **Spotting a crossing.** About 120 times a second the app reads the cursor position in real pixels from Windows, together with each monitor's rectangle and scaling. When the cursor lands on a different monitor, the app works out the exact point where its path left one edge and entered the other. A cursor that moves 600 px between two readings is still caught.
- **Pre-made art.** Every frame of ink was drawn in advance by `tools/generate_frames.py`, using distance fields, halftone shading and seeded noise, so each run gives the same pictures. The app only places and fades ready images, which keeps it light: about 70 MB of memory and a fraction of a percent of the processor when idle. The one live change is the stream on arrival, which is slanted and stretched so it always reaches your cursor.
- **Following the cursor.** On arrival, the re-forming arrow eases from the edge to wherever the mouse is now. When it is complete, it sits exactly on the real cursor, which is then shown again.
- **Never an invisible mouse.** Hiding uses Windows' own switch (`MagShowSystemCursor`), and Windows shows the cursor again if the app is killed. On top of that:
  - a timer inside the app shows the cursor if the effect runs even slightly over time (0.7 seconds at normal speed)
  - a small second process ends the app if it freezes while the cursor is hidden
  - errors, quitting, sleep, locking and monitor changes all show the cursor
  - the rescue key above works even with the app closed

## Run it from source

You need Windows and Python 3.11 or newer.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m cursor_teleport
```

Run the tests with `.venv\Scripts\python -m pytest`. They never hide your cursor.

Other tools:

| Command | What it does |
|---|---|
| `.venv\Scripts\python tools\preview.py` | Plays the ink in a window, at any speed and on light or dark. Nothing is hidden |
| `.venv\Scripts\python tools\generate_frames.py` | Draws every frame into `assets/frames` (about 4 minutes) |
| `.venv\Scripts\python tools\contact_sheet.py` | Lays out the key poses side by side, to compare with `reference/storyboard.jpg` |
| `.venv\Scripts\python tools\safety_drill.py` | A guided test that **does** hide the cursor, kills and freezes the app on purpose, and checks the cursor always comes back |

### Build the app

```powershell
.venv\Scripts\pyinstaller CursorTeleport.spec --noconfirm
```

The app is built into `dist\CursorTeleport`. Zip that folder to share it.

## Known limits

- The real cursor may flash on the new monitor for a moment, because the app notices a crossing just after it happens.
- The hide switch was crash-tested on one Windows 11 PC. Other Windows versions are untested.
- The download isn't signed, so Windows SmartScreen warns about it.
- Programs that draw their own cursor, such as some games and design tools, haven't been tested.
- A maximised window with a title bar isn't treated as full screen, so a game in that mode still gets the effect.
- Windows only. Animated and custom cursor themes always get the standard arrow.

The full design is in [SPEC.md](SPEC.md), a walk-through of the code is in [docs/how-it-works.md](docs/how-it-works.md), and the final test results are in [docs/acceptance.md](docs/acceptance.md).
