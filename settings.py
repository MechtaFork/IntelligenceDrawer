"""Настройки окна (2.0.0): тема, язык, толщина кисти, место окна - %APPDATA%\\DrawGuess\\settings.json.

Что бы ни лежало в файле - мусор, обрезанный файл, чужие типы, - окно открывается с умолчаниями для
испорченных полей и не падает. Запись - через временный файл.
"""
from __future__ import annotations

import json
import os

from theme import TOKENS

PEN_MIN, PEN_MAX, PEN_DEFAULT = 8, 60, 30
DEFAULTS = {"theme": "glass", "lang": "ru", "pen": PEN_DEFAULT, "window": ""}


def path() -> str:
    base = os.environ.get("DRAWGUESS_HOME") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "DrawGuess")
    return os.path.join(base, "settings.json")


def clean(data) -> dict:
    out = dict(DEFAULTS)
    if not isinstance(data, dict):
        return out
    if data.get("theme") in TOKENS:
        out["theme"] = data["theme"]
    if data.get("lang") in ("ru", "en"):
        out["lang"] = data["lang"]
    pen = data.get("pen")
    if isinstance(pen, int) and not isinstance(pen, bool):
        out["pen"] = min(PEN_MAX, max(PEN_MIN, pen))
    if isinstance(data.get("window"), str):
        out["window"] = data["window"]
    return out


def load(p: str | None = None) -> dict:
    try:
        with open(p or path(), encoding="utf-8") as f:
            return clean(json.load(f))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return dict(DEFAULTS)


def save(data: dict, p: str | None = None) -> bool:
    p = p or path()
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(clean(data), f, ensure_ascii=False)
        os.replace(tmp, p)
        return True
    except (OSError, ValueError):      # ValueError - NUL в пути и прочий мусор
        return False
