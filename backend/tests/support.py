"""Общие значения тестов."""

import os
from pathlib import Path

ORIGIN = "app://mexedit"
PORT = 45678

FFMPEG_DIR = Path(os.environ["FFMPEG_DIR"]) if os.environ.get("FFMPEG_DIR") else None
"""FFmpeg из поставки приложения. Если не задан, проверки берут установленный в системе."""
