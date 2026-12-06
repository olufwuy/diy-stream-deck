"""Самопроверка startup_check, уведомлений об ошибках и media без winrt. Без платы, без MessageBox.

  py app/test_startup.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import i18n  # noqa: E402
import startup_check as sc  # noqa: E402

i18n.set_language("ru")      # тексты сверяются по-русски

real_can_import = sc._can_import


def fake(missing):
    sc._can_import = lambda name: name not in missing


# --- check ---
fake(set())
assert sc.check((3, 12, 0)) == []
fake({"PySide6.QtWidgets"})
assert sc.check((3, 12, 0)) == ["PySide6 — окно программы"]
fake({"serial"})
assert sc.check((3, 12, 0)) == ["pyserial — связь с платой"]
fake({"PySide6.QtWidgets", "serial"})
assert len(sc.check((3, 12, 0))) == 2
fake(set())
old = sc.check((3, 9, 7))
assert len(old) == 1 and "3.10" in old[0] and "3.9.7" in old[0]
sc._can_import = real_can_import
assert sc._can_import("sys") and not sc._can_import("no_such_module_xyz")

# --- message ---
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    text = sc.message(["PySide6 — окно программы"], root=root, prefix=sys.prefix)
    assert "PySide6" in text and "setup.bat" in text
    assert "не тем Python" not in text                 # .venv нет — подсказки нет
    (root / ".venv").mkdir()
    text = sc.message(["pyserial — связь с платой"], root=root, prefix=str(root / "other"))
    assert "pyserial" in text and "не тем Python" in text
    text = sc.message(["pyserial — связь с платой"], root=root, prefix=str(root / ".venv"))
    assert "не тем Python" not in text                 # запущено из .venv

# --- RateLimiter ---
now = [100.0]
limit = sc.RateLimiter(30, clock=lambda: now[0])
assert limit.allow()
now[0] = 129.0
assert not limit.allow()
now[0] = 130.0
assert limit.allow()

# --- ensure_or_exit: окно подменено ---
shown = []
sc.show_error = lambda title, text: shown.append((title, text))
sc._append_log = lambda text: None
fake({"serial"})
try:
    sc.ensure_or_exit()
    raise AssertionError("должен был выйти")
except SystemExit as exc:
    assert exc.code == 1
assert len(shown) == 1 and "setup.bat" in shown[0][1]
fake(set())
sc.ensure_or_exit()                                     # проблем нет — не выходит
sc._can_import = real_can_import

# --- media без winrt ---
import media  # noqa: E402

media.HAVE_WINRT = False
notes = []
mc = media.MediaController()
mc.on_notify = lambda title, message: notes.append((title, message))
now2 = [0.0]
mc._notify_limit = sc.RateLimiter(media.NOTIFY_INTERVAL, clock=lambda: now2[0])
mc.command("Spotify", "play_pause")
mc.command("Spotify", "next")
assert len(notes) == 1 and "winrt" in notes[0][1] and "setup.bat" in notes[0][1]
now2[0] = 61.0
mc.command("Spotify", "next")
assert len(notes) == 2
got = []
mc.request_sessions(got.append)
assert got == [None]

# --- уведомление об ошибке в main (не чаще раза в 30 с) ---
import main  # noqa: E402

sent = []
main._error_notify[0] = lambda title, message: sent.append(message)
now3 = [0.0]
main._error_limit = sc.RateLimiter(main.ERROR_NOTIFY_INTERVAL, clock=lambda: now3[0])
main.report_error(ValueError, ValueError("плохо"))
main.report_error(KeyError, KeyError("x"))
assert len(sent) == 1
assert "ValueError: плохо" in sent[0] and "streamdeck.log" in sent[0]
now3[0] = 31.0
main.report_error(KeyError, KeyError("x"))
assert len(sent) == 2

print("OK")
