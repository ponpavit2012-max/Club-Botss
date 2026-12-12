import tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from database import Database

class PlayerWeekTests(unittest.TestCase):
 def setUp(self): self.tmp=tempfile.TemporaryDirectory(); self.db=Database(str(Path(self.tmp.name)/"t.db"))
 def tearDown(self): self.db.conn.close(); self.tmp.cleanup()
 def test_votes_are_isolated_and_one_voter_can_change_choice(self):
  pid=self.db.create_player_week_poll(1,2,"POTW",9999999999,3,[10,11],"th")
  self.db.cast_player_week_vote(pid,20,10); self.db.cast_player_week_vote(pid,20,11)
  self.assertEqual(self.db.player_week_counts(pid),{11:1})
  self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM poll_votes").fetchone()[0],0)
 def test_self_vote_is_rejected_at_database_boundary(self):
  pid=self.db.create_player_week_poll(1,2,"POTW",9999999999,3,[10,11],"th")
  with self.assertRaises(ValueError): self.db.cast_player_week_vote(pid,10,10)
 def test_non_candidate_vote_is_rejected(self):
  pid=self.db.create_player_week_poll(1,2,"POTW",9999999999,3,[10,11],"th")
  with self.assertRaises(ValueError): self.db.cast_player_week_vote(pid,20,12)
 def test_expired_poll_with_no_votes_has_a_result_record(self):
  pid=self.db.create_player_week_poll(1,2,"POTW",100,3,[10,11],"en")
  self.assertIsNotNone(self.db.finalize_player_week_poll(pid,1,2,[],0))
  self.assertEqual(self.db.unannounced_player_week_results()[0]["winners"],"")
 def test_poll_results_are_persisted_for_restart_safe_announcements(self):
  pid=self.db.create_player_week_poll(1,2,"POTW",9999999999,3,[10,11],"en")
  result=self.db.finalize_player_week_poll(pid,1,2,[11],4)
  self.assertEqual(result["winners"],"11")
  self.assertTrue(self.db.get_player_week_poll(pid)["closed"])
  self.assertEqual(len(self.db.unannounced_player_week_results()),1)
  self.db.mark_player_week_announced(pid)
  self.assertEqual(self.db.unannounced_player_week_results(),[])
 def test_create_defers_before_channel_send(self):
  import asyncio
  from types import SimpleNamespace
  from unittest.mock import AsyncMock, Mock, patch
  from cogs.player_week import PlayerWeek
  member10=SimpleNamespace(id=10,bot=False)
  member11=SimpleNamespace(id=11,bot=False)
  channel=SimpleNamespace(send=AsyncMock(return_value=SimpleNamespace(channel=SimpleNamespace(id=2),id=3)))
  interaction=SimpleNamespace(guild_id=1,channel_id=2,user=SimpleNamespace(id=3),guild=SimpleNamespace(name="Club",icon=None,get_member=lambda uid: {10:member10,11:member11}.get(uid)),channel=channel,response=SimpleNamespace(is_done=Mock(side_effect=[False,True]),defer=AsyncMock(),send_message=AsyncMock()),followup=SimpleNamespace(send=AsyncMock()))
  cog=PlayerWeek(SimpleNamespace(db=self.db))
  with patch("cogs.player_week.is_staff", return_value=True):
   asyncio.run(cog.create.callback(cog, interaction, "<@10> <@11>", 1, None, None))
  interaction.response.defer.assert_awaited_once()

 def test_announcement_claim_is_atomic(self):
  pid=self.db.create_player_week_poll(1,2,"POTW",9999999999,3,[10,11],"en")
  self.db.finalize_player_week_poll(pid,1,2,[11],1)
  self.assertTrue(self.db.claim_player_week_result(pid))
  self.assertFalse(self.db.claim_player_week_result(pid))

 def test_poll_candidates_and_close_state_are_persisted(self):
  pid=self.db.create_player_week_poll(1,2,"POTW",200,3,[10,11],"en")
  self.assertEqual(self.db.player_week_candidates(pid),[10,11])
  self.db.close_player_week_poll(pid); self.assertTrue(self.db.get_player_week_poll(pid)["closed"])

if __name__=="__main__": unittest.main()
