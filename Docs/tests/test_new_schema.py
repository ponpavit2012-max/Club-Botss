import sqlite3
import tempfile
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from database import Database

NEW_TABLES = {
    "matchday_hubs", "matchday_rsvps", "match_checkins", "player_availability",
    "player_week_polls", "player_week_candidates", "player_week_votes", "player_week_results", "match_notes",
}

class NewSchemaTests(unittest.TestCase):
    def test_fresh_database_adds_feature_tables(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Database(str(Path(directory) / "club.db"))
            try:
                names = {r[0] for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertTrue(NEW_TABLES <= names)
                columns = {r[1] for r in db.conn.execute("PRAGMA table_info(match_notes)")}
                self.assertIn("updated_by", columns)
            finally:
                db.conn.close()

    def test_legacy_rows_survive_new_schema_initialization(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "club.db")
            db = Database(path)
            db.conn.execute("INSERT INTO fixtures (guild_id, match_type, opponent, start_ts, created_by, created_at) VALUES (1,'league','Legacy FC',100,1,90)")
            db.conn.execute("INSERT INTO trainings (guild_id,title,created_by,created_at) VALUES (1,'Legacy training',1,90)")
            db.conn.execute("INSERT INTO training_rsvp (training_id,user_id,status,updated_at) VALUES (1,10,'yes',91)")
            db.conn.execute("INSERT INTO matches (guild_id,opponent,our_score,their_score,match_type,created_by,created_at) VALUES (1,'Old FC',2,1,'league',1,90)")
            db.conn.commit()
            db.conn.close()
            db = Database(path)
            try:
                self.assertEqual(db.conn.execute("SELECT opponent FROM fixtures WHERE id=1").fetchone()[0], "Legacy FC")
                self.assertEqual(db.conn.execute("SELECT status FROM training_rsvp WHERE training_id=1").fetchone()[0], "yes")
                self.assertEqual(db.conn.execute("SELECT our_score FROM matches WHERE id=1").fetchone()[0], 2)
            finally:
                db.conn.close()

    def test_reopening_does_not_duplicate_legacy_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "club.db")
            first = Database(path)
            first.conn.execute("INSERT INTO roster (guild_id,user_id,joined_at) VALUES (1,50,10)")
            first.conn.commit()
            first.conn.close()
            second = Database(path)
            try:
                self.assertEqual(second.conn.execute("SELECT COUNT(*) FROM roster").fetchone()[0], 1)
            finally:
                second.conn.close()

if __name__ == "__main__":
    unittest.main()
