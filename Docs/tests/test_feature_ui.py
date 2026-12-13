import unittest
from types import SimpleNamespace

from utils.feature_ui import build_feature_embed, localized_count, paginate_embed_fields, paginate_text


class FeatureUiTests(unittest.TestCase):
    def test_feature_embed_has_consistent_author_color_and_footer(self):
        guild = SimpleNamespace(name="Club", icon=None)
        embed = build_feature_embed(guild, "MATCHDAY HUB", "en", "Matchday", "Details", color=0x123456, footer="Hub #1")
        self.assertEqual(embed.title, "Matchday")
        self.assertEqual(embed.description, "Details")
        self.assertEqual(embed.color.value, 0x123456)
        self.assertEqual(embed.footer.text, "Hub #1")
        self.assertIn("MATCHDAY HUB", embed.author.name)

    def test_paginate_text_keeps_each_page_under_embed_description_limit(self):
        pages = paginate_text("\n".join(f"line {i}" for i in range(1000)), limit=100)
        self.assertGreater(len(pages), 1)
        self.assertTrue(all(len(page) <= 100 for page in pages))

    def test_paginate_text_does_not_split_mention_or_line_when_possible(self):
        pages = paginate_text("first\n<@123>\nlast", limit=16)
        self.assertEqual(pages, ["first\n<@123>", "last"])

    def test_paginate_embed_fields_caps_pages_at_25_fields(self):
        pages = paginate_embed_fields([(str(i), "value") for i in range(51)])
        self.assertEqual([len(page) for page in pages], [25, 25, 1])

    def test_empty_data_produces_localized_empty_state(self):
        self.assertEqual(localized_count("th", 0, "คน", "players"), "0 คน")
        self.assertEqual(localized_count("en", 3, "คน", "players"), "3 players")


if __name__ == "__main__":
    unittest.main()
