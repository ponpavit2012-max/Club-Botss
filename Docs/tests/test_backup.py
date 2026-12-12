import tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from database import Database
from utils.backup import BackupService

class BackupTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name); self.db=Database(str(self.root/"live.db")); self.db.conn.execute("INSERT INTO roster (guild_id,user_id,joined_at) VALUES (1,4,10)"); self.db.conn.commit()
 def tearDown(self): self.db.conn.close(); self.tmp.cleanup()
 def test_backup_roundtrip_and_reject_outside_backup_dir(self):
  service=BackupService(self.db,self.root/"backups",2); path=service.create_backup()
  self.assertTrue(service.validate_backup(path))
  self.assertFalse(service.validate_backup(self.root/"live.db"))
  with self.assertRaises(ValueError): service.restore_backup(self.root/"live.db",confirm=True)
 def test_wrong_schema_is_rejected_as_backup(self):
  service=BackupService(self.db,self.root/"backups",2); service.backup_dir.mkdir()
  empty=service.backup_dir/"partial.db"; import sqlite3; conn=sqlite3.connect(empty); conn.execute("CREATE TABLE unrelated (id INTEGER)"); conn.close()
  self.assertFalse(service.validate_backup(empty))
 def test_restore_requires_confirmation_and_creates_pre_restore_backup(self):
  service=BackupService(self.db,self.root/"backups",2); backup=service.create_backup()
  self.db.conn.execute("DELETE FROM roster"); self.db.conn.commit()
  with self.assertRaises(PermissionError): service.restore_backup(backup,confirm=False)
  pre=service.restore_backup(backup,confirm=True)
  self.assertTrue(pre.exists()); self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM roster").fetchone()[0],1)
 def test_retention_keeps_newest_backup_files_only(self):
  service=BackupService(self.db,self.root/"backups",2)
  paths=[service.create_backup() for _ in range(3)]
  self.assertEqual(len(service.list_backups()),2)
  self.assertFalse(paths[0].exists())
 def test_restore_keeps_selected_backup_until_copy_completes_when_retention_is_one(self):
  service=BackupService(self.db,self.root/"single",1); selected=service.create_backup()
  self.db.conn.execute("DELETE FROM roster"); self.db.conn.commit()
  service.restore_backup(selected,confirm=True)
  self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM roster").fetchone()[0],1)
 def test_restore_rejects_backup_missing_current_feature_tables(self):
  service=BackupService(self.db,self.root/"backups",2); service.backup_dir.mkdir()
  import sqlite3
  legacy=service.backup_dir/"legacy.db"
  conn=sqlite3.connect(legacy)
  self.db.conn.backup(conn)
  conn.execute("DROP TABLE matchday_hubs"); conn.commit(); conn.close()
  self.assertFalse(service.validate_backup(legacy))
  with self.assertRaises(ValueError): service.restore_backup(legacy,confirm=True)
 def test_backup_with_required_tables_but_missing_column_is_rejected(self):
  service=BackupService(self.db,self.root/"backups",2); service.backup_dir.mkdir()
  import sqlite3
  path=service.backup_dir/"bad-schema.db"
  conn=sqlite3.connect(path)
  self.db.conn.backup(conn)
  conn.execute("CREATE TABLE malformed (id INTEGER)")
  conn.execute("DROP TABLE player_week_polls")
  conn.execute("CREATE TABLE player_week_polls (id INTEGER PRIMARY KEY, guild_id INTEGER)")
  conn.commit(); conn.close()
  self.assertFalse(service.validate_backup(path))
 def test_corrupt_backup_is_rejected(self):
  service=BackupService(self.db,self.root/"backups",2); service.backup_dir.mkdir()
  bad=service.backup_dir/"bad.db"; bad.write_bytes(b"not sqlite")
  self.assertFalse(service.validate_backup(bad))

if __name__=="__main__": unittest.main()
