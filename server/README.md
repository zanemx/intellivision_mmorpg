# Local FastAPI server

The Intellivision MMORPG server exposes a health check and uses SQLite to store
player identities, avatar positions, room presence, and launch counts.

## Start it

You need Python 3 with the `venv` module. From the repo root:

```sh
cd server
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Leave that terminal open. Press **Ctrl+C** to stop the server. On subsequent
runs, enter `server/` and rerun the last command. Reinstall requirements if
they change. To reload automatically during development, append `--reload`.
No Docker, AWS, or IronForge setup is needed. Don't commit `.venv/` or
`__pycache__/`.

## Verify it

In a second terminal:

```sh
curl -fsS http://127.0.0.1:8000/healthz
```

Expect HTTP 200 and `{"status":"ok"}`. Open
[Swagger UI](http://127.0.0.1:8000/docs) to try the endpoint or
[OpenAPI JSON](http://127.0.0.1:8000/openapi.json) to see the schema.
The route is `/healthz`, not `/health`. The server binds to localhost, so
another machine can't reach it by default.

If port 8000 is already in use, check `/healthz` and `/docs` first. Reuse the
existing process if it's this app. Otherwise choose an unused port (such as 8001)
and pass the matching origin to the client with `--server`.

For two computers on a trusted LAN, bind to the server machine's LAN IP:

```sh
.venv/bin/python -m uvicorn main:app --host 192.168.1.20 --port 8000
```

Replace the example IP with the host's address and use
`./client/run.sh --server http://192.168.1.20:8000` on both machines. Allow
the clients to reach that port. Use HTTPS for connections over an untrusted
network because player credentials are bearer tokens.

## Start the client after the server is healthy

Leave FastAPI running after the health check succeeds. In a second terminal,
from the repo root, run `./client/run.sh`. It starts the FujiNet network
adapter, not this FastAPI server. The ROM retries its position load when the server becomes available.

## Realms, characters and the training grounds

The current ROM uses the `/v3` routes, documented byte by byte in
[docs/PROTOCOL.md](../docs/PROTOCOL.md):

- `POST /v3/realms` is the master list of servers. Without
  `server/realms.json` it lists only this server, named by
  `INTV_REALM_NAME` (default `FINKEEP`). Copy `realms.example.json` to
  `realms.json` to list more, and point `INTV_REALMS_PATH` elsewhere if
  needed.
- `POST /v3/characters` lists the player's characters, and
  `POST /v3/characters/{gender}/{race}/{class}/{spec}/{name}` creates one
  (currently one per player) with the full starting stat sheet.
- `GET /armory/{name}` returns a character sheet as JSON for web pages.
- `POST /v3/room` and `/v3/room/{x}/{y}` work like `/v2/room` but use the
  map in `maps/training_grounds.txt`: steps into walls or longer than one
  step are ignored, and each record ends with the hero's class digit.

The map loads when the server starts, so restart it after editing a map.

## Players, positions and launch counter

- `POST /players` creates a player with a unique integer ID and returns a
  32-character private token as plain text. SQLite stores the token's SHA-256 hash.
- `POST /v2/room` joins or polls the room using the raw player token.
  `POST /v2/room/{x}/{y}` commits a move and returns the same roster.
  Each seven-byte record contains a palette slot (`A`–`O`) and two
  three-digit coordinates. The caller is first. Each of the 15 slots is
  unique among active players. The server remembers a returning player's
  color and selects a free one if another active player has claimed it.
- New players spawn apart, starting near (76, 40). A lease expires ten
  seconds after the last check-in. A full room returns the text `FULL`
  to the new ROM, which shows a message and retries. Rejoining restores
  the saved position. The older `/room` routes still return the original
  one-peer reply for earlier ROMs.
- `POST /position` takes the raw player token and returns the saved position.
  New players and existing profiles with no saved movement start at (76, 40).
- `POST /position/{x}/{y}` takes the same token and saves absolute coordinates
  for that player. The 5×7 avatar uses the existing play area, x = 0–152 and y = 0–80.
  Both position routes return six ASCII digits, e.g. `076040`. An identical
  save can safely be retried after a lost reply.
- `POST /launch-count` takes the raw ASCII token in the request body. The
  server resolves it to the player ID and increments both the player's launches
  and the global counter in one transaction. Missing or unknown tokens receive
  HTTP 401. A successful response contains the updated global count as plain text.
  The ROM calls it once per startup through FujiNet in the background. Repeating the POST counts another launch.
- `GET /launch-count` reads the current count without incrementing it.
- The default database is `server/db.sqlite3`. Set `INTV_DB_PATH` to
  use another file. The API creates missing tables automatically.
  The existing global total is preserved when upgrading, and historical launches have no player attribution.

A SQLite file committed to GitHub is a **snapshot**, not live synchronization.
If you share it in Git, stop writes before committing it and take turns
updating it; don't try to merge two binary snapshots. Separate checkouts
running their own server count separately until they pull a newer snapshot.

## Starting it with Claude Code

Open Claude Code in the repo and paste:

> Read server/README.md. Help me start the local FastAPI server from the
> server folder. Reuse the existing virtual environment if it exists, and
> check whether this app is already running on port 8000 before starting
> another copy. Keep it bound to 127.0.0.1. Verify GET /healthz and tell me
> the Swagger URL. If I ask to start the full app, leave FastAPI running and
> launch ./client/run.sh in a second terminal after the health check. Don't
> change the source or send POST /launch-count just to test the server.

The FastAPI process and the FujiNet adapter are separate. Starting one does
not start the other.
