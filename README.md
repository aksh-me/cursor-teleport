# Cursor Teleport

## Is your mouse invisible?

Try these in order. The first three close Cursor Teleport and bring the cursor back.

1. Press **Ctrl + Alt + Shift + C**. This works even if the app has crashed or is closed.
2. Press the **Windows key**, type **Restore cursor** and press **Enter**.
3. Double-click `restore_cursor.bat` (in the `tools` folder).
4. Press **Ctrl + Alt + Del**, use **Tab** and **Enter** to choose **Sign out**, then sign back in. Unsaved work will be lost.

The key and the Start menu entry are created the first time the app runs.

## What it does

Cursor Teleport is a Windows app in progress. When the mouse moves from one monitor to another, the cursor will melt into manga-style ink at the edge and splash back together on the other side. The design is in [SPEC.md](SPEC.md).

## Run it from source

You need Windows and Python 3.11 or newer.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m cursor_teleport
```

Run the tests with `.venv\Scripts\python -m pytest`. They never hide your cursor.

`tools\safety_drill.py` is a guided test that **does** hide it, kills and freezes the app on purpose, and checks that the cursor always comes back.
