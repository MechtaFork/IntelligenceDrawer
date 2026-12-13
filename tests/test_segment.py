"""Разрезание на символы (segment.py) и чтение нескольких символов в окне."""
import math
import os
import random
import re
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gui  # noqa: E402
import recognizer  # noqa: E402
import segment  # noqa: E402
import settings  # noqa: E402
from segment import Stroke  # noqa: E402

W = 30


def line(x0, y0, x1, y1, n=8, w=W):
    return Stroke(w, [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n + 1)])


def ring(cx, cy, r, w=W, n=24, ry=None):
    ry = r if ry is None else ry
    return Stroke(w, [(cx + r * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n))
                      for i in range(n + 1)])


def arc(cx, cy, rx, ry, w=W, n=18):
    """«c»: дуга от 40° до 320°, разрывом вправо."""
    a0, a1 = math.radians(40), math.radians(320)
    return Stroke(w, [(cx + rx * math.cos(a0 + (a1 - a0) * i / n), cy + ry * math.sin(a0 + (a1 - a0) * i / n))
                      for i in range(n + 1)])


def dot(x, y, w=W):
    return Stroke(w, [(x, y)])


def xs(groups):
    return [(round(g.x0), round(g.x1)) for g in groups]


# ---- разрезание ----------------------------------------------------------------

def test_two_digits_side_by_side_are_two_symbols():
    six = ring(150, 300, 50)
    five_hook = ring(340, 320, 45)
    five_bar = line(310, 180, 440, 180)
    groups = segment.group_strokes([five_bar, six, five_hook])
    assert len(groups) == 2
    assert groups[0].strokes == [six], "символы не слева направо"
    assert set(map(id, groups[1].strokes)) == {id(five_hook), id(five_bar)}, "верх «5» оторвался"


@pytest.mark.parametrize("name, strokes", [
    ("=", [line(100, 200, 300, 200), line(110, 260, 290, 260)]),
    ("i", [line(200, 200, 200, 400), dot(200, 130)]),
    ("÷", [line(100, 250, 300, 250), dot(200, 180), dot(200, 320)]),
    ("+", [line(100, 250, 300, 250), line(200, 150, 200, 350)]),
    ("4", [line(150, 100, 100, 300), line(100, 300, 280, 300), line(230, 150, 230, 420)]),
    ("круг одним мазком", [ring(250, 250, 150)]),
])
def test_multi_stroke_symbols_stay_whole(name, strokes):
    assert len(segment.group_strokes(strokes)) == 1, name


def test_thick_strokes_are_measured_by_their_ink():
    """Толстая кисть: осевые линии двух мазков не перекрываются, а краска -
    да. Это один символ: границы мазка - это края краски, а не середина."""
    a, b = dot(100, 200, w=60), dot(130, 260, w=60)
    assert len(segment.group_strokes([a, b])) == 1
    thin_a, thin_b = dot(100, 200, w=8), dot(130, 260, w=8)
    assert len(segment.group_strokes([thin_a, thin_b])) == 2


def test_three_spaced_symbols_in_any_drawing_order():
    one, two, three = line(80, 150, 80, 350), ring(250, 250, 60), line(400, 150, 420, 350)
    for order in ([one, two, three], [three, one, two], [two, three, one]):
        groups = segment.group_strokes(order)
        assert [g.strokes for g in groups] == [[one], [two], [three]]


def test_empty_and_pointless_strokes():
    assert segment.group_strokes([]) == []
    assert segment.group_strokes([Stroke(W, [])]) == []


def test_random_drawings_keep_the_partition_invariants():
    """Любой набор мазков: каждый мазок ровно в одной группе, группы идут слева
    направо, и соседние группы перекрываются меньше порога."""
    rng = random.Random(3)
    for _ in range(500):
        strokes = []
        for _ in range(rng.randint(1, 9)):
            w = rng.randint(settings.PEN_MIN, settings.PEN_MAX)
            pts = [(rng.randint(0, 500), rng.randint(0, 500)) for _ in range(rng.randint(1, 6))]
            strokes.append(Stroke(w, pts))
        groups = segment.group_strokes(strokes)
        flat = [id(s) for g in groups for s in g.strokes]
        assert sorted(flat) == sorted(map(id, strokes)), "мазок потерялся или попал дважды"
        assert [g.x0 for g in groups] == sorted(g.x0 for g in groups)
        for a, b in zip(groups, groups[1:]):
            inter = min(a.x1, b.x1) - max(a.x0, b.x0)
            assert inter < segment.OVERLAP * min(a.x1 - a.x0, b.x1 - b.x0) + 1e-9 or \
                b.strokes[0].x0 >= a.strokes[-1].x0


