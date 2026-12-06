"""Text maps shared by the server and the ROM build (see content/maps/README.md)."""

from dataclasses import dataclass
from pathlib import Path

COLUMNS = 20
ROWS = 11
MAX_X = 152
MAX_Y = 80
STRIDE = 4
# The hero bitmap covers five columns and seven rows from its (x, y) corner.
HERO_WIDTH = 5
HERO_HEIGHT = 7
WALKABLE = frozenset(".:S")
LEGEND = frozenset(".:S#T~FdgX")
MAPS_DIR = Path(__file__).resolve().parent.parent / "content" / "maps"


@dataclass(frozen=True)
class GameMap:
    name: str
    rows: tuple[str, ...]

    @classmethod
    def load(cls, path: Path) -> "GameMap":
        rows = tuple(path.read_text(encoding="ascii").splitlines())
        if len(rows) != ROWS or any(len(row) != COLUMNS for row in rows):
            raise ValueError(f"{path} must be {COLUMNS} characters wide and {ROWS} rows tall")
        unknown = set("".join(rows)) - LEGEND
        if unknown:
            raise ValueError(f"{path} uses unknown tiles: {''.join(sorted(unknown))}")
        return cls(path.stem, rows)

    def walkable(self, x: int, y: int) -> bool:
        """True when every tile under the hero's 5x7 box can be walked on."""
        if not (0 <= x <= MAX_X and 0 <= y <= MAX_Y):
            return False
        return all(
            self.rows[row][column] in WALKABLE
            for row in range(y // 8, (y + HERO_HEIGHT - 1) // 8 + 1)
            for column in range(x // 8, (x + HERO_WIDTH - 1) // 8 + 1)
        )

    def spawn_points(self) -> list[tuple[int, int]]:
        """Walkable grid positions, nearest the map's S tiles first."""
        marks = [(column * 8, row * 8) for row, line in enumerate(self.rows)
                 for column, tile in enumerate(line) if tile == "S"]
        if not marks:
            raise ValueError(f"map {self.name} has no S spawn tile")
        center_x = sum(x for x, _ in marks) / len(marks)
        center_y = sum(y for _, y in marks) / len(marks)
        points = [(x, y) for y in range(0, MAX_Y + 1, STRIDE)
                  for x in range(0, MAX_X + 1, STRIDE) if self.walkable(x, y)]
        return sorted(points, key=lambda p: ((p[0] - center_x) ** 2 + (p[1] - center_y) ** 2, p))


TRAINING_GROUNDS = GameMap.load(MAPS_DIR / "training_grounds.txt")
TRAINING_SPAWNS = TRAINING_GROUNDS.spawn_points()
