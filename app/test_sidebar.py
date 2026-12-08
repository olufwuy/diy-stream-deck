"""Самопроверка сворачивания бокового меню: py app/test_sidebar.py (offscreen, без платы)."""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import shutil  # noqa: E402
import sys  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QCoreApplication, QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import i18n  # noqa: E402

tmp = tempfile.mkdtemp()
QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, tmp)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tmp)
QSettings.setDefaultFormat(QSettings.IniFormat)
QCoreApplication.setOrganizationName("DIYStreamDeckTest")
QCoreApplication.setApplicationName("sidebar-test")
app = QApplication([])

from gui import window as W  # noqa: E402

for lang in ("en", "ru"):
    i18n.set_language(lang)
    QSettings().remove("window/sidebar_collapsed")
    win = W.MainWindow()
    assert not win.sidebar_collapsed() and win._sidebar.width() == W.SIDEBAR_WIDTH
    full = [b.text() for b, _ in win._nav_buttons]
    assert all(t.strip() for t in full)
    win.set_status("COM5", None)
    win.set_sidebar_collapsed(True)
    win.show()
    app.processEvents()
    card, icon = win.status_card, win.status_card._icon
    assert abs((icon.mapTo(card, icon.rect().center()).x()) - card.rect().center().x()) <= 1
    # порядок: «Настройки» и «Устройство» ниже stretch, устройство последним
    names = [win._nav.button(i) for i in range(len(W.SECTIONS))]
    ys = [b.mapTo(win, b.rect().topLeft()).y() for b in names]
    assert ys == sorted(ys) and names[-1] is card and W.SECTIONS[-2].key == "settings"
    assert ys[-2] - (ys[-3] + names[-3].height()) > 20
    assert win.sidebar_toggle.width() <= W.SIDEBAR_COLLAPSED_WIDTH - 24
    assert card.width() <= W.SIDEBAR_COLLAPSED_WIDTH - 24
    card.click()
    assert win._stack.currentIndex() == win._index["device"] and card.isChecked()
    win.show_section("settings")
    assert not card.isChecked()
    win.show_section("device")
    assert card.isChecked()
    win.set_page("presets", W.QWidget())
    assert win.sidebar_collapsed()
    for b, title in win._nav_buttons:
        assert b.accessibleName() == title
    assert win.sidebar_toggle.accessibleName() == win.sidebar_toggle.toolTip()
    assert card.accessibleName() == card.toolTip()
    assert win.sidebar_collapsed() and win._sidebar.width() == W.SIDEBAR_COLLAPSED_WIDTH
    for b, title in win._nav_buttons:
        assert b.text() == "" and b.toolTip() == title
    assert win.status_card._texts.isHidden()
    assert "COM5" in win.status_card.toolTip()
    win.set_status(None, None)
    c1 = win.status_card._color
    win.set_status("COM5", "bad json")
    assert win.status_card._color != c1 and "bad json" in win.status_card.toolTip()
    assert win.sidebar_toggle.toolTip() == i18n.tr("Expand menu")
    assert QSettings().value("window/sidebar_collapsed") in (True, "true")
    assert W.MainWindow._load_sidebar_collapsed() is True
    win2 = W.MainWindow()                       # запомнилось между запусками
    assert win2.sidebar_collapsed()
    app.processEvents()
    geo = (card.height(), card.mapTo(win, card.rect().topLeft()).y())
    icon_x = icon.mapTo(win, icon.rect().topLeft()).x()
    win.sidebar_toggle.click()                  # кнопка разворачивает
    app.processEvents()
    assert (card.height(), card.mapTo(win, card.rect().topLeft()).y()) == geo   # пункт не прыгает
    assert icon.mapTo(win, icon.rect().topLeft()).x() == icon_x   # иконка не сдвигается
    assert not win.sidebar_collapsed() and win._sidebar.width() == W.SIDEBAR_WIDTH
    assert [b.text() for b, _ in win._nav_buttons] == full
    assert not win.status_card._texts.isHidden() and "bad json" in win.status_card.toolTip() and win.status_card.accessibleName()
    assert win.sidebar_toggle.toolTip() == i18n.tr("Collapse menu")
    win.set_status("COM12", "bad json")
    win.resize(960, 640)
    app.processEvents()
    full = f"{i18n.tr('Error in config.json')} · COM12"
    lab = card._detail
    assert full in card.toolTip() and card.accessibleName() == card.toolTip()
    assert lab.fontMetrics().horizontalAdvance(lab.text()) <= lab.width()
    if lab.text() != full:
        assert lab.text().endswith("…")

QSettings().setValue("window/sidebar_collapsed", "false")
assert W.MainWindow._load_sidebar_collapsed() is False
QSettings().setValue("window/sidebar_collapsed", "true")
assert W.MainWindow._load_sidebar_collapsed() is True
shutil.rmtree(tmp, ignore_errors=True)
print("test_sidebar OK")
