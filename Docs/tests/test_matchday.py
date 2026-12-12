import asyncio
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from database import Database
from cogs.matchday import _embed, _view, MatchdayButton
from utils.guild import LANG_CHOICES

class MatchdayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(str(Path(self.temp.name) / "test.db"))
    def tearDown(self):
        self.db.conn.close()
        self.temp.cleanup()
    def test_matchday_rsvp_is_isolated_from_legacy_fixture_rsvp(self):
        fid = self.db.add_fixture(1, 2, "league", "Old", 300, None, None, None, 8)
        self.db.set_fixture_rsvp(fid, 9, "User", "ready")
        self.assertEqual(len(self.db.fixture_rsvps(fid)), 1)
        mid = self.db.create_matchday(1, 2, "New", "league", 400, "5v5", None, None, 8, "th")
        self.db.set_matchday_rsvp(mid, 10, "Player", "ready")
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM fixture_rsvp").fetchone()[0], 1)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM matchday_rsvps WHERE matchday_id=?", (mid,)).fetchone()[0], 1)
    def test_matchday_view_and_embed_observe_selected_locale(self):
        mid = self.db.create_matchday(1, 2, "Lions", "league", 4102444800, None, None, None, 8, "en")
        row = self.db.get_matchday(mid)
        self.assertTrue(any(c.value == "en" for c in LANG_CHOICES))
        self.assertIn("Match details", _embed(None, row, []).description)
        self.assertEqual(_view(row).children[0].item.label, "Ready")
        self.assertEqual(MatchdayButton(mid, "ready", "th").item.label, "พร้อม")
    def test_empty_required_fields_are_rejected_by_input_contract(self):
        with self.assertRaises(ValueError):
            self.db.create_matchday(1,2,"","league",400,None,None,None,8,"th")
    def test_foreign_guild_matchday_is_not_listed(self):
        self.db.create_matchday(1,2,"Home","league",400,None,None,None,8,"th")
        self.assertEqual(self.db.list_matchdays(2), [])
    def test_cancelled_matchday_is_excluded_from_scheduled_filter(self):
        mid=self.db.create_matchday(1,2,"Home","league",400,None,None,None,8,"th")
        self.db.set_matchday_status(mid,"cancelled")
        self.assertEqual(self.db.list_matchdays(1,"scheduled"), [])
        self.assertEqual(self.db.get_matchday(mid)["status"],"cancelled")

    def test_button_handler_acknowledges_successful_rsvp(self):
        from cogs.matchday import Matchday
        mid = self.db.create_matchday(1, 2, "Home", "league", 400, None, None, None, 8, "th")
        cog = Matchday(SimpleNamespace(db=self.db))
        cog._refresh = AsyncMock()
        interaction = SimpleNamespace(
            guild_id=1, guild=None,
            user=SimpleNamespace(id=10, display_name="Player", roles=[]),
            response=SimpleNamespace(is_done=__import__('unittest.mock').mock.Mock(return_value=False), send_message=AsyncMock(), defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        asyncio.run(cog.handle(interaction, mid, "ready"))
        interaction.response.defer.assert_awaited_once()
        interaction.response.send_message.assert_awaited_once()

    def test_non_staff_creator_cannot_cancel_matchday_button(self):
        from cogs.matchday import Matchday
        from unittest.mock import patch
        mid = self.db.create_matchday(1, 2, "Home", "league", 400, None, None, None, 8, "th")
        cog = Matchday(SimpleNamespace(db=self.db))
        interaction = SimpleNamespace(guild_id=1, guild=None, user=SimpleNamespace(id=8, display_name="Creator", roles=[]), response=SimpleNamespace(is_done=lambda: False, send_message=AsyncMock(), defer=AsyncMock()), followup=SimpleNamespace(send=AsyncMock()))
        with patch("cogs.matchday.is_staff", return_value=False):
            asyncio.run(cog.handle(interaction, mid, "cancel"))
        self.assertEqual(self.db.get_matchday(mid)["status"], "scheduled")

    def test_update_matchday_changes_only_the_new_hub(self):
        mid = self.db.create_matchday(1, 2, "Home", "league", 400, None, None, None, 8, "th")
        self.db.update_matchday(mid, opponent="Away", match_type="cup", start_ts=500)
        row = self.db.get_matchday(mid)
        self.assertEqual((row["opponent"], row["match_type"], row["start_ts"]), ("Away", "cup", 500))
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0], 0)

    def test_matchday_rsvp_status_is_validated(self):
        mid = self.db.create_matchday(1, 2, "New", "league", 400, None, None, None, 8, "th")
        with self.assertRaises(ValueError): self.db.set_matchday_rsvp(mid, 7, "X", "maybe")

if __name__ == "__main__": unittest.main()
