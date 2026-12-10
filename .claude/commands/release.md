---
description: Выпустить новую версию — собрать установщик и выложить его в GitHub Releases
argument-hint: "[необязательно: номер версии, например 0.2.0]"
---

Версия от владельца: $ARGUMENTS

Команду вызывает владелец: это и есть его согласие на публикацию. Ссылка «Download» в README всегда ведёт на последний выпуск, её менять не нужно.

1. Рабочая папка чистая, кроме docs/roadmap.html (иначе сначала `/checkpoint`), `git pull --rebase --autostash`. Последний выпуск — `gh release view --json tagName` (`gh` нет в PATH — `C:\Program Files\GitHub CLI\gh.exe`), затем `git fetch --tags`.
2. `git diff --stat <последний тег>..HEAD -- app firmware release installer ':!app/test_*.py'`. Пусто — выпускать нечего, скажи владельцу и остановись.
3. Номер: если владелец не дал — новые возможности 0.X.0, только исправления 0.0.X. Впиши в `APP_VERSION` (app/gui/__init__.py).
4. Менялся firmware/streamdeck/streamdeck.ino после последнего тега, а firmware/streamdeck.uf2 нет — `py app/firmware.py --build-uf2`.
5. Проверки через `test-runner`, затем `tools/build_installer.ps1`. Что-то упало — остановись, ничего не публикуй. Убедись, что dist/DIYStreamDeck-Setup.exe собран только что.
6. Коммит `Выпуск <версия>: <главное>` (app/gui/__init__.py, .uf2 если пересобран, docs/roadmap.html) и `git push` по правилам шага 6 из `/checkpoint`.
7. Описание выпуска — на английском, коротко и для пользователя: что нового, что исправлено; если менялась прошивка — что плату надо перепрошить (Settings → Flash controller). Затем:
   `gh release create v<версия> dist/DIYStreamDeck-Setup.exe firmware/streamdeck.uf2 --target master --title "DIY Stream Deck <версия>" --notes-file <файл>`.
   Имя установщика не меняй: на нём держится ссылка в README.
8. Проверь, что https://github.com/olufwuy/diy-stream-deck/releases/latest ведёт на новую версию и размер установщика совпадает с dist. Ответь владельцу: номер, ссылка, что вошло.
