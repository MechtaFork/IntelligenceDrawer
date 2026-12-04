"""Распознавание без окна (2.0.0): модель, вероятности и текст ответа на двух языках.

Окно (gui.py) только рисует и показывает; всё, что можно проверить законами без экрана, - здесь.
torch подключается лениво (Model.load): окно появляется сразу, модель грузится в фоне.
"""
from __future__ import annotations

import json
import os

import numpy as np

import segment
from i18n import tr
from preprocess import normalize

SURE = 0.30          # от этой вероятности - «Думаю это», ниже - «Не уверен»
SHOW_MIN = 0.02      # меньше - не показываем совсем
TOP = 8              # строк в ответе на один рисунок
MAX_SYMBOLS = 8      # строк «по символам» в ответе на строку символов
MAX_TEXT = 14        # знаков самой строки


def load_labels(here: str) -> list[str]:
    with open(os.path.join(here, "labels.json"), encoding="utf-8") as f:
        return json.load(f)


def load_names(here: str) -> dict:
    """Названия слов и знаков на двух языках (label_names.json); цифры и буквы - сами себя."""
    try:
        with open(os.path.join(here, "label_names.json"), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def display(label: str, names: dict, lang: str) -> str:
    """Как показать класс: цифра и буква - сама собой; слово - словом на языке окна; знак - знаком
    и названием («-  минус»): одинокий «-» в ответе выглядел прочерком вместо класса (находка 25.10)."""
    if len(label) == 1 and label.isascii() and label.isalnum():
        return label
    entry = names.get(label) or {}
    name = entry.get(lang) or entry.get("ru") or label
    if len(label) == 1:
        return f"{label}  {name}"
    return name


def canvas_to_array(img) -> np.ndarray | None:
    """Рисунок (белое на чёрном, 0..255) -> 28x28 так же, как в обучении; пусто - None."""
    arr = np.asarray(img, dtype="float32") / 255.0
    if not (arr > 0).any():
        return None
    return normalize(arr)


class Model:
    """Сеть и подписи. load() - медленно (torch), поэтому зовётся в фоне."""

    def __init__(self, net, labels):
        self.net, self.labels = net, labels

    @classmethod
    def load(cls, here: str) -> "Model | None":
        path = os.path.join(here, "model.pt")
        if not os.path.exists(path):
            return None
        import torch  # долго: окно к этому времени уже на экране
        from model import SketchNet
        labels = load_labels(here)
        net = SketchNet(num_classes=len(labels))
        net.load_state_dict(torch.load(path, map_location="cpu"))
        net.eval()
        return cls(net, labels)

    def probs(self, img) -> np.ndarray | None:
        px = canvas_to_array(img)
        if px is None:
            return None
        import torch
        t = torch.from_numpy(px).unsqueeze(0).unsqueeze(0)
        with torch.no_grad():
            return torch.softmax(self.net(t), 1)[0].numpy()


def answer_single(probs, labels, names, lang) -> str:
    """Ответ на один рисунок: уверенные и неуверенные варианты, не больше TOP строк."""
    order = np.argsort(-np.asarray(probs))
    sure, unsure = [], []
    for i in order:
        pr = float(probs[i])
        if pr < SHOW_MIN or len(sure) + len(unsure) >= TOP:
            break
        line = f"{display(labels[i], names, lang)}   {pr * 100:4.0f}%"
        (sure if pr >= SURE else unsure).append(line)
    blocks = []
    if sure:
        blocks.append(tr("think", lang) + "\n" + "\n".join(sure))
    if unsure:
        blocks.append(tr("unsure", lang) + "\n" + "\n".join(unsure))
    return "\n\n".join(blocks) if blocks else tr("no_idea", lang)


def answer_sequence(probs_list, heights, labels, names, lang) -> str:
    """Несколько символов рядом: каждый распознан отдельно, читаем слева направо (segment.read_sequence)."""
    chosen, confidence, sure = segment.read_sequence(probs_list, labels, heights)
    text = segment.join_labels([labels[c] for c in chosen])
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT - 1] + "…"
    lines = []
    for p, c, s in list(zip(probs_list, chosen, sure))[:MAX_SYMBOLS]:
        line = f"{display(labels[c], names, lang)}  {s * 100:3.0f}%"
        alt = segment.alternative(p, c, labels)
        if p[alt] >= SHOW_MIN:
            line += f"   {display(labels[alt], names, lang)} {p[alt] * 100:.0f}%"
        lines.append(line)
    if len(probs_list) > MAX_SYMBOLS:
        lines.append("…")
    head = tr("think", lang) if confidence >= SURE else tr("unsure", lang)
    return f"{head}\n{text}   {confidence * 100:.0f}%\n\n{tr('by_symbol', lang)}\n" + "\n".join(lines)
