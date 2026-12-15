"""Saves the tray icon as assets/icon.ico for the built app.

    .venv\\Scripts\\python tools\\make_icon.py
"""
import io
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer
from PySide6.QtWidgets import QApplication

from cursor_teleport.tray import arrow_icon

OUT = Path(__file__).parents[1] / "assets" / "icon.ico"


def main() -> None:
    app = QApplication([])  # noqa: F841  Qt needs one to draw
    buffer = QBuffer()
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    arrow_icon(size=256).pixmap(256, 256).save(buffer, "PNG")
    image = Image.open(io.BytesIO(bytes(buffer.data())))
    image.save(OUT, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])
    print(OUT)


if __name__ == "__main__":
    main()