def test_render_matches_the_window_drawing(qapp):
    """Картинка группы рисуется так же, как окно рисует на холсте: одиночный
    символ, отрендеренный заново, совпадает с тем, что нарисовал человек."""
    from conftest import Ev
    c = gui.Canvas()
    pts = [(100, 100), (180, 140), (220, 260), (160, 330)]
    c.mousePressEvent(Ev(*pts[0]))
    for x, y in pts[1:]:
        c.mouseMoveEvent(Ev(x, y))
    again = segment.render(c.strokes, gui.CANVAS)
    assert np.array_equal(np.asarray(again), np.asarray(c.image))


# ---- чтение строки ---------------------------------------------------------------

LABELS = ["0", "1", "5", "6", "b", "S", "O", "A", "K", "|", "°", "кошка", "дом"]
ALIAS = {"zero": "0", "one": "1", "five": "5", "six": "6", "bar": "|", "deg": "°"}


def probs(**kw):
    p = np.full(len(LABELS), 1e-4)
    for name, v in kw.items():
        p[LABELS.index(ALIAS.get(name, name))] = v
    return p / p.sum()


def read(*ps):
    chosen, conf, sure = segment.read_sequence(list(ps), LABELS)
    return "".join(LABELS[c] for c in chosen), conf, sure


def test_lookalike_letter_next_to_a_digit_becomes_a_digit():
    """Случай со скриншота: «6» рядом с «5» сеть читает как «b»."""
    text, _, sure = read(probs(b=0.55, six=0.05), probs(five=0.9))
    assert text == "65"
    assert sure[0] == pytest.approx(probs(b=0.55, six=0.05)[4] + probs(b=0.55, six=0.05)[3]), \
        "уверенность «6» из «b» - это вероятность формы: b + 6"


def test_doubtful_symbol_takes_a_strong_enough_digit():
    text, _, sure = read(probs(A=0.6, six=0.3), probs(five=0.9))
    assert text == "65" and sure[0] == pytest.approx(probs(A=0.6, six=0.3)[3])


def test_a_weak_digit_does_not_win():
    text, _, _ = read(probs(A=0.9, six=0.05), probs(five=0.9))
    assert text == "A5", "цифра с 5 % перебила уверенную букву, не похожую на цифру"


def test_bars_and_degree_signs_read_as_numbers():
    """Одиночную палочку сеть называет «|», круглый ноль - «°»."""
    assert read(probs(bar=0.99), probs(deg=0.9))[0] == "10"
    assert read(probs(bar=0.99), probs(bar=0.97))[0] == "11"
    assert read(probs(bar=0.9), probs(zero=0.8), probs(O=0.7))[0] == "100"


def test_letters_in_majority_stay_letters():
    assert read(probs(S=0.8), probs(O=0.8), probs(S=0.8))[0] == "SOS"
    assert read(probs(S=0.6, five=0.3), probs(b=0.8), probs(K=0.7))[0] == "SbK"
    assert read(probs(A=0.8), probs(five=0.9), probs(K=0.8))[0] == "A5K"


def test_single_symbol_is_never_pulled():
    assert read(probs(b=0.55, six=0.4))[0] == "b"
    assert read(probs(bar=0.99))[0] == "|"


def test_confidence_is_the_product():
    a, b = probs(six=0.8), probs(five=0.5)
    _, conf, sure = read(a, b)
    assert conf == pytest.approx(a[3] * b[2]) == pytest.approx(sure[0] * sure[1])
    assert 0 <= conf <= 1


WORD_LABELS = ["2", "5", "a", "b", "c", "C", "d", "x", "X", "+", "=", "-", "рыба"]


def wprobs(**kw):
    alias = {"two": "2", "five": "5", "plus": "+", "eq": "=", "minus": "-", "fish": "рыба"}
    p = np.full(len(WORD_LABELS), 1e-4)
    for k, v in kw.items():
        p[WORD_LABELS.index(alias.get(k, k))] = v
    return p / p.sum()


def wread(*ps, heights=None):
    chosen, _, _ = segment.read_sequence(list(ps), WORD_LABELS, heights)
    return "".join(WORD_LABELS[c] for c in chosen)


