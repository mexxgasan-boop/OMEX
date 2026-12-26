"""Поток событий для интерфейса: загрузка компьютера, ход задач, изменения настроек и проектов."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from mexedit.core.context import AppContext

router = APIRouter()

METRICS_EVERY_S = 2.0


@router.websocket("/api/events")
async def events(socket: WebSocket) -> None:
    context: AppContext = socket.app.state.context
    with context.events.subscribe() as queue:
        # Окно считает, что после подключения не пропустит ничего, поэтому подписка — раньше ответа.
        await socket.accept()

        async def forward() -> None:
            while True:
                await socket.send_text((await queue.get()).model_dump_json())

        async def wait_for_disconnect() -> None:
            # Клиент ничего не присылает; чтение нужно, чтобы сразу заметить разрыв.
            while True:
                await socket.receive_text()

        async with asyncio.TaskGroup() as group:
            sender = group.create_task(forward())
            try:
                await wait_for_disconnect()
            except WebSocketDisconnect:
                sender.cancel()


async def publish_metrics(context: AppContext) -> None:
    """Замеряет загрузку, только пока на неё кто-то смотрит."""
    while True:
        if context.events.has_subscribers:
            metrics = await asyncio.to_thread(context.hardware.metrics)
            context.events.publish("system.metrics", metrics)
        await asyncio.sleep(METRICS_EVERY_S)
