"""Lelia's money: copper, silver and gold. 100 copper make a silver and 100
silver a gold. Heroes keep one total in copper (characters.copper)."""


def coins(copper: int, *, short: bool = False) -> str:
    """'2g 5s 40c', or '0c'. `short` drops the spaces ('2g5s40c')."""
    gold, rest = divmod(copper, 10000)
    silver, copper = divmod(rest, 100)
    parts = [f"{gold}g"] if gold else []
    if silver:
        parts.append(f"{silver}s")
    if copper or not parts:
        parts.append(f"{copper}c")
    return ("" if short else " ").join(parts)
