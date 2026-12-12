"""Write the intro story into the ROM source.

Edit PAGES below (a header and eight lines per page, each at most 20
characters), then run `python3 tools/story.py` and rebuild with
`tools/build_rom.py`. Headers are centred; lines are left-aligned.
"""
from pathlib import Path
import re

SOURCE = Path(__file__).resolve().parent.parent / "client" / "source" / "fujinet-controller.bas"

PAGES = [
 ("PARALELLIA", ["BEYOND OUR WORLD", "LIES PARALELLIA,", "A REALM OF LEGEND.", "",
                 "AS THE AGE OF REASON", "GREW, DOUBT DROVE", "THE FOLK OF OLD LORE", "FROM OUR WORLD."]),
 ("THE LOREFOLK", ["DRAGONS, FAIRIES AND", "CREATURES FROM THE", "TALES OF EVERY LAND", "FLED THERE.", "",
                   "BESIDE HUMANS, ELVES", "AND DWARVES, THEIR", "CULTURES LIVE ON."]),
 ("THE MOTH", ["FEW ON EARTH KNOW", "THIS REALM EXISTS.", "", "ONLY THE MOTH STILL",
               "CARRIES MESSAGES", "BETWEEN THE REALM OF", "THE REAL AND", "PARALELLIA."]),
 ("THE CRIMSON FOREST", ["THE WIZARD CROWVEL", "HAS TAKEN THE SOUTH", "OF THE KINGDOM OF",
                         "THE CRIMSON FOREST.", "", "FINKEEP CASTLE IS", "THE LAST STAND.", ""]),
 ("YOUR STORY", ["ADVENTURERS ARE", "NEEDED.", "", "YOUR HERO BEGINS IN",
                 "THE TRAINING", "GROUNDS OUTSIDE", "FINKEEP.", ""]),
]


def story_block() -> str:
    lines = ["story_text:"]
    for header, rows in PAGES:
        if len(rows) != 8 or len(header) > 20:
            raise SystemExit(f"{header!r}: each page needs a header and exactly 8 lines")
        for row in [header.center(20).rstrip()] + rows:
            if len(row) > 20 or '"' in row:
                raise SystemExit(f"{row!r}: lines are at most 20 characters, no double quotes")
            lines.append(f'    DATA PACKED "{row.ljust(20)}"')
    return "\n".join(lines) + "\n\n"


def main() -> None:
    text = SOURCE.read_text()
    text = re.sub(r"CONST STORY_PAGES = \d+", f"CONST STORY_PAGES = {len(PAGES)}", text)
    start = text.index("story_text:\n")
    end = text.index("\' ---- Character slots ----", start)
    SOURCE.write_text(text[:start] + story_block() + text[end:])
    print(f"wrote {len(PAGES)} story pages to {SOURCE.name}")


if __name__ == "__main__":
    main()
