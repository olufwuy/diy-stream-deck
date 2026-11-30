# DIY Stream Deck

Общение на русском. Подробности — в docs/context.md и docs/plan.md, дизайн GUI — docs/app-ui.md.

## Железо (макет v0)

Raspberry Pi Pico, 8 кнопок без подсветки: GP2–GP9 → кнопка → GND, INPUT_PULLUP, антидребезг в коде.

Раскладка 2×4: кнопки 1–4 сверху (GP2–GP5), 5–8 снизу (GP6–GP9).

## Прошивка (firmware/)

Arduino IDE + ядро arduino-pico, USB Stack: Adafruit TinyUSB (HID + CDC).

Протокол по serial (115200, строки): устройство → ПК "D<n>" нажата / "U<n>" отпущена.

## Программа (app/)

Windows, Python. Конфиг кнопок и пресетов — JSON. Окно настройки и трей — PySide6 (app/gui/), один процесс.

Устройство ищется по USB VID/PID, автопереподключение. С USB Stack «Adafruit TinyUSB» Pico видна как 239A:CAFE (Adafruit), со стандартным стеком — 2E8A (Raspberry Pi); ищем оба.

## Правила

Делаем маленькими шагами, после каждого шага — как проверить руками.

## Часть 2: GUI

Что сделано и план этапов — docs/HANDOFF.md. Дизайн — docs/design/: README.md (токены и описание экранов), source/*.pdf (как выглядят экраны), source/*.dc.html (разметка макета).

Ядро (device, config, actions, keys, media) не переписываем, интерфейс строим поверх.

Каждый этап: план → код → как проверить руками → коммит.
