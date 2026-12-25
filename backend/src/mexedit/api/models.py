"""Общие части ответов API."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from pydantic import BaseModel

from mexedit.core.context import AppContext


class ErrorField(BaseModel):
    path: str
    code: str
    message: str
    params: dict[str, str | int | float | bool] = {}


class ErrorInfo(BaseModel):
    code: str
    message: str
    details: dict[str, str | int | float | bool | None] = {}
    fields: list[ErrorField] = []


class ErrorResponse(BaseModel):
    error: ErrorInfo


def get_context(request: Request) -> AppContext:
    context: AppContext = request.app.state.context
    return context


Context = Annotated[AppContext, Depends(get_context)]
