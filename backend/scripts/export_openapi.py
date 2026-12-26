"""Печатает описание API. Из него `npm run api:types` получает типы TypeScript.

События WebSocket в OpenAPI не описываются, поэтому их модели добавляются отдельно.
"""

from __future__ import annotations

import json
import sys

from mexedit.api.app import create_api
from mexedit.jobs.check import ProjectChanged
from mexedit.system.hardware import SystemMetrics

schema = create_api().openapi()
for event in (SystemMetrics, ProjectChanged):
    schema["components"]["schemas"][event.__name__] = event.model_json_schema(mode="serialization")
sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
json.dump(schema, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
