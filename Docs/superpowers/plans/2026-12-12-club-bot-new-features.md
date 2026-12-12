# Club Bot New Features Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add seven independent Thai/English Discord bot features without changing existing feature behavior.

**Architecture:** Add isolated cogs/services and dedicated SQLite tables for new state; register the new cogs and extend schema additively. New features may read existing training RSVP rows only. Shared helpers such as command language options, theme, staff authorization, and database connection are reused without changing existing command flows.

**Tech Stack:** Python 3.10+, discord.py 2.4+, SQLite (`sqlite3`), pytest (new tests; no test suite currently exists).

**Spec:** `Docs/new-features-design.md`

## Global Constraints

- Add new functionality only; do not change existing command names, controls, sequence, or observable behavior.
- Every new command provides a `language` choice for Thai or English; localize descriptions, options, embeds, buttons, errors, and reminders.
- Persist IDs and state for new persistent Discord controls so they survive bot restarts.
- Use new tables for new mutable data; Training Insights reads existing RSVP data read-only.
- Roster Availability persists across process restarts but expires/resets at the next date boundary in `config.TZ`.
- Backup/restore remains local; restrict paths to `config.BACKUP_DIR`, validate backup files, create a pre-restore backup, and require explicit staff/admin confirmation.
- New commands and data must not alter `/schedule`, `/training`, `/result`, `/motm-vote`, or their existing tables/controls.

## Review Focus

- Thai/English option omitted or selected: every command and persistent post uses the resolved/selected language consistently.
- Process restart with active new controls: new controls continue to route correctly without altering legacy controls.
- Timezone boundary: availability expires at local midnight in `config.TZ`, including UTC dates that differ.
- Restore path and malformed backup: traversal/arbitrary paths and corrupt/non-SQLite files are rejected without replacing the live database.
- Legacy compatibility: an existing `club.db` initializes with additive migrations and pre-existing command data/behavior remains intact.

---

## File Structure

- Modify `database.py`: add only new tables and focused methods for matchday hubs, check-ins, availability, weekly polls/votes, match notes, and backup metadata if needed. Existing methods retain behavior.
- Modify `main.py`: register new cogs only; do not reorder or edit existing extensions beyond appending new extension names.
- Create `utils/backup.py`: safe SQLite backup, validation, retention, restore orchestration helpers.
- Create new feature cogs: `cogs/matchday.py`, `cogs/match_checkin.py`, `cogs/training_insights.py`, `cogs/availability.py`, `cogs/backup.py`, `cogs/player_week.py`, `cogs/match_notes.py`.
- Create tests under `tests/`: database, time-boundary, security, and command/helper behavior. Use temporary SQLite files and mocked Discord interactions; do not contact Discord or use the real `club.db` in tests.
- Do not modify existing cogs (`schedule.py`, `training.py`, `results.py`, `vote.py`, etc.) or their current command logic.

## Task 1: Test foundation and additive database tables

**Files:**
- Modify: `database.py`
- Modify: `main.py` (append new extension registrations only as cogs land; do not register nonexistent modules in an intermediate runnable state)
- Create: `tests/conftest.py`
- Create: `tests/test_new_schema.py`

**Interfaces:**
- Produces dedicated CRUD methods for feature entities; each method uses the feature's own table and never writes existing feature tables.
- Schema tables: `matchday_hubs`, `matchday_rsvps`, `match_checkins`, `player_availability`, `player_week_polls`, `player_week_candidates`, `player_week_votes`, `match_notes`.

- [ ] **Step 1: Write failing tests for additive schema and legacy preservation**
  - Test creating a `Database` on a fresh temporary file creates every new table.
  - Test opening an existing database containing representative `fixtures`, `training_rsvp`, `matches`, and `polls` rows preserves row values and remains queryable.
  - Test running initialization twice creates no duplicate data and no schema error.
- [ ] **Step 2: Run `pytest tests/test_new_schema.py -q` and confirm expected failures**
- [ ] **Step 3: Add new `CREATE TABLE IF NOT EXISTS` definitions and indexes to `SCHEMA`**
  - All new tables use stable primary keys and guild-scoped lookups.
  - Do not change existing table definitions or `_migrate` behavior except append additive migration work if a new table requires it.
- [ ] **Step 4: Run `pytest tests/test_new_schema.py -q` and confirm all pass**

## Task 2: Matchday Hub and independent Match Check-in

**Files:**
- Modify: `database.py`
- Create: `cogs/matchday.py`
- Create: `cogs/match_checkin.py`
- Create: `tests/test_matchday.py`
- Create: `tests/test_match_checkin.py`
- Modify: `main.py` (append new extensions)

**Interfaces:**
- `Database.create_matchday(guild_id, channel_id, opponent, match_type, start_ts, mode, formation, note, created_by, lang) -> int`
- `Database.get_matchday(matchday_id)` and `Database.list_matchdays(guild_id, status=None)`
- `Database.set_matchday_rsvp(matchday_id, user_id, display_name, status) -> None`
- `Database.set_matchday_message(matchday_id, channel_id, message_id) -> None`
- `Database.set_matchday_status(matchday_id, status) -> None`
- `Database.set_match_checkin(matchday_id, user_id, checked_in) -> None`
- `Database.list_matchday_checkins(matchday_id)`

