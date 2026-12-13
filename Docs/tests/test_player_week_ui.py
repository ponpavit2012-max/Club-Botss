import unittest
from types import SimpleNamespace

from utils.mentions import parse_member_mentions


class PlayerWeekUiTests(unittest.TestCase):
    def setUp(self):
        self.members = [
            SimpleNamespace(id=10, bot=False, display_name="Alpha", name="alpha"),
            SimpleNamespace(id=11, bot=False, display_name="Bravo", name="bravo"),
            SimpleNamespace(id=12, bot=True, display_name="Bot", name="bot"),
        ]
        self.guild = SimpleNamespace(get_member=lambda uid: next((m for m in self.members if m.id == uid), None), members=self.members)

    def test_parse_member_mentions_accepts_normal_and_nickname_mentions(self):
        self.assertEqual([m.id for m in parse_member_mentions("<@10> <@!11>", self.guild)], [10, 11])

    def test_parse_member_mentions_rejects_unknown_and_bot_users(self):
        self.assertEqual([m.id for m in parse_member_mentions("<@10> <@12> <@999>", self.guild)], [10])

    def test_parse_member_mentions_deduplicates_members(self):
        self.assertEqual([m.id for m in parse_member_mentions("<@10> <@!10>", self.guild)], [10])

    def test_parse_member_mentions_supports_unambiguous_names(self):
        self.assertEqual([m.id for m in parse_member_mentions("Alpha Bravo", self.guild)], [10, 11])


if __name__ == "__main__":
    unittest.main()
