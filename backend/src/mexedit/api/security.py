"""Защита локального API (раздел 19 ТЗ).

Порт на 127.0.0.1 доступен любой программе и любой веб-странице в браузере пользователя, поэтому
каждый запрос проверяется трижды: адрес, источник и токен сессии.
"""

from __future__ import annotations

import logging
import secrets
from collections.abc import Collection

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

log = logging.getLogger("mexedit.security")


class LocalOnlyMiddleware:
    def __init__(self, app: ASGIApp, *, token: str, hosts: Collection[str], origins: Collection[str]) -> None:
        self._app = app
        self._expected = f"Bearer {token}".encode()
        self._hosts = frozenset(hosts)
        self._origins = frozenset(origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self._app(scope, receive, send)
            return
        reason = self._refusal(scope)
        if reason is None:
            await self._app(scope, receive, send)
            return
        log.warning("Отклонён запрос %s: %s", scope["path"], reason)
        if scope["type"] == "websocket":
            await receive()
            await send({"type": "websocket.close", "code": 1008})
            return
        status = 401 if reason == "token" else 403
        body = {"error": {"code": "forbidden", "message": "доступ запрещён", "details": {}, "fields": []}}
        await JSONResponse(body, status)(scope, receive, send)

    def _refusal(self, scope: Scope) -> str | None:
        headers = Headers(scope=scope)
        # Чужой домен, перенаправленный на 127.0.0.1 (DNS rebinding), выдаёт себя заголовком Host.
        if headers.get("host") not in self._hosts:
            return "host"
        origin = headers.get("origin")
        if origin is not None and origin not in self._origins:
            return "origin"
        # Предварительный запрос CORS браузер отправляет без заголовка авторизации. Данных в ответе нет.
        if scope.get("method") == "OPTIONS" and origin is not None:
            return None
        if not secrets.compare_digest(headers.get("authorization", "").encode(), self._expected):
            return "token"
        return None
