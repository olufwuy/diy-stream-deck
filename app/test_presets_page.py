"""Самопроверка раздела «Пресеты»: высота карточек следует за шириной окна (растянули на 2 монитора и обратно).

Запуск: py app/test_presets_page.py
"""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import QApplication, QLabel, QPushButton  # noqa: E402

from gui import theme  # noqa: E402
from gui.presets_page import CARD_MAX_WIDTH, GRID_GAP, MiniGrid, PresetCard, PresetsPage  # noqa: E402

app = QApplication([])
app.setStyleSheet(theme.STYLESHEET)
page = PresetsPage(SimpleNamespace(create=None))
page.show()

for names in ("abc", "a"):
    page.set_config({"active_preset": "a", "presets": {name: {} for name in names}}, None)
    for width in (1280, 5120, 2290, 5120, 600, 900, 1280, 3000):
        page.resize(width, 1000)
        for _ in range(10):
            app.processEvents()
        for card in page._cards:
            if not isinstance(card, PresetCard):
                continue
            grid = card.findChild(MiniGrid)
            caption = card.findChild(QLabel, "Caption")
            where = f"окно {width}: карточка {card.size().toTuple()}, плитки {grid.geometry().getRect()}"
            assert abs(grid.height() - grid.heightForWidth(grid.width())) <= 2, where
            assert 0 <= caption.y() - grid.geometry().bottom() - 1 <= 20, f"{where}, подпись {caption.geometry().getRect()}"
            assert caption.height() <= 40, f"{where}, подпись {caption.geometry().getRect()}"
            assert card.width() <= CARD_MAX_WIDTH + GRID_GAP, where   # отступы пустых колонок достаются карточкам
            bottom = max(b.geometry().bottom() for b in card.findChildren(QPushButton))
            assert 0 <= card.height() - bottom - 1 <= 20, f"{where}, низ кнопок {bottom}"

print("test_presets_page: OK")
