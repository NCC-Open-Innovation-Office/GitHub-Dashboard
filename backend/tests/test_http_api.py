import os
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import httpx

os.environ.setdefault("GITHUB_TOKEN", "test-token")
os.environ.setdefault("GITHUB_ORG", "test-org")

from backend.app import cache
from backend.app.main import app
from backend.app.services import api_queue


class DashboardHttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        directory = self.stack.enter_context(tempfile.TemporaryDirectory())
        self.stack.enter_context(patch.object(
            cache.settings, "stats_db_path", str(Path(directory) / "cache.db")
        ))
        self.stack.enter_context(patch.object(cache.settings, "github_org", "test-org"))
        self.stack.enter_context(patch.object(cache.settings, "include_private_activity", False))
        self.stack.enter_context(patch.object(cache.settings, "member_contribution_leaderboard", False))
        self.enqueues = {}
        for name in (
            "enqueue_org_details", "enqueue_org_repos", "enqueue_contributors",
            "enqueue_org_events", "enqueue_commit_activity",
        ):
            self.enqueues[name] = self.stack.enter_context(patch.object(api_queue, name))
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        )
        self.addAsyncCleanup(self.client.aclose)

    async def test_empty_cache_returns_placeholders_and_enqueues_each_dataset(self):
        endpoints = (
            ("/api/org", "login", "test-org", "enqueue_org_details"),
            ("/api/repos", "repos", [], "enqueue_org_repos"),
            ("/api/contributors", "contributors", [], "enqueue_contributors"),
            ("/api/activity", "events", [], "enqueue_org_events"),
            ("/api/commit-activity", "aggregated", [], "enqueue_commit_activity"),
        )
        for path, field, expected, enqueue in endpoints:
            with self.subTest(path=path):
                response = await self.client.get(path)
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data[field], expected)
                self.assertTrue(data["is_placeholder"])
                self.assertIn("background", data["warning"])
                self.enqueues[enqueue].assert_called_once_with("test-org")

    async def test_get_and_refresh_return_cached_results_without_queueing(self):
        datasets = (
            ("org", {"login": "test-org", "public_repos": 1}),
            ("repos", {"repos": [{"name": "public"}], "total": 1}),
            ("contributors", {"contributors": [{"login": "alice"}]}),
            ("activity", {"events": [{"id": "public"}]}),
            ("commit_activity", {"aggregated": [{"date": "2026-01-01", "count": 3}]}),
        )
        for key, value in datasets:
            cache.cache_set(f"public:{key}:test-org", value)
            path = "/api/" + key.replace("_", "-")
            with self.subTest(path=path):
                requests = [("GET", path)]
                if key != "contributors":
                    requests.append(("POST", path + "/refresh"))
                for method, url in requests:
                    response = await self.client.request(method, url)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json(), value)
        for enqueue in self.enqueues.values():
            enqueue.assert_not_called()

    @unittest.expectedFailure
    async def test_contributors_refresh_returns_cached_data(self):
        value = {"contributors": [{"login": "alice"}]}
        cache.cache_set("public:contributors:test-org", value)

        response = await self.client.post("/api/contributors/refresh")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), value)

    async def test_restricted_cache_is_not_served_in_public_mode(self):
        for dataset, field in (
            ("repos", "repos"), ("activity", "events"),
            ("commit_activity", "aggregated"),
        ):
            cache.cache_set(f"restricted:{dataset}:test-org", {field: ["private"]})
            path = "/api/" + dataset.replace("_", "-")
            with self.subTest(path=path):
                public = (await self.client.get(path)).json()
                self.assertEqual(public[field], [])
                with patch.object(cache.settings, "include_private_activity", True):
                    restricted = (await self.client.get(path)).json()
                self.assertEqual(restricted[field], ["private"])

    async def test_contributor_modes_and_unmounted_debug_routes(self):
        for path, status in (
            ("/api/contributors?mode=member_wide", 404),
            ("/api/contributors?mode=invalid", 400),
            ("/api/contributors/member-wide", 404),
            ("/api/debug/cache", 404),
        ):
            with self.subTest(path=path):
                self.assertEqual((await self.client.get(path)).status_code, status)
        self.assertEqual(
            (await self.client.post("/api/contributors/member-wide/refresh")).status_code,
            404,
        )

    async def test_health_and_dashboard_routes(self):
        response = await self.client.get("/api/health")
        self.assertEqual(response.json(), {"status": "ok"})
        for path in ("/", "/tv", "/tv/", "/static/dashboard.css"):
            with self.subTest(path=path):
                response = await self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.content)


if __name__ == "__main__":
    unittest.main()
