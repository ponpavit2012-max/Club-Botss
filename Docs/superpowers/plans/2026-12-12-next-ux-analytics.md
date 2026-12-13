# Next UX and Analytics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Improve the new Discord bot features with consistent embeds, a persistent daily availability board, easier Player of the Week selection, targeted dropdown assistance, and read-only analysis of legacy data without changing existing command behavior.

**Architecture:** Add small shared presentation and interaction helpers, then extend the existing feature cogs with additive database state and persistent Discord controls. Legacy analytics will use read-only queries over existing tables; no old command, table, or interaction flow will be replaced. The daily availability board will be one persisted message per guild/channel, updated in place across local days and bot restarts.

**Tech Stack:** Python 3.10+, discord.py 2.4+, SQLite, `unittest`, existing `config.TZ`, existing theme/i18n/guild helpers.

**Spec:** `Docs/NEXT-UX-DESIGN.md`

## Global Constraints

- Use the approved targeted approach; do not create a new Club Hub command in this phase.
- Preserve existing `/schedule`, `/training`, `/result`, `/motm-vote`, legacy controls, command names, and observable behavior.
- Every new command, button, select, embed, error, and persisted post supports Thai and English.
- New mutable state uses additive schema changes and stable IDs; legacy data is read-only for analytics.
- Persistent controls must resolve their guild-scoped database record after bot restart.
- Availability expires at local midnight according to `config.TZ`; do not classify missing availability as absence.
- Never trust a user-supplied guild/channel/message/match/poll ID without guild and permission validation.
- Keep Discord payloads within limits: message content <= 2,000 characters, embed description <= 4,096, field value <= 1,024, max 25 fields per embed.
- Do not send database files or legacy member data to external services.
- Use `python -m unittest` for verification because this environment does not currently provide `pytest`.

## Review Focus

- A stale or deleted availability board message must be recreated or repaired without creating duplicate boards; test missing message, wrong channel, restart, and local-midnight rollover in Task 2.
- A UserSelect can include bots, members from another guild, duplicate selections, or fewer/more than 2–4 users; test rejection and localized feedback in Task 3.
- A legacy database may have empty tables, old rows outside the requested range, NULL optional values, or partially migrated columns; test read-only reports and graceful empty output in Task 4.
- A persistent select/button can be clicked after its entity is closed, cancelled, expired, or moved across guilds; test denial and no mutation in Tasks 2–3 and 5.
- Large rosters, notes, analytics results, and legacy events can exceed Discord limits; test pagination/splitting and no partial state corruption in Tasks 1–4.

---

### Task 1: Shared UX presentation helpers and embed audit

**Files:**
- Create: `utils/feature_ui.py`
- Modify: `utils/theme.py` only if a small shared helper is required
- Modify: `cogs/matchday.py`, `cogs/match_checkin.py`, `cogs/training_insights.py`, `cogs/match_notes.py`, `cogs/player_week.py`, `cogs/availability.py`
- Create: `Docs/tests/test_feature_ui.py`
- Modify: `Docs/tests/test_embed_limits.py`

**Interfaces:**
- Produces `build_feature_embed(guild, section: str, lang: str, title: str, description: str | None = None, *, color, footer: str | None = None) -> discord.Embed`.
- Produces `paginate_text(text: str, limit: int = 3900) -> list[str]` and `paginate_embed_fields(fields: list[tuple[str, str]], max_fields: int = 25) -> list[list[tuple[str, str]]]`.
- Produces `localized_count(lang: str, count: int, th_label: str, en_label: str) -> str` for consistent summary lines.
- All helpers must be pure/testable where Discord objects are not required and must not mutate legacy database state.

- [ ] **Step 1: Write failing tests**
  - `test_feature_embed_has_consistent_author_color_and_footer`
  - `test_paginate_text_keeps_each_page_under_embed_description_limit`
  - `test_paginate_text_does_not_split_mention_or_line_when_possible`
  - `test_paginate_embed_fields_caps_pages_at_25_fields`
  - `test_empty_data_produces_localized_empty_state`

- [ ] **Step 2: Run the focused tests and confirm the expected failure**

Run: `python -m unittest Docs.tests.test_feature_ui -v`

Expected: FAIL because `utils.feature_ui` and its helpers do not exist.

- [ ] **Step 3: Implement the shared helpers**
  - Reuse `utils.theme.make_embed`, `Color`, `utils.i18n.tx`, and `trunc` rather than creating a second theme system.
  - Split at newline boundaries first and hard-split only when one line itself exceeds the limit.
  - Keep footer language and section labels supplied by the caller so persisted posts retain their creation language.

