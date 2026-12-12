import tempfile, unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from database import Database
from cogs.availability import Availability

class AvailabilityTests(unittest.TestCase):
 def setUp(self): self.tmp=tempfile.TemporaryDirectory(); self.db=Database(str(Path(self.tmp.name)/"t.db"))
 def tearDown(self): self.db.conn.close(); self.tmp.cleanup()
 def test_local_day_expiry_uses_configured_timezone(self):
  tz=timezone(timedelta(hours=7)); now=datetime(2026,1,1,18,0,tzinfo=timezone.utc)
  start,end=Availability.local_day_bounds(now,tz)
  self.assertEqual(datetime.fromtimestamp(start,tz).date().isoformat(),"2026-01-02")
  self.assertEqual(datetime.fromtimestamp(end-1,tz).date().isoformat(),"2026-01-02")
 def test_availability_survives_reopen_but_expires_at_boundary(self):
  path=str(Path(self.tmp.name)/"t.db")
  now=1000; self.db.set_availability(1,2,"resting","off",now,500,2000)
  self.db.conn.close(); self.db=Database(path)
  self.assertEqual(self.db.get_availability(1,2,1999)["status"],"resting")
  self.assertIsNone(self.db.get_availability(1,2,2000))

if __name__=="__main__": unittest.main()
