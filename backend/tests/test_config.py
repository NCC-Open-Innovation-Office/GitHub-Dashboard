import os
import unittest

os.environ.setdefault("GITHUB_TOKEN", "test-token")
os.environ.setdefault("GITHUB_ORG", "test-org")

from pydantic import ValidationError

from backend.app.config import Settings


class SettingsTests(unittest.TestCase):
    def test_github_token_must_not_be_blank(self):
        for token in ("", " \t\n"):
            with self.subTest(token=token), self.assertRaises(ValidationError):
                Settings(github_token=token, github_org="test-org")

    def test_non_empty_github_token_is_accepted(self):
        settings = Settings(github_token="test-token", github_org="test-org")
        self.assertEqual(settings.github_token, "test-token")


if __name__ == "__main__":
    unittest.main()
