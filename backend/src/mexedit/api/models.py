"""Общие части ответов API."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from pydantic import Field

from mexedit.core.context import AppContext
from mexedit.core.schema import OutputModel


class ErrorField(OutputModel):
    path: str
    code: str
    message: str
    params: dict[str, str | int | float | bool] = Field(default_factory=dict)


class ErrorInfo(OutputModel):
    code: str
    message: str
    details: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    fields: list[ErrorField] = Field(default_factory=list)


class ErrorResponse(OutputModel):
    error: ErrorInfo


def get_context(request: Request) -> AppContext:
    context: AppContext = request.app.state.context
    return context


Context = Annotated[AppContext, Depends(get_context)]
