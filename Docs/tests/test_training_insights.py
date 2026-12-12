import tempfile, unittest
from pathlib import Path
from datetime import date
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from database import Database
from cogs.training_insights import resolve_report_range, ReportRangeError
import config

class TrainingInsightsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.db=Database(str(Path(self.tmp.name)/"test.db"))
    def tearDown(self): self.db.conn.close(); self.tmp.cleanup()

    def test_aggregate_maps_existing_rsvp_and_nonresponse_from_roster(self):
        self.db.upsert_roster(1,1); self.db.upsert_roster(1,2); self.db.upsert_roster(1,3); self.db.upsert_roster(1,4)
        t=self.db.add_training(1,2,"session",100,9)
        self.db.set_rsvp(t,1,"yes"); self.db.set_rsvp(t,2,"no"); self.db.set_rsvp(t,3,"maybe")
        rows=self.db.training_insight_rows(1,90,200)
        rsvps={r["user_id"]:r["status"] for r in rows if r["user_id"] is not None}
        counts={"present":sum(v=="yes" for v in rsvps.values()), "unavailable":sum(v=="no" for v in rsvps.values()), "unsure":sum(v=="maybe" for v in rsvps.values()), "no_response":4-len(rsvps)}
        self.assertEqual(counts,{"present":1,"unavailable":1,"unsure":1,"no_response":1})

    def test_insight_query_does_not_mutate_rsvp(self):
        t=self.db.add_training(1,2,"session",100,9); self.db.set_rsvp(t,1,"yes")
        before=[tuple(r) for r in self.db.conn.execute("SELECT * FROM training_rsvp")]
        self.db.training_insight_rows(1,0,200)
        self.assertEqual(before,[tuple(r) for r in self.db.conn.execute("SELECT * FROM training_rsvp")])

    def test_presets_resolve_last_n_local_days(self):
        from datetime import datetime, timezone
        now=datetime(2026,12,12,12,0,tzinfo=timezone.utc)
        start,end=resolve_report_range(now,"7",None,None,config.TZ)
        self.assertEqual(end-start,7*86400)

    def test_custom_dates_include_full_local_end_date(self):
        from datetime import datetime, timezone
        now=datetime(2026,12,12,12,0,tzinfo=timezone.utc)
        start,end=resolve_report_range(now,None,"2026-12-01","2026-12-03",config.TZ)
        self.assertEqual(datetime.fromtimestamp(start,config.TZ).date(),date(2026,12,1))
        self.assertEqual(datetime.fromtimestamp(end-1,config.TZ).date(),date(2026,12,3))

    def test_custom_dates_require_both_dates_and_valid_order(self):
        from datetime import datetime, timezone
        now=datetime(2026,12,12,12,0,tzinfo=timezone.utc)
        with self.assertRaises(ReportRangeError): resolve_report_range(now,None,"2026-12-01",None,config.TZ)
        with self.assertRaises(ReportRangeError): resolve_report_range(now,None,"2026-12-03","2026-12-01",config.TZ)

if __name__=="__main__": unittest.main()
