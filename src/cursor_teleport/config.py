"""Where the app keeps its files."""
import os
from pathlib import Path

DATA_DIR = Path(os.environ["APPDATA"], "CursorTeleport")
