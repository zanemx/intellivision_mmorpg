import unittest

from fastapi import routing

from main import app


class ApiRoutePolicyTest(unittest.TestCase):
    def test_game_routes_use_v1(self):
        # Older FastAPI versions already flatten included routers into app.routes.
        iter_routes = getattr(routing, "iter_route_contexts", iter)
        for route in iter_routes(app.routes):
            endpoint = getattr(route, "endpoint", None)
            # FastAPI registers its own OpenAPI and interactive documentation views.
            if getattr(endpoint, "__module__", None) == "fastapi.applications":
                continue
            with self.subTest(path=route.path):
                if route.path == "/dashboard/assets":
                    self.assertEqual(route.name, "dashboard-assets")
                elif route.path in {"/healthz", "/readyz", "/dashboard"}:
                    self.assertEqual(route.methods, {"GET"})
                else:
                    self.assertTrue(route.path.startswith("/v1/"), "Game endpoints must use /v1/")
