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
No Docker, AWS, or Allendrial setup is needed. Don't commit `.venv/` or
`__pycache__/`.

## World initialization

Each Uvicorn worker loads the YAML definitions, builds a read-only registry,
and validates every cross-reference during FastAPI startup. The worker starts
serving requests only after all three steps succeed. The startup log includes
the resolved directory, counts by category, and elapsed time. A missing world
directory, invalid file, duplicate ID, or broken reference causes startup to
fail with the underlying diagnostic.

`WORLD_PATH` selects the directory. Unset or empty uses the top-level `world/`
beside `server/`. Relative paths resolve from the repository or packaged release
root. For a container, mount the world directory and set an absolute path such
as `WORLD_PATH=/data/paralellia/world`. Restart workers to pick up edited files.

During the lifespan, `app.state.world` holds the validated `WorldRegistry`.
FastAPI handlers can request `world: Annotated[WorldRegistry, Depends(get_world)]`
using `world_data.dependencies.get_world`. Other game systems can accept that
same registry as an argument. Before accepting requests the server also compiles
`app.state.areas` from its numbered maps. Movement, map packets, gate crossings,
and the dashboard atlas use this read-only snapshot. A realm requires area 1
for new heroes and older cartridges. Shutdown releases both snapshots.
Tools can call `world_data.initialization.initialize_world(path)` independently.
An explicit path takes precedence over `WORLD_PATH`.

### Publish a world content change

