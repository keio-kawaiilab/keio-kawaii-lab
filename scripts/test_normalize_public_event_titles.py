import unittest

from normalize_public_event_titles import choose_corroborated_title


class UpgradeTitleTests(unittest.TestCase):
    clean = "SWEET STEADY 奥田彩友 BIRTHDAY LIVE 2027"
    headline = f"「{clean}」 アップグレード抽選受付のお知らせ"

    def test_upgrade_announcement_yields_to_same_performance_title(self):
        event = {"title": self.headline, "group": "SWEET STEADY", "sourceRowIds": ["original", "upgrade"]}
        sources = {"original": {"title": self.clean}, "upgrade": {"title": self.headline}}
        self.assertEqual(choose_corroborated_title(event, sources), (self.clean, "original"))

    def test_no_title_guessed_without_matching_linked_source(self):
        event = {"title": self.headline, "group": "SWEET STEADY", "sourceRowIds": ["upgrade", "other"]}
        sources = {"original": {"title": self.clean}, "upgrade": {"title": self.headline},
                   "other": {"title": "SWEET STEADY 音井結衣 BIRTHDAY LIVE 2027"}}
        self.assertIsNone(choose_corroborated_title(event, sources))
