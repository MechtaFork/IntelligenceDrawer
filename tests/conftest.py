"""Общее для законов окна (2.0.0, PySide6): одно QApplication на прогон, окна невидимые (offscreen),
настройки - во временной папке, мазки - поддельными событиями мыши."""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


class Ev:
    """Событие мыши для холста: только то, что он читает."""

    def __init__(self, x, y, button=Qt.MouseButton.LeftButton):
        self._p, self._b = QPointF(x, y), button

    def position(self):
        return self._p

    def button(self):
        return self._b


def draw(win, stroke):
    """Провести мазок по холсту окна (толщина - из мазка)."""
    c = win.canvas
    c.pen = stroke.width
    (x, y), rest = stroke.points[0], stroke.points[1:]
    c.mousePressEvent(Ev(round(x), round(y)))
    for x, y in rest:
        c.mouseMoveEvent(Ev(round(x), round(y)))
    c.mouseReleaseEvent(Ev(round(x), round(y)))
