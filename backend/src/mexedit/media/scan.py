"""Проверка записи целиком: где данные не читаются и есть ли у неё конец (раздел 3.3 ТЗ).

Декодируются все ключевые кадры и весь звук. Это в двадцать раз быстрее полного декодирования, а сбой
длиннее пары секунд хотя бы один из них заденет.
"""

from __future__ import annotations

import logging
import re
import subprocess
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar, Protocol

from mexedit.core.schema import OutputModel
from mexedit.media.fmp4 import Fragments
from mexedit.media.seek import Opening
from mexedit.media.source import input_options
from mexedit.system.ffmpeg import FfmpegTools, reason
from mexedit.system.process import run_tool

log = logging.getLogger("mexedit.video")

_MARK = re.compile(r"\bchecked=(\d\S*)")
_ERROR = re.compile(r"\[(?:error|fatal)\]|\[warning\].*corrupt", re.IGNORECASE)
_NOT_ABOUT_FILE = ("[null @", "[out#")
"""Замечания о выводе, которого у проверки нет: к содержимому файла они не относятся."""

_STEP_MS = 500
"""Как часто сообщать, до какого места дошла проверка. Отметки приходят чаще."""
_NEAR_MS = 15_000
"""Сбои ближе друг к другу считаются одним местом."""
_SETTLE_MS = 1_000
"""Ошибка чтения опережает декодирование на доли секунды, поэтому следующий же кадр ещё не конец сбоя."""
WARM_UP_MS = 2_000
"""Проверка с середины начинается не с начала звукового кадра, и первые ошибки — её собственные.

Поэтому запись открывают на столько раньше, а ошибки до нужного места не считаются.
"""
_LOST_END_MS = 5_000
"""Дорожки одного файла часто расходятся на секунду-другую. Большая нехватка требует объяснения."""
_LATE_MS = 60_000
"""Длительность в файле бывает неточной, но время намного больше неё означает, что испорчено само время."""
_END_TIMEOUT_S = 60
_FOREVER_S = 10**9
"""Без конца отрезка FFprobe читает незаполненную память. В Windows он из-за этого в 8 случаях из 100 молча
отвечал, что данных нет, и целая запись считалась повреждённой."""


class Damage(OutputModel):
    start_ms: int
    end_ms: int


class Contents(Protocol):
    """Что должно быть в файле: части MP4 или кадры AVI. Об их пропаже FFmpeg молчит."""

    keeps_time: ClassVar[bool]
    """Время записано в самих данных. Иначе FFmpeg считает кадры, и после пропуска его время отстаёт."""

    def broken(self, start_ms: int, end_ms: int) -> list[tuple[int, int]]: ...


