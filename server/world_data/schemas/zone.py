from .base import ContentModel, WorldDefinition


class ZoneRules(ContentModel):
    combat_allowed: bool
    # Each party plays its own copy of the zone's rooms (see instances.py).
    instance: bool = False


class ZoneDefinition(WorldDefinition):
    rules: ZoneRules
