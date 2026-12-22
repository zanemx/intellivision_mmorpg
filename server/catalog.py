"""Explicit administrator projections for browsing the realm. Never expose login material."""
from typing import Literal

Collection = Literal["characters", "profiles", "positions", "colors", "presence", "migrations"]
PAGE_SIZE = 10

# All relation names, columns and sort keys are fixed by the server.
QUERIES = {
    "profiles": ("players", """
        SELECT h.name FROM players p LEFT JOIN characters h ON h.player_id = p.player_id AND h.active
        ORDER BY p.player_id
    """),
    "positions": ("player_positions", """
        SELECT h.name, p.x, p.y FROM player_positions p
        LEFT JOIN characters h ON h.player_id = p.player_id AND h.active ORDER BY p.player_id
    """),
    "colors": ("player_colors", """
        SELECT h.name, c.slot FROM player_colors c
        LEFT JOIN characters h ON h.player_id = c.player_id AND h.active ORDER BY c.player_id
    """),
    "presence": ("room_presence", """
        SELECT h.name, r.last_seen FROM room_presence r
        LEFT JOIN characters h ON h.player_id = r.player_id AND h.active ORDER BY r.player_id
    """),
    "migrations": ("schema_migrations", "SELECT version FROM schema_migrations ORDER BY version"),
}
