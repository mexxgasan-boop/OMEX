"""Основа моделей, которые backend отдаёт интерфейсу."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class OutputModel(BaseModel):
    """Поля со значением по умолчанию в ответе есть всегда, поэтому в описании API они обязательные.

    Иначе в сгенерированных типах TypeScript почти каждое поле могло бы отсутствовать.
    """

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)
