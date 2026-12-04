# Local FastAPI server

The Intellivision MMORPG server exposes a health check and a SQLite-backed
launch counter. There is no character storage or multiplayer logic yet.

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
for API-only testing instead of killing an unrelated process. The prebuilt
ROM still expects port 8000; use that port for end-to-end testing.

## Start the client after the server is healthy

Leave FastAPI running after the health check succeeds. In a second terminal,
from the repo root, run `./client/run.sh`. It starts the FujiNet network
adapter, not this FastAPI server. If the ROM started before the server,
restart the ROM after FastAPI is healthy.

## Launch counter

- `POST /launch-count` adds one to the counter and returns the updated count as
  plain text. The ROM calls it once per startup through FujiNet and displays
  the reply. Repeating the POST counts another launch.
- `GET /launch-count` reads the current count without incrementing it.
- The default database is `server/db.sqlite3`. Set `INTV_DB_PATH` to
  use another file. Both endpoints create the database if it's missing.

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
