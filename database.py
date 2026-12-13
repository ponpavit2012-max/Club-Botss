"""
ฐานข้อมูล SQLite ไฟล์เดียว (club.db) — ไม่ต้องตั้งเซิร์ฟเวอร์ฐานข้อมูลแยก
สถิติทั้งหมดคำนวณจากตารางผลแข่ง ลบแมตช์ = สถิติถูกหักออกให้อัตโนมัติ
"""
from __future__ import annotations

import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS lineups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL, channel_id INTEGER, message_id INTEGER,
    formation TEXT NOT NULL, title TEXT, creator_id INTEGER NOT NULL,
    start_ts INTEGER, locked INTEGER DEFAULT 0, full_notified INTEGER DEFAULT 0,
    created_at INTEGER NOT NULL, lang TEXT DEFAULT 'th'
);
CREATE TABLE IF NOT EXISTS lineup_slots (
    lineup_id INTEGER NOT NULL, idx INTEGER NOT NULL,
    position TEXT NOT NULL, line TEXT NOT NULL,
    user_id INTEGER, user_name TEXT,
    PRIMARY KEY (lineup_id, idx)
);
CREATE TABLE IF NOT EXISTS lineup_bench (
    lineup_id INTEGER NOT NULL, user_id INTEGER NOT NULL, user_name TEXT,
    joined_at INTEGER NOT NULL,
    PRIMARY KEY (lineup_id, user_id)
);
CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL, opponent TEXT NOT NULL,
    our_score INTEGER NOT NULL, their_score INTEGER NOT NULL,
    match_type TEXT NOT NULL, motm_id INTEGER, note TEXT,
    created_by INTEGER NOT NULL, created_at INTEGER NOT NULL,
    channel_id INTEGER, message_id INTEGER, gk_id INTEGER, fixture_id INTEGER
);
CREATE TABLE IF NOT EXISTS match_events (
    match_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('goal', 'assist')), count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS roster (
    guild_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    number INTEGER, position TEXT, ign TEXT, joined_at INTEGER NOT NULL,
    PRIMARY KEY (guild_id, user_id)
);
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    ign TEXT, position TEXT, experience TEXT, availability TEXT, about TEXT,
    status TEXT NOT NULL DEFAULT 'pending', reviewed_by INTEGER, note TEXT,
    created_at INTEGER NOT NULL, channel_id INTEGER, message_id INTEGER, lang TEXT DEFAULT 'th',
    trial_ts INTEGER, trial_reminded INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS scrims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL, channel_id INTEGER, message_id INTEGER,
    host_id INTEGER NOT NULL, start_ts INTEGER NOT NULL, mode TEXT NOT NULL,
    note TEXT, status TEXT NOT NULL DEFAULT 'open', opponent TEXT,
    reminder_sent INTEGER DEFAULT 0, created_at INTEGER NOT NULL, lang TEXT DEFAULT 'th'
);
CREATE TABLE IF NOT EXISTS scrim_players (
    scrim_id INTEGER NOT NULL, user_id INTEGER NOT NULL, user_name TEXT, joined_at INTEGER NOT NULL,
    PRIMARY KEY (scrim_id, user_id)
);
CREATE TABLE IF NOT EXISTS trainings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL, channel_id INTEGER, message_id INTEGER,
    title TEXT NOT NULL, start_ts INTEGER, created_by INTEGER NOT NULL,
    closed INTEGER DEFAULT 0, created_at INTEGER NOT NULL, lang TEXT DEFAULT 'th'
);
CREATE TABLE IF NOT EXISTS training_rsvp (
    training_id INTEGER NOT NULL, user_id INTEGER NOT NULL, status TEXT NOT NULL,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY (training_id, user_id)
);
CREATE TABLE IF NOT EXISTS user_prefs (user_id INTEGER PRIMARY KEY, lang TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS guild_prefs (guild_id INTEGER PRIMARY KEY, lang TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS fixtures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL, channel_id INTEGER, message_id INTEGER,
    match_type TEXT NOT NULL, opponent TEXT NOT NULL, start_ts INTEGER NOT NULL,
    mode TEXT, formation TEXT, note TEXT, status TEXT NOT NULL DEFAULT 'scheduled',
    created_by INTEGER NOT NULL, reminder_sent INTEGER DEFAULT 0, result_match_id INTEGER,
    created_at INTEGER NOT NULL, lang TEXT DEFAULT 'th'
);
CREATE TABLE IF NOT EXISTS fixture_rsvp (
    fixture_id INTEGER NOT NULL, user_id INTEGER NOT NULL, user_name TEXT,
    status TEXT NOT NULL, noshow INTEGER DEFAULT 0, updated_at INTEGER NOT NULL,
    PRIMARY KEY (fixture_id, user_id)
);
CREATE TABLE IF NOT EXISTS board_messages (
    guild_id INTEGER NOT NULL, kind TEXT NOT NULL, channel_id INTEGER, message_id INTEGER,
    PRIMARY KEY (guild_id, kind)
);
CREATE TABLE IF NOT EXISTS kv (
    guild_id INTEGER NOT NULL, key TEXT NOT NULL, value TEXT,
    PRIMARY KEY (guild_id, key)
);
CREATE TABLE IF NOT EXISTS league_games (
    id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER NOT NULL,
    home TEXT NOT NULL, away TEXT NOT NULL, home_score INTEGER NOT NULL, away_score INTEGER NOT NULL,
    created_by INTEGER, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS polls (
    id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER NOT NULL, channel_id INTEGER, message_id INTEGER,
    title TEXT NOT NULL, end_ts INTEGER NOT NULL, closed INTEGER DEFAULT 0,
    created_by INTEGER NOT NULL, created_at INTEGER NOT NULL, lang TEXT DEFAULT 'th'
);
CREATE TABLE IF NOT EXISTS poll_candidates (poll_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY (poll_id, user_id));
CREATE TABLE IF NOT EXISTS poll_votes (
    poll_id INTEGER NOT NULL, voter_id INTEGER NOT NULL, candidate_id INTEGER NOT NULL,
    PRIMARY KEY (poll_id, voter_id)
);
CREATE TABLE IF NOT EXISTS tryout_slots (
    id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER NOT NULL, start_ts INTEGER NOT NULL,
    capacity INTEGER NOT NULL DEFAULT 1, note TEXT, created_by INTEGER, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tryout_bookings (
    slot_id INTEGER NOT NULL, app_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'requested', created_at INTEGER NOT NULL,
    PRIMARY KEY (slot_id, app_id)
);
CREATE TABLE IF NOT EXISTS matchday_hubs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER NOT NULL, channel_id INTEGER, message_id INTEGER,
    opponent TEXT NOT NULL, match_type TEXT NOT NULL, start_ts INTEGER NOT NULL,
    mode TEXT, formation TEXT, note TEXT, checkin_open INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'scheduled', created_by INTEGER NOT NULL, created_at INTEGER NOT NULL, lang TEXT NOT NULL DEFAULT 'th'
);
CREATE TABLE IF NOT EXISTS matchday_rsvps (
    matchday_id INTEGER NOT NULL, user_id INTEGER NOT NULL, display_name TEXT,
    status TEXT NOT NULL CHECK(status IN ('ready','no')), updated_at INTEGER NOT NULL,
    PRIMARY KEY(matchday_id,user_id)
);
CREATE TABLE IF NOT EXISTS match_checkins (
    matchday_id INTEGER NOT NULL, user_id INTEGER NOT NULL, checked_in INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL, PRIMARY KEY(matchday_id,user_id)
);
CREATE TABLE IF NOT EXISTS player_availability (
    guild_id INTEGER NOT NULL, user_id INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('ready','resting','away')),
    note TEXT, set_at INTEGER NOT NULL, active_from INTEGER NOT NULL, expires_at INTEGER NOT NULL,
    PRIMARY KEY(guild_id,user_id,active_from)
);
CREATE TABLE IF NOT EXISTS player_week_polls (
    id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER NOT NULL, channel_id INTEGER, message_id INTEGER,
    title TEXT NOT NULL, end_ts INTEGER NOT NULL, closed INTEGER NOT NULL DEFAULT 0,
    created_by INTEGER NOT NULL, created_at INTEGER NOT NULL, lang TEXT NOT NULL DEFAULT 'th'
);
CREATE TABLE IF NOT EXISTS player_week_candidates (
    poll_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY(poll_id,user_id)
);
CREATE TABLE IF NOT EXISTS player_week_votes (
    poll_id INTEGER NOT NULL, voter_id INTEGER NOT NULL, candidate_id INTEGER NOT NULL, PRIMARY KEY(poll_id,voter_id)
);
CREATE TABLE IF NOT EXISTS player_week_results (
    poll_id INTEGER NOT NULL, guild_id INTEGER NOT NULL, channel_id INTEGER,
    winners TEXT NOT NULL, top_votes INTEGER NOT NULL, announced INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(poll_id)
);
CREATE TABLE IF NOT EXISTS match_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER NOT NULL, match_ref TEXT,
    author_id INTEGER NOT NULL, visibility TEXT NOT NULL DEFAULT 'staff' CHECK(visibility IN ('public','staff')),
    body TEXT NOT NULL, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, updated_by INTEGER
);
CREATE INDEX IF NOT EXISTS idx_matchday_guild_status ON matchday_hubs(guild_id,status);
CREATE INDEX IF NOT EXISTS idx_player_availability_expiry ON player_availability(guild_id,expires_at);
CREATE INDEX IF NOT EXISTS idx_player_week_end ON player_week_polls(closed,end_ts);
CREATE INDEX IF NOT EXISTS idx_match_notes_guild_ref ON match_notes(guild_id,match_ref);
CREATE TABLE IF NOT EXISTS feature_boards (
    guild_id INTEGER NOT NULL, kind TEXT NOT NULL, channel_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL, local_date TEXT NOT NULL, lang TEXT NOT NULL DEFAULT 'th',
    updated_at INTEGER NOT NULL, PRIMARY KEY (guild_id, kind)
);
CREATE INDEX IF NOT EXISTS idx_events_match ON match_events(match_id);
CREATE INDEX IF NOT EXISTS idx_matches_guild ON matches(guild_id);
"""

MATCH_TYPE_FILTERS = {
    "all": None,
    "official": ("league", "cup"),
    "practice": ("scrim", "friendly"),
}


def _now() -> int:
    return int(time.time())


class Database:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()

    def _migrate(self) -> None:
        """club.db เก่าที่ยังไม่มีคอลัมน์ lang → เพิ่มให้เอง (ข้อมูลเดิมเป็นภาษาไทย)"""
        wanted = [(t, "lang", "TEXT DEFAULT 'th'") for t in ("lineups", "applications", "scrims", "trainings")]
        wanted += [("match_notes", "updated_by", "INTEGER")]
        wanted += [("matches", "gk_id", "INTEGER"), ("matches", "fixture_id", "INTEGER"),
                   ("applications", "trial_ts", "INTEGER"), ("applications", "trial_reminded", "INTEGER DEFAULT 0")]
        for table, col, ddl in wanted:
            cols = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            if col not in cols:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
        self._migrate_old_schedules()

    def _migrate_old_schedules(self) -> None:
        """ตาราง /schedule รุ่นเก่า (match_schedules) → fixtures ใหม่ · ปุ่มบนการ์ดเก่ายังกดได้ · ทำซ้ำได้ไม่ซ้อน"""
        have = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "match_schedules" not in have:
            return
        for old in self.conn.execute("SELECT * FROM match_schedules").fetchall():
            if old["message_id"] and self.conn.execute(
                    "SELECT 1 FROM fixtures WHERE guild_id = ? AND message_id = ?",
                    (old["guild_id"], old["message_id"])).fetchone():
                continue
            kind = old["match_type"] if old["match_type"] in ("league", "cup", "friendly", "scrim") else "scrim"
            fid = self.conn.execute(
                "INSERT INTO fixtures (guild_id, channel_id, message_id, match_type, opponent, start_ts, note, status,"
                " created_by, reminder_sent, created_at, lang) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (old["guild_id"], old["channel_id"], old["message_id"], kind, old["opponent"], old["start_ts"],
                 old["game_plan"], old["status"], old["created_by"], old["reminder_sent"], old["created_at"],
                 old["lang"])).lastrowid
            for r in self.conn.execute("SELECT * FROM schedule_rsvp WHERE schedule_id = ?", (old["id"],)).fetchall():
                self.conn.execute(
                    "INSERT OR IGNORE INTO fixture_rsvp (fixture_id, user_id, user_name, status, noshow, updated_at)"
                    " VALUES (?, ?, NULL, ?, 0, ?)",
                    (fid, r["user_id"], "ready" if r["status"] == "ready" else "no", r["updated_at"]))
        if "schedule_boards" in have:
            for b in self.conn.execute("SELECT * FROM schedule_boards").fetchall():
                self.conn.execute(
                    "INSERT OR IGNORE INTO board_messages (guild_id, kind, channel_id, message_id) VALUES (?, 'upcoming', ?, ?)",
                    (b["guild_id"], b["channel_id"], b["message_id"]))

    # ═════════════════════ LANGUAGE ═════════════════════
    def get_user_lang(self, user_id: int) -> str | None:
        r = self._one("SELECT lang FROM user_prefs WHERE user_id = ?", (user_id,))
        return r["lang"] if r else None

    def set_user_lang(self, user_id: int, lang: str) -> None:
        self._exec("INSERT INTO user_prefs (user_id, lang) VALUES (?, ?)"
                   " ON CONFLICT(user_id) DO UPDATE SET lang = excluded.lang", (user_id, lang))

    def get_guild_lang(self, guild_id: int | None) -> str | None:
        if not guild_id:
            return None
        r = self._one("SELECT lang FROM guild_prefs WHERE guild_id = ?", (guild_id,))
        return r["lang"] if r else None

    def set_guild_lang(self, guild_id: int, lang: str) -> None:
        self._exec("INSERT INTO guild_prefs (guild_id, lang) VALUES (?, ?)"
                   " ON CONFLICT(guild_id) DO UPDATE SET lang = excluded.lang", (guild_id, lang))

    # ── ตัวช่วย ──
    def _exec(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        return cur

    def _one(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        return self.conn.execute(sql, params).fetchone()

    def _all(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, params).fetchall()

    @staticmethod
    def _type_clause(match_filter: str, alias: str = "m") -> tuple[str, tuple]:
        types = MATCH_TYPE_FILTERS.get(match_filter)
        if not types:
            return "", ()
        marks = ",".join("?" * len(types))
        return f" AND {alias}.match_type IN ({marks})", tuple(types)

    # ═════════════════════ NEW FEATURES (isolated from existing command data) ═════════════════════
    def create_matchday(self, guild_id, channel_id, opponent, match_type, start_ts, mode, formation, note, created_by, lang="th") -> int:
        if not opponent.strip() or not match_type.strip(): raise ValueError("opponent and match type are required")
        return self._exec("INSERT INTO matchday_hubs (guild_id,channel_id,opponent,match_type,start_ts,mode,formation,note,created_by,created_at,lang) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (guild_id,channel_id,opponent,match_type,start_ts,mode,formation,note,created_by,_now(),lang)).lastrowid

    def get_matchday(self, mid): return self._one("SELECT * FROM matchday_hubs WHERE id=?", (mid,))
    def update_matchday(self, mid, *, opponent=None, match_type=None, start_ts=None, mode=None, formation=None, note=None):
        fields = {"opponent": opponent, "match_type": match_type, "start_ts": start_ts, "mode": mode, "formation": formation, "note": note}
        updates = {key: value for key, value in fields.items() if value is not None}
        if not updates:
            raise ValueError("at least one field must be provided")
        if "opponent" in updates and not updates["opponent"].strip():
            raise ValueError("opponent is required")
        if "match_type" in updates and not updates["match_type"].strip():
            raise ValueError("match type is required")
        sql = ",".join(f"{key}=?" for key in updates)
        self._exec(f"UPDATE matchday_hubs SET {sql} WHERE id=?", (*updates.values(), mid))
    def list_matchdays(self, guild_id, status=None):
        if status is None: return self._all("SELECT * FROM matchday_hubs WHERE guild_id=? ORDER BY start_ts", (guild_id,))
        return self._all("SELECT * FROM matchday_hubs WHERE guild_id=? AND status=? ORDER BY start_ts", (guild_id,status))
    def set_matchday_rsvp(self, mid, uid, name, status):
        if status not in ("ready","no"): raise ValueError("invalid status")
        self._exec("INSERT INTO matchday_rsvps VALUES (?,?,?,?,?) ON CONFLICT(matchday_id,user_id) DO UPDATE SET display_name=excluded.display_name,status=excluded.status,updated_at=excluded.updated_at", (mid,uid,name,status,_now()))
    def get_matchday_rsvps(self, mid): return self._all("SELECT * FROM matchday_rsvps WHERE matchday_id=? ORDER BY updated_at", (mid,))
    def set_matchday_message(self, mid, channel_id, message_id): self._exec("UPDATE matchday_hubs SET channel_id=?,message_id=? WHERE id=?", (channel_id,message_id,mid))
    def set_matchday_status(self, mid, status):
        if status not in ("scheduled","done","cancelled"): raise ValueError("invalid status")
        self._exec("UPDATE matchday_hubs SET status=? WHERE id=?", (status,mid))
    def set_match_checkin_open(self, mid, is_open): self._exec("UPDATE matchday_hubs SET checkin_open=? WHERE id=?", (int(is_open),mid))
    def match_checkin_is_open(self, mid):
        row=self._one("SELECT checkin_open FROM matchday_hubs WHERE id=?", (mid,)); return bool(row[0]) if row else False
    def set_match_checkin(self, mid, uid, checked): self._exec("INSERT INTO match_checkins VALUES (?,?,?,?) ON CONFLICT(matchday_id,user_id) DO UPDATE SET checked_in=excluded.checked_in,updated_at=excluded.updated_at", (mid,uid,int(checked),_now()))
    def list_matchday_checkins(self, mid): return self._all("SELECT * FROM match_checkins WHERE matchday_id=? ORDER BY updated_at", (mid,))

    def get_feature_board(self, guild_id, kind):
        return self._one("SELECT * FROM feature_boards WHERE guild_id=? AND kind=?", (guild_id, kind))

    def set_feature_board(self, guild_id, kind, channel_id, message_id, local_date, lang="th"):
        self._exec(
            "INSERT INTO feature_boards (guild_id,kind,channel_id,message_id,local_date,lang,updated_at) VALUES (?,?,?,?,?,?,?) "
            "ON CONFLICT(guild_id,kind) DO UPDATE SET channel_id=excluded.channel_id,message_id=excluded.message_id,local_date=excluded.local_date,lang=excluded.lang,updated_at=excluded.updated_at",
            (guild_id, kind, channel_id, message_id, local_date, lang, _now()),
        )

    def training_insight_rows(self, guild_id, start_ts, end_ts):
        return self._all("SELECT t.id AS training_id,t.start_ts,r.user_id,r.status FROM trainings t LEFT JOIN training_rsvp r ON r.training_id=t.id WHERE t.guild_id=? AND t.start_ts>=? AND t.start_ts<? ORDER BY t.start_ts", (guild_id,start_ts,end_ts))

    def get_feature_board(self, guild_id, kind):
        return self._one("SELECT * FROM feature_boards WHERE guild_id=? AND kind=?", (guild_id, kind))

    def set_feature_board(self, guild_id, kind, channel_id, message_id, local_date, lang="th"):
        self._exec(
            "INSERT INTO feature_boards (guild_id,kind,channel_id,message_id,local_date,lang,updated_at) VALUES (?,?,?,?,?,?,?) "
            "ON CONFLICT(guild_id,kind) DO UPDATE SET channel_id=excluded.channel_id,message_id=excluded.message_id,local_date=excluded.local_date,lang=excluded.lang,updated_at=excluded.updated_at",
            (guild_id, kind, channel_id, message_id, local_date, lang, _now()),
        )

    def legacy_insight_rows(self, guild_id, start_ts, end_ts):
        return {
            "roster": self._all("SELECT * FROM roster WHERE guild_id=?", (guild_id,)),
            "trainings": self.training_insight_rows(guild_id, start_ts, end_ts),
            "fixtures": self._all("SELECT * FROM fixtures WHERE guild_id=? AND start_ts>=? AND start_ts<?", (guild_id, start_ts, end_ts)),
            "matches": self._all("SELECT * FROM matches WHERE guild_id=? AND created_at>=? AND created_at<?", (guild_id, start_ts, end_ts)),
            "polls": self._all("SELECT * FROM polls WHERE guild_id=? AND created_at>=? AND created_at<?", (guild_id, start_ts, end_ts)),
        }
    def set_availability(self, guild_id,user_id,status,note,set_at,active_from,expires_at):
        if status not in ("ready","resting","away"): raise ValueError("invalid status")
        self._exec("INSERT INTO player_availability VALUES (?,?,?,?,?,?,?) ON CONFLICT(guild_id,user_id,active_from) DO UPDATE SET status=excluded.status,note=excluded.note,set_at=excluded.set_at,expires_at=excluded.expires_at", (guild_id,user_id,status,note,set_at,active_from,expires_at))
    def get_availability(self,guild_id,user_id,now): return self._one("SELECT * FROM player_availability WHERE guild_id=? AND user_id=? AND active_from<=? AND expires_at>? ORDER BY active_from DESC LIMIT 1", (guild_id,user_id,now,now))
    def list_availability(self,guild_id,now,status=None):
        clause=" AND status=?" if status else ""; params=(guild_id,now,now)+((status,) if status else ())
        return self._all("SELECT * FROM player_availability WHERE guild_id=? AND active_from<=? AND expires_at>?"+clause+" ORDER BY status,user_id", params)

    def create_player_week_poll(self,guild_id,channel_id,title,end_ts,created_by,candidates,lang="th"):
        unique=list(dict.fromkeys(int(u) for u in candidates))
        if not 2<=len(unique)<=4: raise ValueError("2-4 distinct candidates required")
        pid=self._exec("INSERT INTO player_week_polls (guild_id,channel_id,title,end_ts,created_by,created_at,lang) VALUES (?,?,?,?,?,?,?)", (guild_id,channel_id,title,end_ts,created_by,_now(),lang)).lastrowid
        self.conn.executemany("INSERT INTO player_week_candidates VALUES (?,?)", [(pid,u) for u in unique]); self.conn.commit(); return pid
    def get_player_week_poll(self,pid): return self._one("SELECT * FROM player_week_polls WHERE id=?", (pid,))
    def set_player_week_message(self,pid,cid,mid): self._exec("UPDATE player_week_polls SET channel_id=?,message_id=? WHERE id=?", (cid,mid,pid))
    def player_week_candidates(self,pid): return [r[0] for r in self._all("SELECT user_id FROM player_week_candidates WHERE poll_id=? ORDER BY user_id", (pid,))]
    def cast_player_week_vote(self,pid,voter,candidate):
        poll=self.get_player_week_poll(pid)
        if not poll or poll["closed"] or poll["end_ts"]<=_now(): raise ValueError("poll closed")
        if voter==candidate: raise ValueError("self vote")
        if candidate not in self.player_week_candidates(pid): raise ValueError("not a candidate")
        self._exec("INSERT INTO player_week_votes VALUES (?,?,?) ON CONFLICT(poll_id,voter_id) DO UPDATE SET candidate_id=excluded.candidate_id", (pid,voter,candidate))
    def validate_player_week_vote(self,pid,voter,candidate,guild_id,now):
        poll=self._one("SELECT * FROM player_week_polls WHERE id=? AND guild_id=?", (pid,guild_id))
        if not poll or poll["closed"] or poll["end_ts"]<=now: return "closed"
        if voter==candidate: return "self_vote"
        if candidate not in self.player_week_candidates(pid): return "invalid_candidate"
        return None
    def player_week_counts(self,pid): return {r["candidate_id"]:r["n"] for r in self._all("SELECT candidate_id,COUNT(*) n FROM player_week_votes WHERE poll_id=? GROUP BY candidate_id", (pid,))}
    def player_week_polls_to_close(self,now): return self._all("SELECT * FROM player_week_polls WHERE closed=0 AND end_ts<=?", (now,))
    def close_player_week_poll(self,pid): self._exec("UPDATE player_week_polls SET closed=1 WHERE id=?", (pid,))
    def finalize_player_week_poll(self, pid, guild_id, channel_id, winners, top_votes):
        serialized=",".join(str(int(uid)) for uid in winners)
        self._exec("INSERT OR IGNORE INTO player_week_results (poll_id,guild_id,channel_id,winners,top_votes) VALUES (?,?,?,?,?)",(pid,guild_id,channel_id,serialized,top_votes))
        self.close_player_week_poll(pid)
        return self._one("SELECT * FROM player_week_results WHERE poll_id=?",(pid,))
    def claim_player_week_result(self,pid):
        cur=self.conn.execute("UPDATE player_week_results SET announced=1 WHERE poll_id=? AND announced=0",(pid,))
        self.conn.commit()
        return cur.rowcount == 1
    def mark_player_week_announced(self,pid): self._exec("UPDATE player_week_results SET announced=1 WHERE poll_id=?",(pid,))
    def unannounced_player_week_results(self): return self._all("SELECT * FROM player_week_results WHERE announced=0")
    def create_match_note(self,guild_id,match_ref,author_id,visibility,body,created_at):
        if visibility not in ("public", "staff"):
            raise ValueError("visibility must be public or staff")
        return self._exec("INSERT INTO match_notes (guild_id,match_ref,author_id,visibility,body,created_at,updated_at) VALUES (?,?,?,?,?,?,?)", (guild_id,match_ref,author_id,visibility,body,created_at,created_at)).lastrowid
    def get_match_note(self,nid): return self._one("SELECT * FROM match_notes WHERE id=?", (nid,))
    def list_match_notes(self,guild_id,match_ref=None,include_staff_only=False):
        vis="" if include_staff_only else " AND visibility='public'"
        if match_ref is None: return self._all(f"SELECT * FROM match_notes WHERE guild_id=?{vis} ORDER BY created_at DESC", (guild_id,))
        return self._all(f"SELECT * FROM match_notes WHERE guild_id=? AND match_ref=?{vis} ORDER BY created_at DESC", (guild_id,match_ref))
    def update_match_note(self,nid,body,updated_at,editor_id=None): self._exec("UPDATE match_notes SET body=?,updated_at=?,updated_by=? WHERE id=?", (body,updated_at,editor_id,nid))
    def delete_match_note(self,nid): self._exec("DELETE FROM match_notes WHERE id=?", (nid,))

    # ═════════════════════ LINEUP ═════════════════════
    def create_lineup(self, guild_id, channel_id, formation, title, creator_id, start_ts, slots, lang="th") -> int:
        cur = self._exec(
            "INSERT INTO lineups (guild_id, channel_id, formation, title, creator_id, start_ts, created_at, lang)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (guild_id, channel_id, formation, title, creator_id, start_ts, _now(), lang),
        )
        lid = cur.lastrowid
        self.conn.executemany(
            "INSERT INTO lineup_slots (lineup_id, idx, position, line) VALUES (?, ?, ?, ?)",
            [(lid, s.idx, s.position, s.line) for s in slots],
        )
        self.conn.commit()
        return lid

    def set_lineup_message(self, lid: int, message_id: int) -> None:
        self._exec("UPDATE lineups SET message_id = ? WHERE id = ?", (message_id, lid))

    def get_lineup(self, lid: int):
        return self._one("SELECT * FROM lineups WHERE id = ?", (lid,))

    def get_slots(self, lid: int):
        return self._all("SELECT * FROM lineup_slots WHERE lineup_id = ? ORDER BY idx", (lid,))

    def get_bench(self, lid: int):
        return self._all("SELECT * FROM lineup_bench WHERE lineup_id = ? ORDER BY joined_at", (lid,))

    def lineup_remove_user(self, lid: int, user_id: int) -> bool:
        a = self.conn.execute(
            "UPDATE lineup_slots SET user_id = NULL, user_name = NULL WHERE lineup_id = ? AND user_id = ?",
            (lid, user_id),
        ).rowcount
        b = self.conn.execute(
            "DELETE FROM lineup_bench WHERE lineup_id = ? AND user_id = ?", (lid, user_id)
        ).rowcount
        self.conn.commit()
        return bool(a or b)

    def lineup_set_slot(self, lid: int, idx: int, user_id: int, name: str) -> None:
        self.lineup_remove_user(lid, user_id)
        self._exec(
            "UPDATE lineup_slots SET user_id = ?, user_name = ? WHERE lineup_id = ? AND idx = ?",
            (user_id, name, lid, idx),
        )

    def lineup_add_bench(self, lid: int, user_id: int, name: str) -> None:
        self.lineup_remove_user(lid, user_id)
        self._exec(
            "INSERT INTO lineup_bench (lineup_id, user_id, user_name, joined_at) VALUES (?, ?, ?, ?)",
            (lid, user_id, name, _now()),
        )

    def set_lineup_flag(self, lid: int, column: str, value: int) -> None:
        if column not in ("locked", "full_notified"):
            raise ValueError(column)
        self._exec(f"UPDATE lineups SET {column} = ? WHERE id = ?", (value, lid))

    # ═════════════════════ MATCHES ═════════════════════
    def add_match(self, guild_id, opponent, our, their, match_type, motm_id, note, created_by,
                  goals: dict[int, int], assists: dict[int, int], gk_id: int | None = None,
                  fixture_id: int | None = None) -> int:
        cur = self._exec(
            "INSERT INTO matches (guild_id, opponent, our_score, their_score, match_type, motm_id, note,"
            " created_by, created_at, gk_id, fixture_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (guild_id, opponent, our, their, match_type, motm_id, note, created_by, _now(), gk_id, fixture_id),
        )
        mid = cur.lastrowid
        rows = [(mid, uid, "goal", n) for uid, n in goals.items()]
        rows += [(mid, uid, "assist", n) for uid, n in assists.items()]
        self.conn.executemany(
            "INSERT INTO match_events (match_id, user_id, kind, count) VALUES (?, ?, ?, ?)", rows
        )
        self.conn.commit()
        return mid

    def set_match_message(self, mid: int, channel_id: int, message_id: int) -> None:
        self._exec("UPDATE matches SET channel_id = ?, message_id = ? WHERE id = ?", (channel_id, message_id, mid))

    def get_match(self, guild_id: int, mid: int):
        return self._one("SELECT * FROM matches WHERE id = ? AND guild_id = ?", (mid, guild_id))

    def delete_match(self, mid: int) -> None:
        self._exec("DELETE FROM match_events WHERE match_id = ?", (mid,))
        self._exec("DELETE FROM matches WHERE id = ?", (mid,))

    def matches(self, guild_id: int, match_filter: str = "all", limit: int | None = None):
        clause, params = self._type_clause(match_filter)
        sql = f"SELECT * FROM matches m WHERE m.guild_id = ?{clause} ORDER BY m.created_at DESC, m.id DESC"
        if limit:
            sql += f" LIMIT {int(limit)}"
        return self._all(sql, (guild_id, *params))

    def leaderboard(self, guild_id: int, category: str, match_filter: str = "all", limit: int = 10):
        """category: goals / assists / ga / motm → [(user_id, goals, assists, motm)]"""
        clause, params = self._type_clause(match_filter)
        rows = self._all(
            f"""
            SELECT e.user_id,
                   SUM(CASE WHEN e.kind = 'goal' THEN e.count ELSE 0 END) AS goals,
                   SUM(CASE WHEN e.kind = 'assist' THEN e.count ELSE 0 END) AS assists
            FROM match_events e JOIN matches m ON m.id = e.match_id
            WHERE m.guild_id = ?{clause}
            GROUP BY e.user_id
            """,
            (guild_id, *params),
        )
        motm_rows = self._all(
            f"SELECT motm_id, COUNT(*) AS n FROM matches m WHERE m.guild_id = ? AND motm_id IS NOT NULL{clause}"
            " GROUP BY motm_id",
            (guild_id, *params),
        )
        stats: dict[int, list[int]] = {}
        for r in rows:
            stats[r["user_id"]] = [r["goals"], r["assists"], 0]
        for r in motm_rows:
            stats.setdefault(r["motm_id"], [0, 0, 0])[2] = r["n"]

        key = {
            "goals":   lambda v: (v[0], v[1]),
            "assists": lambda v: (v[1], v[0]),
            "ga":      lambda v: (v[0] + v[1], v[0]),
            "motm":    lambda v: (v[2], v[0] + v[1]),
        }[category]
        ranked = sorted(stats.items(), key=lambda kv: key(kv[1]), reverse=True)
        ranked = [(uid, *v) for uid, v in ranked if key(v)[0] > 0]
        return ranked[:limit] if limit else ranked

    def player_stats(self, guild_id: int, user_id: int) -> dict:
        r = self._one(
            """
            SELECT COALESCE(SUM(CASE WHEN e.kind = 'goal' THEN e.count END), 0) AS goals,
                   COALESCE(SUM(CASE WHEN e.kind = 'assist' THEN e.count END), 0) AS assists,
                   COUNT(DISTINCT e.match_id) AS involved
            FROM match_events e JOIN matches m ON m.id = e.match_id
            WHERE m.guild_id = ? AND e.user_id = ?
            """,
            (guild_id, user_id),
        )
        motm = self._one(
            "SELECT COUNT(*) AS n FROM matches WHERE guild_id = ? AND motm_id = ?", (guild_id, user_id)
        )["n"]
        board = self.leaderboard(guild_id, "goals", limit=0)
        rank = next((i + 1 for i, row in enumerate(board) if row[0] == user_id), None)
        return {"goals": r["goals"], "assists": r["assists"], "involved": r["involved"],
                "motm": motm, "goal_rank": rank}

    # ═════════════════════ ROSTER ═════════════════════
    def upsert_roster(self, guild_id, user_id, number=None, position=None, ign=None) -> None:
        existing = self.get_roster_member(guild_id, user_id)
        if existing:
            self._exec(
                "UPDATE roster SET number = COALESCE(?, number), position = COALESCE(?, position),"
                " ign = COALESCE(?, ign) WHERE guild_id = ? AND user_id = ?",
                (number, position, ign, guild_id, user_id),
            )
        else:
            self._exec(
                "INSERT INTO roster (guild_id, user_id, number, position, ign, joined_at) VALUES (?, ?, ?, ?, ?, ?)",
                (guild_id, user_id, number, position, ign, _now()),
            )

    def get_roster(self, guild_id: int):
        return self._all("SELECT * FROM roster WHERE guild_id = ? ORDER BY number IS NULL, number, joined_at", (guild_id,))

    def get_roster_member(self, guild_id: int, user_id: int):
        return self._one("SELECT * FROM roster WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))

    def remove_roster(self, guild_id: int, user_id: int) -> bool:
        return self._exec("DELETE FROM roster WHERE guild_id = ? AND user_id = ?", (guild_id, user_id)).rowcount > 0

    def number_owner(self, guild_id: int, number: int):
        return self._one("SELECT user_id FROM roster WHERE guild_id = ? AND number = ?", (guild_id, number))

    def roster_count(self, guild_id: int) -> int:
        return self._one("SELECT COUNT(*) AS n FROM roster WHERE guild_id = ?", (guild_id,))["n"]

    # ═════════════════════ APPLICATIONS ═════════════════════
    def add_application(self, guild_id, user_id, ign, position, experience, availability, about, lang="th") -> int:
        return self._exec(
            "INSERT INTO applications (guild_id, user_id, ign, position, experience, availability, about, created_at, lang)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (guild_id, user_id, ign, position, experience, availability, about, _now(), lang),
        ).lastrowid

    def set_application_message(self, app_id: int, channel_id: int, message_id: int) -> None:
        self._exec("UPDATE applications SET channel_id = ?, message_id = ? WHERE id = ?", (channel_id, message_id, app_id))

    def get_application(self, app_id: int):
        return self._one("SELECT * FROM applications WHERE id = ?", (app_id,))

    def latest_application(self, guild_id: int, user_id: int, status: str | None = None):
        sql = "SELECT * FROM applications WHERE guild_id = ? AND user_id = ?"
        params: tuple = (guild_id, user_id)
        if status:
            sql += " AND status = ?"
            params += (status,)
        return self._one(sql + " ORDER BY id DESC LIMIT 1", params)

    def set_application_status(self, app_id: int, status: str, reviewer_id: int, note: str | None) -> None:
        self._exec("UPDATE applications SET status = ?, reviewed_by = ?, note = ? WHERE id = ?",
                   (status, reviewer_id, note, app_id))

    # ═════════════════════ SCRIMS ═════════════════════
    def add_scrim(self, guild_id, channel_id, host_id, start_ts, mode, note, lang="th") -> int:
        return self._exec(
            "INSERT INTO scrims (guild_id, channel_id, host_id, start_ts, mode, note, created_at, lang)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (guild_id, channel_id, host_id, start_ts, mode, note, _now(), lang),
        ).lastrowid

    def set_scrim_message(self, sid: int, message_id: int) -> None:
        self._exec("UPDATE scrims SET message_id = ? WHERE id = ?", (message_id, sid))

    def get_scrim(self, sid: int):
        return self._one("SELECT * FROM scrims WHERE id = ?", (sid,))

    def set_scrim_status(self, sid: int, status: str, opponent: str | None = None) -> None:
        self._exec("UPDATE scrims SET status = ?, opponent = COALESCE(?, opponent) WHERE id = ?", (status, opponent, sid))

    def reopen_scrim(self, sid: int) -> None:
        self._exec("UPDATE scrims SET status = 'open', opponent = NULL, reminder_sent = 0 WHERE id = ?", (sid,))

    def scrim_players(self, sid: int):
        return self._all("SELECT * FROM scrim_players WHERE scrim_id = ? ORDER BY joined_at", (sid,))

    def toggle_scrim_player(self, sid: int, user_id: int, name: str) -> bool:
        """คืน True ถ้าเข้าร่วม, False ถ้าถอนตัว"""
        if self._exec("DELETE FROM scrim_players WHERE scrim_id = ? AND user_id = ?", (sid, user_id)).rowcount:
            return False
        self._exec("INSERT INTO scrim_players (scrim_id, user_id, user_name, joined_at) VALUES (?, ?, ?, ?)",
                   (sid, user_id, name, _now()))
        return True

    def scrims_needing_reminder(self, now: int, lead_seconds: int):
        return self._all(
            "SELECT * FROM scrims WHERE status = 'closed' AND reminder_sent = 0 AND start_ts - ? <= ? AND start_ts > ?",
            (now, lead_seconds, now - 600),
        )

    def scrims_to_expire(self, now: int):
        return self._all("SELECT * FROM scrims WHERE status = 'open' AND start_ts < ?", (now,))

    def mark_scrim_reminded(self, sid: int) -> None:
        self._exec("UPDATE scrims SET reminder_sent = 1 WHERE id = ?", (sid,))

    # ═════════════════════ TRAINING ═════════════════════
    def add_training(self, guild_id, channel_id, title, start_ts, created_by, lang="th") -> int:
        return self._exec(
            "INSERT INTO trainings (guild_id, channel_id, title, start_ts, created_by, created_at, lang)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (guild_id, channel_id, title, start_ts, created_by, _now(), lang),
        ).lastrowid

    def set_training_message(self, tid: int, message_id: int) -> None:
        self._exec("UPDATE trainings SET message_id = ? WHERE id = ?", (message_id, tid))

    def get_training(self, tid: int):
        return self._one("SELECT * FROM trainings WHERE id = ?", (tid,))

    def close_training(self, tid: int) -> None:
        self._exec("UPDATE trainings SET closed = 1 WHERE id = ?", (tid,))

    def set_rsvp(self, tid: int, user_id: int, status: str) -> str | None:
        """กดซ้ำสถานะเดิม = ยกเลิก → คืนสถานะใหม่ (หรือ None)"""
        cur = self._one("SELECT status FROM training_rsvp WHERE training_id = ? AND user_id = ?", (tid, user_id))
        if cur and cur["status"] == status:
            self._exec("DELETE FROM training_rsvp WHERE training_id = ? AND user_id = ?", (tid, user_id))
            return None
        self._exec(
            "INSERT INTO training_rsvp (training_id, user_id, status, updated_at) VALUES (?, ?, ?, ?)"
            " ON CONFLICT(training_id, user_id) DO UPDATE SET status = excluded.status, updated_at = excluded.updated_at",
            (tid, user_id, status, _now()),
        )
        return status

    def get_rsvps(self, tid: int):
        return self._all("SELECT * FROM training_rsvp WHERE training_id = ? ORDER BY updated_at", (tid,))

    # ═════════════════════ FIXTURES (ตารางแข่ง) ═════════════════════
    def add_fixture(self, guild_id, channel_id, match_type, opponent, start_ts, mode, formation, note,
                    created_by, lang="th") -> int:
        return self._exec(
            "INSERT INTO fixtures (guild_id, channel_id, match_type, opponent, start_ts, mode, formation, note,"
            " created_by, created_at, lang) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (guild_id, channel_id, match_type, opponent, start_ts, mode, formation, note, created_by, _now(), lang),
        ).lastrowid

    def set_fixture_message(self, fid: int, channel_id: int, message_id: int) -> None:
        self._exec("UPDATE fixtures SET channel_id = ?, message_id = ? WHERE id = ?", (channel_id, message_id, fid))

    def get_fixture(self, fid: int):
        return self._one("SELECT * FROM fixtures WHERE id = ?", (fid,))

    def set_fixture_status(self, fid: int, status: str) -> None:
        self._exec("UPDATE fixtures SET status = ? WHERE id = ?", (status, fid))

    def upcoming_fixtures(self, guild_id: int, now: int, grace: int = 1800, limit: int = 5):
        return self._all(
            "SELECT * FROM fixtures WHERE guild_id = ? AND status = 'scheduled' AND start_ts >= ?"
            " ORDER BY start_ts LIMIT ?", (guild_id, now - grace, limit))

    def fixtures_needing_reminder(self, now: int, lead_seconds: int):
        return self._all(
            "SELECT * FROM fixtures WHERE status = 'scheduled' AND reminder_sent = 0"
            " AND start_ts - ? <= ? AND start_ts > ?", (now, lead_seconds, now - 900))

    def mark_fixture_reminded(self, fid: int) -> None:
        self._exec("UPDATE fixtures SET reminder_sent = 1 WHERE id = ?", (fid,))

    def fixtures_to_finish(self, now: int, after: int = 10800):
        """ผ่านเวลาแข่งไปแล้ว 3 ชม. แต่ยังไม่มีใครบันทึกผล → ปิดเป็น done"""
        return self._all("SELECT * FROM fixtures WHERE status = 'scheduled' AND start_ts < ?", (now - after,))

    def fixture_for_result(self, guild_id: int, opponent: str, now: int):
        """หาแมตช์ในตารางที่ชื่อคู่แข่งตรงกัน (ไม่สนตัวพิมพ์) ใกล้เวลาปัจจุบันที่สุด"""
        return self._one(
            "SELECT * FROM fixtures WHERE guild_id = ? AND status = 'scheduled' AND lower(opponent) = lower(?)"
            " AND start_ts <= ? ORDER BY ABS(start_ts - ?) LIMIT 1", (guild_id, opponent.strip(), now + 21600, now))

    def link_fixture_result(self, fid: int, match_id: int) -> None:
        self._exec("UPDATE fixtures SET status = 'done', result_match_id = ? WHERE id = ?", (match_id, fid))
        self._exec("UPDATE matches SET fixture_id = ? WHERE id = ?", (fid, match_id))

    def fixture_rsvps(self, fid: int):
        return self._all("SELECT * FROM fixture_rsvp WHERE fixture_id = ? ORDER BY updated_at", (fid,))

    def set_fixture_rsvp(self, fid: int, user_id: int, name: str, status: str) -> str | None:
        """กดสถานะเดิมซ้ำ = ยกเลิก → คืนสถานะใหม่ (หรือ None)"""
        cur = self._one("SELECT status FROM fixture_rsvp WHERE fixture_id = ? AND user_id = ?", (fid, user_id))
        if cur and cur["status"] == status:
            self._exec("DELETE FROM fixture_rsvp WHERE fixture_id = ? AND user_id = ?", (fid, user_id))
            return None
        self._exec(
            "INSERT INTO fixture_rsvp (fixture_id, user_id, user_name, status, noshow, updated_at)"
            " VALUES (?, ?, ?, ?, 0, ?) ON CONFLICT(fixture_id, user_id) DO UPDATE SET"
            " status = excluded.status, user_name = excluded.user_name, noshow = 0, updated_at = excluded.updated_at",
            (fid, user_id, name, status, _now()))
        return status

    def mark_noshow(self, fid: int, user_id: int, flag: bool = True) -> bool:
        return self._exec("UPDATE fixture_rsvp SET noshow = ? WHERE fixture_id = ? AND user_id = ? AND status = 'ready'",
                          (1 if flag else 0, fid, user_id)).rowcount > 0

    def attendance(self, guild_id: int, now: int):
        """[(user_id, ready, noshow)] เฉพาะแมตช์ที่เริ่มไปแล้ว และไม่ถูกยกเลิก"""
        return self._all(
            """
            SELECT r.user_id, COUNT(*) AS ready, SUM(r.noshow) AS noshow
            FROM fixture_rsvp r JOIN fixtures f ON f.id = r.fixture_id
            WHERE f.guild_id = ? AND f.status != 'cancelled' AND f.start_ts < ? AND r.status = 'ready'
            GROUP BY r.user_id
            """, (guild_id, now))

    def player_attendance(self, guild_id: int, user_id: int, now: int) -> dict:
        for row in self.attendance(guild_id, now):
            if row["user_id"] == user_id:
                ready, ns = row["ready"], row["noshow"] or 0
                return {"ready": ready, "noshow": ns, "rate": (ready - ns) / ready if ready else None}
        return {"ready": 0, "noshow": 0, "rate": None}

    def recent_form(self, guild_id: int, n: int = 5) -> dict[int, int]:
        """คะแนนฟอร์มจาก n แมตช์ล่าสุด: ประตู×3 + แอสซิสต์×2 + MOTM×3"""
        ids = [r["id"] for r in self._all(
            "SELECT id FROM matches WHERE guild_id = ? ORDER BY created_at DESC, id DESC LIMIT ?", (guild_id, n))]
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        score: dict[int, int] = {}
        for r in self._all(f"SELECT user_id, kind, SUM(count) AS c FROM match_events WHERE match_id IN ({marks})"
                           " GROUP BY user_id, kind", tuple(ids)):
            score[r["user_id"]] = score.get(r["user_id"], 0) + r["c"] * (3 if r["kind"] == "goal" else 2)
        for r in self._all(f"SELECT motm_id, COUNT(*) AS c FROM matches WHERE id IN ({marks}) AND motm_id IS NOT NULL"
                           " GROUP BY motm_id", tuple(ids)):
            score[r["motm_id"]] = score.get(r["motm_id"], 0) + r["c"] * 3
        return score

    # ═════════════════════ แผนกสถิติเพิ่มเติม ═════════════════════
    def period_stats(self, guild_id: int, since: int) -> dict[int, tuple[int, int, int]]:
        """{user_id: (goals, assists, motm)} นับตั้งแต่เวลา since"""
        out: dict[int, list[int]] = {}
        for r in self._all(
            """SELECT e.user_id, e.kind, SUM(e.count) AS c FROM match_events e JOIN matches m ON m.id = e.match_id
               WHERE m.guild_id = ? AND m.created_at >= ? GROUP BY e.user_id, e.kind""", (guild_id, since)):
            out.setdefault(r["user_id"], [0, 0, 0])[0 if r["kind"] == "goal" else 1] += r["c"]
        for r in self._all("SELECT motm_id, COUNT(*) AS c FROM matches WHERE guild_id = ? AND created_at >= ?"
                           " AND motm_id IS NOT NULL GROUP BY motm_id", (guild_id, since)):
            out.setdefault(r["motm_id"], [0, 0, 0])[2] += r["c"]
        return {k: tuple(v) for k, v in out.items()}

    def matches_since(self, guild_id: int, since: int):
        return self._all("SELECT * FROM matches WHERE guild_id = ? AND created_at >= ? ORDER BY created_at",
                         (guild_id, since))

    def opponent_matches(self, guild_id: int, opponent: str):
        return self._all("SELECT * FROM matches WHERE guild_id = ? AND lower(opponent) = lower(?)"
                         " ORDER BY created_at DESC, id DESC", (guild_id, opponent.strip()))

    def opponent_scorers(self, guild_id: int, opponent: str):
        return self._all(
            """SELECT e.user_id, SUM(e.count) AS goals FROM match_events e JOIN matches m ON m.id = e.match_id
               WHERE m.guild_id = ? AND lower(m.opponent) = lower(?) AND e.kind = 'goal'
               GROUP BY e.user_id ORDER BY goals DESC LIMIT 5""", (guild_id, opponent.strip()))

    def opponent_names(self, guild_id: int, prefix: str = "", limit: int = 25):
        return [r["opponent"] for r in self._all(
            "SELECT opponent, MAX(created_at) AS t FROM matches WHERE guild_id = ? AND opponent LIKE ?"
            " GROUP BY lower(opponent) ORDER BY t DESC LIMIT ?", (guild_id, f"%{prefix}%", limit))]

    def match_events_for(self, mid: int):
        return self._all("SELECT user_id, kind, count FROM match_events WHERE match_id = ?", (mid,))

    # ═════════════════════ LEAGUE ═════════════════════
    def add_league_game(self, guild_id, home, away, hs, as_, created_by) -> int:
        return self._exec(
            "INSERT INTO league_games (guild_id, home, away, home_score, away_score, created_by, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)", (guild_id, home, away, hs, as_, created_by, _now())).lastrowid

    def league_games(self, guild_id: int):
        return self._all("SELECT * FROM league_games WHERE guild_id = ? ORDER BY created_at, id", (guild_id,))

    def delete_league_game(self, guild_id: int, gid: int) -> bool:
        return self._exec("DELETE FROM league_games WHERE guild_id = ? AND id = ?", (guild_id, gid)).rowcount > 0

    # ═════════════════════ BOARD / KV ═════════════════════
    def get_board(self, guild_id: int, kind: str):
        return self._one("SELECT * FROM board_messages WHERE guild_id = ? AND kind = ?", (guild_id, kind))

    def set_board(self, guild_id: int, kind: str, channel_id: int, message_id: int) -> None:
        self._exec("INSERT INTO board_messages (guild_id, kind, channel_id, message_id) VALUES (?, ?, ?, ?)"
                   " ON CONFLICT(guild_id, kind) DO UPDATE SET channel_id = excluded.channel_id,"
                   " message_id = excluded.message_id", (guild_id, kind, channel_id, message_id))

    def get_kv(self, guild_id: int, key: str) -> str | None:
        r = self._one("SELECT value FROM kv WHERE guild_id = ? AND key = ?", (guild_id, key))
        return r["value"] if r else None

    def set_kv(self, guild_id: int, key: str, value: str) -> None:
        self._exec("INSERT INTO kv (guild_id, key, value) VALUES (?, ?, ?)"
                   " ON CONFLICT(guild_id, key) DO UPDATE SET value = excluded.value", (guild_id, key, value))

    def known_guilds(self) -> list[int]:
        rows = self._all("SELECT guild_id FROM matches UNION SELECT guild_id FROM fixtures"
                         " UNION SELECT guild_id FROM roster UNION SELECT guild_id FROM guild_prefs")
        return [r["guild_id"] for r in rows]

    # ═════════════════════ POLLS (โหวตนักเตะยอดเยี่ยม) ═════════════════════
    def add_poll(self, guild_id, channel_id, title, end_ts, created_by, candidates: list[int], lang="th") -> int:
        pid = self._exec(
            "INSERT INTO polls (guild_id, channel_id, title, end_ts, created_by, created_at, lang)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)", (guild_id, channel_id, title, end_ts, created_by, _now(), lang)).lastrowid
        self.conn.executemany("INSERT INTO poll_candidates (poll_id, user_id) VALUES (?, ?)",
                              [(pid, u) for u in candidates])
        self.conn.commit()
        return pid

    def set_poll_message(self, pid: int, message_id: int) -> None:
        self._exec("UPDATE polls SET message_id = ? WHERE id = ?", (message_id, pid))

    def get_poll(self, pid: int):
        return self._one("SELECT * FROM polls WHERE id = ?", (pid,))

    def poll_candidates(self, pid: int) -> list[int]:
        return [r["user_id"] for r in self._all("SELECT user_id FROM poll_candidates WHERE poll_id = ? ORDER BY rowid", (pid,))]

    def cast_vote(self, pid: int, voter_id: int, candidate_id: int) -> None:
        self._exec("INSERT INTO poll_votes (poll_id, voter_id, candidate_id) VALUES (?, ?, ?)"
                   " ON CONFLICT(poll_id, voter_id) DO UPDATE SET candidate_id = excluded.candidate_id",
                   (pid, voter_id, candidate_id))

    def poll_counts(self, pid: int) -> dict[int, int]:
        return {r["candidate_id"]: r["n"] for r in self._all(
            "SELECT candidate_id, COUNT(*) AS n FROM poll_votes WHERE poll_id = ? GROUP BY candidate_id", (pid,))}

    def close_poll(self, pid: int) -> None:
        self._exec("UPDATE polls SET closed = 1 WHERE id = ?", (pid,))

    def polls_to_close(self, now: int):
        return self._all("SELECT * FROM polls WHERE closed = 0 AND end_ts <= ?", (now,))

    # ═════════════════════ TRYOUT TICKET เพิ่มเติม ═════════════════════
    def application_by_channel(self, channel_id: int):
        return self._one("SELECT * FROM applications WHERE channel_id = ? ORDER BY id DESC LIMIT 1", (channel_id,))

    def set_trial(self, app_id: int, ts: int) -> None:
        self._exec("UPDATE applications SET trial_ts = ?, trial_reminded = 0 WHERE id = ?", (ts, app_id))

    def trials_needing_reminder(self, now: int, lead_seconds: int):
        return self._all("SELECT * FROM applications WHERE status = 'pending' AND trial_ts IS NOT NULL"
                         " AND trial_reminded = 0 AND trial_ts - ? <= ? AND trial_ts > ?",
                         (now, lead_seconds, now - 900))

    def mark_trial_reminded(self, app_id: int) -> None:
        self._exec("UPDATE applications SET trial_reminded = 1 WHERE id = ?", (app_id,))

    def latest_lineup(self, guild_id: int, size: int | None = None):
        """ไลน์อัพล่าสุดที่มีคนจองแล้ว (กรองตามจำนวนผู้เล่นรวมโกลได้)"""
        for row in self._all("SELECT * FROM lineups WHERE guild_id = ? ORDER BY id DESC LIMIT 30", (guild_id,)):
            slots = self.get_slots(row["id"])
            if size and len(slots) != size:
                continue
            if any(s["user_id"] for s in slots):
                return row
        return None

    # ═════════════════════ TRYOUT SLOTS (ให้ผู้สมัครเลือกเวลาทดสอบ) ═════════════════════
    def add_slot(self, guild_id, start_ts, capacity, note, created_by) -> int:
        return self._exec("INSERT INTO tryout_slots (guild_id, start_ts, capacity, note, created_by, created_at)"
                          " VALUES (?, ?, ?, ?, ?, ?)", (guild_id, start_ts, capacity, note, created_by, _now())).lastrowid

    def get_slot(self, sid: int):
        return self._one("SELECT * FROM tryout_slots WHERE id = ?", (sid,))

    def slots(self, guild_id: int, now: int, limit: int = 25):
        return self._all("SELECT * FROM tryout_slots WHERE guild_id = ? AND start_ts >= ? ORDER BY start_ts LIMIT ?",
                         (guild_id, now, limit))

    def delete_slot(self, guild_id: int, sid: int) -> bool:
        ok_ = self._exec("DELETE FROM tryout_slots WHERE guild_id = ? AND id = ?", (guild_id, sid)).rowcount > 0
        if ok_:
            self._exec("DELETE FROM tryout_bookings WHERE slot_id = ?", (sid,))
        return ok_

    def slot_bookings(self, sid: int, active_only: bool = False):
        extra = " AND status IN ('requested', 'approved')" if active_only else ""
        return self._all(f"SELECT * FROM tryout_bookings WHERE slot_id = ?{extra} ORDER BY created_at", (sid,))

    def slot_taken(self, sid: int) -> int:
        return self._one("SELECT COUNT(*) AS n FROM tryout_bookings WHERE slot_id = ?"
                         " AND status IN ('requested', 'approved')", (sid,))["n"]

    def open_slots(self, guild_id: int, now: int, app_id: int):
        """ช่วงเวลาที่ยังว่างและใบสมัครนี้ยังไม่ได้จอง"""
        return [r for r in self.slots(guild_id, now + 600) if self.slot_taken(r["id"]) < r["capacity"]
                and not self._one("SELECT 1 FROM tryout_bookings WHERE slot_id = ? AND app_id = ?"
                                  " AND status IN ('requested', 'approved')", (r["id"], app_id))]

    def active_booking(self, app_id: int):
        return self._one("SELECT * FROM tryout_bookings WHERE app_id = ? AND status IN ('requested', 'approved')"
                         " ORDER BY created_at DESC LIMIT 1", (app_id,))

    def get_booking(self, sid: int, app_id: int):
        return self._one("SELECT * FROM tryout_bookings WHERE slot_id = ? AND app_id = ?", (sid, app_id))

    def book_slot(self, sid: int, app_id: int, user_id: int) -> None:
        self._exec("UPDATE tryout_bookings SET status = 'cancelled' WHERE app_id = ?"
                   " AND status IN ('requested', 'approved')", (app_id,))
        self._exec("INSERT INTO tryout_bookings (slot_id, app_id, user_id, status, created_at) VALUES (?, ?, ?, 'requested', ?)"
                   " ON CONFLICT(slot_id, app_id) DO UPDATE SET status = 'requested', created_at = excluded.created_at",
                   (sid, app_id, user_id, _now()))

    def set_booking_status(self, sid: int, app_id: int, status: str) -> None:
        self._exec("UPDATE tryout_bookings SET status = ? WHERE slot_id = ? AND app_id = ?", (status, sid, app_id))

    # ═════════════════════ BACKUP ═════════════════════
    def backup_to(self, path: str) -> None:
        dest = sqlite3.connect(path)
        try:
            self.conn.backup(dest)
        finally:
            dest.close()
