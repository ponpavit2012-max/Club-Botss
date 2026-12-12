import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from main import EXTENSIONS
from utils.guild import LANG_CHOICES

class BilingualTests(unittest.TestCase):
 def test_all_registered_extensions_have_setup(self):
  import importlib
  for extension in EXTENSIONS:
   self.assertTrue(callable(getattr(importlib.import_module(extension), "setup", None)), extension)
 def test_all_new_cogs_are_registered(self):
  self.assertTrue({"cogs.matchday","cogs.match_checkin","cogs.training_insights","cogs.availability","cogs.player_week","cogs.match_notes","cogs.backup"} <= set(EXTENSIONS))
 def test_language_choice_offers_thai_and_english(self):
  self.assertEqual([c.value for c in LANG_CHOICES],["th","en"])
 def test_backup_restore_buttons_are_bilingual(self):
  from cogs.backup import BackupRestoreView
  from utils.backup import BackupService
  import tempfile
  from pathlib import Path
  from database import Database
  with tempfile.TemporaryDirectory() as d:
   db=Database(str(Path(d)/"x.db")); view=BackupRestoreView(BackupService(db,Path(d)/"b"),Path(d)/"b"/"x.db","th",1)
   labels={child.label for child in view.children}
   self.assertIn("ยืนยันกู้คืน",labels); self.assertIn("ยกเลิก",labels)
   view=BackupRestoreView(BackupService(db,Path(d)/"b"),Path(d)/"b"/"x.db","en",1)
   labels={child.label for child in view.children}
   self.assertIn("Confirm restore",labels); self.assertIn("Cancel",labels)
   db.conn.close()
 def test_persistent_matchday_button_restores_post_language(self):
  import asyncio
  from types import SimpleNamespace
  from cogs.matchday import MatchdayButton
  from database import Database
  import tempfile
  with tempfile.TemporaryDirectory() as directory:
   db=Database(str(Path(directory)/"club.db"))
   mid=db.create_matchday(1,2,"Lions","league",1000,None,None,None,3,"en")
   client=SimpleNamespace(get_cog=lambda name: SimpleNamespace(db=db))
   interaction=SimpleNamespace(client=client)
   item=SimpleNamespace()
   match={"mid":str(mid),"act":"ready"}
   button=asyncio.run(MatchdayButton.from_custom_id(interaction,item,match))
   self.assertEqual(button.item.label,"Ready")
   db.conn.close()
 def test_persistent_player_week_buttons_restore_post_language(self):
  import asyncio
  from types import SimpleNamespace
  from cogs.player_week import PlayerWeekVote,PlayerWeekClose
  from database import Database
  import tempfile
  with tempfile.TemporaryDirectory() as directory:
   db=Database(str(Path(directory)/"club.db"))
   pid=db.create_player_week_poll(1,2,"POTW",9999999999,3,[10,11],"en")
   client=SimpleNamespace(get_cog=lambda name: SimpleNamespace(db=db))
   interaction=SimpleNamespace(client=client)
   vote=asyncio.run(PlayerWeekVote.from_custom_id(interaction,SimpleNamespace(),{"pid":str(pid),"uid":"10"}))
   close=asyncio.run(PlayerWeekClose.from_custom_id(interaction,SimpleNamespace(),{"pid":str(pid)}))
   self.assertIn("Vote for",vote.item.label)
   self.assertEqual(close.item.label,"Close vote")
   db.conn.close()
 def test_status_and_visibility_choices_are_bilingual(self):
  from cogs.availability import Availability
  from cogs.match_notes import MatchNotes
  for cls in (Availability,MatchNotes):
   for command in cls.__cog_app_commands__:
    for option in command.parameters:
     if option.name in ("status","visibility"):
      self.assertTrue(all(" · " in choice.name for choice in option.choices),f"{cls.__name__}.{command.name}.{option.name}")
 def test_matchday_edit_command_is_registered_and_bilingual(self):
  from cogs.matchday import Matchday
  command=next(command for command in Matchday.__cog_app_commands__ if command.name=="matchday-edit")
  self.assertIn("language",{parameter.name for parameter in command.parameters})
  self.assertTrue({choice.value for choice in next(p for p in command.parameters if p.name=="language").choices}>={"th","en"})
 def test_every_new_command_exposes_th_and_en_language_choices(self):
  from cogs.matchday import Matchday
  from cogs.match_checkin import MatchCheckin
  from cogs.training_insights import TrainingInsights
  from cogs.availability import Availability
  from cogs.player_week import PlayerWeek
  from cogs.match_notes import MatchNotes
  from cogs.backup import Backup
  for cls in (Matchday,MatchCheckin,TrainingInsights,Availability,PlayerWeek,MatchNotes,Backup):
   for command in cls.__cog_app_commands__:
    language=next(p for p in command.parameters if p.name=="language")
    self.assertEqual([choice.value for choice in language.choices],["th","en"], f"{cls.__name__}.{command.name}")
 def test_every_new_command_declares_language_parameter(self):
  from cogs.matchday import Matchday
  from cogs.match_checkin import MatchCheckin
  from cogs.training_insights import TrainingInsights
  from cogs.availability import Availability
  from cogs.player_week import PlayerWeek
  from cogs.match_notes import MatchNotes
  from cogs.backup import Backup
  for cls in (Matchday,MatchCheckin,TrainingInsights,Availability,PlayerWeek,MatchNotes,Backup):
   for command in cls.__cog_app_commands__:
    self.assertIn("language", {p.name for p in command.parameters}, f"{cls.__name__}.{command.name}")

if __name__=="__main__": unittest.main()
