"""Самопроверка HTTP-действия без платы и внешней сети: py app/test_http.py"""

import http.server
import logging
import threading

import i18n
import webhook
from actions import ActionRunner  # noqa: F401  (импорт не должен падать)
from config import ConfigError, HttpAction, parse_config

i18n.set_language("en")


def cfg(action):
    return parse_config({"presets": {"p": {"1": action}}}).buttons[1]


def rejects(action):
    try:
        cfg(action)
    except ConfigError:
        return True
    return False


# --- конфиг ---
assert cfg({"action": "http", "url": "http://a/b"}) == HttpAction("http://a/b", "GET")
assert cfg({"action": "http", "url": "https://a", "body": "x"}).method == "POST"
assert cfg({"action": "http", "url": "https://a", "body": " ", "method": None}).method == "GET"
assert cfg({"action": "http", "url": "https://a", "method": "delete"}).method == "DELETE"
assert rejects({"action": "http"})
assert rejects({"action": "http", "url": "ftp://a"})
assert rejects({"action": "http", "url": "http://a", "method": "FETCH"})
assert rejects({"action": "http", "url": "http://a", "body": 5})

# --- запросы ---
seen = []


class H(http.server.BaseHTTPRequestHandler):
    def _do(self):
        n = int(self.headers.get("Content-Length") or 0)
        seen.append((self.command, self.path, self.rfile.read(n).decode(), self.headers.get("Content-Type"),
                     self.headers.get("User-Agent")))
        self.send_response(404 if self.path == "/missing" else 302 if self.path == "/redir" else 200)
        if self.path == "/redir":
            self.send_header("Location", "/ok")
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _do

    def log_message(self, *a):
        pass


srv = http.server.HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]


def run(method, url, body=""):
    errors = []
    webhook.send_async(method, url, body, lambda t, m: errors.append(m)).join(10)
    return errors


assert run("GET", f"http://127.0.0.1:{port}/ok?token=1") == []
assert seen[-1][:3] == ("GET", "/ok?token=1", "") and seen[-1][4] == "DIYStreamDeck"
assert run("POST", f"http://127.0.0.1:{port}/j", '{"a": 1}') == []
assert seen[-1][:4] == ("POST", "/j", '{"a": 1}', "application/json; charset=utf-8")
assert run("POST", f"http://127.0.0.1:{port}/t", "hi") == []
assert seen[-1][3] == "text/plain; charset=utf-8"
errs = run("GET", f"http://127.0.0.1:{port}/missing")
assert len(errs) == 1 and "404" in errs[0], errs
for m in ("PUT", "PATCH", "DELETE"):
    assert run(m, f"http://127.0.0.1:{port}/m", "b") == [] and seen[-1][:3] == (m, "/m", "b")
n = len(seen)
errs = run("POST", f"http://127.0.0.1:{port}/redir", "body")      # редирект не идём
assert len(errs) == 1 and "302" in errs[0] and len(seen) == n + 1 and seen[-1][0] == "POST", (errs, seen[n:])
assert run("GET", f"http://127.0.0.1:{port}/путь?q=ё") == []
assert seen[-1][1] == "/%D0%BF%D1%83%D1%82%D1%8C?q=%D1%91", seen[-1]
assert run("GET", f"http://127.0.0.1:{port}/a%20b") == [] and seen[-1][1] == "/a%20b"
webhook.send_async("GET", f"http://127.0.0.1:{port}/missing").join(10)    # notify=None не падает

# токен из пути не попадает в лог и уведомление
logs = []


class Cap(logging.Handler):
    def emit(self, record):
        logs.append(record.getMessage())


webhook.log.addHandler(Cap())
secret = "SECRETTOKEN"
errs = run("GET", f"http://user:pw@127.0.0.1:{port}/missing/{secret}?k={secret}") + run("GET", f"http://127.0.0.1:{port}/bot{secret}/missing")
errs += run("GET", f"http://[bad/{secret}")
assert errs and logs, (errs, logs)
assert not any(secret in t or "pw" in t for t in errs + logs), (errs, logs)
assert webhook._safe("http://[bad/x") == "?" and webhook._safe("http://h:99999999/x") == "?"
srv.shutdown()
srv.server_close()
errs = run("GET", f"http://127.0.0.1:{port}/")      # порт закрыт
assert len(errs) == 1 and "127.0.0.1" in errs[0], errs
assert webhook._safe("http://u:p@h:81/p?token=s#f") == "http://h:81"
print("test_http: OK")
