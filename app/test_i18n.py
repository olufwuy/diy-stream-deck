"""Самопроверка языка интерфейса: py app/test_i18n.py"""

import ast
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))

import i18n  # noqa: E402
from i18n import tr  # noqa: E402

# --- язык по умолчанию и выбор языка ---
assert i18n.DEFAULT_LANGUAGE == "en" and set(i18n.LANGUAGES) == {"en", "ru"}
assert i18n.get_language() == "en"
assert tr("Stream stopped") == "Stream stopped"
assert tr("Pause {ms} ms", ms=200) == "Pause 200 ms"
assert tr("Text \"{text}\"", text="hi") == 'Text "hi"'                        # kwarg с именем text не конфликтует

i18n.set_language("ru")
assert i18n.get_language() == "ru"
assert tr("Stream stopped") == "Стрим остановлен"
assert tr("Pause {ms} ms", ms=200) == "Пауза 200 мс"
assert tr("{where}: expected an object {{...}}", where="x") == "x: ожидался объект {...}"
assert tr("No such string in the dictionary") == "No such string in the dictionary"      # нет перевода — исходник
assert tr("Brace {x} stays", ) == "Brace {x} stays"                                      # без kwargs не форматируется

i18n.set_language("xx")
assert i18n.get_language() == "en"
i18n.set_language(None)
assert i18n.get_language() == "en"

# --- у каждого tr("литерал") в app/**/*.py есть русский перевод, плейсхолдеры совпадают ---
ru = i18n.ru_dictionary()
assert ru, "app/lang/ru_*.py не найдены"


def placeholders(text: str) -> set[str]:
    text = text.replace("{{", "").replace("}}", "")
    return {m.split("!")[0].split(":")[0] for m in re.findall(r"\{([^{}]*)\}", text)}


used: dict[str, str] = {}
for path in sorted(APP.rglob("*.py")):
    if path.name.startswith("test_"):
        continue
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
                and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            used.setdefault(node.args[0].value, f"{path.relative_to(APP)}:{node.lineno}")

missing = [f"{where}  {text!r}" for text, where in used.items() if text not in ru]
assert not missing, "нет русского перевода:\n  " + "\n  ".join(missing)

broken = [f"{text!r} -> {ru[text]!r}" for text in ru if placeholders(text) != placeholders(ru[text])]
assert not broken, "плейсхолдеры в переводе не совпадают:\n  " + "\n  ".join(broken)

# --- один английский ключ в разных ru_*.py не должен иметь разные переводы ---
import importlib  # noqa: E402

seen: dict[str, dict[str, str]] = {}
for path in sorted((APP / "lang").glob("ru_*.py")):
    module = importlib.import_module(f"lang.{path.stem}")
    for key, value in module.RU.items():
        seen.setdefault(key, {})[path.stem] = value
conflicts = [f"{key!r}: " + "; ".join(f"{m} -> {v!r}" for m, v in mods.items())
             for key, mods in seen.items() if len(set(mods.values())) > 1]
assert not conflicts, "конфликт переводов между модулями:\n  " + "\n  ".join(conflicts)

# --- пакет lang недоступен: tr() не падает, возвращает английский, словарь собирается один раз ---

saved_ru, saved_lang = i18n._ru, sys.modules.pop("lang", None)
sys.modules["lang"] = None            # import lang -> ImportError
i18n._ru = None
i18n.set_language("ru")
assert tr("Stream stopped") == "Stream stopped"
assert i18n._ru == {} and i18n.ru_dictionary() is i18n._ru
del sys.modules["lang"]
if saved_lang is not None:
    sys.modules["lang"] = saved_lang
i18n._ru = saved_ru
i18n.set_language("en")

print(f"OK ({len(used)} строк в коде, {len(ru)} переводов)")
