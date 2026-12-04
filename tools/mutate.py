"""Мутанты на законы 2.0.0: нарочно ломаем одно место - законы обязаны покраснеть.

    build_env\\Scripts\\python.exe tools\\mutate.py

Файл перед мутантом копируется во временную папку и возвращается копией (не git checkout).
Итог: «мутанты N/N», код 0 - все пойманы.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MUTANTS = [
    ("знак без названия", "recognizer.py", "    if len(label) == 1:\n        return f\"{label}  {name}\"\n", ""),
    ("любая буква Юникода - сама собой", "recognizer.py", "label.isascii() and label.isalnum()", "label.isalnum()"),
    ("названия не читаются", "recognizer.py", "        return data if isinstance(data, dict) else {}", "        return {}"),
    ("варианты не по убыванию", "recognizer.py", "order = np.argsort(-np.asarray(probs))", "order = np.argsort(np.asarray(probs))"),
    ("строк больше TOP", "recognizer.py", "len(sure) + len(unsure) >= TOP", "len(sure) + len(unsure) > TOP"),
    ("граница уверенности не 30 %", "recognizer.py", "(sure if pr >= SURE else unsure)", "(sure if pr >= 0.25 else unsure)"),
    ("длинная строка не режется", "recognizer.py", "    if len(text) > MAX_TEXT:\n", "    if False:\n"),
    ("окно готово до модели", "gui.py", "        self._menus()\n        self._set_ready(self.ready)\n", "        self._menus()\n"),
    ("модель грузится до окна", "gui.py", "        if wait:\n", "        if True:\n"),
    ("ластик не стирает", "gui.py", "        if len(keep) == len(self.strokes):\n            return False\n", "        return False\n"),
    ("картинка не пересобирается после ластика", "gui.py", "        self._new_image(segment.render(keep, CANVAS))\n", ""),
    ("толщина не в пределах", "settings.py", "        out[\"pen\"] = min(PEN_MAX, max(PEN_MIN, pen))", "        out[\"pen\"] = pen"),
    ("испорченный путь роняет запись", "settings.py", "    except (OSError, ValueError):", "    except OSError:"),
    ("белое на «Тёплой»", "theme.py", "\"#ffffff\" if _contrast(\"#ffffff\", accent) >= 3 else base", "\"#ffffff\""),
    ("язык не переключается", "gui.py", "        if lang in (\"ru\", \"en\"):\n            self.lang = lang", "        if lang in (\"ru\", \"en\"):\n            pass"),
]


def run_tests() -> int:
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests"],
                          cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def main() -> int:
    check = "--check" in sys.argv
    backup = Path(tempfile.mkdtemp(prefix="dg-mutate-"))
    killed, bad = 0, 0
    for name, rel, old, new in MUTANTS:
        path = ROOT / rel
        raw = path.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw
        text = raw.replace("\r\n", "\n")
        if text.count(old) != 1:
            bad += 1
            print(f"  ?? {name}: место найдено {text.count(old)} раз")
            continue
        if check:
            continue
        shutil.copy2(path, backup / (rel + ".orig"))
        try:
            m = text.replace(old, new)
            path.write_bytes((m.replace("\n", "\r\n") if crlf else m).encode("utf-8"))
            caught = run_tests() != 0
        finally:
            shutil.copy2(backup / (rel + ".orig"), path)
        killed += caught
        print(f"  {'пойман ' if caught else 'ВЫЖИЛ  '} {name}")
    if check:
        print(f"мутантов {len(MUTANTS)}, не находится {bad}")
        return 1 if bad else 0
    print(f"мутанты {killed}/{len(MUTANTS)}")
    return 0 if killed == len(MUTANTS) and not bad else 1


if __name__ == "__main__":
    sys.exit(main())
