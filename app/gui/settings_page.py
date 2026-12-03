"""Раздел «Настройки»: общие переключатели, запуск без терминала, конфигурация (папка, экспорт, импорт).

Макет — docs/design/source/6 · Настройки.pdf, разметка — Settings.dc.html.
Горячие клавиши (6b) регистрируются здесь же — через gui/hotkeys.GlobalHotkeys; если сочетание занято
другой программой, это видно прямо в строке.
"""

import logging
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

import presets
import system
from config import ConfigError, ConfigStore, dump_config, parse_config, read_json
from settings import Settings
from gui import APP_VERSION, icons
from gui.hotkeys import OPEN_TEXT, PRESETS_TEXT, GlobalHotkeys
from gui.tray_icon import open_in_editor
from gui.widgets import ComboBox, Switch

log = logging.getLogger("gui")

CONTENT_MAX_WIDTH = 760
BACKUP_DIR = Path(__file__).resolve().parent.parent / "backups"
ICON_PATH = Path(__file__).resolve().parent / "assets" / "streamdeck.ico"


def _label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


def _button(text: str, name: str = "DialogButton") -> QPushButton:
    button = QPushButton(text)
    button.setObjectName(name)
    button.setCursor(Qt.PointingHandCursor)
    return button


def backup_config(config_path: Path) -> Optional[Path]:
    """Копия текущего config.json (даже сломанного) в app/backups/ перед импортом."""
    if not config_path.exists():
        return None
    BACKUP_DIR.mkdir(exist_ok=True)
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    target = BACKUP_DIR / f"config-{stamp}.json"
    n = 2
    while target.exists():                      # два импорта в одну секунду — не затирать копию
        target = BACKUP_DIR / f"config-{stamp}-{n}.json"
        n += 1
    shutil.copy2(config_path, target)
    return target


def ensure_icon() -> Optional[Path]:
    """Иконка .ico для ярлыка — рисуется из логотипа один раз."""
    if ICON_PATH.exists():
        return ICON_PATH
    pixmap = icons.logo_icon().pixmap(256, 256)
    return ICON_PATH if pixmap.save(str(ICON_PATH), "ICO") else None


class SettingRow(QWidget):
    """Строка: название и пояснение слева, управление справа, разделитель снизу."""

    def __init__(self, name: str, desc: str, control: Optional[QWidget] = None, badge: str = ""):
        super().__init__()
        self.setObjectName("SettingRow")
        self.setAttribute(Qt.WA_StyledBackground)
        text = QVBoxLayout()
        text.setSpacing(3)
        text.addWidget(_label(name, "SettingName"))
        self.desc = _label(desc, "SettingDesc", wrap=True)
        text.addWidget(self.desc)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 10, 0, 10)
        row.setSpacing(16)
        row.addLayout(text, 1)
        if badge:
            row.addWidget(_label(badge, "PickerSoon"), 0, Qt.AlignVCenter)
        if control is not None:
            row.addWidget(control, 0, Qt.AlignVCenter)


