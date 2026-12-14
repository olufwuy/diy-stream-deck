"""Самопроверка: превью кнопок не «прыгает» при переключении вкладок пресетов.

Запуск: py app/test_buttons_jump.py
"""

import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

from gui import theme  # noqa: E402
from gui.buttons_page import ButtonsPage  # noqa: E402

app = QApplication([])
app.setStyleSheet(theme.STYLESHEET)
page = ButtonsPage(save_config=lambda d: None, run_button=lambda n: None)
page.show()
data = {"active_preset": "a", "presets": {"a": {}, "b": {}, "c": {}},
        "preset_meta": {"a": {"title": "A"}, "b": {"title": "Очень длинное название пресета для переноса строки"},
                        "c": {"title": "Ccc"}}}
page.set_config(data, None)


def settle():
    for _ in range(10):
        app.processEvents()
    page.layout().activate()


for width in (1280, 900, 700):
    page.resize(width, 900)
    settle()
    seen = {}
    for pid in ("a", "b", "c", "a", "c", "b"):
        page.view_preset(pid)
        settle()
        g = page.grid
        seen[pid] = (g.mapTo(page, g.rect().topLeft()).toTuple(), g.size().toTuple())
        assert len(set(seen.values())) == 1, f"окно {width}: превью прыгает, {seen}"
# переименование без смены размера окна (set_config, без resize)
page.resize(1280, 900)
settle()
data = {**data, "preset_meta": {**data["preset_meta"], "c": {"title": ""}}}
data["preset_meta"]["c"]["title"] = "Ещё одно очень-очень длинное название пресета, которое точно перенесётся на несколько строк. " * 4
page.set_config(data, None)
settle()
seen = {}
for pid in ("a", "b", "c", "a", "c", "b"):
    page.view_preset(pid)
    settle()
    g = page.grid
    seen[pid] = (g.mapTo(page, g.rect().topLeft()).toTuple(), g.size().toTuple())
    assert len(set(seen.values())) == 1, f"после set_config превью прыгает, {seen}"
# выравнивание подписи: «Не активен ·», кнопка и первая строка слева — на одной линии
page.set_config({**data, "preset_meta": {"a": {"title": "A"}, "b": {"title": "B"}, "c": {"title": "C"}}}, None)
page.view_preset("b")
settle()


def vcenter(w):
    return w.mapTo(page, w.rect().center()).y()


link, dev, pc = page._activate_link, page._device_caption, page._preset_caption
assert link.isVisible(), "кнопка «Включить этот пресет» не показана для неактивного пресета"
assert abs(vcenter(dev) - vcenter(link)) <= 1, "«Не активен» и кнопка на разной высоте"
first = pc.mapTo(page, pc.rect().topLeft()).y() + pc.contentsMargins().top() + pc.fontMetrics().height() // 2
assert abs(first - vcenter(link)) <= 2, "первая строка левой подписи не на линии с кнопкой"
print("test_buttons_jump: OK")
