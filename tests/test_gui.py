"""Окно 2.0.0 (PySide6, offscreen): сразу на экране, модель в фоне, кисть и ластик, темы, языки, настройки."""
import gc
import json
import os
import sys
import time
import tracemalloc

import numpy as np
import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gui  # noqa: E402
import settings  # noqa: E402
import theme  # noqa: E402
from conftest import Ev, draw  # noqa: E402
from i18n import tr  # noqa: E402
from test_segment import fake_model, line, ring  # noqa: E402


def make(tmp_path, load=None):
    return gui.MainWindow(str(tmp_path / "settings.json"), load=load or (lambda: fake_model(lambda k: "6")))


def flush():
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()


def test_window_is_up_before_the_model_and_says_so(qapp, tmp_path):
    """Находка 25.10: запуск 8-10 с без окна. Теперь окно сразу, модель - в фоне; до неё холст и кнопки
    выключены, подсказка говорит почему."""
    slow = []

    def load():
        time.sleep(0.4)
        slow.append(1)
        return fake_model(lambda k: "6")
    w = make(tmp_path, load)
    try:
        w.show()
        w.start_loading()
        assert not slow, "модель грузилась до показа окна"
        assert w.answer.text() == tr("loading", "ru")
        for b in (w.canvas, w.pen_btn, w.eraser_btn, w.clear_btn):
            assert not b.isEnabled() and tr("loading_tip", "ru") in b.toolTip()
        t0 = time.time()
        while not w.ready and time.time() - t0 < 10:
            QApplication.processEvents()
            time.sleep(0.02)
        assert w.ready and slow
        assert all(b.isEnabled() for b in (w.canvas, w.pen_btn, w.eraser_btn, w.clear_btn))
        assert w.answer.text() == tr("draw_something", "ru")
    finally:
        w.close()
        w.deleteLater()


def test_no_model_and_a_broken_model_are_explained(qapp, tmp_path):
    w = make(tmp_path, lambda: None)
    w.start_loading(wait=True)
    assert w.answer.text() == tr("no_model", "ru") and w.ready
    w.deleteLater()

    def boom():
        raise RuntimeError("файл испорчен")
    w = make(tmp_path, boom)
    w.start_loading(wait=True)
    assert "файл испорчен" in w.answer.text() and w.ready
    w.set_lang("en")
    assert w.answer.text().startswith("The model did not load")
    w.deleteLater()


def test_eraser_removes_whole_strokes_and_the_picture_follows(qapp, tmp_path):
    w = make(tmp_path)
    w.start_loading(wait=True)
    try:
        draw(w, line(100, 100, 100, 400))
        draw(w, line(300, 100, 300, 400))
        both = np.asarray(w.canvas.image).copy()
        w.eraser_btn.click()
        assert w.canvas.eraser and not w.pen_btn.isChecked()
        w.canvas.mousePressEvent(Ev(102, 250))
        w.canvas.mouseReleaseEvent(Ev(102, 250))
        assert len(w.canvas.strokes) == 1 and w.canvas.strokes[0].points[0][0] == 300
        img = np.asarray(w.canvas.image)
        assert not img[:, 60:140].any() and img[:, 280:320].any(), "стёртый мазок остался на картинке"
        assert not w.canvas.erase_at(10, 10), "мимо мазков - ничего не стирается"
        w.pen_btn.click()
        assert not w.canvas.eraser
        draw(w, line(100, 100, 100, 400))
        assert np.array_equal(np.asarray(w.canvas.image), both), "тот же рисунок - та же картинка"
    finally:
        w.deleteLater()


def test_pen_width_slider_draws_thicker_and_is_remembered(qapp, tmp_path):
    w = make(tmp_path)
    w.start_loading(wait=True)
    w.width_slider.setValue(settings.PEN_MIN)
    draw_w = w.canvas.pen
    w.canvas.mousePressEvent(Ev(100, 250))
    w.canvas.mouseMoveEvent(Ev(400, 250))
    w.canvas.mouseReleaseEvent(Ev(400, 250))
    thin = int((np.asarray(w.canvas.image)[:, 250] > 0).sum())
    w.clear()
    w.width_slider.setValue(settings.PEN_MAX)
    w.canvas.mousePressEvent(Ev(100, 250))
    w.canvas.mouseMoveEvent(Ev(400, 250))
    w.canvas.mouseReleaseEvent(Ev(400, 250))
    thick = int((np.asarray(w.canvas.image)[:, 250] > 0).sum())
    assert draw_w == settings.PEN_MIN and thick > thin * 3, (thin, thick)
    assert "60" in w.width_label.text()
    assert w.save_state()
    w.deleteLater()
    w2 = make(tmp_path)
    assert w2.canvas.pen == settings.PEN_MAX and w2.width_slider.value() == settings.PEN_MAX
    w2.deleteLater()


