"""Проверка перед git push: в публичный репозиторий не должно уйти личное и временное.

Смотрит каждый ещё не отправленный коммит, а не только последний: файл, удалённый следующим коммитом, остаётся в истории.
Запускает git (.githooks/pre-push), список отправляемого — в stdin. Руками: py tools/check_push.py < NUL (проверит HEAD).
"""

import json
import re
import subprocess
import sys
from pathlib import Path

MAX_SIZE = 1024 * 1024      # установщик и сборки — в Releases, не в git
BAD_PATH = re.compile(r"(^|/)(__pycache__|\.venv|dist|build|graphify-out|backups)/"
                      r"|^app/(config|settings)\.json$"
                      r"|(^|/)\.env(\.|$)|(^|/)settings\.local\.json$"
                      r"|\.(log(\.\d+)?|pyc|tmp|bak|bundle|exe|zip|pem|key|pfx)$", re.I)
SECRET = re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-[A-Za-z0-9_-]{30,}|AKIA[0-9A-Z]{16}"
                    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|\"obs_password\"\s*:\s*\"[^\"]+\"")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout.decode("utf-8", "replace")


def personal() -> list[tuple[str, re.Pattern]]:
    """Личное с этого компьютера — берётся на месте, в репозитории не записано."""
    found = [("путь с именем пользователя Windows", re.compile(r"Users[\\/]+" + re.escape(Path.home().name) + r"\b", re.I))]
    mail = subprocess.run(["git", "config", "--global", "user.email"], capture_output=True, text=True).stdout.strip()
    if mail and not mail.endswith("@users.noreply.github.com"):
        found.append(("личная почта", re.compile(re.escape(mail), re.I)))
    try:
        password = json.loads(Path("app/settings.json").read_text(encoding="utf-8")).get("obs_password")
    except (OSError, ValueError):
        password = None
    if password:
        found.append(("пароль OBS", re.compile(re.escape(password))))
    return found


def check(tips: list[str]) -> list[str]:
    problems = []
    patterns = [("ключ или пароль", SECRET), *personal()]
    for commit in git("rev-list", *tips, "--not", "--remotes=origin").split():
        short = commit[:7]
        for mail in set(git("show", "-s", "--format=%ae%n%ce", commit).split()):
            if not mail.endswith("noreply.github.com"):
                problems.append(f"{short}: в подписи коммита личная почта (git config user.email)")
        message = git("show", "-s", "--format=%B", commit)
        problems += [f"{short}: {what} в тексте коммита" for what, pattern in patterns if pattern.search(message)]
        names = git("diff-tree", "-r", "-m", "--root", "--no-commit-id", "--name-only", "--diff-filter=d", "-z", commit)
        for path in sorted(set(filter(None, names.split("\0")))):
            if BAD_PATH.search(path):
                problems.append(f"{short}: лишний файл {path}")
            if int(git("cat-file", "-s", f"{commit}:{path}")) > MAX_SIZE:
                problems.append(f"{short}: файл больше 1 МБ {path}")
            text = git("show", f"{commit}:{path}")
            if "\0" in text:        # двоичный: компилятор пишет в .uf2 путь сборки, это известно и допустимо
                continue
            problems += [f"{short}: {what} в {path}" for what, pattern in patterns if pattern.search(text)]
    return problems


def main() -> int:
    # строки git: <ветка> <хэш> <ветка на сервере> <хэш там>; хэш из нулей — удаление ветки
    pushed = [line.split()[1] for line in sys.stdin.read().splitlines() if line.strip()]
    tips = [sha for sha in pushed if sha.strip("0")] if pushed else ["HEAD"]
    problems = check(tips) if tips else []
    for problem in problems:
        print("✘", problem)
    print("Отправка остановлена: убери это из коммитов и повтори." if problems else "Проверка перед отправкой: лишнего нет")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
