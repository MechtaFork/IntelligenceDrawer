"""Распознавание и текст ответа без окна (recognizer.py, 2.0.0)."""
import os
import re
import sys

import numpy as np
from hypothesis import given, settings as hsettings, strategies as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import recognizer as rc  # noqa: E402
from i18n import TEXT, tr  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LABELS = rc.load_labels(HERE)
NAMES = rc.load_names(HERE)


def test_every_class_has_a_readable_name_in_both_languages():
    """Находка 25.10: горизонтальная линия -> «Думаю это: - 100%» - одинокий «-» читался прочерком
    вместо класса. Каждый знак и слово названы словами на обоих языках; цифра и буква - сами собой."""
    for lang in ("ru", "en"):
        shown = [rc.display(l, NAMES, lang) for l in LABELS]
        for l, d in zip(LABELS, shown):
            assert d.strip(), (l, lang)
            assert re.search(r"[0-9A-Za-zА-Яа-яЁё]", d), f"«{l}» показан без единой буквы: «{d}» ({lang})"
            if len(l) == 1 and not l.isalnum():
                assert d.startswith(l) and len(d) > 3, f"знак «{l}» без названия: «{d}»"
        assert len(set(shown)) == len(shown), f"два класса показаны одинаково ({lang})"
    assert rc.display("-", NAMES, "ru") == "-  минус" and rc.display("-", NAMES, "en") == "-  minus"
    assert rc.display("кошка", NAMES, "en") == "cat" and rc.display("кошка", NAMES, "ru") == "кошка"
    assert rc.display("7", NAMES, "en") == "7"


def test_names_file_missing_or_broken_falls_back_to_the_label(tmp_path):
    assert rc.load_names(str(tmp_path)) == {}
    (tmp_path / "label_names.json").write_text("[1, 2", encoding="utf-8")
    assert rc.load_names(str(tmp_path)) == {}
    (tmp_path / "label_names.json").write_text("[1, 2]", encoding="utf-8")
    assert rc.load_names(str(tmp_path)) == {}
    assert rc.display("±", {}, "ru") == "±  ±" and rc.display("кошка", {}, "en") == "кошка"


def test_every_text_has_both_languages():
    for key, pair in TEXT.items():
        assert len(pair) == 2 and all(isinstance(x, str) and x.strip() for x in pair), key
        assert pair[0] != pair[1] or key == "title", key
    assert tr("width", "en", n=5) == "Brush width: 5"


probs_st = st.lists(st.floats(min_value=0, max_value=1, allow_nan=False), min_size=len(LABELS), max_size=len(LABELS))


@hsettings(max_examples=150, deadline=None)
@given(probs_st, st.sampled_from(["ru", "en"]))
def test_single_answer_follows_its_rules(raw, lang):
    p = np.asarray(raw) + 1e-9
    p = p / p.sum()
    text = rc.answer_single(p, LABELS, NAMES, lang)
    lines = [l for l in text.splitlines() if l and not l.endswith(":")]
    shown = [l for l in lines if re.search(r"\d+%$", l)]
    assert len(shown) <= rc.TOP
    vals = [int(re.search(r"(\d+)%$", l).group(1)) for l in shown]
    assert vals == sorted(vals, reverse=True), "варианты не по убыванию"
    if (p >= rc.SHOW_MIN).any():
        assert shown, text
        assert text.startswith(tr("think", lang) if p.max() >= rc.SURE else tr("unsure", lang))
    else:
        assert text == tr("no_idea", lang)
    if tr("think", lang) in text and tr("unsure", lang) in text:
        assert text.index(tr("think", lang)) < text.index(tr("unsure", lang))


def test_single_answer_blocks_split_at_thirty_percent():
    p = np.full(len(LABELS), 0.0)
    p[LABELS.index("7")] = 0.6
    p[LABELS.index("1")] = 0.29
    p[LABELS.index("-")] = 0.11
    text = rc.answer_single(p, LABELS, NAMES, "ru")
    think, unsure = text.split("\n\n")
    assert think.splitlines() == ["Думаю это:", "7     60%"]
    assert unsure.splitlines()[0] == "Не уверен:"
    assert "-  минус" in unsure and "1" in unsure


def test_sequence_answer_cuts_long_text_and_lists_symbols():
    n = len(LABELS)
    one = LABELS.index("1")
    probs = []
    for _ in range(16):
        p = np.full(n, 1e-4)
        p[one] = 0.9
        probs.append(p / p.sum())
    text = rc.answer_sequence(probs, [100] * 16, LABELS, NAMES, "en")
    lines = text.splitlines()
    assert lines[0] in (tr("think", "en"), tr("unsure", "en"))
    shown = lines[1].split("   ")[0]
    assert len(shown) <= rc.MAX_TEXT and shown.endswith("…")
    assert lines[3] == tr("by_symbol", "en")
    assert lines[-1] == "…" and len(lines) == 4 + rc.MAX_SYMBOLS + 1


def test_empty_canvas_gives_nothing():
    assert rc.canvas_to_array(np.zeros((500, 500), dtype=np.uint8)) is None
    img = np.zeros((500, 500), dtype=np.uint8)
    img[200:300, 240:260] = 255
    a = rc.canvas_to_array(img)
    assert a.shape == (28, 28) and a.max() > 0


def test_model_missing_is_none_and_real_model_loads(tmp_path):
    assert rc.Model.load(str(tmp_path)) is None
    m = rc.Model.load(HERE)
    assert m is not None and len(m.labels) == len(LABELS)
    img = np.zeros((500, 500), dtype=np.uint8)
    img[100:400, 240:260] = 255
    p = m.probs(img)
    assert p.shape == (len(LABELS),) and abs(float(p.sum()) - 1) < 1e-4
    assert m.probs(np.zeros((500, 500), dtype=np.uint8)) is None


def test_the_same_drawing_shifted_gives_the_same_input():
    """Нормализация как в обучении: где на холсте нарисовано - неважно."""
    img = np.zeros((500, 500), dtype=np.uint8)
    img[100:300, 100:120] = 255
    img[100:120, 100:200] = 255
    moved = np.roll(np.roll(img, 150, axis=0), 170, axis=1)
    assert np.allclose(rc.canvas_to_array(img), rc.canvas_to_array(moved), atol=1e-5)


def test_batch_normalization_is_the_same_as_one_by_one_and_empty_stays_empty():
    from preprocess import normalize, normalize_batch
    rng = np.random.default_rng(7)
    stack = (rng.random((5, 64, 64)) > 0.97).astype("float32")
    stack[2] = 0
    b = normalize_batch(stack)
    assert b.shape == (5, 28, 28)
    for i in range(5):
        assert np.array_equal(b[i], normalize(stack[i]))
    assert not b[2].any()


def test_no_more_than_top_lines_even_when_many_classes_are_likely():
    p = np.full(len(LABELS), 0.0)
    for i in range(12):
        p[i] = 1 / 12            # двенадцать цифр-букв по 8 %: все выше SHOW_MIN
    text = rc.answer_single(p, LABELS, NAMES, "ru")
    shown = [l for l in text.splitlines() if l.endswith("%")]
    assert len(shown) == rc.TOP, text