- [ ] **Step 4: Refactor only new-feature embeds to use the helpers**
  - Matchday summary: add clear counts and consistent status labels.
  - Check-in summary: use paginated content.
  - Training/notes/availability reports: use consistent title, period, count, and empty-state layout.
  - Player Week: keep vote buttons and result semantics unchanged while improving visual hierarchy.
  - Do not edit existing legacy cog output in this task unless a shared helper import is strictly additive.

- [ ] **Step 5: Run focused and existing embed tests**

Run: `python -m unittest Docs.tests.test_feature_ui Docs.tests.test_embed_limits -v`

Expected: PASS with all pages inside Discord limits.

- [ ] **Step 6: Commit**

```bash
git add utils/feature_ui.py utils/theme.py cogs Docs/tests/test_feature_ui.py Docs/tests/test_embed_limits.py
git commit -m "Improve new feature embeds and pagination"
```

### Task 2: Persistent daily Roster Availability board

**Files:**
- Modify: `database.py`
- Modify: `cogs/availability.py`
- Modify: `main.py` only if a background task registration is required by the existing bot lifecycle
- Create: `Docs/tests/test_availability_board.py`

**Interfaces:**
- Add table `feature_boards(guild_id, kind, channel_id, message_id, local_date, lang, updated_at, PRIMARY KEY(guild_id, kind))`, or an equivalent additive schema using the existing `board_messages` pattern without changing legacy rows.
- Produces `Database.get_feature_board(guild_id: int, kind: str) -> Row | None`.
- Produces `Database.set_feature_board(guild_id: int, kind: str, channel_id: int, message_id: int, local_date: str, lang: str) -> None`.
- Produces `Availability.build_daily_board_embed(guild, lang, local_date: str, rows, roster_count: int) -> discord.Embed`.
- Produces `Availability.build_daily_board_view(guild_id: int, local_date: str, lang: str) -> discord.ui.View` with Ready, Resting, Away, List, and Refresh controls.
- Produces `Availability.ensure_daily_board(guild: discord.Guild, *, channel: discord.TextChannel | None = None, lang: str | None = None) -> discord.Message`.

- [ ] **Step 1: Write failing database and helper tests**
  - `test_board_record_survives_database_reopen`
  - `test_local_date_uses_configured_timezone`
  - `test_board_embed_contains_counts_and_localized_empty_state`
  - `test_board_view_contains_three_status_actions_and_refresh`
  - `test_expired_previous_day_statuses_are_not_counted`
  - `test_large_board_output_stays_within_embed_limits`

- [ ] **Step 2: Run tests and confirm failure**

Run: `python -m unittest Docs.tests.test_availability_board -v`

Expected: FAIL because board persistence and board helpers do not exist.

- [ ] **Step 3: Add additive board persistence**
  - Create the new table with `CREATE TABLE IF NOT EXISTS`.
  - Preserve existing `board_messages` rows and legacy behavior.
  - Scope every lookup by `guild_id` and fixed board kind `availability_daily`.

- [ ] **Step 4: Implement the board embed and persistent view**
  - Display local date, counts by Ready/Resting/Away, roster context, and no-response count without treating it as absence.
  - Resolve button language from the persisted board language after restart.
  - Every callback rechecks guild ID, current local date, and member identity before mutation.
  - A status click writes `player_availability`, then edits the existing board message.

- [ ] **Step 5: Implement board creation/reconciliation**
  - Reuse the stored message if it exists in the expected channel.
  - If the message is deleted or the channel is unavailable, create one replacement and update the single board record.
  - On a new local date, update the same message to the new date and current rows.
  - Do not create a new post for every user click or every restart.
  - Use an existing configured availability channel when available; otherwise expose a staff-only setup/refresh command using the current interaction channel.

- [ ] **Step 6: Run focused tests and full availability tests**

Run: `python -m unittest Docs.tests.test_availability_board Docs.tests.test_availability -v`

Expected: PASS, including restart, missing-message, permission, timezone, and limit cases.

- [ ] **Step 7: Commit**

```bash
git add database.py cogs/availability.py main.py Docs/tests/test_availability_board.py
 git commit -m "Add persistent daily availability board"
```

### Task 3: Player of the Week selection and mention fallback

**Files:**
- Modify: `cogs/player_week.py`
- Create: `utils/mentions.py`
- Modify: `Docs/tests/test_player_week.py`
- Create: `Docs/tests/test_player_week_ui.py`

