import unittest
from copy import deepcopy

from apply_known_schedule_corrections import _reconcile_cutie_dec22_online_birthday_sources
from update_official_schedule import OfficialRow, match_existing, propagate_official_schedule_urls


BASE = "https://cutiestreet.asobisystem.com/live_information/detail/"
GOODS = "https://sukisuki-shop.com/goods/650000000"
DAY = "2026-12-22"
GROUP = "CUTIE STREET"


class CutieOnlineBirthdaySourcesTest(unittest.TestCase):
    def test_schedule_never_matches_the_other_member_even_as_only_candidate(self):
        sano = {"group": GROUP, "eventDate": DAY, "title": "佐野愛花 生誕 オンライン特典会"}
        itakura = OfficialRow(GROUP, DAY, "EVENT", "板倉可奈 生誕オンライン特典会", BASE+"48771", "kawaii-lab")
        same = OfficialRow(GROUP, DAY, "EVENT", "佐野愛花 生誕記念オンライン特典会", BASE+"48770", "kawaii-lab")
        self.assertIsNone(match_existing(itakura, [sano]))
        self.assertIs(match_existing(same, [sano]), sano)
        self.assertEqual(0, propagate_official_schedule_urls([sano], [itakura]))
        self.assertEqual(1, propagate_official_schedule_urls([sano], [itakura, same]))
        self.assertEqual(BASE+"48770", sano["officialScheduleUrl"])

    def test_verified_sale_products_repair_only_event_and_citation_fields(self):
        def event(stem, wrong):
            urls = [GOODS+str(stem), GOODS+str(stem+1)]
            return dict(group=GROUP, eventDate=DAY, url=wrong or urls[0], urls=urls+[wrong] if wrong else urls,
                        offers=[dict(url=u, urls=[u,wrong] if wrong else [u], applyEnd="2026-12-22T15:30") for u in urls])
        rows = [event(6322, BASE+"48771"), event(6324, None), event(6400, None),
                {**event(6322, BASE+"48771"), "eventDate": "2026-12-23"}]
        before = deepcopy(rows)
        self.assertEqual(2, _reconcile_cutie_dec22_online_birthday_sources(rows))
        self.assertEqual(0, _reconcile_cutie_dec22_online_birthday_sources(rows))
        self.assertEqual(before[2:], rows[2:])
        for i, detail in enumerate(("48770", "48771")):
            row, old = rows[i], before[i]
            self.assertEqual(BASE+detail, row["url"])
            self.assertEqual(BASE+detail, row["officialScheduleUrl"])
            for claim, original in zip(row["offers"], old["offers"]):
                self.assertEqual([claim["url"], BASE+detail], claim["urls"])
                self.assertEqual({k:v for k,v in original.items() if k!="urls"},
                                 {k:v for k,v in claim.items() if k!="urls"})


if __name__ == "__main__":
    unittest.main()