- [ ] **Step 1: Write failing database tests** for guild scoping, RSVP isolation from `fixture_rsvp`, check-in isolation, and status closure.
- [ ] **Step 2: Run the two focused tests and confirm failures**
- [ ] **Step 3: Implement the listed database methods in `database.py`** using only new tables.
- [ ] **Step 4: Write failing cog/helper tests** for Thai/English embeds, staff-only create/edit/cancel, member RSVP, check-in window open/closed behavior, and rejecting a hub ID from another guild.
- [ ] **Step 5: Run focused tests and confirm expected failures**
- [ ] **Step 6: Implement `/matchday` command group and `/match-checkin` command group** in separate cogs.
  - Each command includes `@lang_option` and uses `resolve`/`tx` consistently.
  - Matchday card has its own persistent dynamic controls; check-in is tied only to a new Matchday Hub ID.
  - Check-in requires explicit configured/open window state and never infers attendance from `/schedule` RSVP.
- [ ] **Step 7: Register the two new cogs and run focused tests**
  - Run: `pytest tests/test_matchday.py tests/test_match_checkin.py -q`
  - Expected: PASS; existing schedule tests/behavior unchanged.

## Task 3: Training Insights read-only report

**Files:**
- Create: `cogs/training_insights.py`
- Create: `tests/test_training_insights.py`
- Modify: `main.py` (append extension)

**Interfaces:**
- `TrainingInsights.summarize(guild_id: int, start_ts: int, end_ts: int) -> dict[str, dict[str, int]]`
- Status keys are exactly `present`, `unavailable`, `unsure`, `no_response`; values are counts. Map existing RSVP values `yes` → `present`, `no` → `unavailable`, `maybe` → `unsure`. Compute no-response per session from current roster members who have no RSVP row; do not classify non-response as absence.

- [ ] **Step 1: Write failing tests** with RSVP rows for `yes`/`no`/`maybe`, one current roster member without a response, a training outside range, and an open/closed session; include all sessions whose `start_ts` is in range and use `roster` as the denominator for no-response.
- [ ] **Step 2: Run `pytest tests/test_training_insights.py -q` and confirm failures**
- [ ] **Step 3: Implement the report query** using read-only `SELECT` statements against `trainings` and `training_rsvp`; do not call any mutation method.
- [ ] **Step 4: Add bilingual `/training-insights` command** with date range inputs and status counts/percentages.
- [ ] **Step 5: Register cog and run focused tests**
  - Run: `pytest tests/test_training_insights.py -q`
  - Expected: PASS; verify database snapshot of the source rows is unchanged.

## Task 4: Roster Availability with local-day expiry

**Files:**
- Modify: `database.py`
- Create: `cogs/availability.py`
- Create: `tests/test_availability.py`
- Modify: `main.py` (append extension)

**Interfaces:**
- `Database.set_availability(guild_id, user_id, status, note, set_at, expires_at) -> None`
- `Database.get_availability(guild_id, user_id, now_ts) -> row | None` (returns `None` when expired)
- `Database.list_availability(guild_id, now_ts, status=None)` (excludes expired rows)
- `Availability.local_day_bounds(now: datetime, tz) -> tuple[int, int]`

- [ ] **Step 1: Write failing tests** for `ready`/`resting`/`away`, persistence on database reopen, expiry at local midnight, UTC/local date disagreement, and no visibility of expired state.
- [ ] **Step 2: Run `pytest tests/test_availability.py -q` and confirm failures**
- [ ] **Step 3: Implement table CRUD and timezone boundary helper** using `config.TZ`; store UTC epoch timestamps and compare by exact expiry.
- [ ] **Step 4: Add bilingual `/availability` and `/availability-list` commands**; members manage their own status, staff may view all. Use a status choice and optional note; do not change roster/lineup behavior.
- [ ] **Step 5: Register cog and run focused tests**
  - Run: `pytest tests/test_availability.py -q`
  - Expected: PASS.

## Task 5: Player of the Week

**Files:**
- Modify: `database.py`
- Create: `cogs/player_week.py`
- Create: `tests/test_player_week.py`
- Modify: `main.py` (append extension)

**Interfaces:**
- `Database.create_player_week_poll(guild_id, channel_id, title, end_ts, created_by, candidates, lang) -> int`
- `Database.get_player_week_poll(poll_id)`
- `Database.player_week_candidates(poll_id) -> list[int]`
- `Database.cast_player_week_vote(poll_id, voter_id, candidate_id) -> None`
- `Database.player_week_counts(poll_id) -> dict[int, int]`
- `Database.close_player_week_poll(poll_id) -> None`

