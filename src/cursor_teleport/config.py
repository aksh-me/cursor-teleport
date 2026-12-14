"""Where the app keeps its files."""
import os
import sys
from pathlib import Path

DATA_DIR = Path(os.environ["APPDATA"], "CursorTeleport")
# PyInstaller puts bundled files in sys._MEIPASS; from source they're in the project folder.
FRAMES_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parents[2]), "assets", "frames")
