# Working in this repo

Paralellia is a fantasy MMORPG for the Intellivision, played online
through FujiNet. Read `README.md`, then `docs/PROTOCOL.md` before changing
anything that crosses the network.

## Who owns what

- **Server (`server/`)**: Roger. Changes are welcome but go through a pull
  request he reviews.
- **Client (`client/`) and game design**: Caleb, working with Claude.
  Caleb's design document lives at `docs/GDD.docx` once added; he is its
  only editor.
- **Maps (`maps/`)**: shared. The server reads them at startup and
  `tools/build_map.py` turns them into ROM data.

## Rules

- Work on a branch and open a pull request. Never push to `main`.
- Any change to a route or reply format updates `docs/PROTOCOL.md` in the
  same pull request.
- Keep the older routes (`/room`, `/v2/room`, `/position`) working until
  Roger retires them; old ROMs still use them.
- Don't commit `server/db.sqlite3` changes made while testing. Use
  `INTV_DB_PATH=/tmp/test.db` for a throwaway database.
- After editing a map, run `python3 tools/build_map.py` and rebuild the ROM.
- After editing `client/source/*.bas`, rebuild the ROM and commit the new
  `client/intv-fujinet-controller.bin` and `.cfg` together.

## Intellivision limits to respect

- 8-bit RAM is nearly full (220 of 228 bytes). Reuse variables or move
  data into 16-bit variables before adding arrays.
- Code lives at $5000–$6FFF and $A000–$BFFF (`ASM ORG $A000` in the
  source). Never let it reach $7000 (the EXEC probes it at boot and the
  game shows a magenta screen) or $9C00–$9F3F (the FujiNet mailbox).
- Don't use `OPTION MAP 2` or higher: its ECS bootstrap hook at $4800
  hangs the bundled Mini EXEC.
- Every `PRINT AT` must stay within its row and below position 240;
  writing past the screen corrupts RAM.
- 8 hardware sprites, 64 GRAM cards (0–23 in use; see the comment by the
  `DEFINE` calls), 16 colors.