def reaches(tools: FfmpegTools, path: Path, moment_ms: int, parts: Fragments | None = None) -> bool:
    """Есть ли в файле данные после этого момента. Читается только его конец, поэтому это быстро."""
    if parts and (target_ms := parts.seek_target(moment_ms)) != moment_ms:
        if target_ms < moment_ms:
            return False
        moment_ms = target_ms
    moment = moment_ms / 1000
    args = ["-v", "error", "-read_intervals", f"{moment:.3f}%{_FOREVER_S}", *input_options(path, parts)]
    args += ["-show_entries", "packet=pts_time,dts_time", "-of", "csv=p=0"]
    try:
        done = run_tool(tools.ffprobe, args, timeout=_END_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        log.info("Конец записи не прочитан за %s с: %s", _END_TIMEOUT_S, path)
        return True
    if done.returncode != 0:
        # Если конец потерян, FFprobe просто не находит данных. Его собственный отказ ничего не значит.
        log.warning("Конец записи не прочитан, код %s: %s: %s", done.returncode, path, reason(done.stderr))
        return True
    times = done.stdout.decode("ascii", "replace").replace(",", "\n").split()
    return any(_seconds(time) >= moment for time in times)


def scan_args(opening: Opening, *, sound: bool) -> list[str]:
    """Команда проверки. В ошибках FFmpeg времени нет, поэтому он печатает время каждого кадра."""
    return [
        *("-hide_banner", "-v", "level+warning", "-nostats"),
        # Сколько бы ошибок ни нашлось, нужно дойти до конца.
        *("-max_error_rate", "1"),
        # Один поток для ключевых кадров не медленнее нескольких и точнее указывает место ошибки.
        *("-threads", "1", "-skip_frame", "nokey", *opening.options),
        # Выводы раздельные: в общем картинка копилась бы в памяти, пока не начнётся звук.
        *("-map", "0:V:0", *_marks("pipe:1")),
        # Отметки каждые 0,1 с. Несколько последних ещё не напечатаны, когда приходит ошибка, поэтому
        # с редкими отметками место сбоя получалось бы на пару секунд раньше настоящего.
        *(("-map", "0:a:0", "-af", "asetnsamples=4800", *_marks("pipe:2")) if sound else ()),
    ]


@dataclass(slots=True)
class Scan:
    """Разбор вывода проверки: место сбоя видно по соседним отметкам времени."""

    duration_ms: int
    start_ms: int = 0
    """Место, с которого продолжается прерванная проверка."""
    damage: list[Damage] = field(default_factory=list)
    contents: Contents | None = None
    origin_ms: int = 0
    """Место, с которого открыта запись: отсюда FFmpeg отсчитывает время."""
    position_ms: int = field(init=False)
    last_error: str = field(default="", init=False)
    _checked_ms: int = field(init=False)
    _failed_ms: int | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self.position_ms = self._checked_ms = self.start_ms

    def read(self, lines: Iterable[str]) -> Iterator[int]:
        """Разбирает вывод FFmpeg. Возвращает места, до которых всё проверено и записано в damage."""
        warm = self.start_ms == 0
        message = ""
        for line in lines:
            match = _MARK.search(line)
            # Отметки пишет другой поток, и они бывают посреди сообщения: тогда его продолжение — дальше.
            message += line[: match.start()] if match else line
            if _ERROR.search(message) and not any(mark in message for mark in _NOT_ABOUT_FILE):
                self.last_error, message = message.strip(), ""
                if warm and self._failed_ms is None:
                    self._failed_ms = self.position_ms
            if match is None:
                message = ""
                continue
            moment_ms = self.origin_ms + round(_seconds(match[1]) * 1000)
            warm = warm or moment_ms >= self.start_ms
            if self.position_ms < moment_ms <= self.duration_ms + _LATE_MS:
                self.position_ms = moment_ms
                if self._failed_ms is not None and moment_ms >= self._failed_ms + _SETTLE_MS:
                    self._report(moment_ms)
                if self._failed_ms is None and moment_ms >= self._checked_ms + _STEP_MS:
                    self._check_contents(moment_ms)
                    yield moment_ms
        if not warm and self.last_error and self._failed_ms is None:
            self._failed_ms = self.start_ms

    def missing_from(self) -> int | None:
        """Время, к которому данные уже не читаются, хотя запись должна продолжаться. Иначе None."""
        last_ms = self.duration_ms - _LOST_END_MS
        return last_ms if self.position_ms < last_ms else None

    def finish(self, *, interrupted: bool, end_lost: bool = False) -> int:
        """Подводит итог и возвращает настоящую длительность записи."""
        if interrupted and not end_lost:
            # Последний кадр оборван на полуслове. Это не повреждение: запись просто не дописана.
            if self.damage and self.position_ms - self.damage[-1].end_ms < _NEAR_MS:
                self.damage.pop()
            return max(self.position_ms, self.duration_ms)
        self._check_contents(self.duration_ms + 1)
        if end_lost and self._failed_ms is None:
            self._failed_ms = self.position_ms
        if self._failed_ms is not None:
            self._report(self.duration_ms)
        return self.duration_ms

    def _check_contents(self, end_ms: int) -> None:
        """Ищет пропажу между прежним местом и новым: сейчас эти данные ещё в памяти компьютера."""
        begin_ms, self._checked_ms = self._checked_ms, end_ms
        if self.contents is None:
            return
        for start_ms, stop_ms in self.contents.broken(begin_ms, end_ms):
            self._add(start_ms, stop_ms)
            if not self.contents.keeps_time:
                self.origin_ms += stop_ms - start_ms

    def _report(self, end_ms: int) -> None:
        start_ms, self._failed_ms = self._failed_ms or 0, None
        self._add(start_ms, end_ms)

    def _add(self, start_ms: int, end_ms: int) -> None:
        if self.damage and start_ms - self.damage[-1].end_ms <= _NEAR_MS:
            last = self.damage.pop()
            start_ms, end_ms = min(start_ms, last.start_ms), max(end_ms, last.end_ms)
        self.damage.append(Damage(start_ms=start_ms, end_ms=end_ms))


def _marks(target: str) -> list[str]:
    """Вывод, который ничего не сохраняет, а только печатает время каждого кадра."""
    return ["-stats_enc_pre", target, "-stats_enc_pre_fmt", "checked={t}", "-f", "null", "-"]


def _seconds(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return -1
