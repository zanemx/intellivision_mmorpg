import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi import Depends

from main import create_app
from world_data.dependencies import get_world
from world_data.initialization import initialize_world
from world_data.loader import WorldLoadError
from world_data.registry import DuplicateWorldIdError, WorldRegistry
from world_data.validator import WorldValidationError


ROOT = Path(__file__).resolve().parent.parent
ZONE = "id: camp\nname: Camp\nrules: {combat_allowed: false}\n"


def starting_map(zone_id):
    return (f"id: home\nname: Home\nzone_id: {zone_id}\narea_id: 1\nspawn_points: {{}}\nterrain:\n"
            + '  - "S..................."\n' + '  - "...................."\n' * 10)


async def get_json(app, path):
    """Send an HTTP GET through the application's ASGI routing and dependencies."""
    messages = []

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        messages.append(message)

    scope = {"type": "http", "http_version": "1.1", "method": "GET", "scheme": "http",
             "path": path, "query_string": b"", "headers": []}
    await app(scope, receive, send)
    body = b"".join(message["body"] for message in messages if message["type"] == "http.response.body")
    return messages[0]["status"], json.loads(body)


class WorldStartupTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_default_environment_and_explicit_paths_from_another_cwd(self):
        self.write("zones/camp.yml", ZONE)
        custom = os.path.relpath(self.root, ROOT)
        previous = Path.cwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(self.root)
        with patch.dict(os.environ):
            os.environ.pop("WORLD_PATH", None)
            self.assertEqual(initialize_world().npcs["village_elder"].name, "Village Elder")
            os.environ["WORLD_PATH"] = custom
            with self.assertLogs("uvicorn.error", "INFO") as logs:
                world = initialize_world()
            self.assertEqual(list(world.zones), ["camp"])
            self.assertIn(str(self.root), logs.output[0])
            for category, count in world.counts.items():
                self.assertIn(f"{category}={count}", "\n".join(logs.output))
            self.assertRegex(logs.output[-1], r"complete in \d+\.\d+ ms")
            self.assertIn("iron_sword", initialize_world(ROOT / "world").items)

    async def test_lifespan_publishes_one_registry_for_injected_requests(self):
        source = self.write("zones/camp.yml", ZONE)
        self.write("maps/home.yaml", starting_map("camp"))
        app = create_app()
        seen = []

        @app.get("/test-registry")
        def inspect_registry(world: WorldRegistry = Depends(get_world)):
            seen.append(world)
            return world.zones["camp"].name

        with patch.dict(os.environ, WORLD_PATH=str(self.root)), patch("main.initialize_world", wraps=initialize_world) as init:
            self.assertFalse(hasattr(app.state, "world"))
            async with app.router.lifespan_context(app):
                world = app.state.world
                source.unlink()
                for _ in range(2):
                    self.assertEqual(await get_json(app, "/test-registry"), (200, "Camp"))
                self.assertEqual(seen, [world, world])
                self.assertEqual(await get_json(app, "/healthz"), (200, {"status": "ok"}))
                with patch("main.open_db") as db:
                    self.assertEqual(await get_json(app, "/readyz"), (200, {"status": "ready"}))
                    db.assert_called_once_with(timeout=1)
                with patch.dict(os.environ):
                    os.environ.pop("INTV_DATABASE_URL", None)
                    self.assertEqual(await get_json(app, "/readyz"), (503, {"detail": "Game database unavailable"}))
            init.assert_called_once_with(None)
        self.assertFalse(hasattr(app.state, "world"))
        with patch("main.open_db") as db:
            self.assertEqual(await get_json(app, "/readyz"), (503, {"detail": "World unavailable"}))
            db.assert_not_called()

    async def test_authored_quest_levels_in_server_memory(self):
        expected_levels = {
            "village_request": 1, "copper_mines": 3, "forgotten_ruins": 5, "mountain_expedition": 5,
            "hunt_for_fenris": 5,
            "wolf_problem": 1, "bash_wolf_hunt": 1, "miners_return": 3,
        }
        app = create_app(ROOT / "world")
        async with app.router.lifespan_context(app):
            self.assertEqual(app.state.world.quests["miners_return"].requirements.completed_quest_ids, ("copper_mines",))
            for quest_id, level in expected_levels.items():
                with self.subTest(quest_id=quest_id):
                    self.assertEqual(app.state.world.quests[quest_id].requirements.min_level, level)

    async def test_independent_apps_release_only_their_own_registry(self):
        self.write("one/zones/camp.yml", ZONE)
        self.write("two/zones/lake.yml", ZONE.replace("camp", "lake"))
        self.write("one/maps/home.yml", starting_map("camp"))
        self.write("two/maps/home.yml", starting_map("lake").replace("name: Home", "name: Dock"))
        first = create_app(self.root / "one")
        second = create_app(self.root / "two")
        async with first.router.lifespan_context(first):
            async with second.router.lifespan_context(second):
                self.assertEqual(list(first.state.world.zones), ["camp"])
                self.assertEqual(list(second.state.world.zones), ["lake"])
                self.assertEqual(first.state.areas[1].name, "Home")
                self.assertEqual(second.state.areas[1].name, "Dock")
            self.assertFalse(hasattr(second.state, "world"))
            self.assertIn("camp", first.state.world.zones)

    async def test_realm_requires_a_starting_area_before_publishing_either_snapshot(self):
        self.write("zones/camp.yml", ZONE)
        app = create_app(self.root)
        with self.assertRaisesRegex(ValueError, "starting area_id 1"):
            async with app.router.lifespan_context(app):
                self.fail("started without a playable starting area")
        self.assertFalse(hasattr(app.state, "areas"))
        self.assertFalse(hasattr(app.state, "world"))

    async def test_bad_world_aborts_startup_without_publishing_state(self):
        cases = (
            ("missing", {}, WorldLoadError, "directory"),
            ("syntax", {"zones/bad.yml": "id: ["}, WorldLoadError, "invalid YAML"),
            ("schema", {"zones/bad.yml": "id: bad\nname: Bad"}, WorldLoadError, "rules"),
            ("duplicate", {"zones/a.yml": ZONE, "zones/b.yml": ZONE}, DuplicateWorldIdError, "Duplicate ID 'camp'"),
            ("reference", {"monsters/wolf.yml": "id: wolf\nname: Wolf\nmax_health: 1\nattack: 1\nloot_table_id: lost"},
             WorldValidationError, "Loot table 'lost' does not exist"),
        )
        for case, files, error_type, message in cases:
            with self.subTest(case=case):
                for filename, text in files.items():
                    self.write(Path(case) / filename, text)
                app = create_app(self.root / case)
                with self.assertLogs("uvicorn.error", "ERROR") as logs, self.assertRaises(error_type) as caught:
                    async with app.router.lifespan_context(app):
                        self.fail("startup completed with invalid content")
                self.assertIn(message, str(caught.exception))
                self.assertIn(str(self.root / case), str(caught.exception))
                self.assertIn(message, logs.output[-1])
                self.assertFalse(hasattr(app.state, "world"))
