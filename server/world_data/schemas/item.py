from pydantic import NonNegativeInt, PositiveInt

from .base import WorldDefinition


class ItemDefinition(WorldDefinition):
    price: NonNegativeInt | None = None


class WeaponDefinition(ItemDefinition):
    attack: PositiveInt


class ArmorDefinition(ItemDefinition):
    defense: PositiveInt


class ConsumableDefinition(ItemDefinition):
    heal_amount: PositiveInt
