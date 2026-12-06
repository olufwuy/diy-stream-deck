"""Самопроверка дефолтного конфига для установки (release/config.json): py app/test_release.py"""

import ast
import json
import re
from pathlib import Path

from config import load_config

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / "release" / "config.json"


def _tile_icon_names() -> set[str]:
    """Имена из TILE_ICONS разбором текста: gui.icons тянет Qt, а тут он не нужен."""
    src = (ROOT / "app" / "gui" / "icons.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "TILE_ICONS" for t in node.targets):
            return {k.value for k in node.value.keys if isinstance(k, ast.Constant)}
    raise AssertionError("TILE_ICONS не найден в app/gui/icons.py")


data = json.loads(PATH.read_text(encoding="utf-8"))
cfg = load_config(PATH)          # бросит ConfigError, если конфиг сломан
presets, macros, icon_names = data["presets"], data.get("macros", {}), _tile_icon_names()
assert cfg.active_preset in presets

for pid, buttons in presets.items():
    has_switch = False
    for key, b in buttons.items():
        where = f"{pid}/{key}"
        if b["action"] == "macro":
            assert b["macro"] in macros, f"{where}: нет макроса {b['macro']!r}"
        if b["action"] == "preset":
            has_switch = True
            target = b["preset"]
            assert target in ("next", "prev") or target in presets, f"{where}: нет пресета {target!r}"
        if "icon" in b:
            assert b["icon"] in icon_names, f"{where}: иконки {b['icon']!r} нет в TILE_ICONS"
        if "color" in b:
            assert re.fullmatch(r"#[0-9A-Fa-f]{6}", b["color"]), f"{where}: плохой цвет"
    if len(presets) > 1:
        assert has_switch, f"в пресете {pid!r} нет кнопки переключения пресета"

# --- сборка копирует app/lang (без него в релизе падает русский язык) ---
build = (ROOT / "tools" / "build_release.ps1").read_text(encoding="utf-8-sig")
assert re.search(r'Copy-Glob\s+"app\\lang"\s+"\*\.py"', build), "build_release.ps1 не копирует app/lang"
assert (ROOT / "app" / "lang" / "__init__.py").exists()

assert set(data.get("preset_meta", {})) <= set(presets)
print("test_release: ok")
