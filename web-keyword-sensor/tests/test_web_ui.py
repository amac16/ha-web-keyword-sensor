import copy
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rootfs" / "usr" / "bin"))
try:
    import pyotp
except ModuleNotFoundError:
    sys.modules["pyotp"] = types.SimpleNamespace(TOTP=object)

import web_ui


class CheckStoreDuplicateTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.path_patch = patch.object(web_ui, "PATH", Path(self.temp_dir.name) / "checks.json")
        self.path_patch.start()
        self.addCleanup(self.path_patch.stop)

    def make_store(self, checks):
        return web_ui.CheckStore(copy.deepcopy(checks))

    def test_duplicate_copies_configuration_and_secrets_but_resets_runtime_state(self):
        source = {
            "id": "original",
            "name": "Calendar",
            "url": "https://example.com",
            "phrase": "event",
            "entity_type": "binary_sensor",
            "interval": 15,
            "unit": "minutes",
            "days": ["monday", "friday"],
            "headers": {"X-Test": "value"},
            "auth_mode": "basic",
            "username": "user",
            "password": "password",
            "totp_secret": "JBSWY3DPEHPK3PXP",
            "last_ran_at": 123,
            "next_run_at": 456,
            "verification_status": "verified",
            "verified": True,
            "verified_at": 789,
            "needs_attention": False,
            "auth_status": "Credentials successful",
            "auth_retry_done": True,
        }
        store = self.make_store([source])

        duplicate = store.duplicate("original")

        self.assertNotEqual(duplicate["id"], source["id"])
        self.assertEqual(duplicate["name"], "Calendar 2")
        self.assertEqual(duplicate["url"], source["url"])
        self.assertEqual(duplicate["headers"], source["headers"])
        self.assertEqual(duplicate["username"], source["username"])
        self.assertEqual(duplicate["password"], source["password"])
        self.assertEqual(duplicate["totp_secret"], source["totp_secret"])
        for key in (
            "last_ran_at", "next_run_at", "verification_status", "verified",
            "verified_at", "needs_attention", "auth_status", "auth_retry_done",
        ):
            self.assertNotIn(key, duplicate)

        public_copy = next(check for check in store.get() if check["id"] == duplicate["id"])
        self.assertEqual(public_copy["password"], "")
        self.assertEqual(public_copy["totp_secret"], "")
        self.assertTrue(public_copy["login_configured"])

        duplicate["headers"]["X-Test"] = "changed"
        self.assertEqual(source["headers"]["X-Test"], "value")

    def test_duplicate_uses_next_number_after_existing_names(self):
        store = self.make_store([
            {"id": "one", "name": "Keyword"},
            {"id": "two", "name": "Keyword 2"},
            {"id": "five", "name": "keyword 5"},
        ])

        duplicate = store.duplicate("two")

        self.assertEqual(duplicate["name"], "Keyword 6")

    def test_duplicate_rejects_unknown_check(self):
        store = self.make_store([])

        with self.assertRaisesRegex(ValueError, "check not found"):
            store.duplicate("missing")


if __name__ == "__main__":
    unittest.main()
