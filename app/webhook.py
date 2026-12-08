"""HTTP-запрос по кнопке (вебхук): urllib, отдельный демон-поток, без Qt."""

import http.client
import logging
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Optional

from i18n import tr

log = logging.getLogger("webhook")

TIMEOUT = 5
USER_AGENT = "DIYStreamDeck"


def _safe(url: str) -> str:
    """scheme://host[:port] для лога и уведомлений: путь, query и userinfo несут токены. Не бросает."""
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname
        if not parts.scheme or not host:
            return "?"
        port = f":{parts.port}" if parts.port else ""
        return f"{parts.scheme}://{host}{port}"
    except ValueError:
        return "?"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib на 301/302/303 меняет POST на GET и теряет тело: редиректы не идём, 3xx приходит как HTTPError."""

    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)
_URL_SAFE = ":/?#[]@!$&'()*+,;=%~-._"


def _content_type(body: str) -> str:
    kind = "application/json" if body.strip()[:1] in ("{", "[") else "text/plain"
    return kind + "; charset=utf-8"


def send_async(method: str, url: str, body: str = "",
               notify: Optional[Callable[[str, str], None]] = None) -> threading.Thread:
    """Отправить запрос в демон-потоке. Ошибку — в лог и notify(заголовок, текст); успех — только в лог."""
    def job():
        target = os.path.expandvars(url).strip()
        shown = _safe(target)
        error = None
        try:
            data = body.encode("utf-8") if body else None
            req = urllib.request.Request(urllib.parse.quote(target, safe=_URL_SAFE), data=data, method=method)
            req.add_header("User-Agent", USER_AGENT)
            if data:
                req.add_header("Content-Type", _content_type(body))
            with _opener.open(req, timeout=TIMEOUT) as resp:
                log.info("%s %s: %s", method, shown, resp.status)
        except urllib.error.HTTPError as exc:       # 3xx (редиректы выключены), 4xx, 5xx
            error = tr("HTTP request: server replied {code}", code=exc.code)
            exc.close()
        except TimeoutError:
            error = tr("HTTP request: no reply in {seconds} s", seconds=TIMEOUT)
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                error = tr("HTTP request: no reply in {seconds} s", seconds=TIMEOUT)
            else:
                error = tr("HTTP request: could not connect to {host}", host=shown)
        except (ValueError, OSError, http.client.HTTPException):   # плохой адрес, сеть, обрыв/мусор в ответе
            error = tr("HTTP request: could not connect to {host}", host=shown)
        except Exception:
            log.exception("%s %s: неожиданная ошибка", method, shown)
            error = tr("HTTP request: could not connect to {host}", host=shown)
        if error:
            log.warning("%s %s: %s", method, shown, error)
            if notify:
                try:
                    notify(tr("Button failed"), error)
                except Exception:
                    log.exception("уведомление не показано")

    thread = threading.Thread(target=job, name="Webhook", daemon=True)
    thread.start()
    return thread
