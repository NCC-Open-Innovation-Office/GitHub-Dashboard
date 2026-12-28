import unittest

from backend.app.public_data import (
    activity_cache_key,
    commit_activity_cache_key,
    contributors_cache_key,
    filter_public_repos,
    is_public_repo,
    repos_cache_key,
)


class PublicDataTests(unittest.TestCase):
    def test_public_visibility_filter_rejects_private_internal_and_unknown(self):
        repos = [
            {"name": "public", "visibility": "public", "private": False},
            {"name": "private", "visibility": "private", "private": True},
            {"name": "internal", "visibility": "internal", "private": True},
            {"name": "missing", "private": False},
        ]

        self.assertTrue(is_public_repo(repos[0]))
        self.assertFalse(is_public_repo(repos[1]))
        self.assertFalse(is_public_repo(repos[2]))
        self.assertFalse(is_public_repo(repos[3]))
        self.assertEqual(filter_public_repos(repos), [repos[0]])

    def test_cache_namespaces_separate_public_and_restricted_data(self):
        datasets = (
            (activity_cache_key, "activity"),
            (repos_cache_key, "repos"),
            (commit_activity_cache_key, "commit_activity"),
        )
        for key_function, dataset in datasets:
            with self.subTest(dataset=dataset):
                public = key_function("org", False)
                restricted = key_function("org", True)
                self.assertEqual(public, f"public:{dataset}:org")
                self.assertEqual(restricted, f"restricted:{dataset}:org")

    def test_member_contributor_cache_namespace_is_restricted_when_enabled(self):
        self.assertEqual(
            contributors_cache_key("org", False),
            "public:contributors:org",
        )
        self.assertEqual(
            contributors_cache_key("org", True),
            "restricted:member_contributors:org",
        )


if __name__ == "__main__":
    unittest.main()
