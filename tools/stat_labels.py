"""Compile the two character-sheet pages' half-width labels into spare GRAM cards."""

# Five rows of three ink bits. Each letter occupies four pixels including spacing.
FONT = {
    " ": (0, 0, 0, 0, 0), "A": (2, 5, 7, 5, 5), "C": (3, 4, 4, 4, 3),
    "D": (6, 5, 5, 5, 6), "E": (7, 4, 6, 4, 7), "G": (3, 4, 5, 5, 3),
    "H": (5, 5, 7, 5, 5), "I": (7, 2, 2, 2, 7), "K": (5, 5, 6, 5, 5),
    "L": (4, 4, 4, 4, 7), "M": (5, 7, 7, 5, 5), "N": (5, 7, 7, 7, 5),
    "O": (2, 5, 5, 5, 2), "R": (6, 5, 6, 5, 5), "S": (3, 4, 2, 1, 6),
    "T": (7, 2, 2, 2, 2), "U": (5, 5, 5, 5, 7), "W": (5, 5, 7, 7, 5),
    "Y": (5, 5, 2, 2, 2),
}

# Same row order as the authenticated /v1/sheet pages.
PAGES = (
    ("HEALTH", "STRENGTH", "AGILITY", "INTELLIGENCE", "WILL", "STAMINA", "LUCK"),
    ("ARMOR", "DAMAGE RATE", "HIT RATE", "CRITICAL STRIKE", "DODGE", "RESIST MAGIC", "SKILL CHANCE"),
)


def compile_labels() -> str:
    load = ["load_sheet_labels: PROCEDURE"]
    data = ["sheet_labels:"]
    art = []
    for page, labels in enumerate(PAGES):
        tiles = {}
        for label in labels:
            if len(label) > 16:
                raise ValueError(f"Stat label exceeds eight cards: {label}")
            cards = []
            for offset in range(0, 16, 2):
                pair = label.ljust(16)[offset:offset + 2]
                if pair == "  ":
                    cards.append("0")
                else:
                    slot = tiles.setdefault(pair, 26 + len(tiles))
                    cards.append(f"${0x800 + slot * 8 + 7:04X}")
            data.append("    DATA " + ",".join(cards) + "   ' " + label)
        if len(tiles) > 38:
            raise ValueError("Character sheet exceeds the 38 spare GRAM cards")
        load.append("    IF #sheet_page = 0 THEN" if page == 0 else "    ELSE")
        for i, pair in enumerate(tiles):
            if i % 12 == 0:
                bitmap = f"sheet_font_{page}_{i}"
                load.extend([f"        DEFINE {26 + i},{min(12, len(tiles) - i)},{bitmap}", "        WAIT"])
                art.append(bitmap + ":")
            a, b = pair
            pixels = [0, *((left << 5) | (right << 1) for left, right in zip(FONT[a], FONT[b])), 0, 0]
            art.extend(f'    BITMAP "{row:08b}"' for row in pixels)
    return "\n".join([*load, "    END IF", "    RETURN", "END", *data, *art, ""])
