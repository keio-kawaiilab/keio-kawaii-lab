from __future__ import annotations

import unittest

from normalize_special_event_entities import normalize_payload, reconnect_fivever_more_star_schedule_sources
from special_event_occurrence_details import expand_occurrence_views


CENTRAL = "https://kawaiilab.asobisystem.com/news/detail/99378"
TOKYO = "https://morestar.asobisystem.com/live_information/detail/48638"
SAPPORO = "https://morestar.asobisystem.com/live_information/detail/48639"


def event():
    return dict(
        id="special-5522e9a183ff51be", group="MORE STAR",
        eventCategory="release-event", eventDate="2027-02-06",
        title="MORE STAR 『5EVER KAWAII♡』リリースイベント",
        applicationDisplayMode="schedule-only", offers=[],
        url=TOKYO, urls=[TOKYO, CENTRAL, SAPPORO],
        schedule=[{"date": "2027-02-06", "venue": "東京都 都内某所"},
                  {"date": "2027-02-10", "venue": "北海道 サッポロファクトリー アトリウム"}],
    )


class FiveverOccurrenceSourcesTests(unittest.TestCase):
    def test_canonical_aggregate_restores_both_date_matched_display_links(self):
        result, _ = normalize_payload({"events": [event()], "publicEvents": [event()]})
        for key in ("events", "publicEvents"):
            self.assertEqual(1, len(result[key]))
            row = result[key][0]
            self.assertEqual([], row["offers"])
            views = expand_occurrence_views([row])
            self.assertEqual([("2027-02-06", TOKYO), ("2027-02-10", SAPPORO)],
                             [(view["eventDate"], view["url"]) for view in views])
        again, _ = normalize_payload(result)
        self.assertEqual(result["publicEvents"], again["publicEvents"])

    def test_new_offer_is_not_copied_to_both_dates(self):
        row = event()
        reconnect_fivever_more_star_schedule_sources([row])
        row["offers"] = [{"url": "https://example.com/ticket"}]
        reconnect_fivever_more_star_schedule_sources([row])
        views = expand_occurrence_views([row])
        self.assertEqual(1, len(views))
        self.assertEqual(row["offers"], views[0]["offers"])
        self.assertEqual(CENTRAL, views[0]["url"])

    def test_unrelated_venue_does_not_inherit_sapporo_url(self):
        row = event()
        row["schedule"][1]["venue"] = "別会場"
        reconnect_fivever_more_star_schedule_sources([row])
        self.assertNotIn("occurrenceDetails", row)
