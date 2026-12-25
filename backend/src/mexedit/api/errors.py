"""Единый вид ошибок API: машинный код для интерфейса и пояснение для журнала."""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from mexedit.api.models import ErrorField, ErrorInfo, ErrorResponse
from mexedit.core.errors import AppError
from mexedit.settings.service import SettingsInvalidError

log = logging.getLogger("mexedit.api")


def _respond(status: int, info: ErrorInfo) -> JSONResponse:
    return JSONResponse(ErrorResponse(error=info).model_dump(mode="json"), status)


class CrashGuardMiddleware:
    """Превращает необработанное исключение в обычный ответ 500.

    Штатный обработчик Starlette стоит снаружи CORS: его ответ браузер скрыл бы от интерфейса,
    и вместо причины пользователь увидел бы «сеть недоступна».
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        started = False

        async def watch(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self._app(scope, receive, watch)
        except Exception:
            # Номер связывает сообщение на экране с трассировкой в журнале.
            number = uuid.uuid4().hex[:8]
            log.exception("Сбой %s в %s %s", number, scope["method"], scope["path"])
            if started:
                raise
            info = ErrorInfo(code="internal_error", message="внутренняя ошибка", details={"number": number})
            await _respond(500, info)(scope, receive, send)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def on_app_error(request: Request, exc: AppError) -> JSONResponse:
        log.info("%s %s: %s (%s)", request.method, request.url.path, exc.code, exc.message)
        fields = (
            [ErrorField.model_validate(f) for f in exc.fields]
            if isinstance(exc, SettingsInvalidError)
            else []
        )
        return _respond(
            exc.status, ErrorInfo(code=exc.code, message=exc.message, details=exc.details, fields=fields)
        )

    @app.exception_handler(RequestValidationError)
    async def on_bad_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            ErrorField(path=".".join(map(str, item["loc"][1:])), code=item["type"], message=item["msg"])
            for item in exc.errors()
        ]
        log.info("%s %s: неверный запрос %s", request.method, request.url.path, [f.path for f in fields])
        return _respond(422, ErrorInfo(code="request_invalid", message="неверный запрос", fields=fields))

    @app.exception_handler(HTTPException)
    async def on_http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return _respond(exc.status_code, ErrorInfo(code=code, message=str(exc.detail)))
