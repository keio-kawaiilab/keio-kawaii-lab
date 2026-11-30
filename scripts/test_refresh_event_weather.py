#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import refresh_event_weather as weather


class ResolveVenueTest(unittest.TestCase):
    def test_exact_alias_wins_over_earlier_generic_partial_match(self) -> None:
        venues = [
            {
                "id": "niigata-prefectural-hall",
                "name": "新潟県民会館 大ホール",
                "aliases": ["新潟県民会館"],
                "prefecture": "新潟県",
            },
            {
                "id": "niterra-forest-hall",
                "name": "Niterra日本特殊陶業市民会館 フォレストホール",
                "aliases": ["愛知県 Niterra日本特殊陶業市民会館フォレストホール"],
                "prefecture": "愛知県",
            },
        ]

        resolved = weather.resolve_venue(
            "愛知県 Niterra日本特殊陶業市民会館フォレストホール",
            venues,
        )

        self.assertIsNotNone(resolved)
        self.assertEqual("niterra-forest-hall", resolved["id"])
        self.assertEqual("愛知県", resolved["prefecture"])

    def test_longest_specific_partial_match_is_used_without_exact_alias(self) -> None:
        venues = [
            {"id": "generic", "name": "市民会館"},
            {"id": "specific", "name": "日本特殊陶業市民会館"},
        ]

        resolved = weather.resolve_venue(
            "Niterra日本特殊陶業市民会館フォレストホール",
            venues,
        )

        self.assertIsNotNone(resolved)
        self.assertEqual("specific", resolved["id"])


if __name__ == "__main__":
    unittest.main()
