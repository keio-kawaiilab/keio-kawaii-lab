#!/usr/bin/env python3
from __future__ import annotations

import unittest
from unittest.mock import patch

from augment_recent_official_news import augment_ticket, merge_discovered_ticket_event
from augment_kawaiilab_official import augment_schedule, infer_target_groups
from update_official_schedule import OfficialRow


class RecentOfficialBodyMergeTests(unittest.TestCase):
    def test_body_discovery_publishes_runtime_fallback_on_initial_build_and_replay(self):
        # The 2027-01-03 discovery published 73 publicEvents but the offline
        # script still carried the preceding distributed run's 79 rows.
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/recent-official-body-discovery.yml").read_text(encoding="utf-8")
        artifact = "live-runtime-fallback.js"
        rebuilt = False
        staged = 0
        checked = False
        for line in map(str.strip, workflow.splitlines()):
            if line == "python scripts/strip_schedule_explanations.py":
                rebuilt = False
            elif line == "python scripts/build_live_runtime_fallback.py":
                rebuilt = True
            elif "git status --porcelain" in line and "data/live-events.json" in line:
                self.assertTrue(rebuilt)
                self.assertIn(artifact, line)
                checked = True
            elif line.startswith("git add ") and "data/live-events.json" in line:
                self.assertTrue(rebuilt, "Rebuild from the audited publicEvents before staging")
                self.assertIn(artifact, line.split())
                staged += 1
                rebuilt = False
        self.assertTrue(checked)
        self.assertEqual(staged, 2)

    def test_upgrade_eligibility_does_not_create_an_annual_fc_reception(self):
        url = "https://cutiestreet.asobisystem.com/news/detail/92733"
        parsed = {"id": "new-parser-id", "group": "CUTIE STREET",
                  "eventDate": "2026-11-14", "ticketType": "年会費コース会員先行",
                  "applyStart": "2026-10-15T12:00", "applyEnd": "2026-10-20T23:59"}
        article = {"group": "CUTIE STREET", "url": url,
                   "title": "広島・愛知 アップグレード抽選受付のお知らせ"}
        with patch("augment_recent_official_news.ticket.parse_candidate", return_value=([parsed], None)), \
                patch("augment_recent_official_news.has_ticket_signal", return_value=True), \
                patch("augment_recent_official_news.future_event", return_value=True):
            result, _ = augment_ticket({"events": []}, [article], [])
        self.assertEqual("アップグレード抽選", result["events"][0]["ticketType"])
        self.assertEqual("new-parser-id", result["events"][0]["id"])
        self.assertEqual(url, result["events"][0]["discoverySourceUrl"])

    def test_cutie_asia_tour_is_split_into_three_schedule_only_events(self):
        url = "https://cutiestreet.asobisystem.com/news/detail/98036"
        article = {
            "group": "CUTIE STREET",
            "url": url,
            "title": "CUTIE STREET 1st ASIA TOUR 2027 開催決定！",
            "text": "4/24 横浜 ぴあアリーナMM 5/9 台北 Zepp New Taipei 5/22 香港 TBA",
        }
        payload = {
            "events": [],
            "pendingReview": [{"group": "CUTIE STREET", "url": url, "reason": "unparsed"}],
        }
        result, diagnostics = augment_ticket(payload, [article], [])
        self.assertEqual(3, diagnostics["newEvents"])
        self.assertEqual([], result["pendingReview"])
        self.assertEqual(
            ["2027-04-24", "2027-05-09", "2027-05-22"],
            [event["eventDate"] for event in result["events"]],
        )
        self.assertTrue(all(event["ticketType"] == "受付情報未発表" for event in result["events"]))
        self.assertTrue(all("openTime" not in event and "startTime" not in event for event in result["events"]))

    def test_existing_rich_metadata_is_not_downgraded(self):
        existing = {
            "id": "same-id",
            "group": "SWEET STEADY",
            "eventTitle": "Example Live",
            "url": "https://example.com/live/detail/1",
            "urls": ["https://example.com/live/detail/1"],
            "source": "official-schedule",
            "sourceChannel": "direct",
            "officialScheduleUrl": "https://example.com/live/detail/1",
            "eventScope": "hosted",
            "eventStart": "18:30",
            "performanceTime": "18:30",
            "performanceTimeSourceUrl": "https://example.com/live/detail/1",
            "doorsOpen": "17:30",
            "doorsOpenSourceUrl": "https://example.com/live/detail/1",
            "ticketType": "FC先行",
            "applyEnd": "2026-09-01T23:59",
            "schedule": [{"date": "2026-12-07", "venue": "Zepp Example", "start": "18:30"}],
        }
        incoming = {
            "id": "same-id",
            "group": "SWEET STEADY",
            "eventTitle": "Example Live",
            "url": "https://example.com/news/detail/99",
            "source": "official-news",
            "sourceChannel": "recent-official-body",
            "ticketType": "一般先着受付",
            "applyEnd": "2026-12-06T23:59",
            "schedule": [{"date": "2026-12-07", "venue": "Zepp Example"}],
            "discoverySourceUrl": "https://example.com/news/detail/99",
        }

        merged = merge_discovered_ticket_event(existing, incoming)

        self.assertEqual(merged["ticketType"], "一般先着受付")
        self.assertEqual(merged["applyEnd"], "2026-12-06T23:59")
        self.assertEqual(merged["url"], existing["url"])
        self.assertEqual(merged["source"], "official-schedule")
        self.assertEqual(merged["sourceChannel"], "direct")
        self.assertEqual(merged["officialScheduleUrl"], existing["officialScheduleUrl"])
        self.assertEqual(merged["eventStart"], "18:30")
        self.assertEqual(merged["performanceTime"], "18:30")
        self.assertEqual(merged["doorsOpen"], "17:30")
        self.assertEqual(merged["eventScope"], "hosted")
        self.assertIn("https://example.com/live/detail/1", merged["urls"])
        self.assertIn("https://example.com/news/detail/99", merged["urls"])
        self.assertEqual(merged["schedule"][0]["start"], "18:30")

    def test_missing_rich_metadata_can_be_filled(self):
        existing = {"id": "same-id", "eventTitle": "Example Live", "url": "https://example.com/news/old"}
        incoming = {
            "id": "same-id",
            "eventTitle": "Example Live",
            "eventScope": "hosted",
            "eventStart": "19:00",
            "discoverySourceUrl": "https://example.com/news/new",
        }
        merged = merge_discovered_ticket_event(existing, incoming)
        self.assertEqual(merged["eventScope"], "hosted")
        self.assertEqual(merged["eventStart"], "19:00")
        self.assertEqual(merged["url"], "https://example.com/news/old")
        self.assertIn("https://example.com/news/new", merged["urls"])


