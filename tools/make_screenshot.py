"""Снимки окна для README: собираются программой, а не руками (2.0.0, PySide6).

    python tools\\make_screenshot.py

Окно поднимается невидимо (offscreen), модель настоящая, мазки идут через те же обработчики мыши, что и
у живой руки; снимок - QWidget.grab() самого окна (не экран: только что открытое окно легко оказалось бы
позади чужих). Кадры: «10» в теме «Стеклянная» по-русски и «Объёмная» по-английски.
"""
import math
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# offscreen без шрифтов рисует квадратики - шрифты Windows явно
os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.chdir(ROOT)

from PySide6.QtWidgets import QApplication  # noqa: E402

import gui  # noqa: E402
from conftest import draw  # noqa: E402
from segment import Stroke  # noqa: E402


def shot(theme, lang, name):
    w = gui.MainWindow(os.path.join(tempfile.mkdtemp(prefix="dg-shot-"), "settings.json"))
    w.apply_theme(theme)
    w.set_lang(lang)
    w.show()
    w.start_loading(wait=True)
    draw(w, Stroke(30, [(150, 130), (170, 110), (170, 390)]))                                   # 1
    draw(w, Stroke(30, [(360 + 80 * math.sin(t / 28 * 2 * math.pi), 250 - 130 * math.cos(t / 28 * 2 * math.pi))
                        for t in range(29)]))                                                  # 0
    QApplication.processEvents()
    path = OUT / name
    img = w.grab()
    img.save(str(path))
    print(f"  {path.name} {img.width()}x{img.height()} ({path.stat().st_size // 1024} КБ)")
    w.close()
    w.deleteLater()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    QApplication.instance() or QApplication([])
    shot("glass", "ru", "window.png")
    shot("soft", "en", "window-soft-en.png")


if __name__ == "__main__":
    main()
