# DIY Stream Deck

Общение на русском. Подробности — в docs/context.md и docs/plan.md, дизайн GUI — docs/app-ui.md.

## Железо (макет v0)

Raspberry Pi Pico, 8 кнопок без подсветки: GP2–GP9 → кнопка → GND, INPUT_PULLUP, антидребезг в коде.

Раскладка 2×4: кнопки 1–4 сверху (GP2–GP5), 5–8 снизу (GP6–GP9).

## 3D (корпус)

Модели — в models/ (размеры деталей — models/parts.md), через sculta: MCP-сервер `sculta` в .mcp.json, инструкция — скилл .claude/skills/sculta. Версия закреплена (0.4.6), CLI — `npx -y sculta-3d@0.4.6`. Единицы — `units("mm")`, результат проверять `--strict` (WT=ok NM=0). Для печати — .3mf/.stl, превью — .png.

## Прошивка (firmware/)

Arduino IDE + ядро arduino-pico, USB Stack: Adafruit TinyUSB (HID + CDC).

Протокол по serial (115200, строки): устройство → ПК "D<n>" нажата / "U<n>" отпущена (и в режиме KEY тоже). ПК → устройство (шаг 8d): "K<n> <mods hex> <key hex>", "C<n> <usage hex>", "E<n>", "S" (запись в EEPROM), "?" (V1, слоты, P0/P1, OK); "G <8 пинов>" — назначение GP кнопкам 1–8 (по умолчанию 2..9, хранится в EEPROM после "S"); шаг 8g: "P1" — пауза HID на 5 с (продлевается повтором, D/U идут), "P0" — снять; "L1"/"L0" — индикатор нажатия (светодиод GP25) вкл/выкл, хранится в EEPROM после "S"; ответ OK/ERR. Плата сама шлёт HID-клавиши для слотов K/C.

## Программа (app/)

Windows, Python. Конфиг кнопок и пресетов — JSON. Окно настройки и трей — PySide6 (app/gui/), один процесс.

Устройство ищется по USB VID/PID, автопереподключение. С USB Stack «Adafruit TinyUSB» Pico видна как 239A:CAFE (Adafruit), со стандартным стеком — 2E8A (Raspberry Pi); ищем оба.

## Правила

Делаем маленькими шагами, после каждого шага — как проверить руками.

## Часть 2: GUI

Что сделано и план этапов — docs/HANDOFF.md. Дизайн — docs/design/: README.md (токены и описание экранов), source/*.pdf (как выглядят экраны), source/*.dc.html (разметка макета).

Ядро (device, config, actions, keys, media) не переписываем, интерфейс строим поверх.

Каждый этап: план → код → как проверить руками → коммит.

## Проверки

```powershell
py -m compileall -q app                 # синтаксис
py app/test_obs.py                      # самопроверки на assert, по одной на модуль: app/test_*.py
```

Программу (`py app/main.py`) запускает владелец: она занимает порт платы и нажимает клавиши. Прошивку собирает и заливает владелец в Arduino IDE (arduino-cli здесь нет).

## Оркестрация: ты — дирижёр, агенты — исполнители

Главная сессия (Opus) **планирует, решает и проверяет**, а рутину отдаёт субагентам из `.claude/agents/`, чтобы экономить токены.

| Агент | Модель | Когда звать |
|---|---|---|
| `explorer` | haiku | найти файлы/функции перед планированием (через graphify) |
| `core-implementer` | sonnet | ядро `app/*.py` и самопроверки `app/test_*.py` по готовому плану |
| `gui-implementer` | sonnet | интерфейс `app/gui/` по готовому плану и дизайну |
| `firmware-implementer` | sonnet | прошивка `firmware/streamdeck/` и сторона протокола на ПК |
| `i18n-manager` | sonnet | русские переводы новых строк (app/lang/ru_*.py), упал test_i18n |
| `debugger` | sonnet | упала проверка или баг с неочевидной причиной: регрессия в test_*.py + минимальная правка |
| `test-runner` | haiku | прогнать проверки, получить краткий итог |
| `reviewer` | sonnet | ревью этапа перед коммитом |
| `docs-writer` | haiku | записать этап в docs/HANDOFF.md, инструкции «как проверить руками» |
| `model-designer` | opus | новая 3D-деталь или крупная переделка: размеры, допуски, печать → models/<name>/spec.md |
| `model-builder` | sonnet | модель models/<name>/<name>.sculta по готовому spec.md, сборка и выгрузка |
| `model-checker` | haiku | проверить модели: strict, габариты, lint, свежесть выгрузок |

Цикл каждого этапа:
1. `explorer` — разведка (если нужно понять текущий код).
2. Ты пишешь короткий план: подзадачи с точными файлами и критериями готовности.
3. Подзадачи → `core-implementer` / `gui-implementer` / `firmware-implementer`. Независимые (разные файлы) запускай параллельно; если GUI зависит от нового в ядре — сначала ядро.
4. `test-runner` → при ошибках верни задачу тому же исполнителю с текстом ошибки.
5. `reviewer` → 🔴 и 🟡 отправь на исправление.
6. `docs-writer` — пункт этапа в docs/HANDOFF.md.
7. Ты кратко докладываешь владельцу, что проверить руками, и предлагаешь коммит.

Команды владельца (`.claude/commands/`): `/next` — следующий этап по этому циклу, `/fix <баг>`, `/check`, `/progress`, `/checkpoint` — коммит этапа и отправка на GitHub, `/release` — новый установщик в GitHub Releases.

Правила для дирижёра:
- Сам код не пиши, кроме правок в 1–5 строк, которые дешевле сделать, чем объяснить.
- Задача субагенту должна быть самодостаточной: какие файлы, что сделать, критерий готовности, ссылка на раздел docs/HANDOFF.md или docs/design/. Субагент не видит этот разговор.
- Не пересылай субагентам большие куски кода: давай пути, они прочитают сами.
- Архитектурные решения (формат config.json, протокол, потоки), разбор сложных багов и всё, что противоречит HANDOFF, решаешь сам или спрашиваешь владельца.
- Если исполнитель дважды не справился с одной задачей — разбери проблему сам.

## Git

Один этап — один коммит, сообщение в стиле истории: `GUI, шаг 8a: <что сделано>`.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
