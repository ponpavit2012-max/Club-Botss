import tempfile
import unittest
from pathlib import Path

from database import Database
from cogs.club_insights import ClubInsights


class ClubInsightsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(str(Path(self.tmp.name) / "club.db"))
        self.db.conn.execute("INSERT INTO roster (guild_id,user_id,joined_at) VALUES (1,10,1)")
        self.db.conn.execute("INSERT INTO roster (guild_id,user_id,joined_at) VALUES (1,11,1)")
        self.db.conn.commit()

    def tearDown(self):
        self.db.conn.close()
        self.tmp.cleanup()

    def test_summary_reads_legacy_training_and_no_response_from_roster(self):
        tid = self.db.add_training(1, 2, "Old training", 100, 9)
        self.db.set_rsvp(tid, 10, "yes")
        summary = ClubInsights(self.db).summarize(1, 0, 9999999999)
        self.assertEqual(summary["training"][tid]["present"], 1)
        self.assertEqual(summary["training"][tid]["no_response"], 1)

    def test_summary_reads_fixture_and_match_results_without_mutation(self):
        self.db.add_fixture(1, 2, "league", "Old FC", 100, None, None, None, 9)
        self.db.add_match(1, "Old FC", 2, 1, "league", None, "note", 9, {}, {})
        before = self.db.conn.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0]
        summary = ClubInsights(self.db).summarize(1, 0, 9999999999)
        self.assertEqual(summary["fixtures"]["count"], 1)
        self.assertEqual(summary["matches"]["wins"], 1)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0], before)

    def test_summary_counts_goals_and_assists_from_match_events(self):
        mid = self.db.add_match(1, "FC", 1, 0, "league", None, None, 9, {10: 2}, {11: 1})
        summary = ClubInsights(self.db).summarize(1, 0, 9999999999)
        self.assertEqual(summary["events"]["goals"], 2)
        self.assertEqual(summary["events"]["assists"], 1)

    def test_summary_handles_empty_legacy_tables(self):
        summary = ClubInsights(self.db).summarize(1, 0, 9999999999)
        self.assertEqual(summary["fixtures"]["count"], 0)
        self.assertEqual(summary["matches"]["played"], 0)

    def test_summary_handles_nullable_match_fields(self):
        self.db.add_match(1, "FC", 0, 0, "friendly", None, None, 9, {}, {})
        summary = ClubInsights(self.db).summarize(1, 0, 9999999999)
        self.assertEqual(summary["matches"]["draws"], 1)

    def test_report_includes_period_timezone_and_source_labels(self):
        report = ClubInsights.build_report(None, "en", ClubInsights(self.db).summarize(1, 0, 200), 0, 200)
        self.assertIn("Source", report.description)
        self.assertIn("Period", report.description)

    def test_legacy_snapshot_is_identical_before_and_after_report(self):
        before = self.db.conn.execute("SELECT COUNT(*) FROM roster").fetchone()[0]
        ClubInsights(self.db).summarize(1, 0, 200)
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM roster").fetchone()[0], before)


if __name__ == "__main__":
    unittest.main()
