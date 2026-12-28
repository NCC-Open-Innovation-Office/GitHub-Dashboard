import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("GITHUB_TOKEN", "test-token")
os.environ.setdefault("GITHUB_ORG", "test-org")

from backend.app import cache


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "stats.db")
        self.settings_patch = patch.object(
            cache.settings, "stats_db_path", self.db_path
        )
        self.settings_patch.start()
        cache.cache_clear()

    def tearDown(self):
        cache.cache_clear()
        self.settings_patch.stop()
        self.temp_dir.cleanup()

    def test_set_get_expiry_and_stats(self):
        cache.cache_set("fresh", {"value": 1}, ttl_seconds=60)

        self.assertEqual(cache.cache_get("fresh"), {"value": 1})
        self.assertIsNone(cache.cache_get("missing"))

        stats = cache.cache_stats()
        self.assertEqual(stats["hits"], 1)
        self.assertEqual(stats["misses"], 1)
        self.assertEqual(stats["total"], 2)

        cache.cache_set("expired", "old", ttl_seconds=-1)
        self.assertIsNone(cache.cache_get("expired"))
        self.assertTrue(cache.cache_expires_in_seconds("expired") is None)

    def test_last_good_fallback_and_placeholder_warning(self):
        cache.cache_set_last_good("repos:test-org", {"repos": ["a"]})

        result = cache.cache_get_or_last_good("repos:test-org")

        self.assertEqual(result["repos"], ["a"])
        self.assertTrue(result["is_placeholder"])
        self.assertIn("last known data", result["warning"])

        cache.cache_set("repos:test-org", {"repos": []}, ttl_seconds=-1)
        stale = cache.cache_get_or_last_good(
            "repos:test-org", "Refresh failed."
        )
        self.assertEqual(stale["repos"], ["a"])
        self.assertEqual(stale["warning"], "Refresh failed.")

    def test_placeholder_does_not_hide_last_good_data(self):
        cache.cache_set("activity:test-org", {
            "events": [],
            "is_placeholder": True,
        })
        cache.cache_set_last_good(
            "activity:test-org", {"events": [{"id": "old"}]}
        )

        result = cache.cache_get_or_last_good("activity:test-org")

        self.assertEqual(result["events"], [{"id": "old"}])
        self.assertTrue(result["is_placeholder"])

    def test_metadata_cache_clear_and_cache_info(self):
        cache.cache_set("one", {"ok": True}, ttl_seconds=60)

        metadata = cache.cache_entry_metadata("one")
        self.assertTrue(metadata["key"] == "one")
        self.assertFalse(metadata["is_expired"])
        self.assertGreater(metadata["seconds_until_expiry"], 0)

        info = cache.cache_info()
        self.assertEqual(info["size"], 1)
        self.assertIn("one", info["keys"])
        self.assertEqual(info["db_path"], self.db_path)

        cache.cache_clear("one")
        self.assertIsNone(cache.cache_get("one"))
        cache.cache_set("two", 2)
        cache.cache_clear()
        self.assertEqual(cache.cache_info()["size"], 0)

    def test_invalid_cache_stat_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Invalid cache stat"):
            cache._increment_stat("bad")


if __name__ == "__main__":
    unittest.main()
