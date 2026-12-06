"""Самопроверка launch / open без запуска программ: py app/test_launcher.py"""

import os
import threading

import i18n
import launcher
from actions import ActionRunner
from config import ConfigError, LaunchAction, OpenAction, parse_config

i18n.set_language("ru")      # тексты ошибок сверяются по-русски


def cfg(action):
    return parse_config({"presets": {"p": {"1": action}}}).buttons[1]


def rejects(action):
    try:
        cfg(action)
    except ConfigError:
        return True
    return False


# --- конфиг ---
assert cfg({"action": "launch", "path": "C:\\a\\b.exe"}) == LaunchAction("C:\\a\\b.exe")
assert cfg({"action": "launch", "path": " x.lnk ", "args": "-a 1", "label": "L"}) == LaunchAction("x.lnk", "-a 1", "L")
assert cfg({"action": "open", "target": "steam://run/1"}) == OpenAction("steam://run/1")
assert cfg({"action": "open", "target": "mailto:a@b.c"}).target == "mailto:a@b.c"
assert cfg({"action": "launch", "path": "Z:\\нет\\такого.exe"})      # существование не проверяется
assert cfg({"action": "launch", "path": ""}) == LaunchAction("")      # пустое — можно сохранить
assert cfg({"action": "open", "target": "  "}) == OpenAction("")
for bad in ({"action": "launch"}, {"action": "launch", "path": 5}, {"action": "launch", "path": "a", "args": 1},
            {"action": "launch", "path": "a", "args": None},
            {"action": "open"}, {"action": "open", "target": 3}):
    assert rejects(bad), bad

# --- расшифровка ошибок и переменные ---
assert launcher.error_text(2, "a.exe") == "Не удалось запустить: a.exe (файл не найден)"
assert "путь не найден" in launcher.error_text(3, "a")
assert "нет доступа" in launcher.error_text(5, "a")
assert "нет программы для открытия" in launcher.error_text(31, "a", "открыть")
assert "код ошибки 7" in launcher.error_text(7, "a")
os.environ["SD_TEST_DIR"] = "C:\\Prog"
assert launcher.expand("%SD_TEST_DIR%\\x.exe") == "C:\\Prog\\x.exe"

# --- поиск окна Проводника (чистая функция) ---
WINS = [(1, "Chrome_WidgetWin_1", "Docs"), (2, "CabinetWClass", "Documents"),
        (3, "CabinetWClass", r"C:\Users\me\Music"), (4, "Notepad", "Pictures"),
        (5, "CabinetWClass", "Локальный диск (C:)"), (6, "CabinetWClass", "C:\\")]
assert launcher.find_folder_window(WINS, r"C:\Users\me\documents") == 2     # по имени, без регистра
assert launcher.find_folder_window(WINS, r"C:\Users\me\Music" + "\\") == 3  # по полному пути
assert launcher.find_folder_window(WINS, r"D:\Pictures") is None            # другой класс (Notepad)
assert launcher.find_folder_window(WINS, r"C:\Users\me\Videos") is None     # другой заголовок
assert launcher.find_folder_window(WINS, "C:\\") == 6                       # корень диска
assert launcher.find_folder_window([], r"C:\x") is None
TABS = [(7, "CabinetWClass", "Downloads 2"), (8, "CabinetWClass", "Downloads и ещё 2 вкладки — Проводник")]
assert launcher.find_folder_window(TABS, r"C:\Users\me\Downloads") == 8   # вкладки, «Downloads 2» не путаем
assert launcher.find_folder_window(TABS + [(9, "CabinetWClass", "Downloads")], r"C:\Users\me\Downloads") == 9  # точное — первым
assert launcher.find_folder_window([(10, "CabinetWClass", "Downloads and 1 more tab - File Explorer")],
                                   r"C:\Users\me\Downloads") == 10
# Windows 11, одна вкладка: имя программы в конце заголовка (реальный заголовок у владельца)
EXPL = [(11, "CabinetWClass", "app - copy - File Explorer"), (12, "CabinetWClass", "app - File Explorer"),
        (13, "CabinetWClass", "Загрузки — Проводник")]
assert launcher.find_folder_window(EXPL, r"C:\x\app") == 12                 # «app - copy» — другая папка
assert launcher.find_folder_window(EXPL, r"C:\x\app - copy") == 11
assert launcher.find_folder_window(EXPL, r"C:\Users\me\Загрузки") == 13
assert launcher.find_folder_window([(14, "CabinetWClass", "Foo - File Explorer")], r"C:\x\app") is None

