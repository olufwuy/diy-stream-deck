"""Самопроверка перетаскивания шагов макроса: py app/test_macro_drag.py (offscreen, без платы, файлы не трогает)."""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import copy  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

import i18n  # noqa: E402

app = QApplication([])

from gui import macros_page as M  # noqa: E402

# --- чистая функция ---
C = [100, 200, 300]
assert M.target_index([50], 999, 0, 1) == 0                  # одна карточка — некуда
assert M.target_index(C, 10, 1, -1) == 0                     # верхним краем выше середины первой
assert M.target_index(C, 999, 1, 1) == 2                     # нижним краем ниже середины последней
assert M.target_index(C, 150, 1, 1) == 1                     # у себя — остаётся
assert M.target_index(C, 210, 0, 1) == 1                     # прошли середину соседа вниз
assert M.target_index(C, 200, 0, 1) == 0                     # ровно на середине — ещё нет
assert M.target_index(C, 90, 2, -1) == 0                     # прыжок через две вверх
assert M.target_index(C, 90, 1, 1) == 1                      # против направления не переставляем
assert M.target_index(C, 999, 1, 0) == 1                     # стоит — не переставляем
assert M.target_index(C, 99, 1, -1) == 0                     # край чуть выше середины крайней

STEPS = [{"type": "keys", "keys": "ctrl+c"}, {"type": "text", "text": "hi"}, {"type": "delay", "ms": 300}]


def wait_for(cond, timeout_ms):
    """Ждать условие, не дольше timeout_ms (в PySide6 нет QTest.qWaitFor)."""
    waited = 0
    while not cond() and waited < timeout_ms:
        QTest.qWait(10)
        waited += 10
    assert cond(), "не дождались"


def make(steps=None):
    data = {"macros": {"m1": {"title": "T", "steps": copy.deepcopy(steps or STEPS), "extra": 1}}, "unknown": [1]}
    calls = []

    def update(mutate):
        calls.append(1)
        mutate(data)

    page = M.MacrosPage(update)
    page.resize(900, 700)
    page.set_config(data, None)
    page.show()
    app.processEvents()
    return page, data, calls


def order(data):
    return [s["type"] for s in data["macros"]["m1"]["steps"]]


def grip_press(row):
    g = row.grip
    QTest.mousePress(g, Qt.LeftButton, Qt.NoModifier, g.rect().center())
    return g


def move_to(g, global_y):
    p = g.mapFromGlobal(QPoint(g.mapToGlobal(g.rect().center()).x(), int(global_y)))
    QTest.mouseMove(g, p)
    page_row = g.parentWidget()
    g.moved.emit(float(global_y))      # offscreen: захват мыши не гарантирует доставку mouseMove — шлём напрямую
    return page_row


def mid_global(row):
    return row.mapToGlobal(row.rect().center()).y()