1. Add definitions and references in the top-level `world/` tree. Follow the
   [authoring guide](../world/README.md#add-a-definition) and run its
   [offline validation command](../world/README.md#validating-world-relationships).
2. Restart the local FastAPI process with the intended `WORLD_PATH`. Check
   `GET /readyz`, then sign in at `/dashboard#overview` to see numbered maps and gate
   connections. The atlas reads the same areas as the game.
3. Point the ROM at that server and re-enter the area. For a new room, walk
   the outbound and return gates. For new artwork, use the [rebuilt cartridge](../client/README.md#add-or-update-sprite-artwork).

## Verify it

In a second terminal:

```sh
curl -fsS http://127.0.0.1:8000/healthz
curl -fsS http://127.0.0.1:8000/readyz
```

Liveness returns HTTP 200 with `{"status":"ok"}`. Readiness checks the world
registry and PostgreSQL write access. It returns HTTP 200 with `{"status":"ready"}`
or HTTP 503 if either is unavailable. Open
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

The standalone world loader in `world_data/loader.py` validates authored YAML
with the models in `world_data/schemas/`. The registry in `world_data/registry.py`
indexes that snapshot by permanent ID for read-only lookups. The validator in
`world_data/validator.py` checks relationships in the registry and reports
broken references with their source files. See the [validation example and test command](../world/README.md#validating-world-relationships).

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
- `POST /v1/map` returns the saved area's layout from the configured world’s numbered YAML maps.
  Restart the realm to publish map edits. The next entry fetches the new layout.
- `POST /v1/figures/{area}` returns that area's static NPC and monster placements
  using the figure codes the ROM can draw.
- `POST /v1/play/{area}` polls the area's roster. Adding `/{x}/{y}` requests a
  move to the reported position. PostgreSQL stores the hero's area and coordinates.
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

## Realm dashboard

FastAPI serves the React dashboard and its Press Start 2P font at `/dashboard`.
Visitors can read **Lore** at `#lore` or `#lore/<chapter>` and browse **Armory**.
The readings are in `dashboard/src/lore.mjs`. Rebuild the bundle after editing.
All other tabs require a staff account. The server checks access to the snapshot
and each private resource, including the backlog, reports and screenshots.
Only explicitly listed shared assets are public. Files committed to a public
repository are still public there. Keep sensitive material out of the repository.

For staff, **Overview** polls `GET /v1/dashboard` every five seconds. The roster counts active heroes across every area using the same ten-second
activity window as the ROM. The atlas shows each area and its gate connections together. Select a
hero in the roster to highlight their position as they move across rooms. **Last Git restart** shows
elapsed time and links to the deployed commit. Hover over the time for the
exact UTC timestamp. A deployment publishes its restart record after readiness
succeeds. An ordinary service restart preserves the previous deployment time.

**Database** requires Admin or Owner and fetches a collection only when opened. The read-only endpoint is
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

## Dashboard staff access

Create a Google OAuth web client with the exact HTTPS dashboard origin as an
authorized JavaScript origin. Set `INTV_GOOGLE_CLIENT_ID` to its public client ID
and `INTV_DASHBOARD_OWNER_EMAIL` to the initial Gmail or Workspace email in
the realm service and migration environment. No client secret is used. Run
`python migrate.py` before starting the API. The migration seeds one owner
only when none exists. Changing the setting later does not transfer ownership.
The reverse proxy must preserve Host and forward the HTTPS scheme.

Sign in at `/dashboard#sign-in`. Under **Staff**, the Owner can add an email or
change its role with **Save access**, revoke access and review recent activity.
For Google apps in Testing, also add the account under Google Auth Platform →
Audience → Test users if required. The first verified login links the Google
account ID to that address. Role changes terminate the affected sessions.
Moderators can read Overview, Features, Playtesting and Analytics. Admins and the Owner can also read Database
and manage Beta keys. Sessions expire after 15 minutes without an active private API
request or eight hours total. Automatic snapshot polls and asset loads do not extend a session. Sign out before leaving a shared device.

On installations without Google only, `INTV_BETA_ADMIN_SHA256` (the lowercase
SHA-256 hex digest of a random administrator password) enables legacy Admin
access. Google configuration disables both password login and bearer access.
With neither setting, all private routes are disabled.

## Beta keys

Open `/dashboard#beta-keys` over HTTPS. Key values appear only after creation or
regeneration. Check the tester list before retrying an interrupted request.
Use `beta_keys.py --help` for the server CLI.

## Analytics

Open `/dashboard#analytics` as a signed-in staff member. It shows
players online and active, play time and session length, day 1/7/30
retention by the day players started, the new-player funnel, where players
who stopped were (level, room, open quest), classes, time to each level,
rooms, quests, the economy and every player. Data is recorded by database
triggers (migration 037) and by combat for monster kills (migration 045).
Kills count for the hero who lands the final hit. Days are counted in
`INTV_ANALYTICS_TZ` (default `America/New_York`). Detailed events are kept
for 180 days, then folded into daily totals; sessions and room time are kept.

To host the [web player](../client/web/README.md) on the realm, build it
with `python3 tools/build_web.py --realm https://your-realm.example`.
Publish only the contents of `build/lelia-play/` to a dedicated directory
readable by the API. Set `INTV_WEB_PLAYER_DIR` to its absolute path and
restart. The player is served at `/v1/web/`. Update the static files separately
when the cartridge or web client changes.

## Allendrial operations

Caddy accepts public HTTPS on TCP 443 and forwards game and dashboard requests
to the `paralellia.service` system service at `127.0.0.1:18401`. The live realm
uses PostgreSQL over a private Unix socket. Its data and credentials live
outside the checkout.

The user timer `paralellia-deploy.timer` fetches `origin/main` every minute.
Changes under `server/` or `world/`, including deletions, trigger deployment.
The deploy script archives both directories and `client/source/fujinet-controller.bas`
for the chat and item rarity tests. Client-only changes do not trigger deployment.
It runs migrations and integration tests on disposable PostgreSQL databases, then migrates the
live realm, switches the release, and restarts FastAPI. It records the SHA after
`/readyz` succeeds.
If readiness fails, it restores the previous compatible release.

When the deployment script itself changes, install the new runner on Allendrial.
The timer runs an installed copy independently of the release. Ordinary
`world/` edits are picked up by the existing timer. To update the runner,
use the updated checkout on Allendrial as the deployment user:

```sh
deploy_bin="$HOME/.local/share/paralellia/bin/deploy"
install -m 0755 server/deploy/deploy "$deploy_bin.next" && mv -T "$deploy_bin.next" "$deploy_bin"
systemctl --user start paralellia-deploy.service
```

The user timer `paralellia-backup.timer` runs daily at 03:20 UTC. It restores
each custom-format `pg_dump` into a disposable database before placing the
verified dump in `~/.local/share/paralellia/backups/` for the deployment user.

Run these on Allendrial as the deployment user:

```sh
systemctl --user list-timers paralellia-deploy.timer paralellia-backup.timer
journalctl -u paralellia.service -n 50
journalctl --user -u paralellia-deploy.service -u paralellia-backup.service -n 50
cat ~/.local/share/paralellia/deployed
```


While staff are signed in, in-page notifications announce new registrations,
characters entering the room, and server restarts. The first snapshot sets the
baseline. Subsequent five-second polls compare a rolling window of 128 recent
game events and the running service instance. Registrations are anonymous.