def test_case_follows_height_next_to_tall_symbols():
    """c, o, s, u, v, w, x, z: строчная и заглавная - одна форма, нормализация
    размер стирает. В строке он виден по высоким соседям."""
    assert wread(wprobs(b=0.9), wprobs(C=0.9), heights=[200, 110]) == "bc"
    assert wread(wprobs(b=0.9), wprobs(c=0.9), heights=[200, 190]) == "bC"
    assert wread(wprobs(C=0.9), wprobs(x=0.9), heights=[100, 200]) == "Cx", "без высокого символа регистр не трогаем"
    assert wread(wprobs(b=0.9), wprobs(C=0.9)) == "bC", "без высот регистр не трогаем"
    assert wread(wprobs(C=0.9), heights=[50]) == "C", "один символ - сравнить не с чем"
    assert wread(wprobs(b=0.9), wprobs(d=0.9), wprobs(C=0.9), heights=[200, 120, 110]) == "bdc", \
        "рост строки - по самому высокому символу"


def test_word_context_pulls_a_doubtful_symbol_to_a_letter():
    """Рукописную «a» сеть часто зовёт «2», а «a» ставит второй."""
    assert wread(wprobs(two=0.6, a=0.25), wprobs(b=0.9), wprobs(c=0.9), heights=[110, 200, 110]) == "abc"
    assert wread(wprobs(two=0.6, a=0.05), wprobs(b=0.9), wprobs(c=0.9)) == "2bc", "буква с 5 % не перебивает"
    assert wread(wprobs(two=0.6, a=0.25), wprobs(five=0.9)) == "25", "число важнее слова"
    assert wread(wprobs(two=0.6, a=0.25), wprobs(plus=0.9), wprobs(eq=0.9)) == "2+=", "букв меньшинство - не слово"
    assert wread(wprobs(two=0.6, a=0.25), wprobs(b=0.9), wprobs(plus=0.9)) == "2b+", "одна буква из трёх - не слово"


def test_picture_inside_an_inscription_becomes_a_sign():
    assert wread(wprobs(fish=0.5, plus=0.2), wprobs(eq=0.9), wprobs(minus=0.9)) == "+=-"
    assert wread(wprobs(fish=0.5, plus=0.05), wprobs(eq=0.9), wprobs(minus=0.9)) == "рыба=-"
    assert wread(wprobs(fish=0.5, plus=0.2)) == "рыба", "одна картинка остаётся картинкой"


def test_alternative_skips_the_source_of_the_choice():
    p = wprobs(C=0.6, x=0.3)
    assert WORD_LABELS[segment.alternative(p, WORD_LABELS.index("c"), WORD_LABELS)] == "x", \
        "у «c», полученной из «C», альтернатива «C» бессмысленна"


@pytest.mark.parametrize("labels", [LABELS, WORD_LABELS])
def test_random_reads_keep_their_invariants(labels):
    """Любые вероятности и высоты: уверенность - произведение и в [0, 1]; в
    числе (цифр не меньше половины) цифра остаётся цифрой; символ меняется
    только на класс, у которого не меньше 10 %, или на свою пару (похожая
    цифра, другой регистр); один символ не меняется никогда."""
    rng = np.random.default_rng(5)
    for _ in range(2000):
        n = int(rng.integers(1, 6))
        ps = [rng.dirichlet(np.full(len(labels), 0.3)) for _ in range(n)]
        heights = list(rng.integers(20, 300, n)) if rng.random() < 0.5 else None
        chosen, conf, sure = segment.read_sequence(ps, labels, heights)
        tops = [int(np.argmax(p)) for p in ps]
        assert len(chosen) == len(ps) == len(sure)
        assert 0 <= conf <= 1 + 1e-9 and conf == pytest.approx(float(np.prod(sure)))
        assert all(0 <= s <= 1 + 1e-9 for s in sure)
        numeric = sum(labels[t] in segment.DIGITS for t in tops) * 2 >= n
        for p, t, c in zip(ps, tops, chosen):
            if numeric and labels[t] in segment.DIGITS:
                assert c == t
            if c != t:
                pair = segment.LOOKALIKES.get(labels[t]) == labels[c] or labels[t].lower() == labels[c].lower()
                other_case = labels[c].swapcase()
                via_case = other_case in labels and p[labels.index(other_case)] >= 0.10 - 1e-9
                assert pair or via_case or p[c] >= 0.10 - 1e-9, (labels[t], labels[c], p[c])
        if n == 1:
            assert chosen == tops


