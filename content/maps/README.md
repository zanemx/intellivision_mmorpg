# Maps

Each map is a plain text file, 20 characters wide and 11 rows tall. One
character is one 8×8 background tile on the Intellivision screen. The top
screen row is reserved for the status bar.

Edit the text file and restart the realm. FujiNet fetches the layout on entry
and each time a hero crosses a gate. The cartridge contains the tile artwork.
For a new room, add a text file and an entry in `areas.json`. Each ID from 1
to 99 identifies a saved area. Keep assigned IDs stable across releases.
An exit binds a tile symbol to a destination ID and the hero's landing pixel
coordinates, which must be on a whole card (multiples of 8) so heroes land
on the card grid.

On Ironforge, a change anywhere under `content/` on `main` triggers the deployment timer.
After readiness succeeds, the public dashboard shows the running training
grounds and links to the commit that restarted the realm.
[Realm dashboard](https://paralellia.73-114-44-177.sslip.io/dashboard)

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
| `d` | Door (exit when linked) | no |
| `g` | Gate (exit when linked) | no |
| `X` | Training dummy | no |

New players appear at the `S` tiles first, then at the nearest open
ground. The north gate in the training grounds leads to Finkeep courtyard.
Its south gate leads back.
