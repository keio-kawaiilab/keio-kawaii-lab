import unittest

import enrich_event_metadata as e


class EnrichEventMetadataTests(unittest.TestCase):
    def test_ogawa_birthday_venue_is_filled(self):
        payload = {
            "events": [
                {
                    "group": "CANDY TUNE",
                    "title": "CANDY TUNE 小川奈々子 生誕祭 2026",
                    "eventDate": "2026-10-01",
                    "venue": None,
                    "url": "https://candytune.asobisystem.com/news/detail/87180",
                    "urls": [
                        "https://candytune.asobisystem.com/news/detail/86518",
                        "https://candytune.asobisystem.com/news/detail/87180",
                    ],
                }
            ]
        }
        result, changed = e.enrich_payload(payload)
        self.assertEqual(changed, 1)
        self.assertEqual(result["events"][0]["venue"], "SGCホール有明")

    def test_tour_news_link_is_replaced_by_official_feature(self):
        payload = {
            "events": [
                {
                    "group": "CANDY TUNE",
                    "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
                    "eventDate": "2026-08-29",
                    "sourceType": "derived",
                    "url": "https://candytune.asobisystem.com/news/detail/82537",
                    "urls": ["https://candytune.asobisystem.com/news/detail/82537"],
                }
            ]
        }
        result, changed = e.enrich_payload(payload)
        event = result["events"][0]
        expected = "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026"
        self.assertEqual(changed, 1)
        self.assertEqual(event["url"], expected)
        self.assertEqual(event["officialTourUrl"], expected)
        self.assertEqual(event["urls"][0], expected)
        self.assertIn("https://candytune.asobisystem.com/news/detail/82537", event["urls"])

    def test_verified_streaming_checkout_is_restored_and_kept_through_resale_refresh(self):
        feature = "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026"
        seller = "https://www.mellow-fan.com/ppv/CANDY_CIRCUS"
        row = dict(group="CANDY TUNE", title="CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
                   eventDate="2026-12-09", ticketType="PPV視聴券",
                   url=feature, urls=[feature, seller], applyEnd="2026-12-31T20:00",
                   archiveViewEnd="2026-12-31T23:59", applicationWindowVerified=True,
                   deadlineVerified=True, applicationWindowSource=seller)
        base = dict(row)
        self.assertTrue(e.normalize_tour_link(row))
        self.assertEqual(seller, row["url"])
        self.assertEqual(feature, row["officialTourUrl"])
        self.assertEqual([seller, feature], row["urls"])
        self.assertFalse(e.normalize_tour_link(row))
        for changed in (
            dict(deadlineVerified=False),
            dict(urls=[feature]),
            dict(applicationWindowSource="https://www.mellow-fan.com.example.org/ppv/other",
                 urls=[feature, "https://www.mellow-fan.com.example.org/ppv/other"]),
        ):
            unverified = dict(base, **changed)
            e.normalize_tour_link(unverified)
            self.assertEqual(feature, unverified["url"])

    def test_exact_venue_counter_notice_is_not_replaced_by_tour_hub(self):
        article = "https://candytune.asobisystem.com/news/detail/98960"
        feature = "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026"
        notice = dict(group="CANDY TUNE", title="CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
                      ticketType="当日券（会場先着）", applicationDisplayMode="notice-only",
                      url=feature, urls=[feature, article], applicationWindowSource=article)
        self.assertTrue(e.normalize_tour_link(notice))
        self.assertEqual(article, notice["url"])
        self.assertEqual(feature, notice["officialTourUrl"])
        self.assertFalse(e.normalize_tour_link(notice))

    def test_verified_candy_resale_keeps_exact_instructions_and_tour_identity(self):
        feature = "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026"
        resale = e.CANDY_AUTUMN_RESALE_ARTIST
        fc = e.CANDY_AUTUMN_RESALE_FC
        event = {
            "group": "CANDY TUNE", "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "eventDate": "2026-12-09", "ticketType": "リセール",
            "url": feature, "urls": [feature, fc, resale],
            "applyEnd": "2026-12-08T23:59",
            "applicationWindowVerified": True, "applicationWindowSource": fc,
        }
        self.assertTrue(e.normalize_tour_link(event))
        self.assertEqual(resale, event["url"])
        self.assertEqual([resale, feature, fc], event["urls"])
        self.assertEqual(feature, event["officialTourUrl"])
        self.assertEqual("2026-12-08T23:59", event["applyEnd"])
        self.assertFalse(e.normalize_tour_link(event))
        for override in ({"ticketType": "一般発売"}, {"applicationWindowVerified": False},
                         {"applicationWindowSource": "https://example.invalid/unknown"}):
            separate = {**event, **override}
            e.normalize_tour_link(separate)
            self.assertEqual(feature, separate["url"])

    def test_sweet_winter_resale_links_to_artist_notice_without_touching_tour_hub(self):
        feature = "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026"
        event = {
            "group": "SWEET STEADY", "title": "SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle",
            "eventDate": "2026-12-18", "ticketType": "公式リセール",
            "url": e.SWEET_WINTER_RESALE_FC,
            "applyStart": "2026-12-16T10:00", "applyEnd": "2026-12-17T23:59",
            "applicationWindowVerified": True, "applicationWindowSource": e.SWEET_WINTER_RESALE_FC,
        }
        self.assertTrue(e.normalize_tour_link(event))
        self.assertEqual(event["url"], e.SWEET_WINTER_RESALE_ARTIST)
        self.assertEqual(event["officialTourUrl"], feature)
        self.assertEqual(event["urls"], [e.SWEET_WINTER_RESALE_ARTIST, feature, e.SWEET_WINTER_RESALE_FC])
        self.assertFalse(e.normalize_tour_link(event))
        another = {**event, "ticketType": "アップグレード抽選"}
        e.normalize_tour_link(another)
        self.assertEqual(another["url"], feature)

    def test_all_known_tours_use_their_feature_pages(self):
        cases = [
            (
                "FRUITS ZIPPER",
                "FRUITS ZIPPER JAPAN TOUR 2026 - AUTUMN -",
                "https://fruitszipper.asobisystem.com/feature/2026tour_autumn",
            ),
            (
                "CANDY TUNE",
                "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
                "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026",
            ),
            (
                "SWEET STEADY",
                "SWEET STEADY JAPAN HALL TOUR 2026",
                "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026",
            ),
            (
                "CUTIE STREET",
                "CUTIE STREET ARENA TOUR 2026",
                "https://cutiestreet.asobisystem.com/feature/autumntour",
            ),
        ]
        for group, title, expected in cases:
            with self.subTest(group=group):
                payload = {
                    "events": [
                        {
                            "group": group,
                            "title": title,
                            "eventDate": "2026-10-10",
                            "sourceType": "derived",
                            "url": "https://example.invalid/old-source",
                        }
                    ]
                }
                result, changed = e.enrich_payload(payload)
                self.assertEqual(changed, 1)
                self.assertEqual(result["events"][0]["url"], expected)
                self.assertEqual(result["events"][0]["officialTourUrl"], expected)

    def test_playguide_tour_link_is_not_overwritten(self):
        payload = {
            "events": [
                {
                    "group": "FRUITS ZIPPER",
                    "title": "FRUITS ZIPPER JAPAN TOUR 2026 - AUTUMN -",
                    "eventDate": "2026-09-03",
                    "sourceType": "pia",
                    "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=12345",
                }
            ]
        }
        result, changed = e.enrich_payload(payload)
        self.assertEqual(changed, 0)
        self.assertTrue(result["events"][0]["url"].startswith("https://t.pia.jp/"))

    def test_unrelated_event_is_not_changed(self):
        payload = {
            "events": [
                {
                    "group": "CANDY TUNE",
                    "title": "CANDY TUNE 単独ライブ",
                    "eventDate": "2026-10-01",
                    "venue": None,
                    "url": "https://candytune.asobisystem.com/news/detail/99999",
                }
            ]
        }
        result, changed = e.enrich_payload(payload)
        self.assertEqual(changed, 0)
        self.assertIsNone(result["events"][0]["venue"])


if __name__ == "__main__":
    unittest.main()
