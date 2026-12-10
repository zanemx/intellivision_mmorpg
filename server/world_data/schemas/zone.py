from .base import ContentModel, WorldDefinition


class ZoneRules(ContentModel):
    combat_allowed: bool


class ZoneDefinition(WorldDefinition):
    rules: ZoneRules
