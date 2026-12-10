from typing import Annotated, TypeVar

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, StringConstraints


_ID_PATTERN = r"[a-z][a-z0-9]*(_[a-z0-9]+)*"
WorldId = Annotated[str, StringConstraints(pattern=rf"^{_ID_PATTERN}$")]
SpriteRef = WorldId | Annotated[
    str, StringConstraints(pattern=rf"^assets/sprites/(npcs|monsters|classes)/{_ID_PATTERN}\.png$"),
]
DisplayText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

T = TypeVar("T")


def _freeze_yaml_list(value: object) -> object:
    return tuple(value) if isinstance(value, list) else value


# YAML sequences arrive as lists. Keep their order and reject non-sequences.
WorldSequence = Annotated[tuple[T, ...], BeforeValidator(_freeze_yaml_list)]


def _unique_ids(ids: tuple[str, ...]) -> tuple[str, ...]:
    if len(set(ids)) != len(ids):
        raise ValueError("each ID may appear only once")
    return ids


IdList = Annotated[WorldSequence[WorldId], AfterValidator(_unique_ids)]


class ContentModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class WorldDefinition(ContentModel):
    id: WorldId
    name: DisplayText
    description: DisplayText | None = None
