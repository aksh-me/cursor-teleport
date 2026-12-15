# PyInstaller build: .venv\Scripts\pyinstaller CursorTeleport.spec --noconfirm
# One folder, not one file: a one-file app unpacks itself at every start.
import shutil
from pathlib import Path

ROOT = Path(SPECPATH)

a = Analysis(
    [str(ROOT / "tools" / "app_entry.py")],
    datas=[(str(ROOT / "assets" / "frames"), "assets/frames"),
           (str(ROOT / "config.default.json"), ".")],
    # The art tools' packages are only for drawing frames, never needed by the app.
    excludes=["numpy", "cv2", "PIL", "tkinter", "pytest", "inkart", "PySide6.QtNetwork"],
)
# Parts of Qt the app never uses: software OpenGL, translations, networking, other image types.
UNUSED = ("opengl32sw", "translations", "Qt6Network", "QtNetwork", "plugins/tls", "qdirect2d",
          "qtiff", "qjpeg", "qwebp", "qgif", "qsvg", "qicns", "qpdf", "Qt6Svg", "Qt6Pdf")
a.binaries = [b for b in a.binaries if not any(u in b[0].replace("\\", "/") for u in UNUSED)]
a.datas = [d for d in a.datas if not any(u in d[0].replace("\\", "/") for u in UNUSED)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="CursorTeleport",
          icon=str(ROOT / "assets" / "icon.ico"), console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="CursorTeleport", upx=False)

# Next to the exe, where people look for it
out = Path(DISTPATH) / "CursorTeleport"
shutil.copy(ROOT / "tools" / "restore_cursor.bat", out)
shutil.copy(ROOT / "config.default.json", out)
