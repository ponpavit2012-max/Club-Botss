import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import discord
from cogs.availability import Availability
from cogs.matchday import _embed
from cogs.training_insights import TrainingInsights
from cogs.match_notes import MatchNotes
from cogs.player_week import PlayerWeek
from database import Database

class EmbedLimitTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.db=Database(str(Path(self.tmp.name)/"t.db"))
 def tearDown(self): self.db.conn.close(); self.tmp.cleanup()
 def test_matchday_rsvp_lists_fit_discord_field_limit(self):
  mid=self.db.create_matchday(1,2,"Club","league",1000,None,None,None,3,"en")
  for uid in range(1,180): self.db.set_matchday_rsvp(mid,uid,"player","ready")
  embed=_embed(None,self.db.get_matchday(mid),self.db.get_matchday_rsvps(mid))
  self.assertTrue(all(len(f.value)<=1024 for f in embed.fields))
  self.assertIn("ready players", embed.description)
 def test_training_insights_paginates_at_embed_field_limit(self):
  roster=[]
  for i in range(30):
   tid=self.db.add_training(1,2,f"Training {i}",100+i,9); roster.append(tid)
  cog=TrainingInsights(type("Bot",(),{"db":self.db})())
  embeds=cog.build_report_embeds(None,"en",{tid:{"present":1,"unavailable":0,"unsure":0,"no_response":0} for tid in roster})
  self.assertGreaterEqual(len(embeds),2)
  self.assertTrue(all(len(e.fields)<=25 for e in embeds))
 def test_availability_list_splits_large_results_into_pages(self):
  rows=[{"user_id":uid,"status":"ready","note":"x"*160} for uid in range(80)]
  embeds=Availability.build_availability_embeds(None,"en",rows)
  self.assertGreaterEqual(len(embeds),2)
  self.assertTrue(all(len(e.description or "")<=4096 for e in embeds))
 def test_match_notes_split_large_results_into_pages(self):
  rows=[{"id":i,"author_id":i,"visibility":"public","body":"x"*1300,"created_at":i} for i in range(1,8)]
  embeds=MatchNotes.build_note_embeds(None,"en","opponent",rows)
  self.assertGreaterEqual(len(embeds),2)
  self.assertTrue(all(len(e.description or "")<=4096 for e in embeds))
 def test_player_week_expirer_retries_unannounced_closed_results(self):
  pid=self.db.create_player_week_poll(1,2,"POTW",9999999999,3,[10,11],"en")
  self.db.finalize_player_week_poll(pid,1,2,[10],1)
  self.assertEqual(self.db.unannounced_player_week_results()[0]["poll_id"],pid)
  self.assertEqual(self.db.player_week_polls_to_close(9999999999),[])
  self.assertTrue(hasattr(PlayerWeek,"retry_unannounced_results"))

if __name__=="__main__": unittest.main()
