import asyncio
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from database import Database
from cogs.availability import Availability, AvailabilityBoardButton


class AvailabilityBoardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(str(Path(self.tmp.name) / "club.db"))

    def tearDown(self):
        self.db.conn.close()
        self.tmp.cleanup()

    def test_board_record_survives_database_reopen(self):
        self.db.set_feature_board(1, "availability_daily", 2, 3, "2026-12-12", "en")
        path = self.db.conn.execute("PRAGMA database_list").fetchone()[2]
        self.db.conn.close()
        reopened = Database(path)
        try:
            row = reopened.get_feature_board(1, "availability_daily")
            self.assertEqual((row["channel_id"], row["message_id"], row["local_date"], row["lang"]), (2, 3, "2026-12-12", "en"))
        finally:
            reopened.conn.close()

    def test_local_date_uses_configured_timezone(self):
        now = datetime(2026, 12, 11, 18, 0, tzinfo=timezone.utc)
        local_date = Availability.local_date(now, timezone(timedelta(hours=7)))
        self.assertEqual(local_date, "2026-12-12")

    def test_board_embed_contains_counts_and_localized_empty_state(self):
        guild = SimpleNamespace(name="Club", icon=None)
        embed = Availability.build_daily_board_embed(guild, "en", "2026-12-12", [], 10)
        self.assertIn("2026-12-12", embed.title)
        self.assertIn("No availability", embed.description)

    def test_board_view_contains_status_actions_and_refresh(self):
        view = Availability.build_daily_board_view(1, "2026-12-12", "en")
        labels = {item.item.label for item in view.children}
        self.assertTrue(any("Ready" in label for label in labels))
        self.assertTrue(any("Resting" in label for label in labels))
        self.assertTrue(any("Away" in label for label in labels))
        self.assertTrue(any("Refresh" in label for label in labels))

    def test_expired_previous_day_statuses_are_not_counted(self):
        self.db.set_availability(1, 10, "ready", None, 100, 0, 1000)
        self.assertEqual(self.db.list_availability(1, 1000), [])

    def test_large_board_output_stays_within_embed_limits(self):
        rows = [{"user_id": uid, "status": "ready", "note": "x" * 160} for uid in range(100)]
        guild = SimpleNamespace(name="Club", icon=None)
        embed = Availability.build_daily_board_embed(guild, "en", "2026-12-12", rows, 100)
        self.assertLessEqual(len(embed.description or ""), 4096)

    def test_status_button_rechecks_guild_and_updates_board(self):
        self.db.set_feature_board(1, "availability_daily", 2, 3, "2026-12-12", "en")
        cog = Availability(SimpleNamespace(db=self.db))
        interaction = SimpleNamespace(
            guild_id=2,
            user=SimpleNamespace(id=10),
            response=SimpleNamespace(is_done=Mock(return_value=False), defer=AsyncMock(), send_message=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        asyncio.run(cog.handle_board_action(interaction, "ready"))
        self.assertIsNone(self.db.get_availability(2, 10, 100000))


if __name__ == "__main__":
    unittest.main()
