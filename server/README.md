# Paralellia FastAPI server

The Intellivision MMORPG server exposes a health check and uses PostgreSQL to store
player identities, characters, avatar positions, and room presence.

## Start it

For local development, start with Python 3, the `venv` module, and a running
PostgreSQL instance. Create a dedicated database owned by your development role
(for example, `createdb paralellia` if your local role can create databases).
The example connects over a Unix socket as the current user. From the repo root:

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
from the repo root, run `./client/run.sh --server http://127.0.0.1:8000`
on Linux or `python3 client/play.py --server http://127.0.0.1:8000` on macOS. It starts the FujiNet network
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
- `POST /v1/map` returns the saved area's layout from `content/maps/`.
  Restart the realm to publish map edits. The next entry fetches the new layout.
- `POST /v1/play/{area}` polls the area's roster. Adding `/{x}/{y}` requests a
  four-pixel step. PostgreSQL stores the hero's area and coordinates.
- Gate previews deliver the destination layout. The ROM validates it before
  confirming the crossing. Older cartridges use the original training grounds routes.
- The realm holds 15 active heroes. A full realm replies `FULL`, and an inactive player's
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
> launch the client with `--server http://127.0.0.1:8000` after the readiness check. Don't
> change the source.

The FastAPI process and the FujiNet adapter are separate. Starting one does
not start the other.

## Public realm dashboard

FastAPI serves the React dashboard and its Press Start 2P font at `/dashboard`.
**Overview** polls `GET /v1/dashboard` every five seconds. The roster counts active heroes across every area using the same ten-second
activity window as the ROM. The atlas shows each area and its gate connections together. Select a
hero in the roster to highlight their position as they move across rooms. **Last Git restart** shows
elapsed time and links to the deployed commit. Hover over the time for the
exact UTC timestamp. A deployment publishes its restart record after readiness
succeeds. An ordinary service restart preserves the previous deployment time.

**Database** fetches a collection only when opened. The read-only endpoint is
`GET /v1/dashboard/database/{collection}?page=1`. Pages start at 1 and contain
up to ten rows. The supported collection names are `characters`, `profiles`,
`positions`, `colors`, `presence`, and `migrations`. Character rows expand to
show stats. Profile rows expose the character association and omit login data.
[Live database browser](https://paralellia.73-114-44-177.sslip.io/dashboard#database)

After editing dashboard JSX, run these commands from `server/dashboard/` and
commit the updated bundle alongside the source:

```sh
npm ci
npm run build
```

## Ironforge operations

Caddy accepts public HTTPS on TCP 443 and forwards game and dashboard requests
to the `paralellia.service` system service at `127.0.0.1:18401`. The live realm
uses PostgreSQL over a private Unix socket. Its data and credentials live
outside the checkout.

The user timer `paralellia-deploy.timer` fetches `origin/main` every minute.
Changes under `server/` or `content/`, including deletions, trigger
deployment. It stages the release, runs migrations and integration tests on
disposable PostgreSQL databases, then migrates the live realm, switches the
release, and restarts FastAPI. It records the SHA after `/readyz` succeeds.
If readiness fails, it restores the previous compatible release.

When upgrading Ironforge from the old top-level maps layout, refresh the
timer's installed deploy script once. After the content move lands on
`main`, run these commands from the updated checkout as the deployment user:

```sh
deploy_bin="$HOME/.local/share/paralellia/bin/deploy"
install -m 0755 server/deploy/deploy "$deploy_bin.next" && mv -T "$deploy_bin.next" "$deploy_bin"
systemctl --user start paralellia-deploy.service
```

The user timer `paralellia-backup.timer` runs daily at 03:20 UTC. It restores
each custom-format `pg_dump` into a disposable database before placing the
verified dump in `~/.local/share/paralellia/backups/` for the deployment user.

Run these on Ironforge as the deployment user:

```sh
systemctl --user list-timers paralellia-deploy.timer paralellia-backup.timer
journalctl -u paralellia.service -n 50
journalctl --user -u paralellia-deploy.service -u paralellia-backup.service -n 50
cat ~/.local/share/paralellia/deployed
```


While either dashboard tab is open, in-page notifications announce new registrations,
characters entering the room, and server restarts. The first snapshot sets the
baseline. Subsequent five-second polls compare a rolling window of 128 public
game events and the running service instance. Registrations are anonymous.
