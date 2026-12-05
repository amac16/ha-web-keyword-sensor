import asyncio
import base64
import copy
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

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

    def test_set_enabled_persists_sensor_state(self):
        store = self.make_store([{"id": "weather", "name": "Weather", "enabled": True}])

        store.set_enabled("weather", False)

        self.assertFalse(store.get()[0]["enabled"])
        self.assertFalse(web_ui.CheckStore([]).get()[0]["enabled"])

    def test_set_enabled_requires_boolean_and_existing_check(self):
        store = self.make_store([{"id": "weather", "name": "Weather"}])

        with self.assertRaisesRegex(ValueError, "enabled must be a boolean"):
            store.set_enabled("weather", "false")
        with self.assertRaisesRegex(ValueError, "check not found"):
            store.set_enabled("missing", False)

    def test_runtime_updates_do_not_replace_enabled_setting(self):
        store = self.make_store([{"id": "weather", "name": "Weather", "enabled": False}])

        store.update_fields("weather", {"last_ran_at": 123})

        self.assertFalse(store.get()[0]["enabled"])
        self.assertEqual(store.get()[0]["last_ran_at"], 123)


class BrowserNavigationTests(unittest.TestCase):
    def test_ai_click_changes_rendered_page_before_returning_content(self):
        class Mouse:
            def __init__(self, page):
                self.page = page
                self.clicks = []

            async def click(self, x, y):
                self.clicks.append((x, y))
                self.page.text = "Month view: requested date is visible"

            async def wheel(self, x, amount):
                self.page.scrolls.append((x, amount))

        class Page:
            def __init__(self):
                self.text = "Week view"
                self.url = "https://example.test/calendar"
                self.mouse = Mouse(self)
                self.waits = []
                self.scrolls = []

            async def screenshot(self, **_):
                return b"fake png"

            async def evaluate(self, _):
                return self.text

            async def wait_for_timeout(self, milliseconds):
                self.waits.append(milliseconds)

        navigator = types.SimpleNamespace(navigate=Mock(side_effect=[
            {"action": "click", "x": 345, "y": 178, "amount": 0, "reason": "Open month view"},
            {"action": "done", "x": 0, "y": 0, "amount": 0, "reason": "Requested date is visible"},
        ]))
        page = Page()
        with patch.dict(sys.modules, {"ai_providers": navigator}):
            text, image, actions = asyncio.run(web_ui.BrowserSessions._navigate_page(
                page, {"context_prompt": "Find the requested calendar date"}, {"timeout": 20},
            ))

        self.assertEqual(page.mouse.clicks, [(345, 178)])
        self.assertEqual(text, "Month view: requested date is visible")
        self.assertEqual(image, base64.b64encode(b"fake png").decode())
        self.assertEqual(actions, ["click", "done"])
        self.assertEqual(navigator.navigate.call_count, 2)


class RelativeDateContextTests(unittest.TestCase):
    def test_tomorrow_is_resolved_from_application_local_date(self):
        request, reference = web_ui.add_relative_date_context(
            "Find tomorrow's caregiver",
            datetime(2026, 12, 5, 12, tzinfo=timezone.utc),
        )

        self.assertIn("today is Saturday, December 5, 2026", request)
        self.assertIn("tomorrow is Sunday, December 6, 2026", request)
        self.assertEqual(reference, {
            "yesterday": "2026-12-04",
            "today": "2026-12-05",
            "tomorrow": "2026-12-06",
            "timezone": "UTC",
        })

    def test_non_relative_request_is_left_unchanged(self):
        request, reference = web_ui.add_relative_date_context(
            "Find the next appointment",
            datetime(2026, 12, 5, 12, tzinfo=timezone.utc),
        )

        self.assertEqual(request, "Find the next appointment")
        self.assertIsNone(reference)


if __name__ == "__main__":
    unittest.main()
