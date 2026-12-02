import asyncio
import json
import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx

os.environ.setdefault("GITHUB_TOKEN", "test-token")
os.environ.setdefault("GITHUB_ORG", "test-org")

from backend.app.services import api_queue, github_service


class RepoPaginationTests(unittest.TestCase):
    def response(self, content, status=200, headers=None):
        return httpx.Response(
            status,
            content=content,
            headers=headers,
            request=httpx.Request("GET", "https://api.github.com/orgs/test-org/repos"),
        )

    def test_page_rejects_non_array_json_and_malformed_body(self):
        for content in (b"{}", b"null", b'"text"', b"42", b"<html>"):
            with self.subTest(content=content), patch.object(
                github_service.request_queue, "add_request",
                AsyncMock(return_value=self.response(content)),
            ):
                with self.assertRaises((ValueError, RuntimeError)):
                    asyncio.run(github_service.get_org_repos_page("test-org"))

    def test_page_accepts_empty_and_nonempty_arrays_and_checks_status(self):
        next_url = "https://api.github.com/orgs/test-org/repos?page=2"
        responses = [
            self.response(b"[]"),
            self.response(b'[{"name":"repo"}]', headers={"Link": f'<{next_url}>; rel="next"'}),
            self.response(b"[]", status=403),
        ]
        with patch.object(
            github_service.request_queue, "add_request", AsyncMock(side_effect=responses),
        ), patch.object(github_service.asyncio, "sleep", AsyncMock()):
            self.assertEqual(asyncio.run(github_service.get_org_repos_page("test-org")), ([], None))
            self.assertEqual(
                asyncio.run(github_service.get_org_repos_page("test-org")),
                ([{"name": "repo"}], next_url),
            )
            with self.assertRaises(httpx.HTTPStatusError):
                asyncio.run(github_service.get_org_repos_page("test-org"))

    def test_invalid_page_does_not_cache_completed_scan(self):
        next_url = "https://api.github.com/orgs/test-org/repos?page=2"
        repo = {"id": 1, "name": "repo", "full_name": "test-org/repo", "private": False,
                "visibility": "public"}
        for partial in (False, True):
            with self.subTest(partial=partial):
                cache = {}
                responses = []
                if partial:
                    responses.append(self.response(
                        json.dumps([repo]).encode(),
                        headers={"Link": f'<{next_url}>; rel="next"'},
                    ))
                responses.append(self.response(b'{"message":"unexpected"}'))

                def set_cache(key, value, ttl):
                    cache[key] = value

                with patch.object(api_queue, "cache_get", side_effect=cache.get), \
                     patch.object(api_queue, "cache_set", side_effect=set_cache), \
                     patch.object(api_queue, "cache_set_last_good"), \
                     patch.object(github_service.request_queue, "add_request",
                                  AsyncMock(side_effect=responses)), \
                     patch.object(github_service.asyncio, "sleep", AsyncMock()), \
                     patch.object(api_queue, "_mark_job_error") as mark_error:
                    with self.assertRaisesRegex(RuntimeError, "repository.*array"):
                        asyncio.run(api_queue._refresh_org_repos("test-org"))

                mark_error.assert_called_once()
                if partial:
                    self.assertEqual(cache["raw_repos:test-org"], [repo])
                    self.assertEqual(cache["raw_repos_progress:test-org"]["next_url"], next_url)
                    self.assertFalse(cache["raw_repos_progress:test-org"]["complete"])
                    self.assertTrue(cache["public:repos:test-org"]["is_placeholder"])
                else:
                    self.assertNotIn("raw_repos:test-org", cache)
                    self.assertNotIn("raw_repos_progress:test-org", cache)
                    self.assertNotIn("public:repos:test-org", cache)


if __name__ == "__main__":
    unittest.main()
