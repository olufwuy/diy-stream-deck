"""Язык интерфейса. Исходные строки в коде — английские, tr() подставляет перевод для текущего языка.

  tr("Open link or folder")                    -> "Открыть ссылку или папку" при языке "ru"
  tr("Scene \"{name}\"", name="Game")          -> перевод, затем .format(name=...)

Русские переводы лежат в app/lang/ru_*.py (RU = {...}); собираются при первом обращении.
Нет перевода — возвращается английский исходник (один раз пишется в лог на уровне debug).
tr() вызывать в момент показа, а не на уровне модуля: язык выставляется после чтения настроек.
"""

import importlib
import logging
import pkgutil
from typing import Optional

log = logging.getLogger("i18n")

LANGUAGES = {"en": "English", "ru": "Русский"}
DEFAULT_LANGUAGE = "en"

_language = DEFAULT_LANGUAGE
_ru: Optional[dict[str, str]] = None
_missing: set[str] = set()


def set_language(code) -> None:
    """Неизвестный код (или не строка) — английский."""
    global _language
    _language = code if isinstance(code, str) and code in LANGUAGES else DEFAULT_LANGUAGE


def get_language() -> str:
    return _language


def ru_dictionary() -> dict[str, str]:
    """Все переводы из app/lang/ru_*.py одним словарём (собирается один раз)."""
    global _ru
    if _ru is None:
        merged: dict[str, str] = {}
        try:
            import lang as lang_package
            names = sorted(i.name for i in pkgutil.iter_modules(lang_package.__path__) if i.name.startswith("ru_"))
        except Exception:
            log.exception("не удалось загрузить пакет переводов lang")
            lang_package, names = None, []
        for name in names:
            try:
                module = importlib.import_module(f"{lang_package.__name__}.{name}")
                merged.update(module.RU)
            except Exception:
                log.exception("не удалось загрузить перевод %s", name)
        _ru = merged      # при ошибке — пустой/неполный словарь, повторных попыток нет
    return _ru


def tr(text: str, /, **kwargs) -> str:   # / — чтобы tr("{text}", text=...) работал
    result = text
    if _language == "ru":
        found = ru_dictionary().get(text)
        if found is None:
            if text not in _missing:
                _missing.add(text)
                log.debug("нет русского перевода: %r", text)
        else:
            result = found
    return result.format(**kwargs) if kwargs else result
