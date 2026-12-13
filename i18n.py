"""Тексты окна на русском и английском (2.0.0)."""

TEXT = {
    "title": ("Нарисуй - угадаю", "Draw - I'll guess"),
    "draw_something": ("Нарисуй что-нибудь", "Draw something"),
    "loading": ("Загружаю модель…", "Loading the model…"),
    "loading_tip": ("Модель ещё загружается - подожди пару секунд", "The model is still loading - wait a couple of seconds"),
    "no_model": ("Нет model.pt.\nСначала: python train.py", "No model.pt.\nFirst run: python train.py"),
    "load_failed": ("Модель не загрузилась:\n{err}", "The model did not load:\n{err}"),
    "think": ("Думаю это:", "I think it is:"),
    "unsure": ("Не уверен:", "Not sure:"),
    "no_idea": ("Не пойму что это", "No idea what this is"),
    "by_symbol": ("По символам:", "By symbol:"),
    "clear": ("Очистить", "Clear"),
    "pen": ("Кисть", "Brush"),
    "eraser": ("Ластик", "Eraser"),
    "eraser_tip": ("Ластик стирает мазок целиком", "The eraser removes a whole stroke"),
    "width": ("Толщина кисти: {n}", "Brush width: {n}"),
    "theme": ("Тема", "Theme"),
    "lang": ("Язык", "Language"),
}
LANGS = ("ru", "en")


def tr(key: str, lang: str = "ru", **kw) -> str:
    ru, en = TEXT[key]
    s = en if lang == "en" else ru
    return s.format(**kw) if kw else s
