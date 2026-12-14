"""Русские переводы ядра (app/*.py, кроме gui)."""

RU = {
    # actions
    "Stream: press again": "Стрим: нажмите ещё раз",
    "Confirm within {seconds} seconds": "Подтвердите в течение {seconds} секунд",
    # config
    "{where}, step {i}": "{where}, шаг {i}",
    "{where}: unknown action {kind!r} (available: key, media, preset, text, macro, audio, obs, launch, open, http)":
        "{where}: неизвестное действие {kind!r} (есть: key, media, preset, text, macro, audio, obs, launch, open, http)",
    '{where}: "steps" must be a list [...]': '{where}: "steps" должен быть списком [...]',
    '"macros" must be an object {...}': '"macros" должен быть объектом {...}',
    "macro {macro_id!r}": "макрос {macro_id!r}",
    "{where}: expected an object {{...}}": "{where}: ожидался объект {{...}}",
    "the config root must be an object {...}": "корень конфига должен быть объектом {...}",
    '"presets" section is missing or empty': 'нет раздела "presets" или он пустой',
    "active_preset {active!r} not found among presets: {options}":
        "active_preset {active!r} не найден среди пресетов: {options}",
    "{at}: expected an object {{...}}": "{at}: ожидался объект {{...}}",
    "macro {macro_id!r}: expected an object {{...}}": "макрос {macro_id!r}: ожидался объект {{...}}",
    '{where}: no application specified ("app")': '{where}: не указано приложение "app"',
    '{where}: "command" must be one of {options}': '{where}: "command" должна быть одной из {options}',
    '{where}: "preset" must be next, prev or a preset name ({options}), not {target!r}':
        '{where}: "preset" — next, prev или имя пресета ({options}), а не {target!r}',
    '{where}: empty "text"': '{where}: пустой текст "text"',
    "no macros": "макросов нет",
    "{where}: macro {macro_id!r} not found ({known})": "{where}: макрос {macro_id!r} не найден ({known})",
    '{where}: volume "step" must be an integer from 1 to 100': '{where}: шаг громкости "step" — целое число от 1 до 100',
    '{where}: no scene or source specified ("target")': '{where}: не указана сцена или источник "target"',
    '{where}: "path" must be a string': '{where}: "path" должен быть строкой',
    '{where}: "args" must be a string': '{where}: "args" должен быть строкой',
    '{where}: "target" must be a string': '{where}: "target" должен быть строкой',
    '{where}: "url" must start with http:// or https://': '{where}: "url" должен начинаться с http:// или https://',
    '{where}: "body" must be a string': '{where}: "body" должно быть строкой',
    '{where}: "method" must be one of {options}': '{where}: "method" должен быть одним из {options}',
    "preset {name!r}: expected an object {{...}}": "пресет {name!r}: ожидался объект {{...}}",
    "preset {name!r}, button {key}": "пресет {name!r}, кнопка {key}",
    "could not read {path}: {error}": "не удалось прочитать {path}: {error}",
    "JSON error at line {line}, column {column}: {message}": "ошибка JSON в строке {line}, столбце {column}: {message}",
    "preset {name!r}: button {key!r} - the number must be from 1 to {count}":
        "пресет {name!r}: кнопка {key!r} — номер должен быть от 1 до {count}",
    "config.json has an error, fix the file first: {error}": "в config.json ошибка, сначала исправьте файл: {error}",
    "{at}: empty text": "{at}: пустой текст",
    "{at}: unknown step {kind!r} (available: keys, text, delay)": "{at}: неизвестный шаг {kind!r} (есть: keys, text, delay)",
    '{at}: pause "ms" must be an integer from 0 to {max}': '{at}: пауза "ms" — целое число от 0 до {max}',
    # firmware
    "Building the firmware… the first time may take a few minutes": "Собираю прошивку… первый раз это может занять несколько минут",
    "Uploading to the controller - do not unplug it…": "Загружаю в контроллер — не отключайте его…",
    "no flashing tools - install Arduino IDE 2": "нет инструментов прошивки — установите Arduino IDE 2",
    "Reinstall the program.": "Переустановите программу.",
    "The program could not prepare its data folder {path}: {error}":
        "Программа не смогла подготовить папку с данными {path}: {error}",
    "no flashing tools - run setup.bat (or install Arduino IDE 2)":
        "нет инструментов прошивки — запустите setup.bat (или установите Arduino IDE 2)",
    "Copying the firmware to the controller drive - do not unplug it…": "Копирую прошивку на диск контроллера — не отключайте его…",
    "Waiting for the controller to restart…": "Жду, пока контроллер перезагрузится…",
    "arduino-cli did not finish within {seconds} s": "arduino-cli не закончил за {seconds} с",
    "could not start arduino-cli: {error}": "не удалось запустить arduino-cli: {error}",
    "arduino-cli: exit code {code}": "arduino-cli: код {code}",
    "Restarting the controller in boot mode…": "Перезагружаю контроллер в режим загрузки…",
    "The RPI-RP2 drive did not appear. Hold BOOTSEL, connect the board to USB, release the button and click Flash again":
        "диск RPI-RP2 не появился. Зажмите BOOTSEL, подключите плату к USB, отпустите кнопку и нажмите «Прошить» снова",
    "The drive disappeared, but the board did not show up as a COM port - check that it reconnected (replug the USB cable if needed)":
        "диск пропал, но плата не появилась как COM-порт — проверьте, что она переподключилась (при необходимости переткните USB)",
    "the build did not produce a .uf2 file": "сборка не создала .uf2",
    "neither the firmware source (firmware/streamdeck) nor the prebuilt firmware/streamdeck.uf2 was found":
        "нет ни исходника прошивки (firmware/streamdeck), ни готового firmware/streamdeck.uf2",
    "Firmware uploaded, the controller will reconnect on its own": "Прошивка загружена, контроллер переподключится сам",
    "Hold BOOTSEL and connect the board to USB without releasing the button…":
        "Зажмите BOOTSEL и подключите плату к USB, не отпуская кнопку…",
    "could not write to drive {drive}: {error}": "не удалось записать на диск {drive}: {error}",
    # keys
    "unknown key {name!r}": "неизвестная клавиша {name!r}",
    "empty key string": "пустая строка клавиш",
    "extra '+' in {text!r} (write the '+' key itself as 'plus')": "лишний '+' в {text!r} (сам знак '+' пиши как 'plus')",
    # webhook
    "HTTP request: server replied {code}": "HTTP-запрос: сервер ответил {code}",
    "HTTP request: no reply in {seconds} s": "HTTP-запрос: нет ответа за {seconds} с",
    "HTTP request: could not connect to {host}": "HTTP-запрос: не удалось подключиться к {host}",
    # launcher
    "error code {code}": "код ошибки {code}",
    "Could not launch: {target} ({reason})": "Не удалось запустить: {target} ({reason})",
    "file not found": "файл не найден",
    "path not found": "путь не найден",
    "access denied": "нет доступа",
    "not enough memory": "не хватает памяти",
    "sharing violation": "нарушение совместного доступа",
    "incomplete or invalid file association": "неполная или неверная ассоциация файла",
    "timed out": "истекло время ожидания",
    "no program to open it with": "нет программы для открытия",
    "library (DLL) not found": "не найдена библиотека (DLL)",
    "Could not open: {target} ({reason})": "Не удалось открыть: {target} ({reason})",
    "No program path specified": "Не указан путь к программе",
    "No link or folder specified": "Не указана ссылка или папка",
    "Button failed": "Кнопка не сработала",
    # macros
    "Macro {n}": "Макрос {n}",
    "{name} (copy)": "{name} (копия)",
    "Keys {keys}": "Клавиши {keys}",
    'Text "{text}"': "Текст «{text}»",
    "Pause {ms} ms": "Пауза {ms} мс",
    "Hello!": "Привет!",
    # main
    "DIY Stream Deck": "Стримдек",
    "Internal error: {error}. Details are in the log {path}":
        "Внутренняя ошибка: {error}. Подробности — в журнале {path}",
    "The program could not start.\n\n{error}\n\nDetails are in the log:\n{path}":
        "Программа не смогла запуститься.\n\n{error}\n\nПодробности — в журнале:\n{path}",
    "Stream Deck is already running - see the tray icon.": "Стримдек уже запущен — иконка в трее.",
    "Switched with a device button": "Включён кнопкой на устройстве",
    "Switched with a hotkey": "Включён горячей клавишей",
    'Preset "{name}"': "Пресет «{name}»",
    "Toggled with a Stream Deck button": "Переключён кнопкой стримдека",
    "Stream Deck is running in the tray": "Стримдек работает в трее",
    "Buttons keep working. To quit, use the icon menu.": "Кнопки продолжают работать. Выход — через меню иконки.",
    "Switched": "Включён",
    "Microphone muted": "Микрофон выключен",
    "Microphone on": "Микрофон включён",
    # media
    "Media buttons don't work: the winrt library is missing. Reinstall the program":
        "Медиа-кнопки не работают: нет библиотеки winrt — переустановите программу",
    "Media buttons don't work: the winrt library is missing. Run setup.bat":
        "Медиа-кнопки не работают: нет библиотеки winrt — запустите setup.bat",
    "Media": "Медиа",
    # obs
    "unexpected reply from OBS ({error})": "непонятный ответ OBS ({error})",
    'Scene "{target}"': "Сцена «{target}»",
    "unknown command {command!r}": "неизвестная команда {command!r}",
    "OBS is not responding. Is it running, and is the WebSocket server enabled?":
        "OBS не отвечает — запущен ли он и включён ли сервер WebSocket?",
    "Stream": "Стрим",
    "Recording": "Запись",
    "{name}: toggled": "{name}: переключено",
    "Recording started": "Запись начата",
    "Recording stopped": "Запись остановлена",
    "{target}: shown": "{target}: показан",
    "{target}: hidden": "{target}: скрыт",
    "\"{target}\" is not in the current scene \"{scene}\"": "«{target}» нет в текущей сцене «{scene}»",
    "{target}: sound muted": "{target}: звук выключен",
    "{target}: sound on": "{target}: звук включён",
    "OBS closed the connection": "OBS закрыл соединение",
    "Stream started": "Стрим запущен",
    "Stream stopped": "Стрим остановлен",
    "{host}:{port} is not an obs-websocket server": "на {host}:{port} отвечает не obs-websocket",
    "reply is too large": "слишком большой ответ",
    "OBS did not accept the connection": "OBS не принял подключение",
    "{kind}: error {code}": "{kind}: ошибка {code}",
    "Connected: OBS {version}, scenes: {count}": "Связь есть: OBS {version}, сцен — {count}",
    "wrong OBS password": "неверный пароль OBS",
    "OBS asks for a password. Enter it in Integrations": "OBS просит пароль — впишите его в «Интеграциях»",
    "OBS: failed": "OBS: не получилось",
    # presets
    "cannot delete the only preset": "нельзя удалить единственный пресет",
    # startup_check
    "The program cannot start. Missing:": "Программа не может запуститься. Не хватает:",
    "Run setup.bat in the program folder, it will install everything.": "Запустите setup.bat в папке программы, он всё установит.",
    "PySide6 - the program window": "PySide6 — окно программы",
    "pyserial - connection to the board": "pyserial — связь с платой",
    "Python {required} or newer (you have {current})": "Python {required} или новее (сейчас {current})",
    "The program seems to be running with the wrong Python. Start it with the DIY Stream Deck shortcut or through setup.bat.":
        "Похоже, программа запущена не тем Python — запускайте ярлыком DIY Stream Deck или через setup.bat.",
    # system
    "code {code}": "код {code}",
    "could not create the shortcut: {error}": "не удалось создать ярлык: {error}",
}
