"""Окно «Нарисуй - угадаю» на PySide6 (2.0.0; до 1.3.1 - Tkinter).

Окно появляется сразу, модель (torch) грузится в фоновом потоке: до готовности холст и кнопки
выключены с подсказкой «модель загружается». Холст - кисть и ластик (ластик убирает мазок целиком,
рисунок пересобирается из оставшихся мазков тем же segment.paint_stroke, что и при рисовании).
Шесть тем Paint Pro, русский и английский, окно помнит место, тему, язык и толщину кисти.
Распознавание и тексты ответа - recognizer.py (законы без окна).
"""
from __future__ import annotations

import os
import sys

from PIL import Image, ImageDraw
from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QIcon, QImage, QPainter
from PySide6.QtWidgets import (QApplication, QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QMenu, QPushButton,
                               QSizePolicy, QSlider, QToolButton, QVBoxLayout, QWidget)

import recognizer
import segment
import settings
import theme
import window_geometry
from i18n import tr

CANVAS = 500          # холст в пикселях: под него обучена нормализация, окно не растягивается
SIDE = 290            # ширина правой колонки
HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


class Canvas(QWidget):
    """Холст: белые мазки на чёрном. Рисунок для сети - картинка PIL (как в 1.x), Qt только показывает её."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(CANVAS, CANVAS)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.strokes: list[segment.Stroke] = []
        self.pen = settings.PEN_DEFAULT
        self.eraser = False
        self._down = False
        self._new_image()

    def _new_image(self, img=None):
        self.image = img if img is not None else Image.new("L", (CANVAS, CANVAS), 0)
        self.draw = ImageDraw.Draw(self.image)

    def paintEvent(self, _e):
        data = self.image.tobytes()
        qimg = QImage(data, CANVAS, CANVAS, CANVAS, QImage.Format.Format_Grayscale8)
        p = QPainter(self)
        p.drawImage(0, 0, qimg)
        p.end()

    @staticmethod
    def _xy(e):
        pos = e.position()
        return int(pos.x()), int(pos.y())

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        self._down = True
        x, y = self._xy(e)
        if self.eraser:
            self.erase_at(x, y)
            return
        self.strokes.append(segment.Stroke(self.pen, [(x, y)]))
        # Точка от простого щелчка: без неё у «i», «j», «÷» и «:» пропадали точки (1.x).
        r = self.pen // 2
        self.draw.ellipse([x - r, y - r, x + r, y + r], fill=255)
        self.update()

    def mouseMoveEvent(self, e):
        if not self._down:
            return
        x, y = self._xy(e)
        if self.eraser:
            self.erase_at(x, y)
            return
        s = self.strokes[-1]
        last, w = s.points[-1], s.width
        self.draw.line([last, (x, y)], fill=255, width=w)
        r = w // 2
        self.draw.ellipse([x - r, y - r, x + r, y + r], fill=255)
        s.points.append((x, y))
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or not self._down:
            return
        self._down = False
        self.changed.emit()

    def erase_at(self, x, y) -> bool:
        """Убрать мазки, которых коснулся ластик (круг толщины кисти). True - что-то стёрто."""
        r = self.pen / 2
        keep = [s for s in self.strokes
                if not any((px - x) ** 2 + (py - y) ** 2 <= (r + s.width / 2) ** 2 for px, py in s.points)]
        if len(keep) == len(self.strokes):
            return False
        self.strokes = keep
        self._new_image(segment.render(keep, CANVAS))
        self.update()
        return True

    def clear(self):
        self.strokes = []
        self._new_image()
        self.update()


class _Loader(QObject):
    done = Signal(object, str)

    def __init__(self, load):
        super().__init__()
        self._load = load

    def run(self):
        try:
            self.done.emit(self._load(), "")
        except Exception as e:  # noqa: BLE001 - любая беда загрузки - словами в окне, а не падение
            self.done.emit(None, str(e) or type(e).__name__)


class MainWindow(QMainWindow):
    def __init__(self, settings_path: str | None = None, load=None):
        super().__init__()
        self.settings_path = settings_path
        self.state = settings.load(settings_path)
        self.lang = self.state["lang"]
        self.theme = self.state["theme"]
        self.model = None
        self.names = recognizer.load_names(HERE)
        self.ready = False
        self._error = ""
        self._load = load or (lambda: recognizer.Model.load(HERE))
        self._thread = None
        ico = os.path.join(HERE, "drawguess.ico")
        if os.path.exists(ico):
            self.setWindowIcon(QIcon(ico))
        self._build()
        self.apply_theme(self.theme)
        self.retranslate()          # в нём же _set_ready(False): до модели всё выключено
        self.setFixedSize(self.sizeHint())
        window_geometry.restore(self, self.state.get("window"))

    # --- разметка ---

    def _build(self):
        page = QWidget(objectName="page")
        row = QHBoxLayout(page)
        row.setContentsMargins(12, 12, 12, 12)
        row.setSpacing(14)
        self.canvas = Canvas()
        self.canvas.pen = self.state["pen"]
        self.canvas.changed.connect(self.predict)
        row.addWidget(self.canvas)
        # Правая колонка постоянной ширины: длинный ответ или подпись темы не раздвигают окно.
        side_box = QWidget()
        side_box.setFixedWidth(SIDE)
        side = QVBoxLayout(side_box)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(8)
        self.answer = QLabel(objectName="answer")
        self.answer.setFixedWidth(SIDE)
        self.answer.setMinimumHeight(250)
        self.answer.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.answer.setWordWrap(True)
        side.addWidget(self.answer, 1)
        tools = QHBoxLayout()
        self.pen_btn = QPushButton(checkable=True, objectName="tool")
        self.eraser_btn = QPushButton(checkable=True, objectName="tool")
        self.pen_btn.setChecked(True)
        group = QButtonGroup(self)
        group.setExclusive(True)
        for b in (self.pen_btn, self.eraser_btn):
            group.addButton(b)
            tools.addWidget(b)
        self.pen_btn.toggled.connect(lambda on: self._set_eraser(not on))
        side.addLayout(tools)
        self.clear_btn = QPushButton()
        self.clear_btn.clicked.connect(self.clear)
        side.addWidget(self.clear_btn)
        self.width_label = QLabel()
        side.addWidget(self.width_label)
        self.width_slider = QSlider(Qt.Orientation.Horizontal)
        self.width_slider.setRange(settings.PEN_MIN, settings.PEN_MAX)
        self.width_slider.setValue(self.state["pen"])
        self.width_slider.valueChanged.connect(self._set_pen)
        side.addWidget(self.width_slider)
        prefs = QVBoxLayout()
        self.theme_btn = QToolButton(popupMode=QToolButton.ToolButtonPopupMode.InstantPopup)
        self.lang_btn = QToolButton(popupMode=QToolButton.ToolButtonPopupMode.InstantPopup)
        for b in (self.theme_btn, self.lang_btn):
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            prefs.addWidget(b)
        side.addLayout(prefs)
        row.addWidget(side_box)
        self.setCentralWidget(page)

    def _menus(self):
        tm = QMenu(self)
        for key in theme.TOKENS:
            a = tm.addAction(theme.NAMES[self.lang][key])
            a.setCheckable(True)
            a.setChecked(key == self.theme)
            a.triggered.connect(lambda _=False, k=key: self.apply_theme(k))
        self.theme_btn.setMenu(tm)
        lm = QMenu(self)
        for key, name in (("ru", "Русский"), ("en", "English")):
            a = lm.addAction(name)
            a.setCheckable(True)
            a.setChecked(key == self.lang)
            a.triggered.connect(lambda _=False, k=key: self.set_lang(k))
        self.lang_btn.setMenu(lm)

    # --- состояние ---

    def retranslate(self):
        L = self.lang
        self.setWindowTitle(tr("title", L))
        self.pen_btn.setText(tr("pen", L))
        self.eraser_btn.setText(tr("eraser", L))
        self.eraser_btn.setToolTip(tr("eraser_tip", L))
        self.clear_btn.setText(tr("clear", L))
        self.width_label.setText(tr("width", L, n=self.canvas.pen))
        self.theme_btn.setText(f"{tr('theme', L)}: {theme.NAMES[L][self.theme]} ▾")
        self.lang_btn.setText(f"{tr('lang', L)}: {'Русский' if L == 'ru' else 'English'} ▾")
        self._menus()
        self._set_ready(self.ready)
        if self.ready:
            self.predict()

    def apply_theme(self, key):
        if key not in theme.TOKENS:
            return
        self.theme = key
        p = theme.palette(key)
        self.setStyleSheet(theme.qss(key) + (
            f"QLabel#answer {{ font-family: 'Segoe UI Symbol', 'Segoe UI'; font-size: 15px; background: {p['surface']};"
            f" border: 1px solid {p['border']}; border-radius: 12px; padding: 12px; }}"
            f"QPushButton#tool:checked {{ background: {p['accent']}; color: {p['accent_text']}; border-color: {p['accent']}; }}"
            f"QPushButton:disabled, QToolButton:disabled {{ color: {p['muted']}; }}"
            f"QToolButton {{ background: {p['surface2']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 6px 10px; }}"
            f"QToolButton::menu-indicator {{ image: none; width: 0; }}"))
        if hasattr(self, "theme_btn"):
            self.retranslate()

    def set_lang(self, lang):
        if lang in ("ru", "en"):
            self.lang = lang
            self.retranslate()

    def _set_pen(self, n):
        self.canvas.pen = int(n)
        self.width_label.setText(tr("width", self.lang, n=self.canvas.pen))

    def _set_eraser(self, on):
        self.canvas.eraser = bool(on)
        self.canvas.setCursor(Qt.CursorShape.PointingHandCursor if on else Qt.CursorShape.CrossCursor)

    def _set_ready(self, ready):
        """До загрузки модели холст и кнопки выключены, подсказка - почему."""
        self.ready = ready
        tip = "" if ready else tr("loading_tip", self.lang)
        for w in (self.canvas, self.pen_btn, self.eraser_btn, self.clear_btn):
            w.setEnabled(ready)
        for w in (self.canvas, self.pen_btn, self.clear_btn):
            w.setToolTip(tip)
        self.eraser_btn.setToolTip(tr("eraser_tip", self.lang) if ready else tip)
        if not ready:
            self.answer.setText(tr("loading", self.lang))

    # --- модель ---

    def start_loading(self, wait=False):
        """Модель - в фоне; wait=True - сразу (тесты)."""
        if wait:
            try:
                m, err = self._load(), ""
            except Exception as e:  # noqa: BLE001
                m, err = None, str(e) or type(e).__name__
            self._loaded(m, err)
            return
        self._thread = QThread(self)
        self._worker = _Loader(self._load)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.done.connect(self._loaded)
        self._worker.done.connect(self._thread.quit)
        self._thread.start()

    def _loaded(self, model, err):
        self.model = model
        self._error = err
        self._set_ready(True)
        self.predict()

    def predict(self):
        L = self.lang
        if self._error:
            self.answer.setText(tr("load_failed", L, err=self._error))
            return
        if self.model is None:
            self.answer.setText(tr("no_model", L))
            return
        groups = segment.group_strokes(self.canvas.strokes)
        if len(groups) > 1:
            read = [(self.model.probs(segment.render(g.strokes, CANVAS)), g.height) for g in groups]
            read = [(p, h) for p, h in read if p is not None]
            if read:
                self.answer.setText(recognizer.answer_sequence([p for p, _ in read], [h for _, h in read],
                                                               self.model.labels, self.names, L))
                return
        probs = self.model.probs(self.canvas.image)
        if probs is None:
            self.answer.setText(tr("draw_something", L))
            return
        self.answer.setText(recognizer.answer_single(probs, self.model.labels, self.names, L))

    def clear(self):
        self.canvas.clear()
        self.predict()

    # --- закрытие ---

    def save_state(self) -> bool:
        return settings.save({"theme": self.theme, "lang": self.lang, "pen": self.canvas.pen,
                              "window": window_geometry.encode(self)}, self.settings_path)

    def closeEvent(self, e):
        self.save_state()
        if self._thread is not None and self._thread.isRunning():
            self._thread.quit()
            self._thread.wait(3000)
        super().closeEvent(e)


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    w = MainWindow()
    w.show()
    w.start_loading()
    return app.exec()
