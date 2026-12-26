"""Проверка записи целиком: где данные не читаются и есть ли у неё конец (раздел 3.3 ТЗ).

Декодируются все ключевые кадры и весь звук. Это в десятки раз быстрее полного декодирования, а сбой
длиннее пары секунд хотя бы один из них заденет.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from mexedit.core.schema import OutputModel
from mexedit.media.source import input_options

_POSITION = re.compile(r"^out_time_us=(\d+)$")
_ERROR = re.compile(r"\[(?:error|fatal)\]|\[warning\].*corrupt", re.IGNORECASE)
_NOT_ABOUT_FILE = ("[null @", "[out#")
"""Замечания о выводе, которого у проверки нет: к содержимому файла они не относятся."""

_NEAR_MS = 15_000
"""Сбои ближе друг к другу считаются одним местом: точнее время ошибки FFmpeg не сообщает."""
_WARM_UP_MS = 2_000
"""Проверка с середины начинается не с начала звукового кадра, и первые ошибки — её собственные."""
_LOST_END_MS = 5_000
"""Дорожки одного файла часто расходятся на секунду-другую. Большая нехватка значит, что конца нет."""


class Damage(OutputModel):
    start_ms: int
    end_ms: int


def scan_args(path: Path, start_ms: int) -> list[str]:
    return [
        *("-hide_banner", "-v", "level+warning", "-nostats", "-progress", "pipe:1", "-stats_period", "0.1"),
        # Один поток для ключевых кадров не медленнее нескольких и точнее указывает место ошибки.
        *("-threads", "1", "-skip_frame", "nokey", "-ss", f"{start_ms / 1000:.3f}"),
        *input_options(path),
        *("-map", "0:V:0", "-map", "0:a:0?", "-f", "null", "-"),
        # Пакеты без декодирования показывают, где файл кончается, даже если звука в нём нет.
        *("-map", "0:V:0", "-c", "copy", "-f", "null", "-"),
    ]


@dataclass(slots=True)
class Scan:
    """Разбирает вывод FFmpeg. Ошибки времени не содержат, поэтому берётся время ближайшей отметки хода."""

    start_ms: int = 0
    damage: list[Damage] = field(default_factory=list)
    position_ms: int = field(init=False)
    last_error: str = field(default="", init=False)
    _failed: bool = field(default=False, init=False)

    def __post_init__(self) -> None:
        self.position_ms = self.start_ms

    def read(self, lines: Iterable[str]) -> Iterator[int]:
        """Возвращает время каждой новой отметки хода."""
        for line in lines:
            if match := _POSITION.match(line.strip()):
                position = max(self.position_ms, self.start_ms + int(match.group(1)) // 1000)
                if self._failed and position > self.position_ms:
                    self._report(position)
                self.position_ms = position
                yield position
            elif _ERROR.search(line) and not any(mark in line for mark in _NOT_ABOUT_FILE):
                self.last_error = line.strip()
                warming_up = self.start_ms and self.position_ms < self.start_ms + _WARM_UP_MS
                self._failed = self._failed or not warming_up

    def finish(self, duration_ms: int, *, interrupted: bool) -> int:
        """Подводит итог и возвращает настоящую длительность записи."""
        if interrupted:
            # Последний кадр оборван на полуслове. Это не повреждение: запись просто не дописана.
            if self.damage and self.damage[-1].end_ms == self.position_ms:
                self.damage.pop()
            return self.position_ms or duration_ms
        if self._failed or self.position_ms < duration_ms - _LOST_END_MS:
            self._report(duration_ms)
        return duration_ms

    def _report(self, end_ms: int) -> None:
        start_ms = self.position_ms
        if self.damage and start_ms - self.damage[-1].end_ms <= _NEAR_MS:
            start_ms = self.damage.pop().start_ms
        self.damage.append(Damage(start_ms=start_ms, end_ms=end_ms))
        self._failed = False
