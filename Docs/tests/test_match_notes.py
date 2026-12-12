import tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from database import Database

class MatchNotesTests(unittest.TestCase):
 def setUp(self): self.tmp=tempfile.TemporaryDirectory(); self.db=Database(str(Path(self.tmp.name)/"t.db"))
 def tearDown(self): self.db.conn.close(); self.tmp.cleanup()
 def test_notes_default_staff_private_and_public_filter_isolated(self):
  private=self.db.create_match_note(1,"A",10,"staff","private",100)
  public=self.db.create_match_note(1,"A",11,"public","public",101)
  self.assertEqual([r["id"] for r in self.db.list_match_notes(1,"A")],[public])
  self.assertEqual(len(self.db.list_match_notes(1,"A",include_staff_only=True)),2)
  self.assertEqual(self.db.list_match_notes(2,"A",include_staff_only=True),[])
 def test_note_records_last_editor(self):
  nid=self.db.create_match_note(1,"A",10,"public","first",100)
  self.db.update_match_note(nid,"updated",200,editor_id=12)
  self.assertEqual(self.db.get_match_note(nid)["updated_by"],12)
 def test_invalid_visibility_is_rejected(self):
  with self.assertRaises(ValueError): self.db.create_match_note(1,"A",10,"private","secret",100)
 def test_update_delete_match_note_does_not_change_result_note(self):
  self.db.add_match(1,"Opponent",1,0,"league",None,"legacy",2,{}, {})
  nid=self.db.create_match_note(1,"1",2,"staff","new",100)
  self.db.update_match_note(nid,"edited",200)
  self.db.delete_match_note(nid)
  self.assertEqual(self.db.conn.execute("SELECT note FROM matches").fetchone()[0],"legacy")

if __name__=="__main__": unittest.main()