# --- вызов ShellExecute (заглушка; ввод и окна не трогаем) ---
launcher.allow_foreground = lambda: None
raised = []
launcher.raise_folder_window = raised.append
calls = []
code = [0]            # 0 — успех, иначе код ошибки Windows
launcher.shell_execute = lambda verb, f, params, d: (calls.append((verb, f, params, d)), code[0])[1]

assert launcher.launch("%SD_TEST_DIR%\\x.exe", "-v") is None
assert calls[-1][:3] == ("open", "C:\\Prog\\x.exe", "-v")
assert launcher.launch(__file__) is None
assert calls[-1][2] is None and calls[-1][3] == os.path.dirname(__file__)
assert launcher.open_target("https://example.com") is None
assert calls[-1] == ("open", "https://example.com", None, None)
assert launcher.launch(r'"C:\Program Files\X\x.exe"') is None          # путь в кавычках
assert calls[-1][1] == r"C:\Program Files\X\x.exe"
assert launcher.open_target(r' "C:\My Docs" ') is None and calls[-1][1] == r"C:\My Docs"
assert not raised
folder = os.path.dirname(__file__)
windows = []
launcher.list_windows = lambda: windows
rose = []
launcher._raise = rose.append

# URL: только "open", окна не ищем
calls.clear()
launcher.list_windows = lambda: (_ for _ in ()).throw(AssertionError("окна не нужны"))
assert launcher.open_target("steam://x") is None and [c[0] for c in calls] == ["open"] and not rose
launcher.list_windows = lambda: windows

# папка — активная вкладка: ShellExecute не вызывается, окно выводится вперёд
windows[:] = [(77, "CabinetWClass", os.path.basename(folder) + " и ещё 2 вкладки — Проводник")]
calls.clear(); raised.clear()
assert launcher.open_target(folder) is None
assert not calls and rose == [77] and not raised

# папки нет среди окон: первым глагол "opennewwindow", затем ожидание окна
windows[:] = [(5, "CabinetWClass", "Другая")]
calls.clear(); rose.clear()
assert launcher.open_target(folder) is None
assert [c[0] for c in calls] == ["opennewwindow"] and calls[0][1] == folder and raised == [folder] and not rose

# "opennewwindow" вернул ошибку: повтор с "open"
results = iter([1155, 0])
launcher.shell_execute = lambda verb, f, params, d: (calls.append((verb, f, params, d)), next(results))[1]
calls.clear(); raised.clear()
assert launcher.open_target(folder) is None
assert [c[0] for c in calls] == ["opennewwindow", "open"] and raised == [folder]
results = iter([5, 5])
calls.clear()
assert "нет доступа" in launcher.open_target(folder) and len(calls) == 2
launcher.shell_execute = lambda verb, f, params, d: (calls.append((verb, f, params, d)), code[0])[1]
code[0] = 0
code[0] = 2
assert launcher.launch("q.exe") == "Не удалось запустить: q.exe (файл не найден)"
assert launcher.open_target("http://x").startswith("Не удалось открыть: http://x")

# --- ActionRunner: нажатие запускает в потоке, ошибка уходит в notify, отпускание ничего не делает ---
class Store:
    error = None
    def __init__(self, action):
        self._c = parse_config({"presets": {"p": {"1": action}}})
    def get(self):
        return self._c

notes = []
done = threading.Event()
def notify(title, text):
    notes.append((title, text))
    done.set()

runner = ActionRunner(Store({"action": "launch", "path": "q.exe"}), None, None, None, notify=notify)
calls.clear()
runner.handle(1, False)
assert not calls
runner.handle(1, True)
assert done.wait(2)
assert notes[0][1] == "Не удалось запустить: q.exe (файл не найден)", notes

code[0] = 0
notes.clear(); done.clear()
runner = ActionRunner(Store({"action": "open", "target": "steam://x"}), None, None, None, notify=notify)
runner.handle(1, True)
import time; time.sleep(0.3)
assert not notes and calls[-1][1] == "steam://x"

# пустое значение: ShellExecute не вызывается, уходит уведомление
for action, text in (({"action": "launch", "path": " "}, "Не указан путь к программе"),
                     ({"action": "open", "target": ""}, "Не указана ссылка или папка")):
    notes.clear(); done.clear(); calls.clear()
    ActionRunner(Store(action), None, None, None, notify=notify).handle(1, True)
    assert done.wait(2)
    assert notes == [("Кнопка не сработала", text)] and not calls, (notes, calls)

print("OK")
