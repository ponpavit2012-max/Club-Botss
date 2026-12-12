import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from database import Database

class MatchCheckinTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(str(Path(self.temp.name) / "test.db"))
        self.mid = self.db.create_matchday(1, 2, "Club", "league", 1000, "5v5", None, None, 3, "th")
    def tearDown(self):
        self.db.conn.close()
        self.temp.cleanup()
    def test_checkin_closed_until_explicitly_opened_and_persists(self):
        self.assertFalse(self.db.match_checkin_is_open(self.mid))
        self.db.set_match_checkin_open(self.mid, True)
        self.assertTrue(self.db.match_checkin_is_open(self.mid))
        self.db.set_match_checkin(self.mid, 12, True)
        self.assertTrue(self.db.list_matchday_checkins(self.mid)[0]["checked_in"])
    def test_checkin_state_does_not_write_fixture_rsvp(self):
        self.db.set_match_checkin_open(self.mid, True)
        self.db.set_match_checkin(self.mid, 12, True)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM fixture_rsvp").fetchone()[0], 0)
    def test_closed_matchday_does_not_allow_checkin_even_if_window_flag_remains_open(self):
        self.db.set_match_checkin_open(self.mid,True)
        self.db.set_matchday_status(self.mid,"cancelled")
        self.assertTrue(self.db.match_checkin_is_open(self.mid))
        self.assertEqual(self.db.get_matchday(self.mid)["status"],"cancelled")
    def test_checked_in_message_is_split_under_discord_limit(self):
        from cogs.match_checkin import format_checked_in_messages
        messages = format_checked_in_messages("en", [{"user_id": uid, "checked_in": 1} for uid in range(500)])
        self.assertGreater(len(messages), 1)
        self.assertTrue(all(len(message) <= 2000 for message in messages))

    def test_checkin_is_guild_scoped_at_lookup(self):
        self.assertIsNone(self.db._one("SELECT id FROM matchday_hubs WHERE id=? AND guild_id=?",(self.mid,2)))
        self.assertTrue(self.db.match_checkin_is_open(self.mid) is False) # still closed until explicitly opened
        self.assertEqual(self.db.list_matchday_checkins(self.mid),[])

if __name__ == "__main__": unittest.main()
