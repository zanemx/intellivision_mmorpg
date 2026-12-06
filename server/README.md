# Local FastAPI server

The Intellivision MMORPG server exposes a health check and uses PostgreSQL to store
player identities, characters, avatar positions, and room presence.

## Start it

You need Python 3 with the `venv` module. From the repo root:

```sh
cd server
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export INTV_DATABASE_URL='dbname=paralellia'  # local DB owned by the connecting role
.venv/bin/python migrate.py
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
curl -fsS http://127.0.0.1:8000/readyz
```

Liveness returns HTTP 200 with `{"status":"ok"}`. Readiness checks PostgreSQL write
access and returns HTTP 200 with `{"status":"ready"}` or HTTP 503 if unavailable. Open
[Swagger UI](http://127.0.0.1:8000/docs) to try the endpoint or
[OpenAPI JSON](http://127.0.0.1:8000/openapi.json) to see the schema.
The server binds to localhost, so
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

## Start the client after the server is ready

Leave FastAPI running after the readiness check succeeds. In a second terminal,
from the repo root, run `./client/run.sh`. It starts the FujiNet network
adapter, not this FastAPI server. The ROM retries its position load when the server becomes available.

## Realms, characters and the training grounds

The current ROM uses the `/v1` routes, documented byte by byte in
[docs/PROTOCOL.md](../docs/PROTOCOL.md):

- `POST /v1/realms` is the master list of servers. Without
  `server/realms.json` it lists only this server, named by
  `INTV_REALM_NAME` (default `FINKEEP`). Copy `realms.example.json` to
  `realms.json` to list more, and point `INTV_REALMS_PATH` elsewhere if
  needed.
- `POST /v1/characters` lists the player's characters, and
  `POST /v1/characters/{gender}/{race}/{class}/{spec}/{name}` creates one
  (currently one per player) with the full starting stat sheet.
- `GET /v1/armory/{name}` returns a character sheet as JSON for web pages.
- `POST /v1/room` joins or polls the training grounds. Each eight-byte record
  contains a color slot, coordinates and a class digit. The caller appears first.
- `POST /v1/room/{x}/{y}` saves a legal four-pixel step and returns the roster.
  The server checks the map in `maps/training_grounds.txt` and restores a
  returning character's saved position. Restart the server after editing a map.
- A room holds 15 heroes. A full room replies `FULL`, and an inactive player's
  slot becomes available after ten seconds.

## Player storage

- `POST /v1/players` creates a player and returns a 32-character private token.
  PostgreSQL stores the token's SHA-256 hash. Run migrate.py before starting each release.
  Keep live data and database credentials outside the checkout.

## Starting it with Claude Code

Open Claude Code in the repo and paste:

> Read server/README.md. Help me start the local FastAPI server from the
> server folder. Reuse the existing virtual environment if it exists, and
> check whether this app is already running on port 8000 before starting
> another copy. Keep it bound to 127.0.0.1. Verify GET /readyz and tell me
> the Swagger URL. If I ask to start the full app, leave FastAPI running and
> launch ./client/run.sh in a second terminal after the readiness check. Don't
> change the source.

The FastAPI process and the FujiNet adapter are separate. Starting one does
not start the other.

## Public realm dashboard

Open `/dashboard` for the live map, active roster and realm totals. The page
polls `GET /v1/dashboard` every five seconds. An active player is a character
seen in the training grounds within the server's ten-second presence window.
The React bundle and licensed Press Start 2P font are served by FastAPI.
After changing JSX, run `npm ci && npm run build` from `server/dashboard`
and commit the updated bundle.

The **Database** tab at `/dashboard#database` lists public realm records in pages of ten.
It reads `GET /v1/dashboard/database/{collection}?page=1`. The overview loads these
records only when a spectator opens the Database tab. Registration entries expose
only the associated character name, if any.
