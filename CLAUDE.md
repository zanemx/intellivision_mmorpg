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
- After editing `client/source/*.bas`, rebuild with `tools/build_rom.py`
  (never by calling IntyBASIC directly) and commit the new
  `client/intv-fujinet-controller.bin` and `.cfg` together.

## Intellivision limits to respect

- The ROM uses JLP RAM. Put new arrays and most new variables in 16-bit
  (`#name`) form so they land in JLP RAM ($8040-$9BFF, about 7,000 words).
  8-bit scratch RAM is 78 of 228 bytes; keep it for hot scalars.
- `tools/build_rom.py` stops IntyBASIC's startup from clearing JLP RAM past
  $9BFF (doing so erases the FujiNet mailbox) and adds `fujinet = 1` to the
  `.cfg` so the cartridge keeps the mailbox inside JLP's window.
- Code lives at $5000–$6FFF and $A000–$BFFF (`ASM ORG $A000` in the
  source). Never let it reach $7000 (the EXEC probes it at boot and the
  game shows a magenta screen) or $9C00–$9F3F (the FujiNet mailbox).
- Don't use `OPTION MAP 2` or higher: its ECS bootstrap hook at $4800
  hangs the bundled Mini EXEC.
- Every `PRINT AT` must stay within its row and below position 240;
  writing past the screen corrupts RAM.
- 8 hardware sprites, 64 GRAM cards (0–23 in use; see the comment by the
  `DEFINE` calls), 16 colors.
