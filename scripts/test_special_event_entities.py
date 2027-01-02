from __future__ import annotations

import unittest

from enforce_physical_event_invariant import duplicate_physical_occurrences, enforce_payload
from expand_special_event_entities import expand_payload
from normalize_special_event_entities import normalize_payload, validate


class SpecialEventEntityTests(unittest.TestCase):
    def test_more_star_second_lottery_details_do_not_point_to_the_first_deadline(self):
        # https://x.com/MORE_STAR_/status/2139285578214744433
        base = dict(group="MORE STAR", title="MORE STAR オンライン特典会",
                    eventCategory="online-benefit", eventDate="2027-01-06",
                    venue="オンライン（SUKISUKI）", startTime="12:00", sourceType="sukisuki")
        first = dict(base, id="first", ticketType="オンライン特典会・抽選販売",
                     applyStart="2026-12-28T18:00", applyEnd="2026-12-29T23:59",
                     url="https://sukisuki-shop.com/goods/6500000006741")
        second = dict(base, id="second", ticketType="オンライン特典会・2次抽選販売",
                      applyStart="2027-01-02T18:00", applyEnd="2027-01-03T23:59",
                      resultDate="2027-01-04", paymentEnd="2027-01-05T23:59",
                      url="https://sukisuki-shop.com/goods/6500000006742")
        out, _ = normalize_payload({"events": [first, second], "publicEvents": [second, first]})
        for key in ("events", "publicEvents"):
            event, = out[key]
            self.assertEqual(second["url"], event["url"])
            self.assertEqual({first["url"]: first["applyEnd"], second["url"]: second["applyEnd"]},
                             {o["url"]: o["applyEnd"] for o in event["offers"]})
        stale = dict(out["events"][0], url=first["url"])
        replay, _ = normalize_payload({"events": [stale]})
        self.assertEqual(out["events"], replay["events"])
        for other in (dict(second, applyStart="2026-12-29T10:00"),
                      dict(second, ticketType="ビンゴ先着販売")):
            unchanged, _ = normalize_payload({"events": [first, other]})
            self.assertEqual(first["url"], unchanged["events"][0]["url"])
        official = "https://morestar.asobisystem.com/live_information/detail/example"
        keep, _ = normalize_payload({"events": [dict(stale, url=official)]})
        self.assertEqual(official, keep["events"][0]["url"])

    def test_fivever_joint_umbrella_floor_and_separate_rakuten_editions(self):
        from normalize_special_event_entities import FIVEVER_JOINT_SALES

        first, second = FIVEVER_JOINT_SALES
        umbrella_url = "https://kawaiilab.asobisystem.com/news/detail/99378"
        schedule_url = "https://morestar.asobisystem.com/live_information/detail/48630"
        shared = dict(group="KAWAII LAB.合同", participants=[first[0], second[0]],
                      eventDate="2027-01-24", eventCategory="large-benefit")
        umbrella = dict(shared, id="umbrella", title="SWEET STEADY／MORE STAR 『5EVER KAWAII♡』大特典会",
                        venue="東京都 ベルサール渋谷ガーデン", urls=[umbrella_url, schedule_url])
        offer = dict(provider="rakuten", url=first[2], urls=[second[1], first[2], second[2]],
                     applyStart="2026-12-22T20:00", applyEnd="2026-12-25T12:00",
                     applicationWindowVerified=True, applicationWindowSource=second[1],
                     ticketType="対象商品予約（参加権付き・先着／1次受付）")
        detail = dict(shared, id="detail", title="5周年記念！ SWEET STEADY／MORE STAR 大特典会開催決定",
                      venue="東京都 ベルサール渋谷ガーデンB1F", startTime="10:00",
                      url=second[1], urls=[second[1], first[1], first[2], second[2]],
                      applicationStatus="none", sourcePublishedAt="2026-12-20", offers=[
                          offer, dict(offer, applyStart="2026-12-23T20:00", sourceGroup="MORE STAR")
                      ],
                      parts=[dict(part="第1部", start="10:00", receptionStart="09:45")])
        other_floor = dict(umbrella, id="different-floor", venue="東京都 ベルサール渋谷ガーデン1F")
        seed = {"events": [umbrella, detail, other_floor], "publicEvents": [umbrella, detail, other_floor]}
        normalized, _ = normalize_payload(seed)
        for key in ("events", "publicEvents"):
            self.assertEqual(2, len(normalized[key]))
            joint = next(r for r in normalized[key] if r["venue"].endswith("B1F"))
            self.assertEqual(1, len(joint["schedule"]))
            self.assertEqual(detail["parts"], joint["parts"])
            self.assertIn("SWEET STEADY盤 3枚セット", joint["product"])
            self.assertIn("MORE STAR盤 2枚セット", joint["product"])
            self.assertIn("3枚セット", joint["offers"][0]["ticketType"])
            self.assertIn("2枚セット", joint["offers"][1]["ticketType"])
            self.assertIn(schedule_url, joint["urls"])
            self.assertEqual([(x[0], x[2], x[1]) for x in (first, second)],
                             [(o["sourceGroup"], o["url"], o["applicationWindowSource"]) for o in joint["offers"]])
            self.assertEqual(["2026-12-22T20:00", "2026-12-23T20:00"],
                             [o["applyStart"] for o in joint["offers"]])
            self.assertTrue(all(o["applyEnd"] == offer["applyEnd"] for o in joint["offers"]))
        expanded, _ = expand_payload(normalized)
        repeated, _ = normalize_payload(expanded)
        repeated_joint = next(r for r in repeated["events"] if r["venue"].endswith("B1F"))
        self.assertEqual(joint["id"], repeated_joint["id"])
        self.assertEqual([first[2], second[2]], [o["url"] for o in repeated_joint["offers"]])
        self.assertEqual(["2026-12-22T20:00", "2026-12-23T20:00"],
                         [o["applyStart"] for o in repeated_joint["offers"]])
        alone, _ = normalize_payload({"events": [umbrella]})
        self.assertEqual(umbrella["venue"], alone["events"][0]["venue"])
        self.assertEqual([], alone["events"][0]["offers"])

    def test_fivever_joint_keeps_both_products_after_first_sale_is_removed(self):
        # The Dec 19/20 notices both specify three SWEET STEADY CDs or two
        # MORE STAR CDs per code. Only the sales, not the check-in, ended Dec 25.
        ss = "https://sweetsteady.asobisystem.com/news/detail/100037"
        ms = "https://morestar.asobisystem.com/news/detail/100059"
        carts = ["https://r10.to/hYEWPg", "https://r10.to/h5soPq"]
        row = dict(id="joint", group="KAWAII LAB.合同", participants=["SWEET STEADY", "MORE STAR"],
                   title="SWEET STEADY／MORE STAR 大特典会", eventCategory="large-benefit",
                   eventDate="2027-01-24", venue="東京都 ベルサール渋谷ガーデンB1F",
                   url=ms, urls=[ms, ss, *carts], product="MORE STAR盤 (KWL-10015) ￥1,200(税込)",
                   ticketIssueMethod="対象商品の購入後に案内される電子チケットまたは参加券",
                   applicationDisplayMode="schedule-only", applicationStatus="none",
                   ticketType="現在受付なし", offers=[],
                   parts=[dict(part="第1部", start="10:00", receptionStart="09:45")])
        first, _ = normalize_payload({"events": [row], "publicEvents": [row]})
        expanded, _ = expand_payload(first)
        repeated, _ = normalize_payload(expanded)
        for event in (first["events"][0], first["publicEvents"][0], repeated["events"][0]):
            self.assertEqual(first["events"][0]["id"], event["id"])
            self.assertEqual(row["parts"], event["parts"])
            self.assertEqual([], event["offers"])
            self.assertEqual("schedule-only", event["applicationDisplayMode"])
            self.assertNotIn("applyStart", event)
            self.assertNotIn("applyEnd", event)
            for edition in ("SWEET STEADY盤 3枚セット", "MORE STAR盤 2枚セット"):
                self.assertEqual(1, event["product"].count(edition))
            for token in ("1次受付", "1/8", "SUKISUKI", "QRコード"):
                self.assertIn(token, event["ticketIssueMethod"])
        for other in (dict(row, eventDate="2027-02-23"), dict(row, urls=[ms, carts[1]]),
                      dict(row, url=carts[0], urls=carts)):
            unchanged = normalize_payload({"events": [other]})[0]["events"][0]
            self.assertEqual(row["product"], unchanged["product"])
            self.assertEqual(row["ticketIssueMethod"], unchanged["ticketIssueMethod"])

    def test_schedule_only_online_archive_keeps_id_on_repeated_expansion(self):
        archive = dict(url="https://www.youtube.com/watch?v=J8CzHtImBoE",
                       until="2026-12-22T15:00")
        row = dict(id="special-review", group="CUTIE STREET",
                   title="古澤里紗 生誕 オンライン特典会", entityType="special-event",
                   specialEventEntityVersion=1, eventCategory="online-benefit", offers=[],
                   eventDate="2026-12-15", startTime="15:00", venue="オンライン（CUTIE STREET YouTube）",
                   publicViewingArchive=archive)
        first, _ = expand_payload({"events": [row]})
        self.assertEqual("special-review-schedule", first["events"][0]["id"])
        normalized, _ = normalize_payload(first)
        second, _ = expand_payload(normalized)
        self.assertEqual(first["events"][0]["id"], second["events"][0]["id"])
        self.assertEqual(archive, second["events"][0]["publicViewingArchive"])
        self.assertEqual("schedule-only", second["events"][0]["applicationDisplayMode"])
        legacy = {**first["events"][0], "id": "special-review-schedule-schedule"}
        self.assertEqual(legacy["id"], expand_payload({"events": [legacy]})[0]["events"][0]["id"])

    def test_online_benefit_notice_survives_offer_normalization_and_expansion(self):
        from normalize_special_event_entities import offer_from_event

        post = "https://x.com/FRUITS_ZIPPER/status/2133086959363097088"
        primary = "https://sukisuki-shop.com/goods/6500000005941"
        notice = dict(id="stream-notice", group="FRUITS ZIPPER",
                      eventCategory="online-benefit", ticketProvider="official",
                      ticketType="配信時間変更のお知らせ", url=post,
                      applicationStatus="observed", applicationDisplayMode="notice-only",
                      ticketNotice="櫻井優衣 12:00、鎮西寿々歌・早瀬ノエル 15:00",
                      ticketNoticeSecondaryUrl=primary)
        offer = offer_from_event(notice)
        self.assertEqual("notice-only", offer["applicationDisplayMode"])
        self.assertEqual(notice["ticketNotice"], offer["ticketNotice"])
        self.assertEqual(primary, offer["ticketNoticeSecondaryUrl"])
        self.assertNotIn("applyStart", offer)
        self.assertNotIn("applyEnd", offer)
        row = dict(id="canonical", entityType="special-event", specialEventEntityVersion=1,
                   group="FRUITS ZIPPER", eventCategory="online-benefit", offers=[offer])
        expanded, _ = expand_payload({"events": [row]})
        self.assertEqual(offer, offer_from_event(expanded["events"][1]))

    def test_fivever_more_star_preserves_dated_official_sources_without_extra_cards(self):
        from audit_public_schedule_coverage import _public_match

        central = "https://kawaiilab.asobisystem.com/news/detail/99378"
        schedule = [{"date": "2027-02-06", "venue": "東京都 都内某所"},
                    {"date": "2027-02-10", "venue": "北海道 サッポロファクトリー アトリウム"}]
        row = dict(id="central-alias", title="MORE STAR 『5EVER KAWAII♡』リリースイベント",
                   group="MORE STAR", participants=["MORE STAR"], eventScope="kawaii-lab",
                   entityType="special-event", specialEventEntityVersion=1, eventCategory="release-event",
                   eventDate="2027-02-06", schedule=schedule, url=central, ticketType="現在受付なし",
                   applicationStatus="none", applicationDisplayMode="schedule-only", offers=[])
        indices = [dict(group="MORE STAR", date=slot["date"], representedBy=f"schedule-{ident}",
                        url=f"https://morestar.asobisystem.com/live_information/detail/{ident}")
                   for slot, ident in zip(schedule, (48638, 48639))]
        result, _ = normalize_payload({"events": [row], "publicEvents": [row]})
        for key in ("events", "publicEvents"):
            self.assertEqual(1, len(result[key]))
            event = result[key][0]
            self.assertEqual([], event["offers"])
            self.assertTrue(all(_public_match(event, idx) for idx in indices))
        again, _ = normalize_payload(result)
        self.assertEqual(result["publicEvents"], again["publicEvents"])
        wrong = {**row, "schedule": [{"date": "2027-02-06", "venue": "別会場"}]}
        untrusted = {**row, "url": "https://example.com/not-the-itinerary"}
        for lookalike in [wrong, untrusted]:
            other, _ = normalize_payload({"events": [lookalike]})
            self.assertFalse(any(_public_match(other["events"][0], idx) for idx in indices))

    def online_rows(self):
        return [
            {"id": "official", "group": "CANDY TUNE", "title": "CANDY TUNE オンライン特典会",
             "eventCategory": "online-benefit", "eventDate": "2026-10-19",
             "eventDates": ["2026-10-19", "2026-10-20"],
             "schedule": [{"date": "2026-10-19", "venue": "その他 オンライン"},
                          {"date": "2026-10-20", "venue": "その他 オンライン"}],
             "ticketType": "現在受付なし", "url": "https://candytune.asobisystem.com/live_information/detail/46277"},
            {"id": "goods19", "group": "CANDY TUNE", "title": "CANDY TUNE lovers book by LARME オンライン特典会",
             "eventCategory": "online-benefit", "eventDate": "2026-10-19", "startTime": "17:00",
             "url": "https://sukisuki-shop.com/goods/6500000004607"},
            {"id": "goods20", "group": "CANDY TUNE", "title": "CANDY TUNE オンライン特典会",
             "eventCategory": "online-benefit", "eventDate": "2026-10-20", "startTime": "17:00",
             "url": "https://sukisuki-shop.com/goods/6500000004622"},
        ]

    def test_online_official_multiday_placeholder_merges_each_day_into_goods(self):
        rows = self.online_rows()
        result, report = normalize_payload({"events": rows})
        self.assertEqual({"goods19", "goods20"}, {row["id"] for row in result["events"]})
        self.assertEqual(2, report["onlinePlaceholderOccurrencesMerged"])
        self.assertEqual("17:00", result["events"][1]["startTime"])
        self.assertIn(rows[0]["url"], result["events"][1]["urls"])
        self.assertNotIn("urls", rows[2])  # caller's data is not mutated
        again, _ = normalize_payload(result)
        self.assertEqual(result["events"], again["events"])

    def test_online_unmatched_days_are_preserved(self):
        result, _ = normalize_payload({"events": self.online_rows()[:2]})
        placeholder = next(row for row in result["events"] if row["id"] == "official")
        self.assertEqual(["2026-10-20"], placeholder["eventDates"])
        self.assertEqual("2026-10-20", placeholder["eventDate"])

    def test_online_multiple_goods_are_not_guessed_or_combined(self):
        rows = self.online_rows()
        other = dict(rows[2], id="other-session", startTime="19:00", url="https://sukisuki-shop.com/goods/999")
        result, _ = normalize_payload({"events": rows + [other]})
        self.assertEqual(4, len(result["events"]))
        self.assertEqual(["2026-10-20"], next(row for row in result["events"] if row["id"] == "official")["eventDates"])

    def test_online_conflicting_times_and_other_groups_are_not_merged(self):
        for change in ({"startTime": "19:00"}, {"group": "SWEET STEADY"}):
            rows = self.online_rows()
            rows[0].update(change)
            result, _ = normalize_payload({"events": rows})
            self.assertEqual(3, len(result["events"]))

    def test_same_online_stream_different_sale_rounds_becomes_one_card(self):
        payload = {"events": [
            {
                "id": "lottery",
                "group": "FRUITS ZIPPER",
                "title": "月足天音 生誕 オンライン特典会",
                "eventCategory": "online-benefit",
                "eventDate": "2026-11-17",
                "startTime": "18:00",
                "venue": "オンライン（SUKISUKI）",
                "ticketType": "オンライン特典会・抽選販売",
                "applyStart": "2026-11-10T18:00",
                "applyEnd": "2026-11-11T23:59",
                "url": "https://sukisuki-shop.com/goods/6500000005471",
                "sourceType": "sukisuki",
            },
            {
                "id": "first-come",
                "group": "FRUITS ZIPPER",
                "title": "月足天音 生誕 オンライン特典会",
                "eventCategory": "online-benefit",
                "eventDate": "2026-11-17",
                "startTime": "18:00",
                "venue": "オンライン（SUKISUKI）",
                "ticketType": "オンライン特典会・先着販売",
                "applyStart": "2026-11-15T17:00",
                "applyEnd": "2026-11-17T18:00",
                "url": "https://sukisuki-shop.com/goods/6500000005472",
                "sourceType": "sukisuki",
            },
        ]}

        normalized, report = normalize_payload(payload)

        self.assertEqual(1, len(normalized["events"]))
        event = normalized["events"][0]
        self.assertEqual("special-event", event["entityType"])
        self.assertEqual(2, len(event["offers"]))
        self.assertEqual({"lottery", "first-come"}, set(event["sourceRowIds"]))
        self.assertEqual(1, report["onlineSaleRowsCollapsed"])
        again, _ = normalize_payload(normalized)
        self.assertEqual(normalized["events"], again["events"])

    def test_verified_cutie_stream_keeps_recovered_lottery_and_bingo_on_one_card(self):
        base = dict(group="CUTIE STREET", title="CUTIE STREETクリスマスオンライン特典会",
                    eventDate="2026-12-17", startTime="12:30", sourceType="sukisuki")
        lottery = dict(base, id="8910d8d157ee9fa3", venue="YouTube",
                       ticketType="抽選販売", applyEnd="2026-12-07T23:59",
                       url="https://sukisuki-shop.com/goods/6500000005951")
        bingo = dict(base, id="c1d3b45bc525d3d6", venue="オンライン（SUKISUKI）",
                     eventCategory="online-benefit", ticketType="ビンゴ先着",
                     applyEnd="2026-12-17T13:30",
                     url="https://sukisuki-shop.com/goods/6500000005952")
        first, _ = normalize_payload({"events": [lottery, bingo], "publicEvents": [bingo, lottery]})
        for key in ("events", "publicEvents"):
            stream, = first[key]
            self.assertEqual("online-benefit", stream["eventCategory"])
            self.assertEqual("12:30", stream["startTime"])
            self.assertEqual({lottery["url"]: lottery["applyEnd"], bingo["url"]: bingo["applyEnd"]},
                             {o["url"]: o["applyEnd"] for o in stream["offers"]})
        official = "https://cutiestreet.asobisystem.com/live_information/detail/48776"
        shadow = dict(base, id="f02e3739ea8d6585", venue="東京都 CUTIE STREET YouTube", startTime=None,
                      eventCategory="online-benefit", url=official, applicationDisplayMode="schedule-only")
        canonical = dict(first["events"][0], url=official,
                         urls=[official, *first["events"][0]["urls"]])
        latest, _ = normalize_payload({"events": [shadow, canonical], "publicEvents": [canonical, shadow]})
        self.assertEqual([canonical], latest["events"])
        self.assertEqual([canonical], latest["publicEvents"])
        no_sale, _ = normalize_payload({"events": [shadow]})
        self.assertEqual([shadow], no_sale["events"])
        repeated, _ = normalize_payload(first)
        self.assertEqual(first["events"], repeated["events"])

    def test_online_streams_with_different_start_times_remain_separate(self):
        rows = [
            {
                "id": "early", "group": "MORE STAR", "title": "MORE STAR オンライン特典会",
                "eventCategory": "online-benefit", "eventDate": "2026-11-16", "startTime": "18:00",
                "venue": "オンライン（SUKISUKI）", "applyEnd": "2026-11-15T23:59",
                "url": "https://sukisuki-shop.com/goods/1", "sourceType": "sukisuki",
            },
            {
                "id": "late", "group": "MORE STAR", "title": "MORE STAR オンライン特典会",
                "eventCategory": "online-benefit", "eventDate": "2026-11-16", "startTime": "20:00",
                "venue": "オンライン（SUKISUKI）", "applyEnd": "2026-11-15T23:59",
                "url": "https://sukisuki-shop.com/goods/2", "sourceType": "sukisuki",
            },
        ]

        normalized, _ = normalize_payload({"events": rows})

        self.assertEqual(2, len(normalized["events"]))
        self.assertEqual({"early", "late"}, {event["id"] for event in normalized["events"]})

    def test_duplicate_ordinary_id_same_logical_row_collapses_before_publication(self):
        payload = {"events": [
            {
                "id": "644a68f1d59b3670",
                "group": "CUTIE STREET",
                "eventTitle": "【CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-】@ IGアリーナ",
                "title": "【CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-】@ IGアリーナ",
                "eventDate": "2026-11-28",
                "venue": "愛知県 IGアリーナ",
                "ticketType": "現在受付なし",
                "sourceType": "official-schedule",
                "url": "https://cutiestreet.asobisystem.com/feature/autumntour",
            },
            {
                "id": "644a68f1d59b3670",
                "group": "CUTIE STREET",
                "eventTitle": "【CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-】@ IGアリーナ",
                "title": "【CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-】@ IGアリーナ",
                "eventDate": "2026-11-28",
                "venue": "愛知県 IGアリーナ",
                "ticketType": "現在受付なし",
                "sourceType": "official-schedule",
                "url": "https://cutiestreet.asobisystem.com/feature/autumntour",
                "officialScheduleUrl": "https://cutiestreet.asobisystem.com/live_information/detail/example",
            },
        ]}

        normalized, report = normalize_payload(payload)

        self.assertEqual(1, len(normalized["events"]))
        self.assertEqual("644a68f1d59b3670", normalized["events"][0]["id"])
        self.assertEqual(1, report["duplicateEventIdCollisions"])
        self.assertEqual(1, report["duplicateEventRowsCollapsed"])
        self.assertEqual(0, report["duplicateEventIdsDisambiguated"])
        self.assertFalse(validate(normalized))

    def test_duplicate_ordinary_id_for_distinct_events_is_disambiguated_not_dropped(self):
        payload = {"events": [
            {
                "id": "reused-id",
                "group": "CUTIE STREET",
                "eventTitle": "ARENA TOUR",
                "eventDate": "2026-11-28",
                "venue": "IGアリーナ",
                "ticketType": "現在受付なし",
                "sourceType": "official-schedule",
            },
            {
                "id": "reused-id",
                "group": "CUTIE STREET",
                "eventTitle": "ARENA TOUR",
                "eventDate": "2026-11-29",
                "venue": "IGアリーナ",
                "ticketType": "現在受付なし",
                "sourceType": "official-schedule",
            },
        ]}

        normalized, report = normalize_payload(payload)

        self.assertEqual(2, len(normalized["events"]))
        ids = {event["id"] for event in normalized["events"]}
        self.assertIn("reused-id", ids)
        self.assertTrue(any(value.startswith("reused-id--") for value in ids))
        self.assertEqual(1, report["duplicateEventIdCollisions"])
        self.assertEqual(0, report["duplicateEventRowsCollapsed"])
        self.assertEqual(1, report["duplicateEventIdsDisambiguated"])
        self.assertFalse(validate(normalized))

    def test_same_large_benefit_different_sales_channels_becomes_one_event(self):
        payload = {"events": [
            {
                "id": "sukisuki-row",
                "group": "FRUITS ZIPPER",
                "eventCategory": "large-benefit",
                "displayTitle": "FRUITS ZIPPER 大特典会",
                "eventDate": "2026-09-06",
                "venue": "ベルサール汐留",
                "startTime": "10:00",
                "ticketProvider": "sukisuki",
                "ticketType": "FC限定・対象商品応募",
                "applyStart": "2026-08-25T21:00",
                "applyEnd": "2026-08-26T23:59",
                "url": "https://sukisuki-shop.com/goods/example",
                "urls": ["https://fruitszipper.asobisystem.com/news/detail/1", "https://sukisuki-shop.com/goods/example"],
                "sourceType": "official-special",
            },
            {
                "id": "hmv-row",
                "group": "FRUITS ZIPPER",
                "eventCategory": "large-benefit",
                "displayTitle": "FRUITS ZIPPER 大特典会",
                "eventDate": "2026-09-06",
                "venue": "ベルサール汐留",
                "startTime": "11:20",
                "ticketProvider": "hmv",
                "ticketType": "対象商品予約（参加権付き）",
                "applyStart": "2026-08-25T21:00",
                "applyEnd": "2026-08-27T11:59",
                "url": "https://www.hmv.co.jp/example",
                "urls": ["https://fruitszipper.asobisystem.com/news/detail/2", "https://www.hmv.co.jp/example"],
                "sourceType": "official-special",
            },
        ]}
        normalized, report = normalize_payload(payload)
        self.assertEqual(report["canonicalSpecialEvents"], 1)
        self.assertEqual(len(normalized["events"]), 1)
        event = normalized["events"][0]
        self.assertEqual(event["entityType"], "special-event")
        self.assertEqual({o["provider"] for o in event["offers"]}, {"sukisuki", "hmv"})
        self.assertEqual(event["ticketType"], "現在受付なし")
        self.assertFalse(validate(normalized))

    def test_joint_large_benefit_articles_become_one_joint_event(self):
        payload = {"events": [
            {
                "id": "cutie",
                "group": "CUTIE STREET",
                "eventCategory": "large-benefit",
                "title": "11/3 CUTIE STREET/MORE STAR大特典会をパシフィコ横浜で開催決定！",
                "eventDate": "2026-11-03",
                "venue": "神奈川県 パシフィコ横浜 展示ホールD",
                "ticketProvider": "hmv",
                "ticketType": "対象商品予約",
                "applyStart": "2026-10-23T21:00",
                "applyEnd": "2026-10-27T23:59",
                "url": "https://cutiestreet.asobisystem.com/news/detail/93713",
                "urls": ["https://cutiestreet.asobisystem.com/news/detail/93713", "https://img.hmv.co.jp/cont/online/cutielandevent_lp/"],
                "sourceType": "official-special",
            },
            {
                "id": "more",
                "group": "MORE STAR",
                "eventCategory": "large-benefit",
                "title": "11/3 CUTIE STREET/MORE STAR大特典会をパシフィコ横浜で開催決定！",
                "eventDate": "2026-11-03",
                "venue": "神奈川県 パシフィコ横浜 展示ホールD",
                "ticketProvider": "hmv",
                "ticketType": "対象商品予約",
                "applyStart": "2026-10-23T21:00",
                "applyEnd": "2026-10-27T23:59",
                "url": "https://morestar.asobisystem.com/news/detail/93714",
                "urls": ["https://morestar.asobisystem.com/news/detail/93714", "https://img.hmv.co.jp/cont/online/morestarevent_lp/"],
                "sourceType": "official-special",
            },
        ]}

        normalized, report = normalize_payload(payload)

        self.assertEqual(1, report["largeBenefitEntities"])
        self.assertEqual(1, len(normalized["events"]))
        event = normalized["events"][0]
        self.assertEqual("KAWAII LAB.合同", event["group"])
        self.assertEqual(["CUTIE STREET", "MORE STAR"], event["participants"])
        self.assertEqual(2, len(event["offers"]))
        self.assertEqual(
            {"CUTIE STREET", "MORE STAR"},
            {offer["sourceGroup"] for offer in event["offers"]},
        )
        self.assertIn("https://cutiestreet.asobisystem.com/news/detail/93713", event["urls"])
        self.assertIn("https://morestar.asobisystem.com/news/detail/93714", event["urls"])
        again, _ = normalize_payload(normalized)
        self.assertEqual(normalized["events"], again["events"])
        self.assertFalse(validate(normalized))

    def test_same_day_same_venue_different_groups_without_joint_title_stay_separate(self):
        rows = []
        for group in ("CUTIE STREET", "MORE STAR"):
            rows.append({
                "id": group,
                "group": group,
                "eventCategory": "large-benefit",
                "title": f"{group} 大特典会",
                "eventDate": "2026-11-03",
                "venue": "神奈川県 パシフィコ横浜 展示ホールD",
                "ticketType": "現在受付なし",
                "sourceType": "official-special",
            })

        normalized, report = normalize_payload({"events": rows})

        self.assertEqual(2, report["largeBenefitEntities"])
        self.assertEqual(2, len(normalized["events"]))

    def test_same_day_shared_sukisuki_goods_merges_bad_online_venue_into_official_event(self):
        duplicate = {
            "id": "sukisuki-only",
            "group": "CUTIE STREET",
            "eventCategory": "large-benefit",
            "title": "CUTIE STREET大特典会＠パシフィコ横浜【1部・3部・6部】",
            "eventDate": "2026-11-03",
            "venue": "オンライン（SUKISUKI）",
            "ticketProvider": "sukisuki",
            "ticketType": "オンライン特典会・抽選販売",
            "applyStart": "2026-10-23T21:00",
            "applyEnd": "2026-10-24T23:59",
            "url": "https://sukisuki-shop.com/goods/6500000004719",
            "sourceType": "sukisuki",
        }
        official = {
            "id": "official-event",
            "group": "CUTIE STREET",
            "eventCategory": "large-benefit",
            "displayTitle": "CUTIE STREET 大特典会",
            "eventDate": "2026-11-03",
            "venue": "神奈川県 パシフィコ横浜 展示ホールD",
            "url": "https://cutiestreet.asobisystem.com/news/detail/93831",
            "urls": [
                "https://cutiestreet.asobisystem.com/news/detail/93831",
                "https://sukisuki-shop.com/goods/6500000004719",
            ],
            "offers": [{
                "sourceRowId": "official-sukisuki-offer",
                "provider": "sukisuki",
                "ticketProvider": "sukisuki",
                "ticketType": "FC限定・対象商品応募（抽選／応募受付）",
                "applyStart": "2026-10-23T21:00",
                "applyEnd": "2026-10-24T23:59",
                "url": "https://sukisuki-shop.com/goods/6500000004719",
                "urls": ["https://sukisuki-shop.com/goods/6500000004719"],
            }],
            "ticketType": "現在受付なし",
            "applicationStatus": "none",
            "sourceType": "official-special",
        }
        payload = {"events": [duplicate, official], "publicEvents": [duplicate, official]}

        normalized, report = normalize_payload(payload)

        self.assertEqual(1, len(normalized["events"]))
        self.assertEqual(1, len(normalized["publicEvents"]))
        for collection in ("events", "publicEvents"):
            event = normalized[collection][0]
            self.assertEqual("神奈川県 パシフィコ横浜 展示ホールD", event["venue"])
            self.assertIn("https://cutiestreet.asobisystem.com/news/detail/93831", event["urls"])
            self.assertEqual(1, len(event["offers"]))
            self.assertEqual(
                "FC限定・対象商品応募（抽選／応募受付）",
                event["offers"][0]["ticketType"],
            )
        self.assertEqual(1, report["rowsCollapsed"])
        self.assertEqual(1, report["publicEvents"]["rowsCollapsed"])
        self.assertFalse(validate(normalized))

    def test_physical_fc_benefit_repairs_stale_online_offer_label(self):
        event = {
            "id": "canonical-event",
            "group": "CUTIE STREET",
            "eventCategory": "large-benefit",
            "displayTitle": "CUTIE STREET 大特典会",
            "eventDate": "2026-11-03",
            "venue": "神奈川県 パシフィコ横浜 展示ホールD",
            "purchaseMethod": "SUKISUKIで対象商品1セットの抽選に応募",
            "parts": [{"part": "第1部", "content": "2ショットチェキ撮影会(ファンクラブ限定)"}],
            "url": "https://cutiestreet.asobisystem.com/news/detail/93831",
            "offers": [{
                "sourceRowId": "old-retailer-row",
                "provider": "sukisuki",
                "ticketProvider": "sukisuki",
                "ticketType": "オンライン特典会・抽選販売",
                "applyStart": "2026-10-23T21:00",
                "applyEnd": "2026-10-24T23:59",
                "url": "https://sukisuki-shop.com/goods/6500000004719",
            }],
            "ticketType": "現在受付なし",
            "applicationStatus": "none",
            "sourceType": "official-special",
        }

        normalized, _ = normalize_payload({"events": [event]})

        self.assertEqual(
            "FC限定・対象商品応募（抽選／応募受付）",
            normalized["events"][0]["offers"][0]["ticketType"],
        )
        self.assertFalse(validate(normalized))

    def test_newer_official_benefit_article_replaces_older_part_timetable(self):
        base = {
            "group": "CUTIE STREET", "eventCategory": "large-benefit",
            "displayTitle": "CUTIE STREET 大特典会", "eventDate": "2026-12-06",
            "venue": "インテックス大阪 3号館", "ticketType": "現在受付なし",
            "applicationStatus": "none", "sourceType": "official-special",
        }
        older = {
            **base, "id": "older", "sourcePublishedAt": "2026-11-14",
            "entityType": "special-event",
            "_expandedSpecialEntity": True,
            "url": "https://cutiestreet.asobisystem.com/news/detail/95083",
            "discoverySourceUrl": "https://cutiestreet.asobisystem.com/news/detail/96353",
            "purchaseMethod": "旧受付方法",
            "ticketName": "メンバー個別2ショットチェキ撮影会参加券",
            "parts": [{"part": "第3部", "content": "チェキ", "start": "12:50"}],
        }
        newer = {
            **base, "id": "newer", "sourcePublishedAt": "2026-11-14",
            "url": "https://cutiestreet.asobisystem.com/news/detail/96353",
            "purchaseMethod": "最新受付方法",
            "ticketName": "メンバー個別プリントチェキお渡し会参加券",
            "parts": [{"part": "第3部", "content": "チェキ", "start": "13:20"}],
        }

        normalized, _ = normalize_payload({"events": [older, newer]})

        self.assertEqual(1, len(normalized["events"]))
        event = normalized["events"][0]
        self.assertEqual("最新受付方法", event["purchaseMethod"])
        self.assertEqual("メンバー個別プリントチェキお渡し会参加券", event["ticketName"])
        self.assertEqual("https://cutiestreet.asobisystem.com/news/detail/96353", event["url"])
        self.assertEqual([{"part": "第3部", "content": "チェキ", "start": "13:20"}], event["parts"])

    def test_multiday_benefit_placeholder_merges_only_matching_detail_day(self):
        payload = {"events": [
            {
                "id": "series",
                "group": "CUTIE STREET",
                "eventCategory": "large-benefit",
                "displayTitle": "CUTIE STREET 大特典会",
                "eventDate": "2026-11-03",
                "eventEndDate": "2026-11-23",
                "eventDates": ["2026-11-03", "2026-11-23"],
                "schedule": [
                    {"date": "2026-11-03", "venue": "【大特典会】神奈川県 パシフィコ横浜展示ホールD"},
                    {"date": "2026-11-23", "venue": "【大特典会】北海道 アクセス札幌"},
                ],
                "ticketType": "現在受付なし",
                "applicationStatus": "none",
                "url": "https://cutiestreet.asobisystem.com/",
                "sourceType": "official-special",
            },
            {
                "id": "detail",
                "group": "CUTIE STREET",
                "eventCategory": "large-benefit",
                "displayTitle": "CUTIE STREET 大特典会",
                "eventDate": "2026-11-03",
                "venue": "神奈川県 パシフィコ横浜 展示ホールD",
                "startTime": "10:00",
                "ticketProvider": "hmv",
                "ticketType": "対象商品予約",
                "applyStart": "2026-10-23T21:00",
                "applyEnd": "2026-10-27T23:59",
                "parts": [{"part": "第1部", "start": "10:00", "end": "11:00"}],
                "url": "https://cutiestreet.asobisystem.com/news/detail/93713",
                "urls": [
                    "https://cutiestreet.asobisystem.com/news/detail/93713",
                    "https://img.hmv.co.jp/cont/online/cutielandevent_lp/",
                ],
                "sourceType": "official-special",
            },
        ]}

        normalized, report = normalize_payload(payload)

        self.assertEqual(2, report["canonicalSpecialEvents"])
        self.assertEqual(2, len(normalized["events"]))
        by_day = {event["eventDate"]: event for event in normalized["events"]}
        self.assertEqual(1, by_day["2026-11-03"]["eventCount"])
        self.assertEqual(1, len(by_day["2026-11-03"]["offers"]))
        self.assertEqual("10:00", by_day["2026-11-03"]["parts"][0]["start"])
        self.assertEqual([], by_day["2026-11-23"]["offers"])
        self.assertNotIn("parts", by_day["2026-11-23"])

    def test_same_physical_event_merges_even_when_titles_differ(self):
        payload = {"events": [
            {
                "id": "second-sale",
                "group": "CANDY TUNE",
                "eventCategory": "large-benefit",
                "displayTitle": "CANDY TUNE 大特典会",
                "eventTitle": "9/5（土）CANDY TUNE 大特典会＠ベルサール汐留 特典会参加券2次販売が決定！",
                "eventDate": "2026-09-05",
                "venue": "ベルサール汐留",
                "startTime": "10:00",
                "ticketType": "現在受付なし",
                "sourceType": "official-special",
                "url": "https://candytune.asobisystem.com/news/detail/second-sale",
            },
            {
                "id": "announcement",
                "group": "CANDY TUNE",
                "eventCategory": "large-benefit",
                "displayTitle": "CANDY TUNE 4thシングル発売記念 大特典会",
                "eventTitle": "4thシングル発売記念！9/5(土) CANDY TUNE大特典会をベルサール汐留にて開催決定！",
                "eventDate": "2026-09-05",
                "venue": "東京都 ベルサール汐留",
                "startTime": "10:00",
                "ticketType": "現在受付なし",
                "sourceType": "official-special",
                "url": "https://candytune.asobisystem.com/news/detail/announcement",
            },
        ]}
        enforced, report = enforce_payload(payload)
        self.assertEqual(report["physicalRowsCollapsed"], 1)
        self.assertEqual(report["internalScheduleRowsCollapsed"], 1)
        self.assertEqual(report["remainingDuplicateCount"], 0)
        self.assertEqual(len(enforced["events"]), 1)
        event = enforced["events"][0]
        self.assertTrue(event["physicalInvariantMerged"])
        self.assertEqual(event["eventCount"], 1)
        self.assertEqual(len(event["schedule"]), 1)
        self.assertFalse(duplicate_physical_occurrences(enforced))

    def test_missing_time_shell_merges_into_same_release_event(self):
        payload = {"events": [
            {
                "id": "detail",
                "group": "CANDY TUNE",
                "eventCategory": "release-event",
                "displayTitle": "4thシングル『総意♡So Free / スペシャル感謝祭』発売記念リリースイベント",
                "eventTitle": "CANDY TUNE 4thシングル『総意♡So Free / スペシャル感謝祭』発売記念リリースイベント @エミテラス所沢2F TOKOROZAWA e-CUBE",
                "eventDate": "2026-09-01",
                "venue": "埼玉県 エミテラス所沢2F TOKOROZAWA e-CUBE",
                "startTime": "18:00",
                "ticketType": "現在受付なし",
                "sourceType": "official-special",
            },
            {
                "id": "official-x-shell",
                "group": "CANDY TUNE",
                "eventCategory": "release-event",
                "displayTitle": "🍬🎸4th single リリースイベント🥁🍬",
                "eventDate": "2026-09-01",
                "venue": "エミテラス所沢 2F TOKOROZAWA e-CUBE",
                "ticketType": "現在受付なし",
                "specialDetailsStatus": "awaiting-details",
                "sourceType": "official-social",
                "sourceChannel": "official-x",
            },
        ]}
        self.assertEqual(len(duplicate_physical_occurrences(payload)), 1)
        enforced, report = enforce_payload(payload)
        self.assertEqual(report["physicalRowsCollapsed"], 1)
        self.assertEqual(report["internalScheduleRowsCollapsed"], 1)
        self.assertEqual(report["remainingDuplicateCount"], 0)
        self.assertEqual(len(enforced["events"]), 1)
        event = enforced["events"][0]
        self.assertTrue(event["physicalInvariantMerged"])
        self.assertEqual(event["eventDate"], "2026-09-01")
        self.assertEqual(event["eventCount"], 1)
        self.assertEqual(len(event["schedule"]), 1)
        self.assertEqual(event["schedule"][0]["startTime"], "18:00")
        self.assertEqual(event["startTime"], "18:00")
        self.assertNotIn("複数会場", event["venue"])
        self.assertFalse(duplicate_physical_occurrences(enforced))

    def test_same_place_and_day_but_different_time_remains_separate(self):
        payload = {"events": [
            {
                "id": "morning",
                "group": "CUTIE STREET",
                "eventCategory": "large-benefit",
                "displayTitle": "午前イベント",
                "eventDate": "2026-10-01",
                "venue": "会場A",
                "startTime": "10:00",
                "ticketType": "現在受付なし",
            },
            {
                "id": "evening",
                "group": "CUTIE STREET",
                "eventCategory": "large-benefit",
                "displayTitle": "夕方イベント",
                "eventDate": "2026-10-01",
                "venue": "会場A",
                "startTime": "17:00",
                "ticketType": "現在受付なし",
            },
        ]}
        enforced, report = enforce_payload(payload)
        self.assertEqual(report["physicalRowsCollapsed"], 0)
        self.assertEqual(len(enforced["events"]), 2)

    def test_release_series_new_date_remains_a_separate_event(self):
        payload = {"events": [
            {
                "id": "old-series",
                "group": "MORE STAR",
                "eventCategory": "release-event",
                "displayTitle": "『サマーゴー！！/WITH KAWAII論』発売記念リリースイベント",
                "eventDate": "2027-01-03",
                "eventEndDate": "2027-02-04",
                "eventDates": ["2027-01-03", "2027-02-04"],
                "schedule": [
                    {"date": "2027-01-03", "venue": "テラスモール松戸 2Fこもれびステージ"},
                    {"date": "2027-02-04", "venue": "アニメイト池袋本店 北館9F"},
                ],
                "ticketType": "現在受付なし",
                "applicationStatus": "none",
                "url": "https://x.com/MORE_STAR_/status/100",
                "sourceType": "official-social",
                "sourceChannel": "official-x",
            },
            {
                "id": "new-day",
                "group": "MORE STAR",
                "eventCategory": "release-event",
                "displayTitle": "『サマーゴー！！/WITH KAWAII論』発売記念リリースイベント",
                "eventDate": "2027-02-05",
                "venue": "テラスモール松戸 2Fこもれびステージ",
                "ticketType": "現在受付なし",
                "applicationStatus": "none",
                "url": "https://x.com/MORE_STAR_/status/101",
                "sourceType": "official-social",
                "sourceChannel": "official-x",
            },
        ]}
        normalized, _ = normalize_payload(payload)
        self.assertEqual(len(normalized["events"]), 2)
        self.assertEqual(len({event["id"] for event in normalized["events"]}), 2)
        by_dates = {tuple(event.get("eventDates") or [event.get("eventDate")]): event for event in normalized["events"]}
        self.assertIn(("2027-01-03", "2027-02-04"), by_dates)
        self.assertIn(("2027-02-05",), by_dates)
        self.assertNotEqual(
            by_dates[("2027-01-03", "2027-02-04")]["id"],
            by_dates[("2027-02-05",)]["id"],
        )

    def test_same_release_occurrence_different_sale_rows_still_merge(self):
        payload = {"events": [
            {
                "id": "detail",
                "group": "CANDY TUNE",
                "eventCategory": "release-event",
                "displayTitle": "4thシングル発売記念リリースイベント",
                "eventDate": "2026-09-30",
                "venue": "イオンモール幕張新都心",
                "ticketProvider": "kawaii-store",
                "ticketType": "商品購入電子整理券（先着）",
                "applyStart": "2026-09-29T21:00",
                "applyEnd": "2026-09-30T10:00",
                "url": "https://candytune.asobisystem.com/news/detail/90321",
            },
            {
                "id": "shell",
                "group": "CANDY TUNE",
                "eventCategory": "release-event",
                "displayTitle": "4thシングル発売記念リリースイベント",
                "eventDate": "2026-09-30",
                "venue": "千葉県 イオンモール幕張新都心",
                "ticketType": "現在受付なし",
                "url": "https://x.com/CANDY_TUNE_/status/1",
            },
        ]}
        normalized, _ = normalize_payload(payload)
        self.assertEqual(len(normalized["events"]), 1)
        self.assertEqual(normalized["events"][0]["eventDate"], "2026-09-30")
        self.assertEqual(len(normalized["events"][0]["offers"]), 1)

    def test_different_large_benefit_dates_remain_different_events(self):
        payload = {"events": [
            {"id": "a", "group": "CANDY TUNE", "eventCategory": "large-benefit", "displayTitle": "CANDY TUNE 大特典会", "eventDate": "2026-09-01", "venue": "会場A", "ticketType": "現在受付なし"},
            {"id": "b", "group": "CANDY TUNE", "eventCategory": "large-benefit", "displayTitle": "CANDY TUNE 大特典会", "eventDate": "2026-09-02", "venue": "会場A", "ticketType": "現在受付なし"},
        ]}
        normalized, _ = normalize_payload(payload)
        self.assertEqual(len(normalized["events"]), 2)

    def test_different_release_products_do_not_merge(self):
        payload = {"events": [
            {"id": "a", "group": "SWEET STEADY", "eventCategory": "release-event", "displayTitle": "発売記念リリースイベント", "product": "Single A", "eventDate": "2026-10-01", "venue": "会場A", "ticketType": "現在受付なし"},
            {"id": "b", "group": "SWEET STEADY", "eventCategory": "release-event", "displayTitle": "発売記念リリースイベント", "product": "Single B", "eventDate": "2026-10-02", "venue": "会場B", "ticketType": "現在受付なし"},
        ]}
        normalized, _ = normalize_payload(payload)
        self.assertEqual(len(normalized["events"]), 2)

    def test_normalize_expand_normalize_is_stable(self):
        payload = {"events": [
            {
                "id": "sale",
                "group": "CUTIE STREET",
                "eventCategory": "release-event",
                "displayTitle": "『Example』発売記念リリースイベント",
                "eventDate": "2026-10-05",
                "venue": "会場A",
                "ticketProvider": "hmv",
                "ticketType": "対象商品予約",
                "applyStart": "2026-09-01T12:00",
                "applyEnd": "2026-10-05T10:00",
                "url": "https://www.hmv.co.jp/example",
                "urls": ["https://cutiestreet.asobisystem.com/news/detail/1", "https://www.hmv.co.jp/example"],
                "sourceType": "official-special",
            }
        ]}
        first, _ = normalize_payload(payload)
        expanded, _ = expand_payload(first)
        second, _ = normalize_payload(expanded)
        self.assertEqual(len(second["events"]), 1)
        self.assertEqual(len(second["events"][0]["offers"]), 1)
        self.assertEqual(first["events"][0]["id"], second["events"][0]["id"])

    def test_public_entity_never_leaks_sale_fields_to_parent(self):
        payload = {"events": [
            {
                "id": "sale-a",
                "group": "CANDY TUNE",
                "eventCategory": "release-event",
                "displayTitle": "『Example』発売記念リリースイベント",
                "eventDate": "2026-11-01",
                "venue": "会場A",
                "ticketProvider": "tower",
                "ticketType": "対象商品予約",
                "applyStart": "2026-10-01T12:00",
                "applyEnd": "2026-11-01T09:00",
                "url": "https://tower.jp/example",
                "sourceType": "official-special",
            }
        ]}
        normalized, _ = normalize_payload(payload)
        parent = normalized["events"][0]
        self.assertEqual(parent["entityType"], "special-event")
        self.assertNotIn("ticketProvider", parent)
        self.assertNotIn("applyStart", parent)
        self.assertNotIn("applyEnd", parent)
        self.assertEqual(parent["ticketType"], "現在受付なし")
        self.assertEqual(parent["applicationStatus"], "none")
        self.assertEqual(len(parent["offers"]), 1)
        self.assertEqual(parent["offers"][0]["provider"], "tower")

    def test_explicit_sales_provider_beats_unrelated_support_link(self):
        payload = {"events": [{
            "id": "tower-sale",
            "group": "CANDY TUNE",
            "eventCategory": "large-benefit",
            "displayTitle": "CANDY TUNE 大特典会",
            "eventDate": "2026-09-22",
            "venue": "東京流通センター 第二展示場 Fホール",
            "ticketProvider": "tower",
            "ticketType": "対象商品予約",
            "applyStart": "2026-09-02T20:00",
            "applyEnd": "2026-09-04T23:59",
            "applicationStatus": "open",
            "applicationWindowVerified": True,
            "url": "https://candytune.asobisystem.com/news/detail/88915",
            "urls": [
                "https://candytune.asobisystem.com/news/detail/88915",
                "https://tower.jp/article/feature_item/example",
                "https://sukisuki-shop.com/contact",
            ],
            "sourceType": "official-special",
        }]}
        normalized, _ = normalize_payload(payload)
        offer = normalized["events"][0]["offers"][0]
        self.assertEqual(offer["provider"], "tower")
        self.assertIn("tower.jp", offer["url"])

    def test_generic_schedule_offer_does_not_duplicate_same_hmv_window(self):
        source = "https://morestar.asobisystem.com/live_information/detail/46447"
        payload = {"events": [
            {
                "id": "joint", "entityType": "special-event", "group": "KAWAII LAB.合同",
                "participants": ["CUTIE STREET", "MORE STAR"], "eventCategory": "large-benefit",
                "displayTitle": "CUTIE STREET／MORE STAR 大特典会", "eventDate": "2026-11-03",
                "venue": "パシフィコ横浜 展示ホールD", "ticketType": "現在受付なし",
                "offers": [{"sourceRowId": "hmv", "provider": "hmv", "ticketType": "対象商品予約", "applyStart": "2026-10-23T21:00", "applyEnd": "2026-10-27T23:59", "urls": [source, "https://img.hmv.co.jp/more/"]}],
            },
            {
                "id": "raw", "group": "MORE STAR", "eventCategory": "large-benefit",
                "title": "MORE STAR 大特典@パシフィコ横浜展示ホールD",
                "eventDate": "2026-11-03", "venue": "パシフィコ横浜展示ホールD",
                "ticketType": "チケット受付", "applyStart": "2026-10-23T21:00",
                "applyEnd": "2026-10-27T23:59", "url": source,
            },
        ]}
        normalized, _ = normalize_payload(payload)
        self.assertEqual(1, len(normalized["events"]))
        self.assertEqual(["hmv"], [offer["sourceRowId"] for offer in normalized["events"][0]["offers"]])
        self.assertEqual("MORE STAR", normalized["events"][0]["offers"][0]["sourceGroup"])

    def test_offer_official_window_source_repairs_inherited_joint_label(self):
        payload = {"events": [{
            "id": "joint", "entityType": "special-event", "group": "KAWAII LAB.合同",
            "participants": ["CUTIE STREET", "MORE STAR"], "eventCategory": "large-benefit",
            "displayTitle": "CUTIE STREET／MORE STAR 大特典会", "eventDate": "2026-11-03",
            "venue": "パシフィコ横浜 展示ホールD", "ticketType": "現在受付なし",
            "offers": [{
                "sourceRowId": "more-star-second-sale", "sourceGroup": "CUTIE STREET",
                "provider": "hmv", "ticketType": "対象商品予約",
                "applyStart": "2026-10-29T21:00", "applyEnd": "2026-10-30T23:59",
                "url": "https://www.hmv.co.jp/example",
                "applicationWindowSource": "https://morestar.asobisystem.com/news/detail/94386",
                "deadlineSource": "https://morestar.asobisystem.com/news/detail/94386",
                "urls": [
                    "https://cutiestreet.asobisystem.com/news/detail/93713",
                    "https://morestar.asobisystem.com/news/detail/94386",
                ],
            }],
        }]}
        normalized, _ = normalize_payload(payload)
        self.assertEqual("MORE STAR", normalized["events"][0]["offers"][0]["sourceGroup"])

    def test_region_only_venue_alias_collapses_into_specific_official_venue(self):
        payload = {"events": [{
            "id": "hokkaido-large-benefit",
            "entityType": "special-event",
            "group": "CUTIE STREET",
            "eventCategory": "large-benefit",
            "displayTitle": "CUTIE STREET 大特典会 in 北海道",
            "eventDate": "2026-11-23",
            "venue": "複数会場（全2公演）",
            "eventCount": 2,
            "eventDates": ["2026-11-23"],
            "venues": ["アクセスサッポロ", "北海道"],
            "schedule": [
                {"date": "2026-11-23", "venue": "アクセスサッポロ", "startTime": "10:00"},
                {"date": "2026-11-23", "venue": "北海道", "startTime": "10:00"},
            ],
            "ticketType": "現在受付なし",
            "url": "https://cutiestreet.asobisystem.com/live_information/detail/47104",
        }]}
        normalized, _ = normalize_payload(payload)
        event = normalized["events"][0]
        self.assertEqual(1, event["eventCount"])
        self.assertEqual(["アクセスサッポロ"], event["venues"])
        self.assertEqual(
            [{"date": "2026-11-23", "venue": "アクセスサッポロ", "startTime": "10:00"}],
            event["schedule"],
        )

    def test_hmv_offer_prefers_event_page_over_account_and_help_links(self):
        official = "https://morestar.asobisystem.com/news/detail/94386"
        landing = "https://img.hmv.co.jp/cont/online/morestar17354910/"
        payload = {"events": [{
            "id": "joint", "entityType": "special-event", "group": "KAWAII LAB.合同",
            "participants": ["CUTIE STREET", "MORE STAR"], "eventCategory": "large-benefit",
            "displayTitle": "CUTIE STREET／MORE STAR 大特典会", "eventDate": "2026-11-03",
            "venue": "パシフィコ横浜 展示ホールD", "ticketType": "現在受付なし",
            "offers": [{
                "sourceRowId": "more-star-second-sale", "sourceGroup": "MORE STAR",
                "provider": "hmv", "ticketType": "対象商品予約",
                "applyStart": "2026-10-29T21:00", "applyEnd": "2026-10-30T23:59",
                "url": "https://www.hmv.co.jp/login/newcustomer/",
                "applicationWindowSource": official,
                "urls": [
                    official,
                    "https://www.hmv.co.jp/login/newcustomer/",
                    "https://www.hmv.co.jp/help/?q=005000041",
                    landing,
                ],
            }],
        }]}
        normalized, _ = normalize_payload(payload)
        self.assertEqual(landing, normalized["events"][0]["offers"][0]["url"])


if __name__ == "__main__":
    unittest.main()
