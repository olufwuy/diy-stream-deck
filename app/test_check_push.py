"""Самопроверка tools/check_push.py (что не даёт уйти на GitHub лишнему): py app/test_check_push.py"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "check_push.py"
ENV = dict(os.environ, PYTHONUTF8="1")


def run(repo: Path, stdin: str = "") -> tuple[int, str]:
    r = subprocess.run([sys.executable, str(SCRIPT)], cwd=repo, input=stdin, capture_output=True, encoding="utf-8", env=ENV)
    assert not r.stderr, r.stderr
    return r.returncode, r.stdout


with tempfile.TemporaryDirectory() as tmp:
    repo = Path(tmp)

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True, encoding="utf-8").stdout.strip()

    def commit(path: str, text: str) -> None:
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text, encoding="utf-8")
        git("add", "-f", path)
        git("commit", "-q", "-m", "x")

    git("init", "-q", "-b", "master")
    git("config", "user.name", "t")
    git("config", "user.email", "1+t@users.noreply.github.com")
    git("config", "core.hooksPath", "none")
    commit("app/main.py", "print('привет')  # C:\\Users\\me\\Music\n")
    commit("release/config.json", "{}")
    good = git("rev-parse", "HEAD")
    assert run(repo)[0] == 0, run(repo)

    bad = {
        "app/config.json": "{}",
        "app/streamdeck.log": "x",
        "docs/big.txt": "x" * (1024 * 1024 + 1),
        "docs/token.md": "gh" + "p_" + "a1" * 20,
        "docs/path.md": "C:\\\\Users\\\\" + Path.home().name + "\\\\Desktop",
        "папка/.env": "A=1",
    }
    for path, text in bad.items():
        git("reset", "-q", "--hard", good)
        commit(path, text)
        code, out = run(repo)
        assert code == 1 and path in out, (path, out)
        git("rm", "-q", path)                       # удалён следующим коммитом — в истории всё равно остался
        git("commit", "-q", "-m", "x")
        assert run(repo)[0] == 1, path

    tip = git("rev-parse", "HEAD")
    assert run(repo, f"refs/heads/a {good} refs/heads/a {'0' * 40}\n")[0] == 0      # отправляется только чистая ветка
    assert run(repo, f"refs/heads/b {tip} refs/heads/b {'0' * 40}\n")[0] == 1
    assert run(repo, f"(delete) {'0' * 40} refs/heads/b {tip}\n")[0] == 0           # удаление ветки на сервере
    git("update-ref", "refs/remotes/origin/master", tip)                            # уже отправленное не проверяем
    assert run(repo)[0] == 0

    git("config", "user.email", "someone@example.com")
    commit("docs/a.md", "a")
    code, out = run(repo)
    assert code == 1 and "почта" in out, out

print("test_check_push: OK")
