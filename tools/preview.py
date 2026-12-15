"""Play the ink animation in a window, before trying the real app. Nothing is hidden.

    .venv\\Scripts\\python tools\\preview.py                                  the frames in assets
    .venv\\Scripts\\python tools\\preview.py --edge top                       another direction
    .venv\\Scripts\\python tools\\preview.py build/art/small build/art/large   compare sets side by side

Keys:  S  normal / slow speed     B  white / dark / checkerboard
       Z  real size / zoomed in   Space  pause     Esc  close
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from contact_sheet import OPPOSITE, Frames, panel
from PySide6.QtCore import QElapsedTimer, QRectF, Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from cursor_teleport.timeline import END, entry_index, exit_index

PANEL = 400  # output px, so 200 logical px
PAUSE = 600  # ms between loops
CHECKS = np.where((np.indices((PANEL, PANEL)) // 25).sum(0) % 2, 235, 60).astype(np.float32)


class Preview(QWidget):
    def __init__(self, folders, edge="right"):
        super().__init__()
        self.setWindowTitle("Ink preview:  S speed   B background   Z size   Space pause   Esc close")
        self.folders = folders
        self.rows = [("exit", edge, "joined"), ("entry", OPPOSITE[edge], "joined"),
                     ("entry", OPPOSITE[edge], "flying")]
        self.titles = ["Leaving", "Arriving, near the edge", "Arriving, fast flick"]
        self.backgrounds, self.background = [245, 30, "checks"], 0
        self.slow, self.zoom = True, False
        self.images = {}
        for folder in folders:
            frames = Frames(folder)
            for row in self.rows:
                for index in [None, *range(18 if row[0] == "exit" else 20)]:
                    for b in self.backgrounds:
                        self.images[folder, row, index, b] = self._image(frames, row, index, b)
        self.clock, self.ms = QElapsedTimer(), 0.0
        self.clock.start()
        self.timer = QTimer(self, interval=8, timerType=Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        self._fit()

    @staticmethod
    def _image(frames, row, index, background):
        value = CHECKS if background == "checks" else background
        if index is None:
            view = panel(frames, row[0], row[1], row[2], -1, PANEL, value, empty=True)
        else:
            view = panel(frames, *row, index, PANEL, value)
        data = np.clip(view, 0, 255).astype(np.uint8).copy()
        return QImage(data.data, PANEL, PANEL, PANEL, QImage.Format.Format_Grayscale8).copy()

    def _fit(self):
        self.cell = 300 if self.zoom else PANEL // 2
        self.resize(len(self.rows) * (self.cell + 10) + 10, len(self.folders) * (self.cell + 30) + 10)

    def _tick(self):
        step = self.clock.restart() * (0.25 if self.slow else 1)
        self.ms = (self.ms + step) % (END + PAUSE * (0.25 if self.slow else 1))
        self.update()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_S:
            self.slow = not self.slow
        elif key == Qt.Key.Key_B:
            self.background = (self.background + 1) % 3
        elif key == Qt.Key.Key_Z:
            self.zoom = not self.zoom
            self._fit()
        elif key == Qt.Key.Key_Space:
            if self.timer.isActive():
                self.timer.stop()
            else:
                self.clock.restart()
                self.timer.start()
        elif key == Qt.Key.Key_Escape:
            self.close()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        speed = "slow, 0.25x" if self.slow else "normal speed"
        for y, folder in enumerate(self.folders):
            for x, (row, title) in enumerate(zip(self.rows, self.titles)):
                index = exit_index(self.ms) if row[0] == "exit" else entry_index(self.ms)
                image = self.images[folder, row, index, self.backgrounds[self.background]]
                left, top = 10 + x * (self.cell + 10), 10 + y * (self.cell + 30)
                crop = 60 if self.zoom else 0  # zoomed in: just the middle
                p.drawImage(QRectF(left, top, self.cell, self.cell), image,
                            QRectF(crop, crop, PANEL - 2 * crop, PANEL - 2 * crop))
                p.drawText(left, top + self.cell + 16, f"{Path(folder).name}: {title} ({speed})")
        p.end()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("folders", nargs="*", default=[str(Path(__file__).parents[1] / "assets" / "frames")])
    parser.add_argument("--edge", default="right", choices=list(OPPOSITE), help="the edge the cursor leaves through")
    options = parser.parse_args()
    app = QApplication(sys.argv[:1])
    window = Preview(options.folders, options.edge)
    window.show()
    sys.exit(app.exec())
