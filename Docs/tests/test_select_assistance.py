import unittest

from utils.selects import build_matchday_options, build_note_options


class SelectAssistanceTests(unittest.TestCase):
    def test_matchday_select_command_is_registered(self):
        from cogs.matchday import Matchday
        self.assertIn("matchday-select", {command.name for command in Matchday.__cog_app_commands__})

    def test_match_note_select_command_is_registered(self):
        from cogs.match_notes import MatchNotes
        self.assertIn("match-note-select", {command.name for command in MatchNotes.__cog_app_commands__})

    def test_matchday_select_lists_only_same_guild_scheduled_rows(self):
        rows = [
            {"id": 1, "guild_id": 1, "opponent": "Home", "status": "scheduled"},
            {"id": 2, "guild_id": 2, "opponent": "Other", "status": "scheduled"},
            {"id": 3, "guild_id": 1, "opponent": "Closed", "status": "cancelled"},
        ]
        options = build_matchday_options(rows, 1, "en")
        self.assertEqual([option.value for option in options], ["1"])

    def test_match_notes_select_hides_staff_only_rows_from_non_staff(self):
        rows = [{"id": 1, "visibility": "public"}, {"id": 2, "visibility": "staff"}]
        self.assertEqual([option.value for option in build_note_options(rows, False, "en")], ["1"])
        self.assertEqual([option.value for option in build_note_options(rows, True, "en")], ["1", "2"])

    def test_select_labels_are_bilingual(self):
        option = build_matchday_options([{"id": 1, "guild_id": 1, "opponent": "Home", "status": "scheduled"}], 1, "th")[0]
        self.assertIn("Home", option.label)

    def test_select_falls_back_when_option_count_exceeds_discord_limit(self):
        rows = [{"id": i, "guild_id": 1, "opponent": f"Team {i}", "status": "scheduled"} for i in range(30)]
        self.assertLessEqual(len(build_matchday_options(rows, 1, "en")), 25)


if __name__ == "__main__":
    unittest.main()
