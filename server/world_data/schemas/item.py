from typing import Literal, get_args

from pydantic import NonNegativeInt, PositiveInt, field_validator

from .base import WorldDefinition, WorldId


ItemRarity = Literal["poor", "common", "uncommon", "rare", "epic", "legendary"]
RARITIES = get_args(ItemRarity)
# Keep the original inventory digits for existing species and equipment.
RARITY_CODES = {"poor": 1, "common": 2, "uncommon": 6, "rare": 3, "epic": 4, "legendary": 5}


class ItemDefinition(WorldDefinition):
    rarity: ItemRarity | None = None
    price: NonNegativeInt | None = None
    # Gold per unit paid by innkeepers. Omitted items cannot be sold.
    sell_price: PositiveInt | None = None
    # 16 rows of 16 characters, "#" for a lit pixel: the cartridge's 16x16
    # icon on the gear page and in the bag.
    icon: list[str] | None = None

    @field_validator("icon")
    @classmethod
    def sixteen_by_sixteen(cls, rows):
        if rows is not None and (len(rows) != 16 or any(len(r) != 16 or set(r) - set("#.") for r in rows)):
            raise ValueError("icon must be 16 rows of 16 '#' or '.' characters")
        return rows

    @property
    def rarity_code(self) -> int:
        return RARITY_CODES[self.rarity] if self.rarity else 0

    @property
    def rarity_rank(self) -> int:
        return RARITIES.index(self.rarity) + 1 if self.rarity else 0


GearSlot = Literal["head", "chest", "legs", "feet", "hands", "neck", "weapon"]
GearStat = Literal["strength", "agility", "intelligence", "will", "stamina", "luck"]


class GearDefinition(ItemDefinition):
    """Something a hero wears or wields in one of the eight gear slots."""
    slot: GearSlot
    level: PositiveInt = 1
    durability: PositiveInt = 20
    bonuses: dict[GearStat, int] = {}


class WeaponDefinition(GearDefinition):
    slot: GearSlot = "weapon"
    attack: PositiveInt


class ArmorDefinition(GearDefinition):
    slot: GearSlot = "chest"
    defense: PositiveInt


class ConsumableDefinition(ItemDefinition):
    heal_amount: PositiveInt
    ingredient_id: WorldId | None = None
    will_bonus: NonNegativeInt = 0
