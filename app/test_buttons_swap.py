"""Самопроверка: перетаскивание плиток «Кнопок» меняет кнопки местами. Запуск: py app/test_buttons_swap.py"""

import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gui import theme  # noqa: E402
from gui.buttons_page import ButtonsPage  # noqa: E402

app = QApplication([])
app.setStyleSheet(theme.STYLESHEET)
saved = []
page = ButtonsPage(save_config=lambda d: saved.append(d), run_button=lambda n: None)
page.resize(1100, 800)
page.show()
B1 = {"action": "key", "keys": "a", "label": "one"}
B2 = {"action": "key", "keys": "b", "label": "two"}
B3 = {"action": "key", "keys": "c", "label": "three"}
page.set_config({"active_preset": "p", "presets": {"p": {"1": B1, "2": B2, "3": B3}}}, None)
for _ in range(5):
    app.processEvents()
g = page.grid


def centre(n):
    r = g._tile_rects()[n - 1].center()
    return QPoint(int(r.x()), int(r.y()))


def drag(a, b, move=True):
    QTest.mousePress(g, Qt.LeftButton, Qt.NoModifier, centre(a))
    if move:
        mid = centre(a) + QPoint(30, 0)
        QTest.mouseMove(g, mid)
        QTest.mouseMove(g, centre(b))
    QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, centre(b))


def preset():
    return page._data["presets"]["p"]


drag(1, 5)   # назначенная -> пустая: ключ переносится
assert preset().get("5") == B1 and "1" not in preset(), preset()
assert page._selected == 5 and saved[-1]["presets"]["p"].get("5") == B1
drag(2, 3)   # обе назначены: меняются
assert preset()["2"] == B3 and preset()["3"] == B2, preset()
assert page._selected == 3
n = len(saved)
before = dict(preset())
drag(2, 7, move=False)   # короткий клик: данные не меняются, выбор — как раньше
assert preset() == before and len(saved) == n and page._selected == 2
drag(2, 2)   # на ту же плитку
assert preset() == before and len(saved) == n
QTest.mousePress(g, Qt.LeftButton, Qt.NoModifier, centre(2))   # Esc отменяет
QTest.mouseMove(g, centre(4))
QTest.keyClick(g, Qt.Key_Escape)
QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, centre(4))
assert preset() == before and len(saved) == n
print("test_buttons_swap: OK")
