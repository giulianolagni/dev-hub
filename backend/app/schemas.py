"""Base comum dos modelos Pydantic expostos em JSON (camelCase)."""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Usa snake_case no Python e camelCase no JSON."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