class SettingsPage(QWidget):
    close_to_tray_changed = Signal(bool)
    notifications_changed = Signal(bool)
    preset_hotkeys_changed = Signal(bool)
    flash_progress = Signal(str)             # приходят из потока прошивки
    flash_finished = Signal(bool, str)

    def __init__(self, settings: Settings, store: ConfigStore, config_path: Path, log_path: Path,
                 hotkeys: Optional[GlobalHotkeys] = None,
                 flash: Optional[Callable[[Callable, Callable], None]] = None):
        """flash(progress, done) — собрать и загрузить прошивку в фоне (firmware.start)."""
        super().__init__()
        self._settings = settings
        self._hotkeys = hotkeys
        self._store = store
        self._config_path = config_path
        self._log_path = log_path

        header = QWidget()
        header.setObjectName("PageHeader")
        header.setAttribute(Qt.WA_StyledBackground)
        header.setFixedHeight(77)
        head = QHBoxLayout(header)
        head.setContentsMargins(28, 18, 28, 18)
        head.addWidget(_label("Настройки", "PageTitle"))
        head.addStretch()

        # --- общие ---
        self._autostart = Switch(system.autostart_enabled())
        self._autostart.toggled.connect(self._on_autostart)
        close_to_tray = Switch(settings.get("close_to_tray"))
        close_to_tray.toggled.connect(lambda on: self._save("close_to_tray", on, self.close_to_tray_changed))
        notifications = Switch(settings.get("notifications"))
        notifications.toggled.connect(lambda on: self._save("notifications", on, self.notifications_changed))
        confirm = Switch(settings.get("confirm_stream"))
        confirm.toggled.connect(lambda on: self._settings.set("confirm_stream", on))
        language = ComboBox()
        language.addItem("Русский")
        language.setEnabled(False)
        language.setMinimumWidth(130)

        general = self._section("Общие", [
            SettingRow("Запускать вместе с Windows", "Программа стартует свёрнутой в трей", self._autostart),
            SettingRow("Закрывать в трей",
                       "Крестик окна не выключает программу — кнопки продолжают работать", close_to_tray),
            SettingRow("Уведомления", "Смена пресета, ошибки в config.json", notifications),
            SettingRow("Подтверждать опасные действия",
                       "Старт и стоп стрима — двойным нажатием кнопки", confirm),
            SettingRow("Язык", "Интерфейс программы", language),
        ])

        # --- запуск ---
        shortcut = _button("Создать ярлык")
        shortcut.clicked.connect(self._create_shortcut)
        self._launch_status = _label(name="Note", wrap=True)
        self._launch_status.hide()
        launch = self._section("Запуск", [
            SettingRow("Ярлык на рабочем столе",
                       "Запускает программу без окна терминала. Ещё так же работает двойной клик "
                       "по app/streamdeck.pyw", shortcut),
        ])
        launch.layout().addWidget(self._launch_status)

        # --- горячие клавиши ---
        self._hk_open = Switch(settings.get("hotkey_open"))
        self._hk_open.toggled.connect(lambda on: self._on_hotkey("hotkey_open", on))
        self._hk_presets = Switch(settings.get("hotkey_presets"))
        self._hk_presets.toggled.connect(lambda on: self._on_hotkey("hotkey_presets", on))
        self._hk_open_row = SettingRow("Открыть окно настройки", OPEN_TEXT, self._hk_open)
        self._hk_presets_row = SettingRow("Пресет 1 / 2 / 3…", f"{PRESETS_TEXT} — по порядку карточек в «Пресетах»",
                                          self._hk_presets)
        hotkeys = self._section("Горячие клавиши программы", [self._hk_open_row, self._hk_presets_row])
        if self._hotkeys is None:
            for switch in (self._hk_open, self._hk_presets):
                switch.setEnabled(False)

        # --- конфигурация ---
        card = QFrame()
        card.setObjectName("WayCard")
        text = QVBoxLayout()
        text.setSpacing(3)
        text.addWidget(_label("Все кнопки и пресеты — в одном JSON", "SettingName"))
        short = "…\\" + "\\".join(config_path.parts[-3:]) if len(config_path.parts) > 3 else str(config_path)
        path_label = _label(short, "SettingPath")   # полный путь — в подсказке
        path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        path_label.setToolTip(str(config_path))
        text.addWidget(path_label)
        open_folder = _button("Открыть папку")
        open_folder.clicked.connect(self._open_folder)
        export = _button("Экспорт")
        export.clicked.connect(self._export)
        import_ = _button("Импорт")
        import_.clicked.connect(self._import)
        card_row = QHBoxLayout(card)
        card_row.setContentsMargins(16, 14, 16, 14)
        card_row.setSpacing(12)
        card_row.addLayout(text, 1)
        for b in (open_folder, export, import_):
            card_row.addWidget(b)
        self._config_status = _label(name="Note", wrap=True)
        self._config_status.hide()
        config_section = self._section("Конфигурация", [card])
        config_section.layout().addWidget(self._config_status)

        # --- прошивка ---
        self._flash = flash
        self.flash_button = _button("Прошить контроллер")
        self.flash_button.setEnabled(flash is not None)
        self.flash_button.clicked.connect(self._confirm_flash)
        self.flash_status = _label(name="Note", wrap=True)
        self.flash_status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.flash_status.hide()
        firmware_section = self._section("Прошивка", [
            SettingRow("Прошивка контроллера",
                       "Собирает firmware/streamdeck/streamdeck.ino и загружает в Pico. "
                       "Нужен Arduino IDE с ядром arduino-pico.", self.flash_button),
        ])
        firmware_section.layout().addWidget(self.flash_status)
        self.flash_progress.connect(self._show_flash)
        self.flash_finished.connect(self._on_flashed)

        # --- о программе ---
        about = QHBoxLayout()
        about.addWidget(_label(f"Стримдек · версия программы {APP_VERSION}", "Caption"))
        about.addStretch()
        log_link = _button("Журнал событий", "LinkButton")
        log_link.clicked.connect(lambda: open_in_editor(self._log_path))
        config_link = _button("Открыть config.json", "LinkButton")
        config_link.clicked.connect(lambda: open_in_editor(self._config_path))
        about.addWidget(log_link)
        about.addWidget(config_link)

        content = QWidget()
        content.setObjectName("PresetsList")
        column = QVBoxLayout()
        column.setSpacing(22)
        for widget in (general, launch, hotkeys, config_section, firmware_section):
            column.addWidget(widget)
        column.addLayout(about)
        column.addStretch()
        holder = QWidget()
        holder.setMaximumWidth(CONTENT_MAX_WIDTH)
        holder.setLayout(column)
        outer = QHBoxLayout(content)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.addWidget(holder, 1)
        outer.addStretch(0)
        scroll = QScrollArea()
        scroll.setObjectName("PresetsScroll")
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addWidget(scroll, 1)

        self.apply_hotkeys()

    def _confirm_flash(self) -> None:
        box = QMessageBox(QMessageBox.Question, "Прошить контроллер",
                          "Заменить прошивку в контроллере на текущий streamdeck.ino? "
                          "Во время загрузки кнопки не работают, не отключайте плату.",
                          QMessageBox.Yes | QMessageBox.Cancel, self)
        box.button(QMessageBox.Yes).setText("Прошить")
        box.button(QMessageBox.Cancel).setText("Отмена")
        box.setDefaultButton(QMessageBox.Cancel)
        if box.exec() == QMessageBox.Yes:
            self.start_flash()

    def start_flash(self) -> None:
        self.flash_button.setEnabled(False)
        self._flash(self.flash_progress.emit, self.flash_finished.emit)

    def _show_flash(self, text: str) -> None:
        self.flash_status.setText(text)
        self.flash_status.show()

    def _on_flashed(self, ok: bool, text: str) -> None:
        self.flash_button.setEnabled(True)
        self._show_flash(("✓ " if ok else "✕ Не получилось (подробности — в журнале событий):\n") + text)

    @staticmethod
    def _section(title: str, rows: list[QWidget]) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(_label(title, "SectionTitle"))
        for row in rows:
            layout.addWidget(row)
        return box

    # --- общие ---

    def _save(self, key: str, value: bool, signal) -> None:
        self._settings.set(key, value)
        signal.emit(value)

    def _on_autostart(self, enabled: bool) -> None:
        try:
            system.set_autostart(enabled)
        except OSError as exc:
            log.error("Автозапуск: %s", exc)
            QMessageBox.warning(self, "Автозапуск", f"Не удалось изменить автозапуск: {exc}")
            self._autostart.blockSignals(True)
            self._autostart.setChecked(system.autostart_enabled())
            self._autostart.blockSignals(False)

    # --- горячие клавиши ---

    def apply_hotkeys(self) -> None:
        """Зарегистрировать клавиши по настройкам и показать, если что-то занято."""
        if self._hotkeys is None:
            return
        self._show_hotkey(self._hk_open_row, OPEN_TEXT, self._hotkeys.set_open(self._settings.get("hotkey_open")))
        self._show_hotkey(self._hk_presets_row, f"{PRESETS_TEXT} — по порядку карточек в «Пресетах»",
                          self._hotkeys.set_presets(self._settings.get("hotkey_presets")))

    def _on_hotkey(self, key: str, on: bool) -> None:
        self._settings.set(key, on)
        self.apply_hotkeys()
        if key == "hotkey_presets":
            self.preset_hotkeys_changed.emit(on)

    @staticmethod
    def _show_hotkey(row: SettingRow, text: str, error: Optional[str]) -> None:
        row.desc.setText(f"{text} — {error}" if error else text)
        row.desc.setProperty("error", bool(error))
        row.desc.style().unpolish(row.desc)
        row.desc.style().polish(row.desc)

    # --- запуск ---

    def _create_shortcut(self) -> None:
        try:
            path = system.create_desktop_shortcut(ensure_icon())
        except (OSError, subprocess.SubprocessError) as exc:
            log.error("Ярлык: %s", exc)
            self._show(self._launch_status, f"Не получилось: {exc}")
            return
        self._show(self._launch_status, f"Ярлык создан: {path}")

    # --- конфигурация ---

    def _open_folder(self) -> None:
        subprocess.Popen(["explorer", f"/select,{self._config_path}"])

    def _export(self) -> None:
        default = Path.home() / "Documents" / f"streamdeck-config-{datetime.now():%Y-%m-%d}.json"
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт кнопок и пресетов", str(default), "JSON (*.json)")
        if not path:
            return
        try:
            Path(path).write_text(dump_config(self._store.raw()), encoding="utf-8")
        except OSError as exc:
            self._show(self._config_status, f"Не удалось сохранить: {exc}")
            return
        self._show(self._config_status, f"Сохранено: {path}")

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Импорт кнопок и пресетов", str(Path.home() / "Documents"),
                                              "JSON (*.json)")
        if not path:
            return
        try:
            data = read_json(Path(path))
            parse_config(data)                       # проверяем до того, как что-то менять
        except ConfigError as exc:
            QMessageBox.warning(self, "Импорт", f"Файл не подходит: {exc}")
            return
        count = len(presets.ids(data))
        box = QMessageBox(QMessageBox.Question, "Импорт",
                          f"Заменить все кнопки и пресеты содержимым «{Path(path).name}»?\n\n"
                          f"В файле пресетов: {count}. Текущий config.json сохранится в app/backups/.",
                          QMessageBox.Yes | QMessageBox.Cancel, self)
        box.button(QMessageBox.Yes).setText("Заменить")
        box.button(QMessageBox.Cancel).setText("Отмена")
        box.setDefaultButton(QMessageBox.Cancel)
        if box.exec() != QMessageBox.Yes:
            return
        try:
            backup = backup_config(self._config_path)
            self._store.save(data, overwrite_broken=True)
        except (ConfigError, OSError) as exc:
            self._show(self._config_status, f"Не удалось импортировать: {exc}")
            return
        log.info("Импорт конфига из %s (копия прежнего: %s)", path, backup)
        self._show(self._config_status, f"Импортировано из {Path(path).name}."
                   + (f" Прежний config.json — {backup.name} в app/backups/" if backup else ""))

    @staticmethod
    def _show(label: QLabel, text: str) -> None:
        label.setText(text)
        label.show()
