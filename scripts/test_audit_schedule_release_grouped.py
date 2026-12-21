#!/usr/bin/env python3
from __future__ import annotations

import copy
import unittest
from datetime import datetime, timezone

from audit_schedule_release_grouped import (
    _replace_candidate_rows,
    audit_grouped,
    is_global_integrity_error,
    repair_local_errors,
)

NOW = datetime(2026, 8, 27, 4, 0, tzinfo=timezone.utc)
SOURCE = "https://x.com/MORE_STAR_/status/2092567739969966299"


def event(event_id: str, day: str, title: str, group: str = "MORE STAR") -> dict:
    return {
        "id": event_id,
        "group": group,
        "eventScope": "kawaii-lab",
        "title": title,
        "eventTitle": title,
        "ticketType": "現在受付なし",
        "applicationStatus": "none",
        "eventDate": day,
        "venue": "公演会場",
        "url": SOURCE,
        "urls": [SOURCE],
        "sourceType": "official-social",
        "primarySource": "official",
    }


def payload(events: list[dict]) -> dict:
    return {"updatedAt": "2026-08-27T13:00:00+09:00", "events": events}


class GroupedReleaseAuditTests(unittest.TestCase):
    def test_shared_sukisuki_bingo_requires_both_exact_verified_rounds(self):
        from apply_known_schedule_corrections import _reconcile_fruits_christmas_bingo_deadlines as fix
        day1, day2 = "2026-12-17", "2026-12-18"
        goods = "https://sukisuki-shop.com/goods/6500000005941"
        row = dict(id="old", group="FRUITS ZIPPER", title="FRUITS ZIPPER クリスマス オンライン特典会",
                   eventCategory="online-benefit", eventScope="kawaii-lab", sourceType="sukisuki", ticketType="オンライン特典会・先着販売",
                   eventDate=day1, eventDates=[day1,day2], eventEndDate=day2,
                   schedule=[dict(date=d,startTime="15:00") for d in (day1,day2)],
                   url=goods, venue="オンライン（SUKISUKI）",
                   applyStart=day1+"T16:00", applyEnd=day2+"T16:00")
        now = datetime.fromisoformat("2026-12-10T21:00:00+09:00")
        split, _ = fix([row])
        self.assertEqual([], audit_grouped(payload([row]), payload(split), now)[0])
        self.assertTrue(audit_grouped(payload([row]), payload(split[:1]), now)[0])
        incorrect = [{**split[0], "applyEnd": day1+"T15:00"}, split[1]]
        self.assertTrue(audit_grouped(payload([row]), payload(incorrect), now)[0])
        from apply_known_schedule_corrections import (
            _attach_fruits_christmas_day1_stream_change as delay_first,
            _attach_fruits_christmas_day2_stream_change as delay_second,
        )
        moved, _ = delay_first(split)
        moved, _ = delay_second(moved)
        self.assertEqual(["16:00", "12:00"], [r["startTime"] for r in moved[:2]])
        self.assertEqual([day1+"T17:00", day2+"T13:30"], [r["applyEnd"] for r in moved[:2]])
        self.assertEqual([], audit_grouped(payload([row]), payload(moved[:2]), now)[0])
        unverified = [{**moved[0], "urls": split[0]["urls"]}, moved[1]]
        self.assertTrue(audit_grouped(payload([row]), payload(unverified), now)[0])
        false_extension = [moved[0], {**moved[1], "applyEnd": day2+"T17:00"}]
        self.assertTrue(audit_grouped(payload([row]), payload(false_extension), now)[0])

    def test_unchanged_shared_announcement_dates_do_not_false_fail(self):
        rows = [
            event("5th", "2026-09-24", "MORE STAR 単独ライブ 5th STAR"),
            event("6th", "2026-10-21", "MORE STAR 単独ライブ 6th STAR"),
            event("7th", "2026-11-12", "MORE STAR 単独ライブ 7th STAR"),
        ]
        errors, warnings, report = audit_grouped(payload(rows), payload(copy.deepcopy(rows)), NOW)
        self.assertEqual([], errors)
        self.assertFalse(any("performance dates added" in item for item in warnings))
        self.assertIn("url:" + SOURCE, report["sharedSourceDateSetsReconciled"])

    def test_removing_only_duplicate_official_fc_offer_is_accepted(self):
        url = "https://morestar.asobisystem.com/news/detail/92107"
        base = {
            "group": "MORE STAR", "eventScope": "kawaii-lab",
            "eventTitle": "MORE STAR 単独ライブ 7th STAR",
            "title": "MORE STAR 単独ライブ 7th STAR",
            "primarySource": "official", "sourceType": "official-schedule",
            "eventDate": "2026-11-25", "startTime": "18:00",
            "applyStart": "2026-10-17T18:00",
            "applyEnd": "2026-10-25T23:59", "url": url, "urls": [url],
        }
        kept = {**base, "id": "good", "ticketType": "FC先行"}
        repeat = {**base, "id": "repeat", "ticketType": "KAWAII LAB. FC先行"}
        # Set an active date so disappearing offers ordinarily remain protected.
        now = datetime.fromisoformat("2026-10-21T11:00:00+09:00")
        errors, warnings, report = audit_grouped(
            payload([kept, repeat]), payload([kept]), now
        )
        self.assertFalse(any("disappeared" in item for item in errors))
        self.assertTrue(any("duplicate official FC offer removed" in item for item in warnings))
        self.assertEqual("ok", report["status"])

    def test_missing_distinct_fc_round_still_blocks(self):
        url = "https://morestar.asobisystem.com/news/detail/92107"
        base = {
            "group": "MORE STAR", "eventScope": "kawaii-lab",
            "eventTitle": "MORE STAR 単独ライブ 7th STAR",
            "title": "MORE STAR 単独ライブ 7th STAR",
            "primarySource": "official", "sourceType": "official-schedule",
            "eventDate": "2026-11-25", "startTime": "18:00",
            "applyEnd": "2026-10-25T23:59", "url": url, "urls": [url],
        }
        kept = {**base, "id": "good", "ticketType": "FC先行",
                "applyStart": "2026-10-17T18:00"}
        distinct = {**base, "id": "distinct", "ticketType": "FC先行",
                    "applyStart": "2026-10-20T18:00"}
        now = datetime.fromisoformat("2026-10-21T11:00:00+09:00")
        errors, _, report = audit_grouped(
            payload([kept, distinct]), payload([kept]), now
        )
        self.assertTrue(any("disappeared" in item for item in errors))
        self.assertEqual("blocked", report["status"])

    def test_filling_missing_performance_time_keeps_same_fc_offer(self):
        url = "https://sweetsteady.asobisystem.com/news/detail/94087"
        base = {
            "id": "okuda", "group": "SWEET STEADY",
            "eventScope": "kawaii-lab",
            "eventTitle": "SWEET STEADY 奥田彩友 BIRTHDAY LIVE 2027",
            "title": "SWEET STEADY 奥田彩友 BIRTHDAY LIVE 2027",
            "primarySource": "official", "sourceType": "auto",
            "eventDate": "2027-01-07", "ticketType": "FC先行",
            "applyStart": "2026-10-27T20:00",
            "applyEnd": "2026-11-04T23:59", "url": url, "urls": [url],
        }
        previous = dict(base)
        candidate = {**base, "openTime": "17:30", "startTime": "19:00"}
        now = datetime.fromisoformat("2026-10-27T23:00:00+09:00")

        errors, warnings, report = audit_grouped(
            payload([previous]), payload([candidate]), now
        )
        self.assertFalse(any("official FC offer disappeared" in item for item in errors))
        self.assertTrue(any("performance time enriched" in item for item in warnings))
        self.assertEqual("ok", report["status"])

    def test_new_date_on_same_multi_event_x_post_keeps_existing_dates_safe(self):
        title = "『サマーゴー！！/WITH KAWAII論』発売記念リリースイベント"
        old_rows = [
            event("feb3", "2027-02-03", title),
            event("feb4", "2027-02-04", title),
        ]
        new_rows = [
            copy.deepcopy(old_rows[0]),
            copy.deepcopy(old_rows[1]),
            event("feb5", "2027-02-05", title),
        ]
        errors, warnings, report = audit_grouped(payload(old_rows), payload(new_rows), NOW)
        self.assertEqual([], errors)
        self.assertFalse(any("2027-02-04" in item and "disappeared" in item for item in errors))
        self.assertTrue(any("2027-02-05" in item and "performance dates added" in item for item in warnings))
        self.assertIn("url:" + SOURCE, report["officialXSharedSourceKeysReconciled"])

    def test_single_event_x_date_change_still_blocks_strict_audit(self):
        title = "MORE STAR リリースイベント"
        old_rows = [event("old", "2027-02-04", title)]
        new_rows = [event("new", "2027-02-03", title)]
        errors, _, report = audit_grouped(payload(old_rows), payload(new_rows), NOW)
        self.assertTrue(any("disappeared" in item for item in errors))
        self.assertEqual("blocked", report["status"])

    def test_real_missing_date_still_blocks_strict_audit(self):
        old_rows = [
            event("5th", "2026-09-24", "MORE STAR 単独ライブ 5th STAR"),
            event("6th", "2026-10-21", "MORE STAR 単独ライブ 6th STAR"),
            event("7th", "2026-11-12", "MORE STAR 単独ライブ 7th STAR"),
        ]
        new_rows = [copy.deepcopy(old_rows[0]), copy.deepcopy(old_rows[1])]
        errors, _, report = audit_grouped(payload(old_rows), payload(new_rows), NOW)
        self.assertTrue(any("disappeared" in item for item in errors))
        self.assertEqual("blocked", report["status"])

    def test_other_group_cannot_mask_a_missing_date(self):
        old_rows = [
            event("more-a", "2026-09-24", "MORE STAR LIVE A"),
            event("more-b", "2026-10-21", "MORE STAR LIVE B"),
            event("other", "2026-10-21", "CANDY TUNE LIVE", group="CANDY TUNE"),
        ]
        new_rows = [copy.deepcopy(old_rows[0]), copy.deepcopy(old_rows[2])]
        errors, _, _ = audit_grouped(payload(old_rows), payload(new_rows), NOW)
        self.assertTrue(any("disappeared" in item for item in errors))

    def test_quarantine_restore_evicts_same_id_even_when_trigger_matches_another_row(self):
        current_same_id = event("shared-id", "2026-11-28", "正規化後の現行タイトル")
        implicated = event("bad-row", "2026-11-29", "監査で隔離される行")
        previous_same_id = event("shared-id", "2026-11-28", "前回の正常タイトル")
        candidate = payload([current_same_id, implicated])

        changed = _replace_candidate_rows(
            candidate,
            lambda row: row.get("id") == "bad-row",
            [previous_same_id],
        )

        self.assertTrue(changed)
        ids = [row.get("id") for row in candidate["events"]]
        self.assertEqual(["shared-id"], ids)
        self.assertEqual("前回の正常タイトル", candidate["events"][0]["title"])

    def test_release_repair_restores_bad_source_but_keeps_unrelated_fresh_event(self):
        title = "MORE STAR リリースイベント"
        old = event("old", "2027-02-04", title)
        changed = event("new", "2027-02-03", title)
        unrelated = event("fresh", "2026-12-20", "新しい別公演")
        other_source = "https://morestar.asobisystem.com/live_information/detail/99999"
        unrelated["url"] = other_source
        unrelated["urls"] = [other_source]
        unrelated["sourceType"] = "official"

        repaired, errors, _, report, actions = repair_local_errors(
            payload([old]), payload([changed, unrelated]), NOW
        )

        ids = {row["id"] for row in repaired["events"]}
        self.assertEqual([], errors)
        self.assertIn("old", ids)
        self.assertIn("fresh", ids)
        self.assertNotIn("new", ids)
        self.assertGreaterEqual(len(actions), 1)
        self.assertEqual("ok", report["status"])

    def test_release_repair_does_not_restore_intentionally_excluded_scope(self):
        url = "https://kawaiilab.asobisystem.com/live_information/detail/47302"
        old = event("mates-only", "2026-12-06", "らぶちゃんと!vol.4", "KAWAII LAB.")
        old["url"] = url
        old["urls"] = [url]
        candidate = payload([])
        candidate["outOfScopeScheduleUrls"] = [url]

        repaired, errors, _, report, actions = repair_local_errors(
            payload([old]), candidate, NOW
        )

        self.assertEqual([], repaired["events"])
        self.assertEqual([], errors)
        self.assertEqual([], actions)
        self.assertEqual("ok", report["status"])

    def test_repair_excludes_only_known_false_more_star_mirror_window(self):
        url = "https://morestar.asobisystem.com/live_information/detail/48831"
        old = event("mirror", "2027-06-22", "MORE STAR 1st TOUR 2027〈愛知公演〉", "MORE STAR")
        old.update(url=url, urls=[url], sourceType="auto", sourceChannel="official-continuous",
                   ticketType="FC先行", applyStart="2027-12-22T23:59", applyEnd="2028-06-22")
        correct = {**old, "id": "verified", "applyStart": "2026-12-14T19:00",
                   "applyEnd": "2026-12-22T23:59"}
        repaired, errors, _, _, actions = repair_local_errors(
            payload([old, correct]), payload([correct]), NOW
        )
        self.assertEqual(["verified"], [r["id"] for r in repaired["events"]])
        self.assertEqual([], errors)
        self.assertEqual([], actions)

    def test_release_repair_withholds_bad_brand_new_row_only(self):
        stable = event("stable", "2026-09-24", "既存公演")
        bad = event("bad-new", "2026-10-01", "新規だが壊れた公演")
        bad["eventScope"] = ""
        other_source = "https://morestar.asobisystem.com/live_information/detail/88888"
        bad["url"] = other_source
        bad["urls"] = [other_source]
        bad["sourceType"] = "official"

        repaired, errors, _, _, actions = repair_local_errors(
            payload([stable]), payload([copy.deepcopy(stable), bad]), NOW
        )

        ids = {row["id"] for row in repaired["events"]}
        self.assertEqual([], errors)
        self.assertEqual({"stable"}, ids)
        self.assertGreaterEqual(len(actions), 1)

    def test_release_repair_keeps_new_pia_general_sale_provider(self):
        stable = event("stable", "2026-11-10", "CANDY TUNE JAPAN TOUR 2026 -AUTUMN-")
        detail = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2631559&rlsCd=003"
        pia = {
            "id": "pia-general",
            "group": "CANDY TUNE",
            "eventScope": "kawaii-lab",
            "title": "CANDY TUNE JAPAN TOUR 2026 -AUTUMN- CANDY CIRCUS",
            "ticketType": "一般発売",
            "applyEnd": "2026-11-09T23:59",
            "eventDate": "2026-11-10",
            "venue": "鳥取県 米子コンベンションセンター",
            "openTime": "17:30",
            "startTime": "18:30",
            "url": detail,
            "urls": [detail, "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2669827"],
            "sourceType": "pia",
            "primarySource": "pia",
            "applicationStatus": "open",
            "applicationWindowVerified": False,
            "deadlineVerified": True,
            "applicationDisplayMode": "band-from-today",
            "deadlineSource": detail,
        }

        repaired, errors, _, report, actions = repair_local_errors(
            payload([stable]), payload([copy.deepcopy(stable), pia]), NOW
        )

        self.assertEqual([], errors)
        self.assertIn("pia-general", {row["id"] for row in repaired["events"]})
        self.assertEqual([], actions)
        self.assertEqual("ok", report["status"])

    def test_last_chance_isolation_prevents_row_error_from_freezing_release(self):
        stable = event("stable", "2026-09-24", "既存公演")
        bad = event("bad-new", "2026-10-01", "壊れた新規公演")
        bad["eventScope"] = ""
        bad_source = "https://morestar.asobisystem.com/live_information/detail/last-chance"
        bad["url"] = bad_source
        bad["urls"] = [bad_source]
        fresh = event("fresh", "2026-12-20", "正常な新規公演")
        fresh_source = "https://morestar.asobisystem.com/live_information/detail/fresh"
        fresh["url"] = fresh_source
        fresh["urls"] = [fresh_source]

        repaired, errors, _, report, actions = repair_local_errors(
            payload([stable]),
            payload([copy.deepcopy(stable), bad, fresh]),
            NOW,
            max_rounds=0,
        )

        ids = {row["id"] for row in repaired["events"]}
        self.assertEqual([], errors)
        self.assertEqual({"stable", "fresh"}, ids)
        self.assertNotIn("bad-new", ids)
        self.assertGreaterEqual(len(actions), 1)
        self.assertEqual("ok", report["status"])
        self.assertFalse(report.get("rowFailuresCanBlockRelease", True))

    def test_release_repair_downgrades_unchanged_legacy_special_row(self):
        title = "『サマーゴー！！/WITH KAWAII論』発売記念リリースイベント"
        legacy = event("legacy-special", "2026-09-10", title)
        legacy["eventCategory"] = "release-event"
        legacy["url"] = ""
        legacy["urls"] = []
        legacy["sourceType"] = "legacy-import"
        legacy["primarySource"] = "legacy"

        fresh = event("fresh", "2026-12-20", "新しい別公演")
        fresh_source = "https://morestar.asobisystem.com/live_information/detail/77777"
        fresh["url"] = fresh_source
        fresh["urls"] = [fresh_source]
        fresh["sourceType"] = "official"

        previous = payload([legacy])
        candidate = payload([copy.deepcopy(legacy), fresh])
        repaired, errors, warnings, report, actions = repair_local_errors(previous, candidate, NOW)

        ids = {row["id"] for row in repaired["events"]}
        self.assertEqual([], errors)
        self.assertEqual({"legacy-special", "fresh"}, ids)
        self.assertEqual([], actions)
        self.assertEqual("ok", report["status"])
        self.assertGreater(report.get("legacyProtectedErrorCount", 0), 0)
        self.assertTrue(any("protected unchanged last-good row" in item for item in warnings))

    def test_release_repair_keeps_global_integrity_failure_blocking(self):
        stable = event("stable", "2026-09-24", "既存公演")
        previous = payload([stable])
        candidate = payload([copy.deepcopy(stable)])
        candidate["updatedAt"] = "not-a-date"

        _, errors, _, report, actions = repair_local_errors(previous, candidate, NOW)

        self.assertTrue(any("candidate updatedAt is invalid" in item for item in errors))
        self.assertEqual([], actions)
        self.assertEqual("blocked", report["status"])

    def test_only_system_wide_errors_are_classified_as_global(self):
        self.assertTrue(is_global_integrity_error("candidate updatedAt is invalid"))
        self.assertTrue(is_global_integrity_error("candidate event count spiked from 10 to 99"))
        self.assertFalse(is_global_integrity_error("missing title: MORE STAR / ? / 現在受付なし"))
        self.assertFalse(is_global_integrity_error("deadline moved earlier for id:x: old -> new"))


if __name__ == "__main__":
    unittest.main()
