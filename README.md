<div align="center">

<img src="docs/icon.png" width="96" alt="">

# DrawGuess

**Draw with the mouse on a black canvas and a PyTorch convolutional network says what it is. Digits, letters, shapes, everyday objects and maths symbols; several symbols in a row are read as a number or a string.**

[Download for Windows](https://github.com/MechtaFork/IntelligenceDrawer/releases/latest) &nbsp;·&nbsp; [Русская версия этого файла](README.ru.md)

[![Status](https://img.shields.io/badge/status-stable-brightgreen)](#) [![Release](https://img.shields.io/github/v/release/MechtaFork/IntelligenceDrawer)](https://github.com/MechtaFork/IntelligenceDrawer/releases/latest) [![CI](https://github.com/MechtaFork/IntelligenceDrawer/actions/workflows/ci.yml/badge.svg)](https://github.com/MechtaFork/IntelligenceDrawer/actions/workflows/ci.yml) [![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE) [![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)](https://www.python.org/) [![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?logo=pytorch&logoColor=white)](https://pytorch.org/) [![Built with Claude Code](https://img.shields.io/badge/Built_with-Claude_Code-D97757?logo=claude&logoColor=white)](https://claude.com/claude-code)

Code, tests and docs are written by Claude (Anthropic) in Claude Code. Ideas, testing and decisions - Alexey.

<img src="docs/screenshots/window.png" width="820" alt="DrawGuess window">

</div>

> **Russian or English** - the button under the brush width switches the window, and words and signs are named in that language. Six themes of Paint Pro.

<img src="docs/screenshots/window-soft-en.png" width="820" alt="DrawGuess window, Soft theme, English">

## What it knows

One classifier trained on four sources at once:

| Source | What it gives | Classes |
| --- | --- | --- |
| EMNIST (byclass) | digits `0-9`, letters `A-Z`, `a-z` | 62 |
| Quick, Draw! (Google) | shapes and objects: circle, square, star, cat, house, tree, car, plane… | 25 |
| synthsigns (generated on the fly) | `+ − = × ÷ ( ) [ ] < >` | 11 |
| HASYv2 | maths symbols: `± ≠ ≤ ≥ ≈ √ ∑ ∫ ∂ ∇ → ∈ ∪ ∩ ∀ ∃ π ∞`… | ~70 |

The final label list lives in `labels.json`.

## How it works

```
drawing on a 500×500 canvas
        │
        ▼
preprocess.normalize()   crop to the ink → scale the long side to 20 px
        │                → centre inside a 28×28 frame (the classic MNIST framing)
        ▼
   SketchNet (CNN)        3 convolution blocks + 2 dense layers, dropout
        │
        ▼
   softmax → top guesses with percentages
```

The point worth copying: **the live drawing and the training data go through the same `normalize()`**, so the two distributions cannot drift apart. That single shared function is why a drawing made in the corner of the canvas gives the network the same input as one made in the middle.

## Several symbols: numbers and strings

The network is trained on single symbols. Until 1.1 the whole canvas went into it as one 28×28 frame, so "65" came out as "W". Now the drawing is cut into symbols first (`segment.py`):

1. **By strokes.** Every stroke, from press to release, is kept separately. Strokes that overlap horizontally by at least 30 % of the narrower one belong to one symbol, which keeps "=", "i", "÷", "+" and "4" whole while a "6" next to a "5" becomes two symbols. Drawing order does not matter: symbols are read left to right.
2. **Each symbol goes through the same network** and the same `normalize()`.
3. **String rules.** If at least half the symbols are digits, look-alikes are turned into digits (`|`, l, I → 1; `°`, O, o → 0; S → 5; b → 6; Z → 2; B → 8; g, q → 9) and a doubtful symbol becomes the best digit that has at least 10 %. A word with no digits, such as "SOS", is left alone. Case is decided by height, because c, o, s, u, v, w, x and z look identical in both cases once size is normalised away.

The same rules live in the author's other project, AlexGPT, which shares this model.

## Running

```bash
pip install -r requirements.txt
python app.py
```

`model.pt` is in the repository, so nothing has to be trained first. Ready Windows builds - installer and portable - are on the [releases page](https://github.com/MechtaFork/IntelligenceDrawer/releases/latest); they carry a CPU build of PyTorch, which is why they weigh about 170 MB. Since 1.3.1 the installer is per user (`%LOCALAPPDATA%\Programs\DrawGuess`) and asks for no admin rights. The window opens where it was closed and remembers theme, language and brush width (`%APPDATA%\DrawGuess\settings.json`).

## Tests

```powershell
build_env\Scripts\python.exe -m pytest tests
```

61 laws, about 10 seconds; windows are invisible (`QT_QPA_PLATFORM=offscreen`).

`test_gui.py` (2.0.0): the window is up before the network and says so, with the canvas and buttons off until it is ready; a missing or broken model is explained in words; the eraser removes a whole stroke and the network's picture matches a fresh redraw; brush width, six themes and two languages switch and are remembered; text is readable in every theme (WCAG contrast); a broken settings file never stops the window; the size is fixed; 20 windows open and close without growing memory.

`test_recognizer.py`: every class has a readable name in both languages (a lone "-" no longer looks like a missing label); the 30 % boundary, the 2 % cut-off, at most 8 lines, guesses in falling order over 150 random probability sets; long strings are cut; the same drawing elsewhere on the canvas gives the same input; the real model loads and answers.

`test_segment.py` checks the cutting and the string rules: "65" is two symbols while "=", "i", "÷", "+" and "4" are one; drawing order does not matter; over 500 random drawings every stroke ends up in exactly one symbol and symbols come out left to right; a re-rendered symbol matches the drawn one pixel for pixel; "b5" reads as "65", "|°" as "10", "SOS" stays a word; over 2000 random probability sets the confidence stays in [0, 1] and equals the product, and a digit is never swapped for a non-digit. On the real model, drawn "10", "11" and "70" are read exactly so.

Then the tests were checked against deliberate damage: 15 planted bugs in the window, the answer, settings and themes (`tools/mutate.py`) and 37 earlier in the cutting and string rules. All were caught.

## Retraining from scratch

1. Download EMNIST (~536 MB) into `~/.cache/emnist/emnist.zip`.
2. Put HASYv2 into `hasy/` (`hasy-data-labels.csv` and the PNGs). Quick, Draw! downloads itself.
3. `python train.py` assembles `assembled_train.npz` / `assembled_test.npz`, trains for 10 epochs and rewrites `model.pt` and `labels.json`.

## Building the Windows binaries

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

The script works inside `build_env`, the project's own environment rather than the system Python: it installs dependencies, runs the tests, builds `dist/DrawGuess.exe` from `DrawGuess.spec`, then `release/DrawGuess-<version>-Setup.exe` (NSIS) and `release/DrawGuess-<version>-portable.zip`.

One trap is worth writing down: `installer.nsi` must be UTF-8 **with** a BOM. With `Unicode true` and no BOM, makensis reads the file as ANSI and the Russian text turns to mojibake. Before 1.0.1 there was no BOM, and the "uninstall DrawGuess" shortcut in the Start menu had an unreadable name.

## Screenshots are generated

`tools/make_screenshot.py` opens the real window invisibly (offscreen), draws "10" through the same mouse handlers a hand would use, waits for the real network and captures the window itself with `QWidget.grab()` - not the screen, where a fresh window can sit behind others. Two shots: Glass in Russian, Soft in English.

## Stack

Python · PyTorch · NumPy · Pillow · PySide6 · PyInstaller · NSIS

## Licence

MIT, see [LICENSE](LICENSE). The weights in `model.pt` were trained on EMNIST, Quick, Draw!, HASYv2 and generated symbols; those datasets keep their own terms.