for lang in ("en", "ru"):
    i18n.set_language(lang)

    # перетаскивание первого шага за середину третьего
    page, data, calls = make()
    rows = list(page._rows)
    g = grip_press(rows[0])
    assert rows[0].property("dragging") == "true"
    move_to(g, mid_global(page._rows[2]) + 5)
    app.processEvents()
    assert page._rows == [rows[1], rows[2], rows[0]]
    assert [r._number.text() for r in page._rows] == ["1", "2", "3"]
    QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, g.rect().center())
    assert order(data) == ["text", "delay", "keys"], order(data)
    assert len(calls) == 1
    assert data["unknown"] == [1] and data["macros"]["m1"]["extra"] == 1
    assert rows[0].property("dragging") == "false"

    # без смены позиции — не сохраняем
    page, data, calls = make()
    rows = list(page._rows)
    g = grip_press(rows[1])
    move_to(g, g.mapToGlobal(g.rect().center()).y())
    QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, g.rect().center())
    assert page._rows == rows and not calls

    # Esc посреди перетаскивания — порядок возвращается, не сохраняется
    page, data, calls = make()
    rows = list(page._rows)
    g = grip_press(rows[0])
    move_to(g, mid_global(page._rows[2]) + 5)
    assert page._rows != rows
    QTest.keyClick(g, Qt.Key_Escape)
    assert page._rows == rows and not calls and order(data) == ["keys", "text", "delay"]
    assert [r._number.text() for r in page._rows] == ["1", "2", "3"]
    assert rows[0].property("dragging") == "false"

    # Alt+↓ в поле первого шага
    page, data, calls = make()
    rows = list(page._rows)
    page.activateWindow()
    rows[0]._edit.setFocus()
    QTest.keyClick(rows[0]._edit, Qt.Key_Down, Qt.AltModifier)
    app.processEvents()
    assert page._rows == [rows[1], rows[0], rows[2]], "Alt+Down не сработал"
    assert order(data) == ["text", "keys", "delay"] and len(calls) == 1
    QTest.keyClick(rows[0]._edit, Qt.Key_Up, Qt.AltModifier)
    assert order(data) == ["keys", "text", "delay"] and len(calls) == 2

    # один шаг — перетаскивать некуда
    page, data, calls = make()
    page._remove(page._rows[2])
    page._remove(page._rows[1])
    calls.clear()
    row = page._rows[0]
    g = grip_press(row)
    move_to(g, mid_global(row) + 200)
    QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, g.rect().center())
    assert not calls

    # текст набран, сразу схватили ручку, таймер сработал посреди перетаскивания, Esc
    page, data, calls = make()
    rows = list(page._rows)
    rows[1]._edit.setPlainText("typed")
    g = grip_press(rows[0])
    move_to(g, mid_global(page._rows[2]) + 5)
    QTest.qWait(M.TYPING_SAVE_MS + 200)
    QTest.keyClick(g, Qt.Key_Escape)
    assert page._rows == rows
    assert order(data) == ["keys", "text", "delay"] and data["macros"]["m1"]["steps"][1]["text"] == "typed"

    # страница скрыта посреди перетаскивания
    page, data, calls = make()
    rows = list(page._rows)
    g = grip_press(rows[0])
    move_to(g, mid_global(page._rows[2]) + 5)
    page.hide()
    app.processEvents()
    assert page._drag_row is None and not page._scroll_timer.isActive()
    assert page._rows == rows and not calls and QWidget.mouseGrabber() is None

    # гнездо и тень во время перетаскивания, посадка с настоящей анимацией
    page, data, calls = make()
    rows = list(page._rows)
    g = grip_press(rows[0])
    holders = [w for w in page._layout_widgets() if w.objectName() == "StepPlaceholder"]
    assert len(holders) == 1 and rows[0].graphicsEffect() is not None
    assert rows[0] not in page._layout_widgets() and rows[0].property("dragging") == "true"
    move_to(g, mid_global(page._rows[2]) + 5)
    assert page._rows == [rows[1], rows[2], rows[0]]
    assert page._steps.indexOf(holders[0]) == 2
    QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, g.rect().center())
    assert order(data) == ["text", "delay", "keys"] and len(calls) == 1
    wait_for(lambda: page._holder is None, 2000)
    assert not [w for w in page._layout_widgets() if w.objectName() == "StepPlaceholder"]
    assert page._holder is None and rows[0].graphicsEffect() is None
    assert page._steps.indexOf(rows[0]) == 2 and page._layout_widgets() == page._rows
    ys = [r.y() for r in page._rows]
    assert ys == sorted(set(ys)), ys
    assert all(page._rows[i].geometry().bottom() < page._rows[i + 1].y() for i in range(2))

    # скрытие посреди «посадки» — всё завершается сразу
    page, data, calls = make()
    rows = list(page._rows)
    g = grip_press(rows[0])
    move_to(g, mid_global(page._rows[2]) + 5)
    QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, g.rect().center())
    assert page._settle_row is rows[0]
    page.hide()
    assert page._holder is None and page._settle_row is None and not page._anims
    assert rows[0].graphicsEffect() is None and page._layout_widgets() == page._rows

    # захват во время анимации возврата (после Esc) не ломает порядок
    page, data, calls = make()
    rows = list(page._rows)
    g = grip_press(rows[0])
    move_to(g, mid_global(page._rows[2]) + 5)
    QTest.keyClick(g, Qt.Key_Escape)
    assert page._rows == rows and page._settle_row is rows[0]
    g2 = grip_press(rows[2])
    assert page._settle_row is None and page._drag_row is rows[2]
    QTest.mouseRelease(g2, Qt.LeftButton, Qt.NoModifier, g2.rect().center())
    wait_for(lambda: page._holder is None, 2000)
    assert page._rows == rows and page._layout_widgets() == rows and not calls
    assert page._holder is None and all(r.graphicsEffect() is None for r in rows)

    # без анимации тоже работает
    saved = M.ANIM_MS
    M.ANIM_MS = 0
    page, data, calls = make()
    rows = list(page._rows)
    g = grip_press(rows[0])
    move_to(g, mid_global(page._rows[2]) + 5)
    QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, g.rect().center())
    assert page._holder is None and page._layout_widgets() == page._rows == [rows[1], rows[2], rows[0]]
    M.ANIM_MS = saved

    # удаление шага посреди перетаскивания
    page, data, calls = make()
    rows = list(page._rows)
    g = grip_press(rows[0])
    move_to(g, mid_global(page._rows[2]) + 5)
    page._remove(rows[1])
    assert page._drag_row is None and page._holder is None and len(page._rows) == 2
    assert order(data) == ["keys", "delay"] and len(calls) == 1      # только само удаление, без промежуточного порядка
    assert len(page._layout_widgets()) == 2 and all(r.graphicsEffect() is None for r in page._rows)

    # смена макроса посреди перетаскивания
    page, data, calls = make()
    data["macros"]["m2"] = {"title": "T2", "steps": [{"type": "delay", "ms": 5}]}
    page.set_config(data, None)
    g = grip_press(page._rows[0])
    move_to(g, mid_global(page._rows[2]) + 5)
    page.select("m2")
    assert page._drag_row is None and page._holder is None and not calls
    assert len(page._rows) == 1 and page._layout_widgets() == page._rows
    assert page._rows[0].graphicsEffect() is None
    assert order(data) == ["keys", "text", "delay"]

    # resize посреди FLIP и посреди перетаскивания
    page, data, calls = make()
    rows = list(page._rows)
    g = grip_press(rows[0])
    move_to(g, mid_global(page._rows[2]) + 5)
    page.resize(700, 700)
    app.processEvents()
    move_to(g, mid_global(page._rows[2]) + 5)
    slot = page._steps.itemAt(page._steps.indexOf(page._holder)).geometry()
    assert rows[0].width() == slot.width() == page._holder.width() and rows[0].x() == slot.x()
    QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, g.rect().center())
    page.resize(1000, 700)
    wait_for(lambda: page._holder is None and not page._anims, 2000)
    ys = [r.y() for r in page._rows]
    assert ys == sorted(set(ys)), ys
    assert all(r.width() == page._steps.geometry().width() for r in page._rows)

    # крайние места: на 1-е и на последнее, одинаковые и разные высоты карточек
    same = [{"type": "delay", "ms": 100}, {"type": "delay", "ms": 200}, {"type": "delay", "ms": 300}]
    mixed = [{"type": "keys", "keys": "a"}, {"type": "text", "text": "b"}, {"type": "delay", "ms": 3}]
    for steps in (same, mixed):
        def ms(d):
            return [x.get("ms") or x.get("text") or x.get("keys") for x in d["macros"]["m1"]["steps"]]
        names = [x.get("ms") or x.get("text") or x.get("keys") for x in steps]
        for src, expected in ((1, [names[1], names[0], names[2]]), (2, [names[2], names[0], names[1]])):
            page, data, calls = make(steps)
            g = grip_press(page._rows[src])
            move_to(g, -5000)
            QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, g.rect().center())
            assert ms(data) == expected, (src, ms(data))
            assert len(calls) == 1
        # первый — вниз до конца и обратно за один захват: вернулся, сохранять нечего
        page, data, calls = make(steps)
        rows = list(page._rows)
        g = grip_press(rows[0])
        move_to(g, 9000)
        assert page._rows[-1] is rows[0]
        move_to(g, -5000)
        assert page._rows[0] is rows[0]
        QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, g.rect().center())
        assert page._rows == rows and not calls
        # последний — вверх до конца и обратно вниз
        page, data, calls = make(steps)
        rows = list(page._rows)
        g = grip_press(rows[2])
        move_to(g, -5000)
        assert page._rows[0] is rows[2]
        move_to(g, 9000)
        assert page._rows[-1] is rows[2]
        QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, g.rect().center())
        assert page._rows == rows and not calls
        # первый — вниз на последнее место, сохраняется один раз
        page, data, calls = make(steps)
        g = grip_press(page._rows[0])
        move_to(g, 9000)
        QTest.mouseRelease(g, Qt.LeftButton, Qt.NoModifier, g.rect().center())
        assert ms(data) == [names[1], names[2], names[0]] and len(calls) == 1

    # ошибка в config.json — редактор выключен, ручка не получает мышь
    page, data, calls = make()
    page.set_config(data, "broken")
    assert not page._editor.isEnabled() and not page._rows[0].grip.isEnabled()

print("OK")
for w in app.topLevelWidgets():
    w.close()
    w.deleteLater()
app.processEvents()