def test_six_paint_themes_and_two_languages_switch_and_are_remembered(qapp, tmp_path):
    w = make(tmp_path)
    w.start_loading(wait=True)
    assert list(theme.TOKENS) == ["glass", "formal", "light", "night", "warm", "soft"]
    assert len(w.theme_btn.menu().actions()) == 6 and len(w.lang_btn.menu().actions()) == 2
    for key in theme.TOKENS:
        w.theme_btn.menu().actions()[list(theme.TOKENS).index(key)].trigger()
        assert w.theme == key and theme.NAMES["ru"][key] in w.theme_btn.text()
        assert theme.palette(key)["bg"] in w.styleSheet()
    w.lang_btn.menu().actions()[1].trigger()
    assert w.lang == "en" and w.clear_btn.text() == "Clear" and w.windowTitle() == tr("title", "en")
    assert w.answer.text() == tr("draw_something", "en")
    w.save_state()
    w.deleteLater()
    w2 = make(tmp_path)
    assert (w2.theme, w2.lang) == ("soft", "en") and w2.pen_btn.text() == "Brush"
    w2.deleteLater()


def _lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("key", list(theme.TOKENS))
def test_text_is_readable_in_every_theme(key):
    p = theme.palette(key)
    for bg in ("bg", "surface", "surface2"):
        assert _contrast(p["text"], p[bg]) >= 4.5, (key, bg)
    assert _contrast(p["accent_text"], p["accent"]) >= 3.0, key


def test_broken_settings_never_stop_the_window(qapp, tmp_path):
    f = tmp_path / "settings.json"
    for junk in ["{oops", "[]", '{"theme": 5, "lang": "de", "pen": "толстая", "window": 7}', '{"pen": 9999}', '{"pen": true}', "\x00\x01"]:
        f.write_text(junk, encoding="utf-8")
        w = gui.MainWindow(str(f), load=lambda: None)
        assert w.theme in theme.TOKENS and w.lang in ("ru", "en")
        assert settings.PEN_MIN <= w.canvas.pen <= settings.PEN_MAX
        w.deleteLater()
    assert settings.clean({"pen": 9999})["pen"] == settings.PEN_MAX
    assert settings.clean({"pen": 1})["pen"] == settings.PEN_MIN
    assert not settings.save({"theme": "glass"}, str(tmp_path / "нет" / "\x00" / "s.json"))


def test_window_has_a_fixed_size_and_does_not_grow_with_the_answer(qapp, tmp_path):
    w = make(tmp_path)
    w.start_loading(wait=True)
    size = w.size()
    assert w.minimumSize() == w.maximumSize() == size
    w.model = fake_model(lambda k: "кошка")
    for k in range(16):
        draw(w, line(15 + k * 30, 150, 15 + k * 30, 350, w=settings.PEN_MIN))
    assert w.size() == size
    w.deleteLater()


def test_twenty_windows_open_and_close_without_growth(qapp, tmp_path):
    def cycle():
        w = make(tmp_path)
        w.show()
        w.start_loading(wait=True)
        draw(w, ring(250, 250, 80))
        w.close()
        w.deleteLater()
        flush()

    for _ in range(3):
        cycle()
    gc.collect()
    flush()
    tops0 = len(QApplication.topLevelWidgets())
    tracemalloc.start()
    before = tracemalloc.take_snapshot()
    for _ in range(20):
        cycle()
    gc.collect()
    flush()
    after = tracemalloc.take_snapshot()
    tracemalloc.stop()
    grown = sum(s.size_diff for s in after.compare_to(before, "filename"))
    assert len(QApplication.topLevelWidgets()) <= tops0, "окна копятся"
    assert grown < 2_000_000, f"20 окон оставили {grown / 1e6:.1f} МБ"
    assert json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["window"], "место окна не записано"