- [ ] **Step 1: Write failing tests** for one vote per voter, changing vote before close, self-vote rejection, non-candidate rejection, cross-guild rejection, tie/no-vote result, and scheduled closure.
- [ ] **Step 2: Run focused tests and confirm failures**
- [ ] **Step 3: Implement isolated poll persistence and atomic vote upsert**; do not call existing `poll_*` methods or alter `polls` tables.
- [ ] **Step 4: Implement `/player-week` creation and persistent vote/close controls** with bilingual copy, staff-managed candidates, own-vote prevention, and an expiry task.
- [ ] **Step 5: Register cog and run focused tests**
  - Run: `pytest tests/test_player_week.py -q`
  - Expected: PASS; existing `/motm-vote` remains unchanged.

## Task 6: Match Notes with visibility enforcement

**Files:**
- Modify: `database.py`
- Create: `cogs/match_notes.py`
- Create: `tests/test_match_notes.py`
- Modify: `main.py` (append extension)

**Interfaces:**
- `Database.create_match_note(guild_id, match_ref, author_id, visibility, body, created_at) -> int`
- `Database.get_match_note(note_id)`
- `Database.list_match_notes(guild_id, match_ref=None, include_staff_only=False)`
- `Database.update_match_note(note_id, body, updated_at) -> None`
- `Database.delete_match_note(note_id) -> None`

- [ ] **Step 1: Write failing tests** for default staff-only visibility, public visibility, cross-guild isolation, author edit/delete, staff access, and non-staff denial for staff-only notes.
- [ ] **Step 2: Run `pytest tests/test_match_notes.py -q` and confirm failures**
- [ ] **Step 3: Implement isolated Match Notes CRUD**; do not read or write `matches.note`.
- [ ] **Step 4: Implement bilingual `/match-note` create/list/edit/delete commands** with visibility defaulting to staff-only and authorization checks on every read and mutation.
- [ ] **Step 5: Register cog and run focused tests**
  - Run: `pytest tests/test_match_notes.py -q`
  - Expected: PASS.

## Task 7: Safe local Backup & Restore

**Files:**
- Create: `utils/backup.py`
- Create: `cogs/backup.py`
- Create: `tests/test_backup.py`
- Modify: `main.py` (append extension only if backup cog is independent of initialization)

**Interfaces:**
- `BackupService(database: Database, backup_dir: Path, keep: int)`
- `BackupService.create_backup() -> Path`
- `BackupService.list_backups() -> list[BackupInfo]`
- `BackupService.validate_backup(path: Path) -> bool`
- `BackupService.restore_backup(path: Path, confirm: bool) -> Path` returns path to pre-restore backup

- [ ] **Step 1: Write failing tests** for online backup correctness, retention preserving newest `BACKUP_KEEP`, path traversal rejection, symlink escape rejection where supported, corrupt/empty/wrong-schema backup rejection, confirmation required, and automatic pre-restore backup.
- [ ] **Step 2: Run `pytest tests/test_backup.py -q` and confirm failures**
- [ ] **Step 3: Implement backup service** using `sqlite3.Connection.backup`; resolve and constrain all selected paths to the configured backup directory; validate with SQLite integrity/schema checks before restore.
- [ ] **Step 4: Implement bilingual staff/admin-only `/backup create`, `/backup list`, and `/backup restore`**; restore uses a confirmation button/modal and must safely refresh/replace the active DB connection without deleting the only valid copy.
- [ ] **Step 5: Register cog and run focused tests**
  - Run: `pytest tests/test_backup.py -q`
  - Expected: PASS with no real database touched.

## Task 8: End-to-end compatibility and bilingual audit

**Files:**
- Create: `tests/test_bilingual_commands.py`
- Create: `tests/test_legacy_compatibility.py`
- Modify: new cogs only when a test identifies a missing translation/behavior

- [ ] **Step 1: Add a command inventory test** asserting each new app command exposes a `language` option with Thai and English values.
- [ ] **Step 2: Add localized output checks** for success, denial, expired/closed state, and persistent post labels in both languages.
- [ ] **Step 3: Add legacy compatibility fixture** containing existing schedules, training RSVPs, result rows, and monthly polls; initialize all cogs/schema and assert rows and legacy command registration remain unchanged.
- [ ] **Step 4: Run complete test suite**
  - Run: `pytest -q`
  - Expected: PASS.
- [ ] **Step 5: Run static import/compile verification**
  - Run: `python -m compileall -q .`
  - Expected: exit code 0.
- [ ] **Step 6: Inspect final diff**
  - Confirm only `database.py` additive changes, `main.py` new cog registrations, new cogs/helpers/tests, and approved docs changed.
  - Confirm no edits to existing feature cogs or their command/control behavior.

## Dependencies and execution order

1. Task 1 first, to establish schema and test harness.
2. Tasks 2–7 can then be developed independently, though one shared working tree requires sequential integration unless isolated worktrees are used.
3. Task 8 is the final compatibility gate.
4. Backup/restore must be exercised only with temporary test databases until separately approved for operational use.
