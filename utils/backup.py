from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import tempfile

# Temporary restore snapshots live outside the retention-managed backup directory.
from database import Database

@dataclass(frozen=True)
class BackupInfo:
    path: Path
    created_at: datetime
    size: int

class BackupService:
    def __init__(self,database:Database,backup_dir:Path,keep:int=7):
        self.database=database; self.backup_dir=Path(backup_dir).resolve(); self.keep=max(1,int(keep))
    def _safe_path(self,path:Path)->Path:
        resolved=Path(path).resolve(strict=False)
        try: resolved.relative_to(self.backup_dir)
        except ValueError: raise ValueError("Backup path is outside configured directory")
        if resolved.is_symlink(): raise ValueError("Symlink backup paths are not allowed")
        return resolved
    def create_backup(self)->Path:
        self.backup_dir.mkdir(parents=True,exist_ok=True)
        stamp=datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        dest=self._safe_path(self.backup_dir/f"club-{stamp}.db")
        target=sqlite3.connect(str(dest))
        try: self.database.conn.backup(target); target.commit()
        finally: target.close()
        backups=sorted((p for p in self.backup_dir.glob("club-*.db") if p.is_file()),key=lambda p:p.stat().st_mtime,reverse=True)
        for old in backups[self.keep:]: old.unlink()
        return dest
    def list_backups(self)->list[BackupInfo]:
        self.backup_dir.mkdir(parents=True,exist_ok=True); out=[]
        for p in sorted(self.backup_dir.glob("club-*.db"),key=lambda q:q.stat().st_mtime,reverse=True):
            safe=self._safe_path(p)
            out.append(BackupInfo(safe,datetime.fromtimestamp(safe.stat().st_mtime,timezone.utc),safe.stat().st_size))
        return out
    def validate_backup(self,path:Path)->bool:
        try: safe=self._safe_path(Path(path))
        except (ValueError,OSError): return False
        if not safe.is_file() or safe.stat().st_size==0: return False
        try:
            conn=sqlite3.connect(f"file:{safe.as_posix()}?mode=ro",uri=True)
            try:
                if conn.execute("PRAGMA integrity_check").fetchone()[0]!="ok": return False
                names={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                required={
                    "roster", "matches", "fixtures", "fixture_rsvp", "trainings", "training_rsvp",
                    "matchday_hubs", "matchday_rsvps", "match_checkins", "player_availability",
                    "player_week_polls", "player_week_candidates", "player_week_votes",
                    "player_week_results", "match_notes",
                }
                if not required <= names:
                    return False
                required_columns = {
                    "player_week_polls": {"end_ts", "closed"},
                    "match_notes": {"body", "visibility", "updated_at", "updated_by"},
                }
                return all(
                    columns <= {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
                    for table, columns in required_columns.items()
                )
            finally: conn.close()
        except sqlite3.DatabaseError: return False
    def restore_backup(self,path:Path,confirm:bool=False)->Path:
        if not confirm: raise PermissionError("Explicit confirmation is required")
        safe=self._safe_path(Path(path))
        if not self.validate_backup(safe): raise ValueError("Backup failed validation")
        # Hold a separate temporary snapshot of the chosen source: retention may
        # prune its original path while the mandatory pre-restore backup is made.
        with tempfile.TemporaryDirectory(prefix="club-restore-") as temp_dir:
            restore_copy = Path(temp_dir) / "selected.db"
            source = sqlite3.connect(f"file:{safe.as_posix()}?mode=ro", uri=True)
            target = sqlite3.connect(str(restore_copy))
            try:
                source.backup(target)
                target.commit()
            finally:
                target.close()
                source.close()
            pre_restore = self.create_backup()
            source_copy = sqlite3.connect(f"file:{restore_copy.as_posix()}?mode=ro", uri=True)
            try:
                source_copy.backup(self.database.conn)
                self.database.conn.commit()
            finally:
                source_copy.close()
        return pre_restore
