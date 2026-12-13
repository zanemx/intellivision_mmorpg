from typing import Literal, get_args

from pydantic import NonNegativeInt, PositiveInt

from .base import WorldDefinition, WorldId


ItemRarity = Literal["poor", "common", "rare", "epic", "legendary"]
RARITIES = get_args(ItemRarity)


class ItemDefinition(WorldDefinition):
    rarity: ItemRarity | None = None
    price: NonNegativeInt | None = None

    @property
    def rarity_code(self) -> int:
        return RARITIES.index(self.rarity) + 1 if self.rarity else 0


class WeaponDefinition(ItemDefinition):
    attack: PositiveInt


class ArmorDefinition(ItemDefinition):
    defense: PositiveInt


class ConsumableDefinition(ItemDefinition):
    heal_amount: PositiveInt
    ingredient_id: WorldId | None = None
    will_bonus: NonNegativeInt = 0
