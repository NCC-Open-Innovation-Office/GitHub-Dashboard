import asyncio
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("GITHUB_TOKEN", "test-token")
os.environ.setdefault("GITHUB_ORG", "test-org")

from backend.app.routers.commit_activity import get_commit_activity
from backend.app.services import api_queue


class CommitActivityTests(unittest.TestCase):
    def test_public_route_uses_public_namespace_and_enqueues_refresh(self):
        with patch.object(api_queue.settings, "include_private_activity", False), \
             patch("backend.app.routers.commit_activity.settings.include_private_activity", False), \
             patch("backend.app.routers.commit_activity.cache_get_or_last_good", return_value=None) as get_cache, \
             patch("backend.app.routers.commit_activity.cache_set") as cache_set, \
             patch.object(api_queue, "enqueue_commit_activity") as enqueue:
            result = asyncio.run(get_commit_activity())

        self.assertEqual(
            get_cache.call_args.args[0],
            "public:commit_activity:test-org",
        )
        self.assertTrue(result["is_placeholder"])
        self.assertIn("background", result["warning"])
        cache_set.assert_called_once()
        enqueue.assert_called_once_with("test-org")

    def test_restricted_route_uses_restricted_namespace(self):
        with patch("backend.app.routers.commit_activity.settings.include_private_activity", True), \
             patch("backend.app.routers.commit_activity.cache_get_or_last_good", return_value={
                 "aggregated": [], "is_placeholder": True,
             }) as get_cache, \
             patch("backend.app.routers.commit_activity.cache_set"), \
             patch.object(api_queue, "enqueue_commit_activity"):
            result = asyncio.run(get_commit_activity())

        self.assertEqual(
            get_cache.call_args.args[0],
            "restricted:commit_activity:test-org",
        )
        self.assertTrue(result["is_placeholder"])


if __name__ == "__main__":
    unittest.main()