**Interfaces:**
- Produces `parse_member_mentions(text: str, guild: discord.Guild) -> list[discord.Member]` supporting `<@123>`, `<@!123>`, and unambiguous display-name/username fallback.
- Produces `PlayerWeekNomineeView` with a `discord.ui.UserSelect` limited to 2–4 valid guild members and a bilingual preview/confirm action.
- Produces `PlayerWeek.create_from_members(interaction, members: list[discord.Member], hours: int, title: str | None, language) -> int`.
- Existing database poll/vote tables and persistent vote/close controls remain unchanged except for duplicate setup cleanup and safe validation.

- [ ] **Step 1: Write failing parsing and UI tests**
  - `test_parse_member_mentions_accepts_normal_and_nickname_mentions`
  - `test_parse_member_mentions_rejects_unknown_cross_guild_and_bot_users`
  - `test_parse_member_mentions_deduplicates_members`
  - `test_user_select_requires_two_to_four_members`
  - `test_user_select_preview_is_bilingual`
  - `test_create_command_uses_selected_members_without_text_split`
  - `test_legacy_text_nominee_fallback_still_accepts_mentions`

- [ ] **Step 2: Run focused tests and confirm failure**

Run: `python -m unittest Docs.tests.test_player_week_ui Docs.tests.test_player_week -v`

Expected: FAIL because member parsing/select view APIs do not exist and current parsing is whitespace-only.

- [ ] **Step 3: Implement mention parser**
  - Extract both mention forms with one regex.
  - Resolve only members from `interaction.guild`; reject bots and ambiguous names.
  - Return stable member IDs in input order without duplicates.
  - Return localized validation errors for unknown or invalid candidates.

- [ ] **Step 4: Implement UserSelect nominee flow**
  - Staff invokes the existing Player Week command and receives a select/confirm flow when nominees are not supplied.
  - UserSelect callback rechecks staff permission, guild scope, count 2–4, and non-bot status.
  - Confirm creates the same persisted poll schema and post as the current command.
  - Keep the text path as fallback for direct command invocation and support `<@id>`/`<@!id>`.
  - Remove the duplicate module-level `setup()` definition in `cogs/player_week.py`.

- [ ] **Step 5: Run focused tests and full Player Week tests**

Run: `python -m unittest Docs.tests.test_player_week_ui Docs.tests.test_player_week -v`

Expected: PASS, including Thai/English labels, duplicate clicks, closed polls, and invalid candidates.

- [ ] **Step 6: Commit**

```bash
git add cogs/player_week.py utils/mentions.py Docs/tests/test_player_week.py Docs/tests/test_player_week_ui.py
git commit -m "Improve Player of the Week nominee selection"
```

### Task 4: Read-only legacy analytics report

**Files:**
- Modify: `database.py` with read-only query methods only
- Create: `cogs/club_insights.py`
- Modify: `main.py` to append `cogs.club_insights`
- Create: `Docs/tests/test_club_insights.py`
- Modify: `Docs/tests/test_legacy_compatibility.py`

**Interfaces:**
- Produces `Database.legacy_insight_rows(guild_id: int, start_ts: int, end_ts: int) -> dict[str, list[sqlite3.Row]]` containing only SELECT results for `roster`, `trainings/training_rsvp`, `fixtures/fixture_rsvp`, `matches/match_events`, and legacy `polls` data.
- Produces `ClubInsights.summarize(guild_id: int, start_ts: int, end_ts: int) -> dict` with keys `roster`, `training`, `fixtures`, `matches`, `events`, and `polls`.
- Produces bilingual `/club-insights` with date presets/custom range and source/period footer.
- Reports empty/missing optional tables gracefully and never mutates legacy rows.

- [ ] **Step 1: Write failing analytics tests**
  - `test_summary_reads_legacy_training_and_no_response_from_roster`
  - `test_summary_reads_fixture_and_match_results_without_mutation`
  - `test_summary_counts_goals_and_assists_from_match_events`
  - `test_summary_handles_empty_legacy_tables`
  - `test_summary_handles_nullable_match_fields`
  - `test_report_includes_period_timezone_and_source_labels_in_thai_and_english`
  - `test_legacy_snapshot_is_identical_before_and_after_report`

- [ ] **Step 2: Run tests and confirm failure**

Run: `python -m unittest Docs.tests.test_club_insights -v`

Expected: FAIL because `ClubInsights` and legacy query methods do not exist.

- [ ] **Step 3: Implement read-only query layer**
  - Use parameterized `SELECT` statements only.
  - Use existing tables and preserve all legacy schemas.
  - Do not infer absence from missing RSVP; expose `no_response` separately.
  - Use current roster as context only when calculating training response denominator.
  - Normalize old match types/statuses in Python rather than rewriting rows.