class KawaiiLabUmbrellaDiscoveryTests(unittest.TestCase):
    def test_infers_single_group_from_umbrella_article(self):
        groups = infer_target_groups("CUTIE STREET JAPAN ARENA TOUR 2026 FC先行開始")
        self.assertEqual(groups, ["CUTIE STREET"])

    def test_infers_multiple_explicit_groups(self):
        groups = infer_target_groups("FRUITS ZIPPERとCANDY TUNEが出演します")
        self.assertEqual(groups, ["FRUITS ZIPPER", "CANDY TUNE"])

    def test_infers_mates_and_south(self):
        groups = infer_target_groups("KAWAII LAB. MATES × KAWAII LAB. SOUTH 合同公演")
        self.assertEqual(groups, ["KAWAII LAB. MATES", "KAWAII LAB. SOUTH"])

    def test_does_not_invent_group_for_generic_umbrella_text(self):
        self.assertEqual(infer_target_groups("KAWAII LAB.からのお知らせ"), [])

    def test_excludes_verified_mates_only_schedule_page_and_existing_neutral_row(self):
        fixtures = (
            ("47302", "2026-12-06", "らぶちゃんと!vol.4@浅草花劇場"),
            ("48258", "2026-12-22", "ONE AND ONLY Vol.48 Xmas SP@Zepp Shinjuku"),
            ("48949", "2027-01-16", "iF Vol.1@duo music exchange"),
        )
        for detail_id, day, title in fixtures:
            with self.subTest(detail_id=detail_id):
                url = f"https://kawaiilab.asobisystem.com/live_information/detail/{detail_id}"
                payload = {"events": [{
                    "id": "wrong-neutral-row", "group": "KAWAII LAB.",
                    "eventTitle": title, "eventDate": day, "url": url, "urls": [url],
                }]}
                row = OfficialRow(
                    group="KAWAII LAB.", day=day, category="LIVE/EVENT",
                    title=title, url=url, event_scope="external",
                )

                result, diagnostics = augment_schedule(payload, [(row, "<html></html>")])

                self.assertEqual(result["events"], [])
                self.assertIn(url, result["outOfScopeScheduleUrls"])
                self.assertEqual(diagnostics["scheduleEventsExcluded"], 2)
                self.assertEqual(diagnostics["scheduleEventsAdded"], 0)


if __name__ == "__main__":
    unittest.main()

