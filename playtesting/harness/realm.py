"""Loopback-only ASGI observer. Never record request bodies or registration replies."""
import asyncio
from hashlib import sha256
import secrets
from tempfile import NamedTemporaryFile
import json
import os
from pathlib import Path
import sys
from urllib.parse import parse_qs
import time
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[2]
for key in ("PGHOSTADDR", "PGSERVICE", "PGOPTIONS"):
    os.environ.pop(key, None)
STATE = ROOT / "playtesting/state/local"
AUDIENCE = os.environ.get("QA_AUDIENCE") == "1"
PORT = 28744 if AUDIENCE else 28743
LOG = ROOT / "playtesting/logs" / ("audience.jsonl" if AUDIENCE else "requests.jsonl")
sys.path.insert(0, str(ROOT / "server"))
os.environ.update(INTV_DATABASE_URL=make_conninfo(host=str(STATE), port=55374,
                  dbname="audience" if AUDIENCE else "field"),
                  INTV_REALMS_PATH=str(STATE / "no-external-realms.json"),
                  INTV_REALM_NAME="PLAYTEST", WORLD_PATH=str(ROOT / "world"))
from main import app
import uvicorn


async def observe(scope, receive, send):
    if scope["type"] != "http":
        return await app(scope, receive, send)
    start = time.monotonic()
    path = scope["path"]
    query = scope["query_string"].decode("ascii", "replace")
    hero = parse_qs(query).get("h", [""])[0]
    fault = STATE / ("fault-" + hero) if not AUDIENCE and hero.isalnum() and len(hero) <= 10 else None
    action = ""
    if path.startswith("/v1/play/") and path.count("/") == 5 and fault and fault.exists():
        action = fault.read_text().strip()
        fault.unlink()
    record = dict(t=round(time.time(), 3), path=path, query=query if path.startswith("/v1/") else "")
    if action:
        record["fault"] = action

    async def capture(message):
        if message["type"] == "http.response.start":
            record["status"] = message["status"]
            if action == "delay":
                await asyncio.sleep(0.65)
        elif message["type"] == "http.response.body":
            if action == "invalid":
                message["body"] = b"?" * len(message["body"])
            if scope["method"] == "POST" and path.startswith(("/v1/play/", "/v1/screen/", "/v1/talk/", "/v1/accept/", "/v1/quest", "/v1/home", "/v1/journal", "/v1/discovery")):
                body = message["body"]
                if body.isascii() and b"\x00" not in body:
                    record["reply"] = body[:255].decode("ascii")
            record["ms"] = round((time.monotonic() - start) * 1000, 2)
            with LOG.open("a") as file:
                print(json.dumps(record), file=file)
        await send(message)
    await app(scope, receive, capture)


if __name__ == "__main__":
    # Keep the lab independent of real staff credentials. Rotate on each start.
    os.environ.pop("INTV_GOOGLE_CLIENT_ID", None)
    password = secrets.token_urlsafe(32)
    os.environ["INTV_BETA_ADMIN_SHA256"] = sha256(password.encode()).hexdigest()
    with NamedTemporaryFile(dir=STATE, mode="w", delete=False) as file:
        file.write(password)
    Path(file.name).replace(STATE / f"dashboard-{PORT}.key")
    uvicorn.run(observe, host="127.0.0.1", port=PORT, access_log=False)
