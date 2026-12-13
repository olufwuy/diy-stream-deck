"""Самопроверка keep_width: py app/test_scroll_width.py
Ширина содержимого QScrollArea одинакова, видна полоса прокрутки или нет."""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import sys  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QScrollArea, QWidget  # noqa: E402

from gui.widgets import keep_width  # noqa: E402

app = QApplication([])
scroll = QScrollArea()
scroll.setWidgetResizable(True)
scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
content = QWidget()
scroll.setWidget(content)
keep_width(scroll)
scroll.resize(300, 200)
scroll.show()

widths = []
for h in (50, 800, 50):
    content.setMinimumHeight(h)
    for _ in range(3):
        app.processEvents()
    widths.append(content.width())
    print(h, "bar visible:", scroll.verticalScrollBar().isVisible(), "width:", content.width())
assert scroll.verticalScrollBar().maximum() == 0
assert len(set(widths)) == 1, f"ширина прыгает: {widths}"
print("test_scroll_width: OK")
