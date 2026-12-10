"""Самопроверка путей и сборки PyInstaller без самой сборки: py app/test_paths.py
Собранную версию имитируем в подпроцессе (sys.frozen / sys._MEIPASS / LOCALAPPDATA ставятся до импорта paths)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parent
ROOT = APP.parent
sys.path.insert(0, str(APP))

import paths  # noqa: E402
import selfcheck  # noqa: E402

# --- из исходников пути прежние ---
assert not paths.FROZEN
assert paths.CONFIG_PATH == APP / "config.json" and paths.SETTINGS_PATH == APP / "settings.json"
assert paths.LOG_PATH == APP / "streamdeck.log" and paths.BACKUP_DIR == APP / "backups"
assert paths.FIRMWARE_DIR == ROOT / "firmware" and (paths.FIRMWARE_DIR / "streamdeck.uf2").is_file()
with tempfile.TemporaryDirectory() as tmp:      # свежий git clone: app/config.json нет в репозитории — копируется комплектный
    clone = Path(tmp, "config.json")
    with mock.patch.object(paths, "CONFIG_PATH", clone):
        paths.prepare_data_dir()
        assert clone.read_bytes() == paths.DEFAULT_CONFIG.read_bytes()
        clone.write_text("мой конфиг", encoding="utf-8")
        paths.prepare_data_dir()
        assert clone.read_text(encoding="utf-8") == "мой конфиг"
        clone.unlink()
        with mock.patch.object(paths, "DEFAULT_CONFIG", Path(tmp, "нет.json")):
            paths.prepare_data_dir()            # dist/DIYStreamDeck без папки release — не падаем
        assert not clone.exists()

# --- список модулей самопроверки совпадает с app/*.py ---
actual = {p.stem for p in APP.glob("*.py")} - {"main", "selfcheck"} - {p.stem for p in APP.glob("test_*.py")}
assert actual == set(selfcheck.MODULES), actual ^ set(selfcheck.MODULES)

# --- имитация собранной версии ---
CHILD = r"""
import json, os, sys
sys.frozen = True
sys._MEIPASS = sys.argv[1]
sys.path.insert(0, sys.argv[2])
import paths, system
cfg = paths.CONFIG_PATH
out = {"data": str(paths.DATA_DIR), "fw": str(paths.FIRMWARE_DIR), "settings": str(paths.SETTINGS_PATH)}
out["existed"] = cfg.exists()
paths.prepare_data_dir()
out["text"] = cfg.read_text(encoding="utf-8")
out["launch"] = system.launch_command(tray=True)
out["relaunch"] = system.relaunch_without_console([])
os.environ.update(QT_PLUGIN_PATH="x", _PYI_ARCHIVE_FILE="y", PATH=sys.argv[1] + os.pathsep + "C:\\other")
paths.clean_frozen_environment()
out["env"] = [os.environ.get("QT_PLUGIN_PATH"), os.environ.get("_PYI_ARCHIVE_FILE"), os.environ["PATH"]]
print(json.dumps(out))
"""


def run_child(bundle: Path, local: Path) -> dict:
    env = dict(os.environ, LOCALAPPDATA=str(local))
    result = subprocess.run([sys.executable, "-c", CHILD, str(bundle), str(APP)], env=env, capture_output=True,
                            text=True, encoding="utf-8", check=True)
    return json.loads(result.stdout)


with tempfile.TemporaryDirectory() as tmp:
    bundle, local = Path(tmp, "bundle"), Path(tmp, "local")
    (bundle / "release").mkdir(parents=True)
    local.mkdir()
    shutil.copyfile(ROOT / "release" / "config.json", bundle / "release" / "config.json")
    default_text = (bundle / "release" / "config.json").read_text(encoding="utf-8")

    first = run_child(bundle, local)
    data = local / "DIYStreamDeck"
    assert first["data"] == str(data) and first["fw"] == str(bundle / "firmware")
    assert first["settings"] == str(data / "settings.json")
    assert first["existed"] is False and first["text"] == default_text      # первый запуск копирует дефолт
    assert "main.py" not in first["launch"] and first["launch"].endswith(' --tray')
    assert not (data / "config.json.tmp").exists()                           # копирование атомарное, tmp не остался
    assert first["launch"].startswith('"') and first["relaunch"] is False
    assert first["env"][:2] == [None, None] and first["env"][2] == "C:\\other"

    (data / "config.json").write_text("мой конфиг", encoding="utf-8")       # пользователь правил (даже сломал)
    second = run_child(bundle, local)
    assert second["existed"] is True and second["text"] == "мой конфиг"     # второй запуск не трогает

print("test_paths: ok")
