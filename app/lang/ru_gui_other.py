"""Русские переводы интерфейса: окно, трей, разделы «Пресеты», «Макросы», «Интеграции», «Устройство», «Настройки»,
горячие клавиши. (Разделы «Кнопки» и окно выбора действия — в ru_gui_buttons.py.)"""

RU = {
    # window.py: боковое меню
    "Collapse menu": "Свернуть меню",
    "Expand menu": "Развернуть меню",
    # window.py: разделы
    "Integrations": "Интеграции",
    "Settings": "Настройки",
    "Device preview 2×4, button selection and the settings panel: label, action, backlight color.":
        "Превью устройства 2×4, выбор кнопки и панель настройки: подпись, действие, цвет подсветки.",
    "Preset cards: create, rename, delete, activate. Switching from the tray.":
        "Карточки пресетов: создать, переименовать, удалить, включить. Переключение из трея.",
    "Step chains: keys, text, pauses, for the Macro action.":
        "Цепочки шагов: клавиши, текст, паузы — для действия «Макрос».",
    "OBS, Windows media sessions, app audio, Discord, DonationAlerts.":
        "OBS, медиасессии Windows, звук приложений, Discord, DonationAlerts.",
    "Board and COM port, reconnect, button test with an event log.":
        "Плата и COM-порт, переподключение, тест кнопок с журналом событий.",
    "Autostart, close to tray, notifications, config.json path, export and import.":
        "Автозапуск, закрывать в трей, уведомления, путь к config.json, экспорт и импорт.",
    "The {title} section is empty for now": "Раздел «{title}» пока пустой",
    "stage {stage}": "этап {stage}",
    "No connection": "Нет связи",
    "Looking for Pico…": "Ищу Pico…",
    "Connected": "Подключено",
    "Error in config.json": "Ошибка в config.json",

    # tray_icon.py
    "No connection, looking for Pico…": "Нет связи — ищу Pico…",
    "Error in config.json · {port}": "Ошибка в config.json · {port}",
    "Connected · {port}": "Подключено · {port}",
    "Error in config.json, open it": "Ошибка в config.json — открыть",
    "Open settings": "Открыть настройку",
    "Reconnect device": "Переподключить устройство",
    "Open config.json": "Открыть config.json",
    "Open log": "Открыть лог",
    "Quit": "Выход",

    # hotkeys.py
    "in use by another program: {keys}": "заняты другой программой: {keys}",
    "in use by another program": "занято другой программой",
    "failed (Windows error {error})": "не удалось (ошибка Windows {error})",

    # main.py
    "Could not restart. Please start the app again manually.":
        "Не удалось перезапустить. Запустите программу ещё раз вручную.",

    # integrations_page.py
    "WebSocket server password": "Пароль сервера WebSocket",
    "Test connection": "Проверить связь",
    "Checking…": "Проверяю…",
    "In OBS: Tools → WebSocket Server Settings → enable the server. "
    "The port and password are there too (Show Connect Info).":
        "В OBS: «Сервис» → «Настройки сервера WebSocket» → включить сервер. "
        "Порт и пароль — там же, «Показать сведения о подключении».",
    "Address": "Адрес",
    "Port": "Порт",
    "Password": "Пароль",

    # device_page.py
    "USB device": "USB-устройство",
    "Auto: Pico over USB": "Авто — Pico по USB",
    "{port} · not found": "{port} · не найден",
    "Reconnect": "Переподключить",
    "Close the port and connect to the Pico again": "Закрыть порт и подключиться к Pico заново",
    "Connection": "Подключение",
    "Board": "Плата",
    "COM port": "COM-порт",
    "Interfaces": "Интерфейсы",
    "COM: button events": "COM — события кнопок",
    "Reconnection": "Переподключение",
    "automatic, every 2 s": "автоматически, каждые 2 с",
    "Actions are paused": "Действия не выполняются",
    "Actions are running": "Действия выполняются",
    "Button test": "Тест кнопок",
    "Press a button on the device, the event will appear here":
        "Нажмите кнопку на устройстве — событие появится здесь",
    "Don't run actions while this section is open": "Не выполнять действия, пока открыт этот раздел",
    "If you minimize the window or switch sections, the buttons work as usual again":
        "Свернули окно или ушли в другой раздел — кнопки снова работают как обычно",
    "Clear log": "Очистить журнал",
    "Backlight": "Подсветка",
    "later": "позже",
    "Press indicator": "Индикатор нажатия",
    "The LED on the board lights up while a button is held. Saved in the device memory.":
        "Светодиод на плате горит, пока зажата кнопка. Хранится в памяти устройства.",
    "Addressable WS2812B LEDs under the buttons will come in the final version: "
    "brightness, off when asleep, blink on preset change.":
        "В финальной версии — адресные WS2812B под кнопками: яркость, гасить во сне, мигать при смене пресета.",
    "Device memory": "Память устройства",
    "Work without the app": "Работают без программы",
    "{n} button(s) in KEY mode": "кнопок в режиме KEY: {n}",
    "no buttons in KEY mode": "нет кнопок в режиме KEY",
    "Free pins (encoders)": "Свободные пины (энкодеры)",
    "Firmware": "Прошивка",
    "Button pins": "Пины кнопок",
    "Show": "Показать",
    "Hide": "Скрыть",
    "Button {number}": "Кнопка {number}",
    "Reset to default": "По умолчанию (GP2–GP9)",
    "The same pin is chosen for several buttons: {pins}": "Один пин выбран для нескольких кнопок: {pins}",
    "Pins are applied right after saving. Needs firmware that supports pins: "
    "if yours is older, flash it below. Tip: the easiest way to find a pin "
    "is the button test on the left.":
        "Пины применяются сразу после сохранения. Нужна прошивка с поддержкой пинов: если у вас старая, "
        "прошейте её ниже. Подсказка: проще всего найти пин в «Тесте кнопок» слева.",
    "connected · {port}": "подключено · {port}",
    "connection lost": "связь потеряна",
    "button {number}  pressed": "кнопка {number}  нажата",
    "button {number}  released": "кнопка {number}  отпущена",
    " · {ms} ms": " · {ms} мс",
    "Port busy": "Порт занят",
    "found": "найдена",
    "not found": "не найдена",
    "{port} is open in another program. Close the Arduino IDE serial monitor or a second "
    "instance of the app. It will connect by itself once the port is free.":
        "{port} открыт другой программой — закройте монитор порта Arduino IDE или второй экземпляр программы. "
        "Подключусь сам, как только порт освободится.",
    "Waiting for {port}…": "Жду {port}…",
    "Port {port} is selected but not present now. Connect the device or "
    "switch back to Auto, then the Pico will be found by itself over USB.":
        "Выбран порт {port}, сейчас его нет. Подключите устройство или верните «Авто» — "
        "тогда Pico найдётся сама по USB.",
    "Looking for the board over USB (VID 2E8A or 239A:CAFE) every 2 s. Check the cable: "
    "it must carry data, not just power.":
        "Ищу плату по USB (VID 2E8A или 239A:CAFE) каждые 2 с. Проверьте кабель: "
        "он должен передавать данные, а не только питание.",
    "port: {port}": "порт: {port}",
    "auto": "авто",
    "reconnecting…": "переподключаюсь…",

    # presets_page.py, preset_ops.py
    "Preset actions": "Действия с пресетом",
    "Name and color…": "Название и цвет…",
    "Duplicate": "Дублировать",
    "Move left": "Левее",
    "Move right": "Правее",
    "Delete…": "Удалить…",
    "Active": "Активен",
    "Activate": "Включить",
    "{count} of {total} buttons": "{count} из {total} кнопок",
    "Edit": "Изменить",
    "Open the buttons of this preset (the device does not switch)":
        "Открыть кнопки этого пресета (устройство не переключается)",
    "New preset": "Новый пресет",
    "empty or a copy of the current one": "пустой или копия текущего",
    "Card order is the order of switching with \"Next preset\". Change it in the ⋯ menu on a card.":
        "Порядок карточек — порядок переключения «Следующий пресет». Менять — в меню ⋯ на карточке.",
    "How to switch": "Как переключать",
    "Several ways can be enabled at once": "Можно будет включить несколько способов сразу",
    "From the app and tray": "Из программы и трея",
    "Always available: the tabs in Buttons, Activate here and the tray menu":
        "Всегда доступно: вкладки на экране «Кнопки», «Включить» здесь и меню в трее",
    "With a device button": "Кнопкой на устройстве",
    "With a hotkey on the PC": "Горячей клавишей на ПК",
    "By active program": "По активной программе",
    "The preset activates itself when the right program is open":
        "Пресет включается сам, когда открыта нужная программа",
    "Ctrl+Alt+1, 2, 3… in card order.": "Ctrl+Alt+1, 2, 3… — по порядку карточек.",
    "Always on": "Всегда включено",
    "No button has a preset action yet - assign one on the Buttons page":
        "Ни одной кнопке не назначено действие «Пресет» — назначьте на экране «Кнопки»",
    "config.json has an error. Fix the file and presets can be edited again.":
        "В config.json ошибка — исправьте файл, и пресеты снова можно будет менять.",
    "\"{name}\", button {number}": "«{name}» — кнопка {number}",
    " and {count} more": " и ещё {count}",
    "Assigned: {where}{more}": "Назначено: {where}{more}",
    "Give a button the \"Next preset\" or \"Switch to preset\" action (System section)":
        "Назначьте кнопке действие «Следующий пресет» или «Переключить на пресет» (раздел «Система»)",
    "For example, Stream": "Например, Стрим",
    "Enter a name": "Введите название",
    "Name": "Название",
    "Color": "Цвет",
    "Empty preset": "Пустой",
    "Could not restart DIY Stream Deck: the previous copy is still running. Start it again from the shortcut.":
        "Не удалось перезапустить DIY Stream Deck: предыдущая копия ещё работает. Запустите программу снова с ярлыка.",
    "Copy of \"{name}\"": "Копия «{name}»",
    "Start from": "Начать с",
    "{name} (copy)": "{name} (копия)",
    "Create": "Создать",
    "Preset \"{name}\"": "Пресет «{name}»",
    "Save": "Сохранить",
    "Delete preset \"{name}\"?": "Удалить пресет «{name}»?",
    "The settings of its buttons ({count}) will be deleted with it.":
        "Вместе с ним удалятся настройки его кнопок ({count}).",
    "\"Switch to {name}\" buttons in other presets will be cleared ({count}).":
        "Кнопки «переключить на «{name}»» в других пресетах будут очищены ({count}).",
    "Delete preset": "Удалить пресет",
    "Delete": "Удалить",
    "Could not save: {error}": "Не удалось сохранить: {error}",

    # macros_page.py
    "Drag to reorder (Alt+↑/↓)": "Перетащите, чтобы изменить порядок (Alt+↑/↓)",
    "Delete step": "Удалить шаг",
    "Press…": "Нажмите…",
    "The text to be typed": "Текст, который будет напечатан",
    " ms": " мс",
    "Enter text": "Введите текст",
    "New macro": "Новый макрос",
    "Macro name": "Название макроса",
    "Test": "Проверить",
    "Run the macro in 3 seconds, so you have time to switch to the right window":
        "Выполнить макрос через 3 секунды — успейте переключиться в нужное окно",
    "Delete macro": "Удалить макрос",
    "Steps run in order": "Шаги — выполняются по порядку",
    "No macros yet": "Макросов пока нет",
    "A macro is a chain of steps: press keys, type text, wait. "
    "You can assign it to a button with the \"Macro\" action.":
        "Макрос — цепочка шагов: нажать клавиши, напечатать текст, подождать. "
        "Его можно назначить кнопке действием «Макрос».",
    "Create macro": "Создать макрос",
    "config.json has an error. Fix the file and macros can be edited again.":
        "В config.json ошибка — исправьте файл, и макросы снова можно будет менять.",
    "button {number} in \"{preset}\"": "кнопка {number} в «{preset}»",
    "Triggered by: {where}": "Запускается: {where}",
    "Not assigned to a button yet. Give a button the \"Macro\" action.":
        "Пока не назначен кнопке — выберите кнопке действие «Макрос».",
    "step": "шаг",
    "steps": "шагов",
    "steps (2-4)": "шага",    # только русский: форма для 2–4
    "button": "кнопка",
    "buttons": "кнопок",
    "buttons (2-4)": "кнопки",
    "not assigned": "не назначен",
    "Not saved: {error}": "Не сохранено: {error}",
    "Delete macro \"{name}\"?": "Удалить макрос «{name}»?",
    "Buttons that run it will become empty ({count}).": "Кнопки, которые его запускают, станут пустыми ({count}).",
    "Fix the step with an error first.": "Сначала исправьте шаг с ошибкой.",
    "Running…": "Выполняю…",
    "In {seconds}… switch to the window where the macro should run.":
        "Через {seconds}… переключитесь в окно, где макрос должен сработать.",

    # settings_page.py
    "General": "Общие",
    "Start with Windows": "Запускать вместе с Windows",
    "The app starts minimized to the tray": "Программа стартует свёрнутой в трей",
    "Close to tray": "Закрывать в трей",
    "The window's close button does not quit the app, the buttons keep working":
        "Крестик окна не выключает программу — кнопки продолжают работать",
    "Notifications": "Уведомления",
    "Preset changes, errors in config.json": "Смена пресета, ошибки в config.json",
    "Confirm dangerous actions": "Подтверждать опасные действия",
    "Start and stop of the stream: press the button twice": "Старт и стоп стрима — двойным нажатием кнопки",
    "Language": "Язык",
    "Interface language": "Интерфейс программы",
    "Language will change after restart. Restart now?":
        "Язык изменится после перезапуска. Перезапустить сейчас?",
    "Restart now": "Перезапустить сейчас",
    "Later": "Позже",
    "Launch": "Запуск",
    "Desktop shortcut": "Ярлык на рабочем столе",
    "Create shortcut": "Создать ярлык",
    "Starts the app without a terminal window. Double-clicking app/streamdeck.pyw works the same way":
        "Запускает программу без окна терминала. Ещё так же работает двойной клик по app/streamdeck.pyw",
    "App hotkeys": "Горячие клавиши программы",
    "Open the settings window": "Открыть окно настройки",
    "Preset 1 / 2 / 3…": "Пресет 1 / 2 / 3…",
    "{keys} in the order of the cards in Presets": "{keys} — по порядку карточек в «Пресетах»",
    "Configuration": "Конфигурация",
    "All buttons and presets in one JSON": "Все кнопки и пресеты — в одном JSON",
    "Open folder": "Открыть папку",
    "Export": "Экспорт",
    "Import": "Импорт",
    "Flash": "Прошить",
    "Controller firmware": "Прошивка контроллера",
    "Builds firmware/streamdeck/streamdeck.ino and uploads it to the Pico. "
    "Needs Arduino IDE with the arduino-pico core.":
        "Собирает firmware/streamdeck/streamdeck.ino и загружает в Pico. Нужен Arduino IDE с ядром arduino-pico.",
    "DIY Stream Deck · app version {version}": "Стримдек · версия программы {version}",
    "Event log": "Журнал событий",
    "Flash controller": "Прошить контроллер",
    "Replace the controller firmware with the current streamdeck.ino? "
    "The buttons do not work during the upload, do not unplug the board.":
        "Заменить прошивку в контроллере на текущий streamdeck.ino? "
        "Во время загрузки кнопки не работают, не отключайте плату.",
    "Failed (details in the event log):": "Не получилось (подробности — в журнале событий):",
    "Autostart": "Автозапуск",
    "Could not change autostart: {error}": "Не удалось изменить автозапуск: {error}",
    "Failed: {error}": "Не получилось: {error}",
    "Shortcut created: {path}": "Ярлык создан: {path}",
    "Export buttons and presets": "Экспорт кнопок и пресетов",
    "Saved: {path}": "Сохранено: {path}",
    "Import buttons and presets": "Импорт кнопок и пресетов",
    "This file does not fit: {error}": "Файл не подходит: {error}",
    "Replace all buttons and presets with the contents of \"{name}\"?":
        "Заменить все кнопки и пресеты содержимым «{name}»?",
    "Presets in the file: {count}. The current config.json will be saved to {folder}.":
        "В файле пресетов: {count}. Текущий config.json сохранится в {folder}.",
    "Replace": "Заменить",
    "Could not import: {error}": "Не удалось импортировать: {error}",
    "Imported from {name}.": "Импортировано из {name}.",
    "The previous config.json is {backup} in {folder}": "Прежний config.json — {backup} в {folder}",
    "Starts the app without a terminal window.": "Запускает программу без окна терминала.",
}
