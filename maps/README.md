# Maps

Each map is a plain text file, 20 characters wide and 11 rows tall. One
character is one 8×8 background tile on the Intellivision screen. The 12th
screen row is reserved for the status bar.

Edit a map in any text editor, then rebuild the ROM data with:

```sh
python3 tools/build_map.py
```

That regenerates `client/source/map_data.bas`. The server reads the `.txt`
file directly when it starts, so restart FastAPI after a change.

## Legend

| Char | Tile | Walkable |
| --- | --- | --- |
| `.` | Open ground (black) | yes |
| `:` | Flagstone path | yes |
| `S` | Spawn point (drawn as path) | yes |
| `#` | Castle wall | no |
| `T` | Tree | no |
| `~` | Water | no |
| `F` | Fountain | no |
| `d` | Door into the keep (future exit) | no |
| `g` | Gate to the city (future exit) | no |

New players appear at the `S` tiles first, then at the nearest open
ground. `courtyard.txt` is the starting area inside the castle, which sits
in the middle of the city.