- [ ] **Step 4: Implement the bilingual report command and embeds**
  - Show period, configured timezone, source tables, and sections for roster/training/fixtures/matches/events/polls.
  - Paginate sections and long player/event lists using Task 1 helpers.
  - Show a clear no-data message for each empty section.
  - Add an optional Matchday/Training link only when a valid same-guild record exists; do not create or alter legacy records.

- [ ] **Step 5: Run focused, compatibility, and full tests**

Run: `python -m unittest Docs.tests.test_club_insights Docs.tests.test_legacy_compatibility -v`

Expected: PASS with legacy row snapshots unchanged.

- [ ] **Step 6: Commit**

```bash
git add database.py cogs/club_insights.py main.py Docs/tests/test_club_insights.py Docs/tests/test_legacy_compatibility.py
 git commit -m "Add read-only legacy club insights"
```

### Task 5: Dropdown assistance and final bilingual/interaction audit

**Files:**
- Modify: `cogs/matchday.py`
- Modify: `cogs/match_checkin.py`
- Modify: `cogs/match_notes.py`
- Create: `utils/selects.py`
- Create: `Docs/tests/test_select_assistance.py`
- Modify: `Docs/tests/test_bilingual_commands.py`, `Docs/tests/test_embed_limits.py`

**Interfaces:**
- Produces guild-scoped `MatchdaySelect`, `MatchNoteMatchSelect`, and shared localized select builders.
- Each select returns a stable database ID, validates current guild/status/visibility on callback, and returns a bilingual closed/not-found response without mutation.
- For more than Discord’s select option limit, use an explicit text/ID fallback rather than truncating silently.

- [ ] **Step 1: Write failing select and audit tests**
  - `test_matchday_select_lists_only_same_guild_scheduled_rows`
  - `test_matchday_select_rejects_closed_or_foreign_row_on_callback`
  - `test_match_notes_select_hides_staff_only_rows_from_non_staff`
  - `test_select_labels_are_bilingual`
  - `test_select_falls_back_when_option_count_exceeds_discord_limit`
  - `test_every_new_command_and_persistent_control_has_language_behavior`
  - `test_all_new_embeds_and_messages_respect_discord_limits`

- [ ] **Step 2: Run focused tests and confirm failure**

Run: `python -m unittest Docs.tests.test_select_assistance -v`

Expected: FAIL because shared select builders do not exist.

- [ ] **Step 3: Implement shared select builders and callbacks**
  - Use `discord.ui.Select`/`UserSelect` with bilingual labels.
  - Re-query records during callback, never trust stale option labels.
  - Keep existing command text arguments as fallback when options cannot fit.
  - Ensure all callbacks acknowledge interactions exactly once, including expired/unauthorized paths.

- [ ] **Step 4: Wire selects into Matchday, Check-in, and Match Notes**
  - Add optional convenience command/view paths without removing current IDs/text paths.
  - Link valid same-guild Matchday records to check-in and availability context where useful.
  - Keep staff-only notes hidden from normal member selects.

- [ ] **Step 5: Run complete verification**

Run:

```bash
python -m compileall -q .
git diff --check
python -m unittest discover -s tests -v
python -m unittest discover -s Docs/tests -v
```

Expected: compile succeeds, diff check succeeds, all tests pass, and no legacy compatibility test changes its snapshot.

- [ ] **Step 6: Inspect final diff and update summary**
  - Update `Docs/IMPLEMENTATION-SUMMARY.md` with new commands, board persistence, dropdowns, legacy report, test count, and known live-Discord limitations.
  - Verify `main.py` contains each new extension exactly once and every registered extension exposes exactly one module-level `setup` function.
  - Verify no `.env`, token, database, cache, or `__pycache__` files are staged.

- [ ] **Step 7: Commit**

```bash
git add database.py main.py cogs utils Docs/tests Docs/IMPLEMENTATION-SUMMARY.md
git commit -m "Improve bot UX and legacy analytics"
```

## Execution Order

1. Task 1 establishes shared presentation and pagination helpers.
2. Task 2 adds the persistent daily Availability board.
3. Task 3 fixes Player Week selection and mention parsing.
4. Task 4 adds read-only legacy analytics.
5. Task 5 adds dropdown assistance and performs the final compatibility audit.

Each task is independently testable and should be executed with TDD. Do not push or deploy until Task 5 verification passes and the owner approves the final summary.
