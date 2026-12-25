"""Шина событий: модули публикуют, WebSocket доставляет их интерфейсу."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from pydantic import BaseModel, JsonValue

_QUEUE_SIZE = 256


class Event(BaseModel):
    type: str
    data: dict[str, JsonValue]


class EventBus:
    """Публиковать можно из любого потока, подписчики живут в цикле событий сервера."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queues: set[asyncio.Queue[Event]] = set()

    def bind(self, loop: asyncio.AbstractEventLoop | None) -> None:
        self._loop = loop

    @property
    def has_subscribers(self) -> bool:
        return bool(self._queues)

    def publish(self, event_type: str, data: BaseModel | dict[str, Any]) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        payload = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
        loop.call_soon_threadsafe(self._deliver, Event(type=event_type, data=payload))

    def _deliver(self, event: Event) -> None:
        for queue in self._queues:
            if queue.full():
                # Отстающий клиент теряет самые старые события, а не тормозит остальных.
                queue.get_nowait()
            queue.put_nowait(event)

    @contextmanager
    def subscribe(self) -> Iterator[asyncio.Queue[Event]]:
        queue: asyncio.Queue[Event] = asyncio.Queue(_QUEUE_SIZE)
        self._queues.add(queue)
        try:
            yield queue
        finally:
            self._queues.discard(queue)
