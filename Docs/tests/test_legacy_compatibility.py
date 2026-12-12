import tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from database import Database
from main import EXTENSIONS

class LegacyCompatibilityTests(unittest.TestCase):
 def test_legacy_features_remain_registered_and_legacy_rows_survive(self):
  self.assertTrue({"cogs.schedule","cogs.training","cogs.results","cogs.vote"} <= set(EXTENSIONS))
  with tempfile.TemporaryDirectory() as d:
   db=Database(str(Path(d)/"old.db"))
   db.add_fixture(1,2,"league","Old FC",1000,None,None,None,9)
   tid=db.add_training(1,2,"Old training",1000,9); db.set_rsvp(tid,11,"yes")
   db.add_match(1,"Opponent",1,0,"league",None,"unchanged",9,{}, {})
   db.add_poll(1,2,"Monthly",2000,9,[11,12])
   before=(db.conn.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0],db.conn.execute("SELECT COUNT(*) FROM training_rsvp").fetchone()[0],db.conn.execute("SELECT note FROM matches").fetchone()[0],db.conn.execute("SELECT COUNT(*) FROM polls").fetchone()[0])
   db.conn.close(); db=Database(str(Path(d)/"old.db"))
   after=(db.conn.execute("SELECT COUNT(*) FROM fixtures").fetchone()[0],db.conn.execute("SELECT COUNT(*) FROM training_rsvp").fetchone()[0],db.conn.execute("SELECT note FROM matches").fetchone()[0],db.conn.execute("SELECT COUNT(*) FROM polls").fetchone()[0])
   self.assertEqual(before,after); db.conn.close()

if __name__=="__main__": unittest.main()