def test_join():
    assert segment.join_labels(["6", "5"]) == "65"
    assert segment.join_labels(["кошка", "дом"]) == "кошка дом"
    assert segment.join_labels(["2", "+", "2"]) == "2+2"


# ---- окно ------------------------------------------------------------------------

from conftest import Ev, draw  # noqa: E402


def fake_model(pick):
    """Подставная сеть: pick(номер вызова) -> какой класс назвать."""
    import torch
    labels = recognizer.load_labels(gui.HERE)
    n = len(labels)
    calls = []

    def net(t):
        calls.append(t)
        p = torch.full((n,), 1e-4)
        p[labels.index(pick(len(calls)))] = 0.9
        return torch.log(p / p.sum()).unsqueeze(0)
    m = recognizer.Model(net, labels)
    m.calls = calls
    return m


@pytest.fixture
def win(qapp, tmp_path):
    w = gui.MainWindow(str(tmp_path / "settings.json"), load=lambda: fake_model(lambda k: "6"))
    w.start_loading(wait=True)
    yield w
    w.deleteLater()


def text(win):
    return win.answer.text()


def test_click_without_moving_leaves_a_dot(win):
    win.canvas.mousePressEvent(Ev(250, 250))
    win.canvas.mouseReleaseEvent(Ev(250, 250))
    assert np.asarray(win.canvas.image)[250, 250] == 255
    assert len(win.canvas.strokes) == 1


def test_clear_forgets_strokes(win):
    draw(win, line(100, 100, 100, 300))
    win.clear()
    assert win.canvas.strokes == []
    assert not np.asarray(win.canvas.image).any()


def test_window_reads_several_symbols_with_a_fake_net(win):
    """Подставная сеть узнаёт символ по порядку: первый - «6», второй - «5». Окно обязано
    сказать «65» и показать каждый символ."""
    win.model = fake_model(lambda k: "6" if k % 2 == 1 else "5")
    draw(win, ring(150, 250, 60))
    draw(win, line(330, 150, 450, 150))
    win.model.calls.clear()
    draw(win, ring(380, 290, 60))
    assert len(win.model.calls) == 2, "каждый символ должен идти в сеть отдельно"
    t = text(win)
    assert t.splitlines()[1].startswith("65"), t
    assert "По символам:" in t
    assert re.search(r"^6\s+\d+%", t, re.M) and re.search(r"^5\s+\d+%", t, re.M), t


def test_many_symbols_do_not_grow_the_window(win):
    before = win.size()
    for k in range(16):                      # больше MAX_SYMBOLS и длиннее MAX_TEXT
        x = 15 + k * 30
        draw(win, line(x, 150, x, 350, w=settings.PEN_MIN))
    t = text(win)
    assert t.count("\n") <= 3 + recognizer.MAX_SYMBOLS + 1
    shown = t.splitlines()[1].split("   ")[0]
    assert len(shown) <= recognizer.MAX_TEXT and shown.endswith("…"), shown
    assert win.size() == before


@pytest.mark.skipif(not os.path.exists(os.path.join(gui.HERE, "model.pt")), reason="нет model.pt")
@pytest.mark.parametrize("expected, strokes", [
    ("10", [line(130, 130, 130, 370), ring(340, 250, 70, ry=120)]),
    ("10", [line(130, 130, 130, 370), ring(340, 250, 100)]),          # круглый ноль
    ("11", [line(150, 130, 150, 370), line(350, 130, 350, 370)]),
    ("70", [line(40, 130, 200, 130), line(200, 130, 100, 380), ring(360, 250, 70, ry=120)]),
    ("101", [line(80, 130, 80, 370), ring(250, 250, 65, ry=120), line(420, 130, 420, 370)]),
    ("bc", [line(150, 110, 150, 370), ring(205, 305, 55, ry=65), arc(390, 305, 55, 65)]),
])
def test_real_model_reads_numbers(qapp, tmp_path, expected, strokes):
    """Настоящая модель, числа из раздельных символов. Без разрезания вся
    картинка шла в сеть одним символом; без правила похожих знаков «1» была
    бы «|», а круглый «0» - «°»."""
    w = gui.MainWindow(str(tmp_path / "s.json"))
    w.start_loading(wait=True)
    try:
        for st in strokes:
            draw(w, st)
        shown = w.answer.text().splitlines()[1].split("   ")[0]
        assert shown == expected, w.answer.text()
    finally:
        w.deleteLater()
