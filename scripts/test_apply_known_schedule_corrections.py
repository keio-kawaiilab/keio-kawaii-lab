#!/usr/bin/env python3
from datetime import date
import unittest

from performance_entities import build_public_events
from apply_known_schedule_corrections import (
    CANDY_AICHI_SAME_DAY_NEWS,
    CANDY_AICHI_SCHEDULE,
    CANDY_FUKUOKA_SAME_DAY_NEWS,
    CANDY_FUKUOKA_SCHEDULE,
    CANDY_TOKYO_GOODS_NEWS,
    CANDY_KYUSHU_LAWSON_SALES,
    CANDY_ONLINE_RESCHEDULE_NEWS,
    CANDY_ONLINE_RESCHEDULE_ABSENCE,
    CANDY_ONLINE_RESCHEDULE_BROADCAST,
    CANDY_ONLINE_RESCHEDULE_BROADCAST_NOTICE,
    CUTIE_PACIFICO_SCHEDULE,
    CUTIE_FUKUOKA_DAYS,
    CUTIE_FUKUOKA_PIA,
    CUTIE_FUKUOKA_TOUR,
    CUTIE_GENERATIONS_NEWS,
    CUTIE_GENERATIONS_SCHEDULE,
    CUTIE_GENERATIONS_PROMOTER,
    CUTIE_GENERATIONS_TICKETBOOK,
    DISASTER_RELIEF_NEWS,
    DISASTER_RELIEF_PIA,
    MORE_STAR_7TH_FC,
    MORE_STAR_7TH_NEWS,
    MORE_STAR_7TH_SCHEDULE,
    MORE_STAR_8TH_FC,
    MORE_STAR_8TH_NEWS,
    MORE_STAR_DREAMY_ONLINE_SCHEDULE,
    MORE_STAR_DREAMY_ONLINE_TITLE,
    MORE_STAR_DREAMY_RESCHEDULE_NOTICE,
    MORE_STAR_DREAMY_BROADCAST_NOTICE,
    MORE_STAR_PACIFICO_HMV,
    MORE_STAR_PACIFICO_NEWS,
    MORE_STAR_PACIFICO_SCHEDULE,
    MORE_STAR_PACIFICO_SECOND_HMV,
    FRUITS_ROLLING_TICKET_SUMMARY,
    SWEET_IDOL_HALLOWEEN_OFFICIAL,
    SWEET_IDOL_HALLOWEEN_SCHEDULE,
    SWEET_IDOL_HALLOWEEN_TICKET,
    _disaster_relief_general_sales,
    _add_sweet_budokan_prereserve,
    _attach_christmas_session_day1_counter,
    _attach_christmas_session_day2_counter,
    apply_known_corrections,
)


class KnownScheduleCorrectionsTest(unittest.TestCase):
    def test_kabukicho_same_day_announcement_separates_doors_dj_and_artist(self):
        from apply_known_schedule_corrections import _reconcile_sweet_kabukicho_countdown as fix
        now = "2026-12-31T20:02"
        other = dict(id="indoor", group="SWEET STEADY", eventDate="2026-12-31",
                     title="NEW YEAR’S EVE KABUKICHO", venue="ZEROTOKYO")
        rows, count = fix([other], include_missing=True, as_of=now)
        self.assertEqual(1, count)
        self.assertEqual((rows, 0), fix(rows, include_missing=True, as_of=now))
        e = rows[1]
        self.assertEqual("https://x.com/SWEET_STEADY/status/2138591021294289022", e["festivalTimetableUrl"])
        self.assertEqual(("2026-12-31", "21:30", "22:00", "23:05"),
                         (e["eventDate"], e["openTime"], e["startTime"], e["artistAppearances"][0]["time"]))
        self.assertEqual(("external", "schedule-only"), (e["eventScope"], e["applicationDisplayMode"]))
        self.assertFalse(e.get("offers") or e.get("applyStart"))
        detail = dict(other, id="official", venue="東京都 歌舞伎町シネシティ広場", applicationStatus="closed")
        self.assertEqual([other, detail], fix(rows + [detail], include_missing=True, as_of=now)[0])
        for t in ("2026-12-31T19:59", "2027-01-01T00:01"):
            self.assertEqual(([], 0), fix([], include_missing=True, as_of=t))

    def test_more_star_eighth_merchandise_is_notice_only_and_source_scoped(self):
        from apply_known_schedule_corrections import _add_more_star_eighth_merchandise_notice

        anchor = dict(group="MORE STAR", eventDate="2026-12-22",
                      title="MORE STAR 単独ライブ 8th STAR〜きらきらクリスマス会☆〜",
                      venue="東京都 ヒューリックホール東京",
                      url="https://morestar.asobisystem.com/live_information/detail/48348")
        wrong = dict(anchor, eventDate="2026-12-23")
        self.assertEqual(([wrong], 0), _add_more_star_eighth_merchandise_notice([wrong]))
        rows, added = _add_more_star_eighth_merchandise_notice([anchor, wrong])
        self.assertEqual(1, added)
        notice = rows[-1]
        self.assertIn("14:00〜16:30", notice["ticketNotice"])
        self.assertIn("公演チケット不要", notice["ticketNotice"])
        self.assertEqual("notice-only", notice["applicationDisplayMode"])
        self.assertNotIn("applyEnd", notice)
        self.assertEqual((rows, 0), _add_more_star_eighth_merchandise_notice(rows))

    def test_more_star_eighth_general_prefers_exact_seller_cutoff(self):
        from apply_known_schedule_corrections import _reconcile_more_star_eighth_general as reconcile
        from build_schedule_snapshot import current_offer_rows, parse_moment

        anchor = "https://morestar.asobisystem.com/live_information/detail/48348"
        direct = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2644493&rlsCd=001"
        parent = dict(id="show", group="MORE STAR", eventDate="2026-12-22",
                      title="MORE STAR 単独ライブ 8th STAR〜きらきらクリスマス会☆〜",
                      venue="東京都 ヒューリックホール東京", openTime="17:00", startTime="18:00",
                      eventScope="kawaii-lab", url=anchor)
        alias = dict(parent, id="fallback", ticketType="一般発売",
                     url="https://red-hot.ne.jp/play/detail.php?pid=py29002", applyStart="2026-12-19T18:00")
        prior = dict(parent, id="prior", ticketType="プレイガイド最速先行",
                     url="https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=47219",
                     applyStart="2026-12-09T18:00", applyEnd="2026-12-14T23:59")
        other = dict(alias, id="another-show", group="CANDY TUNE")
        self.assertEqual(([alias], 0), reconcile([alias]))
        rows, changed = reconcile([parent, alias, prior, other])
        self.assertEqual(1, changed)
        self.assertIn(other, rows)
        self.assertIn(prior, rows)
        self.assertEqual((rows, 0), reconcile(rows))
        public, _ = build_public_events([r for r in rows if r is not other])
        show, = public
        offer, = [o for o in show["offers"] if "一般発売" in o["ticketType"]]
        self.assertEqual((direct, direct, "2026-12-21T23:59"),
                         (offer["url"], offer["deadlineSource"], offer["applyEnd"]))
        self.assertEqual(1, len(current_offer_rows(show, parse_moment("2026-12-21T23:59"))))
        self.assertEqual([], current_offer_rows(show, parse_moment("2026-12-22T00:00")))
        sold, _ = reconcile([*rows, dict(alias, id="sold", url=direct, applicationStatus="sold_out")])
        show, = build_public_events([r for r in sold if r is not other])[0]
        self.assertEqual([], current_offer_rows(show, parse_moment("2026-12-20T12:00")))

    def test_fruits_new_year_two_occurrences_keep_distinct_times_and_fc_rounds(self):
        from apply_known_schedule_corrections import _reconcile_fruits_new_year_2027
        article = "https://fruitszipper.asobisystem.com/news/detail/99774"
        same = dict(id="same", group="FRUITS ZIPPER", eventDate="2027-01-16",
                    title="FRUITS ZIPPER お正月ZIPPER！2027", url=article,
                    applyStart="2026-12-19T12:00", applyEnd="2026-12-20T23:59",
                    ticketType="FC先行", releaseRetentionReason="missing-from-current-refresh")
        mirror = dict(same, id="mirror", url="https://fruitszipper.asobisystem.com/live_information/detail/48900",
                      applyStart=None, applyEnd=None, ticketType="現在受付なし", eventScope="external")
        other = dict(same, id="later", applyStart="2026-12-25T20:00",
                     applyEnd="2026-12-27T23:59", ticketType="別の先行",
                     url="https://fruitszipper.asobisystem.com/news/example")
        rows, _ = _reconcile_fruits_new_year_2027([same, other])
        self.assertEqual(5, len(rows))
        self.assertEqual((rows, 0), _reconcile_fruits_new_year_2027(rows))
        # Late official-index restoration and old acquisition rows cannot
        # masquerade as an external schedule or a second generic offer.
        public, _ = build_public_events([*rows, same, mirror])
        self.assertEqual(
            [("2027-01-16", "15:30", "17:30"), ("2027-01-17", "14:00", "16:00")],
            sorted((e["eventDate"], e["openTime"], e["startTime"]) for e in public),
        )
        for event in public:
            self.assertEqual("kawaii-lab", event["eventScope"])
            annual, = [o for o in event["offers"] if o["url"] == article]
            self.assertEqual("年会費コース会員先行", annual["ticketType"])
            self.assertEqual("2026-12-20T23:59", annual["applyEnd"])
            paid, = [o for o in event["offers"] if o["ticketType"] == "FC有料会員先行（年会費・月会費）"]
            self.assertEqual(("2026-12-21T12:00", "2026-12-23T23:59"), (paid["applyStart"], paid["applyEnd"]))
            self.assertEqual("https://fruitszipper.asobisystem.com/news/detail/99831", paid["url"])
            self.assertEqual(paid["url"], paid["applicationWindowSource"])
            self.assertEqual(paid["url"], paid["deadlineSource"])
        self.assertEqual(3, len(next(e for e in public if e["eventDate"] == "2027-01-16")["offers"]))

    def test_fruits_new_year_public_pia_round_is_restored_on_both_days(self):
        from apply_known_schedule_corrections import _reconcile_fruits_new_year_2027 as reconcile
        url = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=12458"
        anchor = dict(id="schedule", group="FRUITS ZIPPER", eventDate="2027-01-16",
                      title="お正月ZIPPER！2027", sourceType="official-schedule",
                      url="https://fruitszipper.asobisystem.com/live_information/detail/48900")
        rows, _ = reconcile([anchor])
        self.assertEqual((rows, 0), reconcile(rows))
        public, _ = build_public_events(rows)
        self.assertEqual(2, len(public))
        for event in public:
            sale, = [o for o in event["offers"] if o["url"] == url]
            self.assertEqual("プレリザーブ", sale["ticketType"])
            self.assertEqual(("2026-12-24T12:00", "2027-01-04T23:59", "2027-01-08T20:00"),
                             (sale["applyStart"], sale["applyEnd"], sale["resultDate"]))
            self.assertTrue(sale["applicationWindowVerified"])
            self.assertEqual(url, sale["deadlineSource"])
            self.assertEqual(3, len(event["offers"]))
        native = dict(id="native", group="FRUITS ZIPPER", title="FRUITS ZIPPER",
                      eventDate="2027-01-16", eventDates=["2027-01-16", "2027-01-17"],
                      eventEndDate="2027-01-17", venue="LaLa arena TOKYO-BAY",
                      url=url, sourceType="pia", ticketType="プレリザーブ", applicationStatus="sold_out")
        closed, _ = reconcile([*rows, native])
        self.assertEqual((closed, 0), reconcile(closed))
        pub, _ = build_public_events(closed)
        self.assertEqual(2, len(pub))
        for event in pub:
            sale, = [o for o in event["offers"] if o["url"] == url]
            self.assertEqual("sold_out", sale["applicationStatus"])
        other = dict(anchor, id="other", group="CANDY TUNE")
        self.assertFalse(any(x.get("url") == url for x in reconcile([other])[0]))

    def test_okuda_general_sale_with_verified_deadline_survives_refresh(self):
        from apply_known_schedule_corrections import _reconcile_december_solo_lotteries
        anchor = "https://sweetsteady.asobisystem.com/live_information/detail/47116"
        url = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2643526&rlsCd=001"
        official = {"id": "official", "group": "SWEET STEADY", "eventDate": "2027-01-07",
                    "title": "奥田彩友 BIRTHDAY LIVE 2027", "url": anchor}
        rows, _ = _reconcile_december_solo_lotteries([official])
        sale = [r for r in rows if r.get("url") == url]
        self.assertEqual(len(sale), 1)
        self.assertEqual(sale[0]["applyStart"], "2026-12-19T10:00")
        self.assertEqual(sale[0]["applyEnd"], "2026-12-24T23:59")
        self.assertTrue(sale[0]["deadlineVerified"])
        self.assertEqual(sale[0]["deadlineSource"], url)
        public, _ = build_public_events(rows)
        # Verify one calendar occurrence with the general sale and both Pia draws.
        self.assertEqual(len(public), 1)
        self.assertEqual(sum(o.get("url") == url for o in public[0]["offers"]), 1)
        self.assertEqual(sum(o.get("ticketType", "").startswith("プレリザーブ")
                             for o in public[0]["offers"]), 2)
        sale[0]["applicationStatus"] = "sold_out"
        sale[0]["url"] = "https://t.pia.jp/pia/event/event.do?eventCd=2643526&rlsCd=001"
        again, _ = _reconcile_december_solo_lotteries(rows)
        self.assertEqual([r["applicationStatus"] for r in again if r.get("url") == url], ["sold_out"])
        self.assertEqual(again, _reconcile_december_solo_lotteries(again)[0])

    def test_ariake_day1_counter_leaves_active_display_after_confirmed_show_end(self):
        base = {"id": "ariake", "group": "KAWAII LAB.合同",
                "title": "KAWAII LAB. Christmas SESSION 2026", "eventDate": "2026-12-12",
                "startTime": "17:00", "venue": "有明アリーナ"}
        rows, _ = _attach_christmas_session_day1_counter([base], as_of="2026-12-12T19:00:00")
        self.assertEqual("observed", rows[-1]["applicationStatus"])
        rows, _ = _attach_christmas_session_day1_counter(rows, as_of="2026-12-12T21:00:00")
        counter = rows[-1]
        self.assertEqual("ended", counter["applicationStatus"])
        self.assertEqual("2026-12-12T15:00", counter["applyStart"])
        self.assertNotIn("applyEnd", counter)
        self.assertIn("2131708851233890676", counter["applicationCloseSource"])
        self.assertEqual((rows, 0), _attach_christmas_session_day1_counter(rows))
        self.assertEqual(([{**base, "eventDate": "2026-12-13"}], 0),
                         _attach_christmas_session_day1_counter([{**base, "eventDate": "2026-12-13"}]))

    def test_ariake_counter_rediscovered_article_cannot_restore_open_copy(self):
        title = "KAWAII LAB. Christmas SESSION 2026"
        article = "https://kawaiilab.asobisystem.com/news/detail/99432"
        base = dict(id="day1", group="KAWAII LAB.合同", title=title, eventDate="2026-12-12",
                    venue="有明アリーナ", startTime="17:00", url="https://kawaiilab.asobisystem.com/live_information/detail/44571")
        alias = dict(base, id="collector-alias", title=f"{title} Day1 当日券販売のお知らせ",
                     url=article, urls=[article], applicationStatus="observed", ticketType="当日券",
                     applicationDisplayMode="notice-only", applyStart="2026-12-12T15:00")
        day2 = dict(base, id="day2", eventDate="2026-12-13", startTime="16:00",
                    url="https://kawaiilab.asobisystem.com/live_information/detail/44572")
        done, _ = _attach_christmas_session_day1_counter([base, day2], as_of="2026-12-12T21:00:00")
        merged, changed = _attach_christmas_session_day1_counter([*done, alias], as_of="2026-12-12T22:00:00")
        self.assertEqual(1, changed)
        self.assertEqual(done, merged)
        for recovery in build_public_events(merged)[0]:
            offers = [o for o in recovery.get("offers", []) if o.get("url") == article]
            self.assertEqual(1 if recovery["eventDate"] == "2026-12-12" else 0, len(offers))
            for offer in offers:
                self.assertEqual("ended", offer["applicationStatus"])
                self.assertFalse(offer.get("applyEnd"))

    def test_ariake_day2_counter_is_single_date_and_notice_only(self):
        day1 = dict(id="day1", group="KAWAII LAB.合同", title="KAWAII LAB. Christmas SESSION 2026",
                    eventDate="2026-12-12", venue="有明アリーナ", startTime="17:00")
        day2 = dict(day1, id="day2", eventDate="2026-12-13", startTime="16:00")
        wrong = dict(day2, venue="別会場")
        patch = _attach_christmas_session_day2_counter
        self.assertEqual(([day1, wrong], 0), patch([day1, wrong]))
        rows, count = patch([day1, day2], as_of="2026-12-13T11:55:00")
        self.assertEqual(1, count)
        offer = rows[-1]
        self.assertEqual("2026-12-13T14:00", offer["applyStart"])
        self.assertEqual("observed", offer["applicationStatus"])
        self.assertEqual("notice-only", offer["applicationDisplayMode"])
        self.assertIn("現金のみ", offer["ticketType"])
        self.assertNotIn("applyEnd", offer)
        alias = dict(offer, id="collector-alias", url=offer["ticketNoticeSecondaryUrl"])
        self.assertEqual((rows, 1), patch([*rows, alias], as_of="2026-12-13T11:56:00"))
        for public in build_public_events(rows)[0]:
            exact = [o for o in public.get("offers", []) if o.get("url") == offer["url"]]
            self.assertEqual(int(public["eventDate"] == "2026-12-13"), len(exact))
        self.assertEqual((rows, 0), patch(rows, as_of="2026-12-13T18:41:13"))
        closed, change_count = patch(rows, as_of="2026-12-13T18:41:15")
        self.assertEqual(1, change_count)
        self.assertEqual(rows[:-1], closed[:-1])
        ended = closed[-1]
        self.assertEqual("ended", ended["applicationStatus"])
        self.assertEqual("https://x.com/MORE_STAR_/status/2132048189931020773",
                         ended["applicationCloseSource"])
        self.assertIn(ended["applicationCloseSource"], ended["urls"])
        self.assertNotIn("applyEnd", ended)
        self.assertNotIn("applicationClosedAt", ended)
        self.assertEqual((closed, 0), patch(closed, as_of="2026-12-14T00:00:00"))
        sold_out = dict(offer, applicationStatus="sold_out", applicationCloseSource=offer["url"])
        updated, _ = patch([day1, day2, sold_out], as_of="2026-12-13T18:42:00")
        self.assertEqual("sold_out", updated[-1]["applicationStatus"])

    def test_k_arena_members_draw_is_distinct_and_limited_to_yokohama(self):
        from apply_known_schedule_corrections import _add_k_arena_club_tour_lottery

        tour = dict(group="KAWAII LAB.合同", title="KAWAII LAB. 5th ANNIVERSARY TOUR",
                    venue="Kアリーナ横浜", ticketType="プレリザーブ",
                    url="https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=44981",
                    applyStart="2026-12-02T12:00", applyEnd="2026-12-17T23:59")
        rows = [{**tour, "id": "pia-13", "eventDate": "2027-02-13", "startTime": "17:00"},
                {**tour, "id": "pia-14", "eventDate": "2027-02-14", "startTime": "16:00"},
                {**tour, "id": "pia-fukuoka", "eventDate": "2027-04-04", "venue": "マリンメッセ福岡A館"}]
        self.assertEqual(2, _add_k_arena_club_tour_lottery(rows))
        self.assertEqual(0, _add_k_arena_club_tour_lottery(rows))
        self.assertEqual({"2027-02-13", "2027-02-14"}, {r["eventDate"] for r in rows[3:]})
        for r in rows[3:]:
            self.assertEqual("Ｋアリーナクラブ会員限定抽選", r["ticketType"])
            self.assertEqual("2026-12-12T12:00", r["applyStart"])
            self.assertEqual("2026-12-17T23:59", r["applyEnd"])
            self.assertEqual("https://members.k-arena-club.com/sitenews_det.php?id=22263", r["url"])
            self.assertEqual("https://members.k-arena-club.com/sitenews_det.php?id=22262", r["applicationWindowSource"])
            self.assertNotIn("resultDate", r)
        self.assertEqual("プレリザーブ", rows[0]["ticketType"])
        self.assertEqual(0, _add_k_arena_club_tour_lottery([{**tour, "eventDate": "2027-02-12"}]))

    def test_sweet_budokan_microsite_adds_only_the_current_round(self):
        show = {"id": "official-budokan", "group": "SWEET STEADY",
                "title": "SWEET STEADY 3rd ANNIVERSARY LIVE 2027", "venue": "日本武道館",
                "eventDate": "2027-03-04", "startTime": "18:30",
                "offers": [{"ticketProvider": "pia", "ticketType": "いち早プレリザーブ",
                            "applyStart": "2026-11-07T12:00", "applyEnd": "2026-11-12T23:59"}]}
        self.assertEqual(0, _add_sweet_budokan_prereserve([{**show, "eventDate": "2027-03-05"}]))
        rows = [show]
        self.assertEqual(1, _add_sweet_budokan_prereserve(rows))
        self.assertEqual(0, _add_sweet_budokan_prereserve(rows))
        current = rows[1]
        self.assertEqual(("プレリザーブ", "2026-12-12T18:00", "2026-12-21T23:59"),
                         (current["ticketType"], current["applyStart"], current["applyEnd"]))
        self.assertEqual("https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=53546", current["url"])
        exact = {**current, "id": "collected-pia", "applicationStatus": "closed"}
        rows.append(exact)
        self.assertEqual(0, _add_sweet_budokan_prereserve(rows))
        self.assertEqual([show, exact], rows)
        self.assertEqual("いち早プレリザーブ", show["offers"][0]["ticketType"])

    def test_sakina_presale_is_exact_and_yields_to_seller_closure(self):
        from apply_known_schedule_corrections import _add_sweet_sakina_prereserve as attach
        anchor = {"id": "fc", "group": "SWEET STEADY",
                  "title": "SWEET STEADY 山内咲奈 BIRTHDAY LIVE 2027",
                  "eventDate": "2027-02-28", "venue": "東京都 SGCホール有明",
                  "ticketType": "FC先行", "applyEnd": "2026-12-09T23:59"}
        self.assertEqual(0, attach([{**anchor, "eventDate": "2027-02-27"}]))
        self.assertEqual(0, attach([{**anchor, "venue": "日本武道館"}]))
        rows = [anchor]
        self.assertEqual(1, attach(rows))
        self.assertEqual(0, attach(rows))
        sale = rows[1]
        self.assertEqual(("2026-12-13T12:00", "2026-12-17T23:59", "2026-12-23T20:00"),
                         (sale["applyStart"], sale["applyEnd"], sale["resultDate"]))
        self.assertEqual("https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=49183", sale["url"])
        native = {**sale, "id": "pia-native", "applicationStatus": "closed"}
        rows.append(native)
        self.assertEqual(0, attach(rows))
        self.assertEqual([anchor, native], rows)

    def test_otoi_mayama_listed_as_external_viewing_not_ticket(self):
        from unittest.mock import patch
        from datetime import datetime
        with patch("apply_known_schedule_corrections.datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 12, 11, 21)
            result, _ = apply_known_corrections([], include_missing_verified=True)
        event = next(row for row in result if row["id"] == "sweet-steady-otoi-mayama-20261217-live")
        self.assertEqual("https://live.nicovideo.jp/watch/lv351931251", event["url"])
        self.assertEqual(("2026-12-17", "20:00", "external", "notice-only"),
                         (event["eventDate"], event["startTime"], event["eventScope"], event["applicationDisplayMode"]))
        self.assertIn("前半は無料、後半は番組のチャンネル会員限定", event["ticketNotice"])
        self.assertNotIn("applyStart", event)
        self.assertNotIn("applyEnd", event)
        result, _ = apply_known_corrections(result)
        self.assertEqual(1, sum(row["id"] == event["id"] for row in result))

    def test_ariake_cd_lottery_stays_notice_only_across_refreshes(self):
        seller = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2631397&rlsCd=001"
        source = "https://kawaiilab.asobisystem.com/news/detail/99383"
        title = "KAWAII LAB. Christmas SESSION 2026 @有明アリーナ"
        rows = [dict(id="combined-seller", eventDate="2026-12-12", group="KAWAII LAB.合同",
                     title=title, venue="東京都 有明アリーナ", url=seller,
                     schedule=[dict(date="2026-12-12", startTime="17:00"),
                               dict(date="2026-12-13", startTime="16:00")])]
        for _ in range(2):
            rows, _report = apply_known_corrections(rows)
            notices = [row for row in rows if row.get("url") == source]
            self.assertEqual(2, len(notices))
            for day, sales, present in (("2026-12-12", "11:00", "17:00"),
                                        ("2026-12-13", "10:30", "16:00")):
                row = next(r for r in notices if r["eventDate"] == day)
                self.assertEqual("notice-only", row["applicationDisplayMode"])
                self.assertEqual(present, row["startTime"])
                self.assertIn(sales, row["ticketNotice"])
                self.assertIn("前売券所持者のみ（当日券不可）", row["ticketNotice"])
                self.assertNotIn("applyEnd", row)
                self.assertNotIn("offers", row)

    def test_christmas_session_lineup_notice_preserves_admission(self):
        from apply_known_schedule_corrections import _attach_christmas_session_lineup_notice

        seller = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2631397&rlsCd=001"
        admission = dict(url=seller, ticketType="一般発売（先着）", applyEnd="2026-12-12T23:59")
        days = ["2026-12-12", "2026-12-13", "2026-12-14"]
        rows = [
            dict(id=f"known-christmas-session-{day.replace('-', '')}-pia-general",
                 eventDate=day, group="KAWAII LAB.合同", url=seller, offers=[admission],
                 title="KAWAII LAB. Christmas SESSION 2026", venue="東京都 有明アリーナ",
                 startTime="16:00" if day.endswith("13") else "17:00")
            for day in days
        ]
        self.assertEqual(2, _attach_christmas_session_lineup_notice(rows))
        self.assertEqual(0, _attach_christmas_session_lineup_notice(rows))
        for row in rows[:3]:
            self.assertEqual([admission], row["offers"])
        self.assertEqual(days[:2], [row["eventDate"] for row in rows[3:]])
        for notice in rows[3:]:
            self.assertEqual("notice-only", notice["applicationDisplayMode"])
            self.assertIn("村川緋杏", notice["ticketNotice"])
            self.assertNotIn("applyStart", notice)
            self.assertNotIn("applyEnd", notice)

    def test_christmas_lineup_survives_repeated_promotion_and_repairs_corrupted_rows(self):
        from apply_known_schedule_corrections import _attach_christmas_session_lineup_notice

        seller = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2631397&rlsCd=001"
        title = "KAWAII LAB. Christmas SESSION 2026 @有明アリーナ"
        # The backfill may merge the two date-specific sale anchors into
        # one shared seller row; the notice still applies to each performance.
        rows = [dict(id="combined-seller", eventDate="2026-12-12",
                     group="KAWAII LAB.合同", title=title, venue="東京都 有明アリーナ",
                     schedule=[dict(date="2026-12-12", startTime="17:00"),
                               dict(date="2026-12-13", startTime="16:00")],
                     url=seller, ticketType="一般発売（先着）")]
        self.assertEqual(2, _attach_christmas_session_lineup_notice(rows))
        original_notices = {row["id"]: dict(row) for row in rows[1:]}
        for repeat in range(3):
            rows, _ = apply_known_corrections(rows)
            notices = {row["id"]: row for row in rows if row["id"] in original_notices}
            self.assertEqual(original_notices, notices)
            if repeat == 1:
                for row in notices.values():
                    row.update(applicationDisplayMode="offers", offers=[{"ticketType": "プレリザーブ3次"}])

    def test_hawaii_and_ponta_organizer_notices(self):
        hawaii = {
            "id": "hawaii", "group": "KAWAII LAB.合同",
            "participants": ["FRUITS ZIPPER", "CUTIE STREET"],
            "title": "ASOBIEXPO HAWAII 2027",
            "eventDate": "2027-03-08",
            "url": "https://fruitszipper.asobisystem.com/live_information/detail/44008",
            "venue": "TOM MOFFATT WAIKIKI SHELL",
        }
        ponta = {
            "id": "ponta", "group": "SWEET STEADY", "title": "『Pontaパス Listen with #2』",
            "eventDate": "2026-12-11", "startTime": "19:00", "venue": "東京都 都内某所",
            "url": "https://sweetsteady.asobisystem.com/live_information/detail/48542",
        }
        unrelated = {**hawaii, "id": "decoy", "eventDate": "2027-03-09"}
        result, report = apply_known_corrections([hawaii, ponta, unrelated])
        by_id = {row["id"]: row for row in result}
        self.assertEqual(1, report["hawaii2027GeneralNoticed"])
        self.assertEqual(1, report["pontaSweetAudioNoticed"])
        self.assertEqual(["FRUITS ZIPPER", "CANDY TUNE", "CUTIE STREET"], by_id["hawaii"]["participants"])
        general, guide, package = by_id["hawaii"]["offers"]
        self.assertEqual("2026-12-12T05:00", general["applyStart"])
        self.assertTrue(general["url"].endswith("/event/0A00657EE24D9E6F"))
        self.assertEqual("2027-03-09T15:30", general["applyEnd"])
        self.assertEqual("https://eventhawaii.com/pages/ticket-2027", guide["url"])
        self.assertEqual("notice-only", guide["applicationDisplayMode"])
        self.assertEqual("notice-only", package["applicationDisplayMode"])
        self.assertIn("JTB", package["ticketType"])
        self.assertIn("PLAN 03", package["ticketNotice"])
        self.assertIn("https://www.oliolihawaii.com/asobiexpo_hawaii_2027tour", package["urls"])
        self.assertNotIn("applyStart", package)
        self.assertNotIn("applyEnd", package)
        self.assertNotIn("applyStart", guide)
        self.assertNotIn("applyEnd", guide)
        self.assertIn("12/12(土)10:00", guide["ticketNotice"])
        self.assertIn("同じTicketmaster", guide["ticketNotice"])
        self.assertEqual("16:30", by_id["hawaii"]["openTime"])
        self.assertEqual("17:30", by_id["hawaii"]["startTime"])
        self.assertIn("ハワイ現地時間（予定）", guide["ticketNotice"])
        audio, = by_id["ponta"]["offers"]
        self.assertEqual("notice-only", audio["applicationDisplayMode"])
        self.assertIn("Unlimited", audio["ticketNotice"])
        self.assertFalse("applyStart" in audio or "applyEnd" in audio)
        self.assertNotIn("offers", by_id["decoy"])
        again, report = apply_known_corrections(result)
        self.assertEqual(0, report["hawaii2027GeneralNoticed"])
        self.assertEqual(0, report["pontaSweetAudioNoticed"])
        self.assertEqual(by_id["hawaii"], next(row for row in again if row["id"] == "hawaii"))

    def test_hawaii_merges_same_sale_aliases_and_keeps_unrelated_offers(self):
        hawaii = {
            "group": "KAWAII LAB.合同", "title": "ASOBIEXPO HAWAII 2027",
            "eventDate": "2027-03-08",
            "url": "https://fruitszipper.asobisystem.com/live_information/detail/44008",
            "offers": [
                {"sourceRowId": "asobiexpo-hawaii-2027-jtb-general", "ticketType": "一般発売"},
                {"ticketType": "一般発売", "url": "https://eventhawaii.com/pages/ticket-2027"},
                {"ticketType": "一般発売", "url": "https://www.ticketmaster.com/event/0A00657EE24D9E6F",
                 "applicationStatus": "sold_out"},
                {"ticketType": "FCツアー", "url": "https://www.jtb.co.jp/entertainment/tour/2027/asobiexpo27/third.php"},
            ],
        }
        from apply_known_schedule_corrections import _attach_hawaii_2027_and_ponta_notices
        self.assertEqual((1, 0), _attach_hawaii_2027_and_ponta_notices([hawaii]))
        self.assertEqual(["FCツアー", "一般発売（Ticketmaster）", "公演・販売の案内", "JTBチケット付きツアー（一般向け）"],
                         [o["ticketType"] for o in hawaii["offers"]])
        self.assertEqual("sold_out", hawaii["offers"][1]["applicationStatus"])
        self.assertEqual((0, 0), _attach_hawaii_2027_and_ponta_notices([hawaii]))

    def test_candy_tokyo_exchange_sales_preserve_resale_and_day_specific_links(self):
        from apply_known_schedule_corrections import _add_candy_tokyo_exchange_sales

        schedule = "https://candytune.asobisystem.com/live_information/detail/"
        pia = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd="
        first = dict(id="first", group="CANDY TUNE", eventDate="2026-12-08", url=schedule + "40742")
        second = dict(first, id="second", eventDate="2026-12-09", url=schedule + "40743")
        resale = dict(first, id="resale", ticketType="リセール", applyStart="2026-12-06T10:00")
        collected = dict(first, id="collector", url=pia + "010", applicationStatus="sold_out")
        rows, count = _add_candy_tokyo_exchange_sales([first, second, resale, collected])
        self.assertEqual(2, count)
        self.assertEqual([first, second, resale], rows[:3])
        for row, day, suffix, end in zip(rows[3:], ("08", "09"), ("010", "011"), ("07", "08")):
            self.assertEqual("2026-12-" + day, row["eventDate"])
            self.assertEqual(pia + suffix, row["url"])
            self.assertEqual("2026-12-07T00:00", row["applyStart"])
            self.assertEqual("2026-12-" + end + "T23:59", row["applyEnd"])
            self.assertEqual("当日引換券（先着）", row["ticketType"])
        self.assertEqual("sold_out", rows[3]["applicationStatus"])
        self.assertEqual((rows, 0), _add_candy_tokyo_exchange_sales(rows))

    def test_more_star_showroom_body_only_time_does_not_create_ticket(self):
        from apply_known_schedule_corrections import _fill_more_star_showroom_time

        anchor = "https://morestar.asobisystem.com/live_information/detail/48349"
        row = dict(group="MORE STAR", eventDate="2026-12-10", eventScope="external",
                   url=anchor, venue="東京都 SHOWROOM配信", applicationStatus="none")
        rows = [row, dict(row, eventDate="2026-12-11"),
                dict(row, url=anchor.replace("48349", "47350")), dict(row, startTime="21:30"),
                dict(row, startTime="21:00", offers=[{"ticketType": "一般発売"}])]
        self.assertEqual(2, _fill_more_star_showroom_time(rows))
        self.assertEqual(("21:00", "SHOWROOM（オンライン配信）"), (row["startTime"], row["venue"]))
        self.assertIn("https://www.showroom-live.com/event/kawaiilab_karaoke", row["urls"])
        self.assertEqual("https://www.showroom-live.com/r/kawaiilab_karaoke", row["url"])
        self.assertEqual(anchor, row["officialScheduleUrl"])
        self.assertEqual("none", row["applicationStatus"])
        self.assertNotIn("offers", row)
        self.assertNotIn("applyStart", row)
        self.assertNotIn("startTime", rows[1])
        self.assertNotIn("startTime", rows[2])
        self.assertEqual("21:30", rows[3]["startTime"])
        self.assertEqual("SHOWROOM（オンライン配信）", rows[3]["venue"])
        self.assertIn("https://www.showroom-live.com/event/kawaiilab_karaoke", rows[3]["urls"])
        self.assertEqual("東京都 SHOWROOM配信", rows[4]["venue"])
        self.assertEqual(0, _fill_more_star_showroom_time(rows))

    def test_more_star_anniversary_social_general_sale_yields_to_exact_seller_round(self):
        from apply_known_schedule_corrections import _more_star_anniversary_general_sale as enrich

        anchor = "https://morestar.asobisystem.com/live_information/detail/47281"
        base = {"id": "schedule", "group": "MORE STAR", "eventDate": "2026-12-14",
                "title": "MORE STAR 1st ANNIVERSARY LIVE「MORE and MORE」", "url": anchor}
        other = dict(base, id="other", eventDate="2026-12-15")
        presale = dict(base, id="pia-presale", ticketType="プレイガイド最速先行", ticketProvider="pia",
                       url="https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=46878",
                       applyStart="2026-11-28T18:00", applyEnd="2026-12-01T23:59")
        self.assertEqual(([other], 0), enrich([other]))
        source_rows = [base, other, presale]
        rows, changes = enrich(source_rows)
        self.assertEqual(1, changes)
        self.assertEqual(source_rows, rows[:-1])
        offer = rows[-1]
        self.assertEqual("一般発売", offer["ticketType"])
        self.assertEqual("2026-12-07T18:00", offer["applyStart"])
        self.assertEqual("2026-12-13T23:59", offer["applyEnd"])
        self.assertEqual(offer["url"], offer["applicationWindowSource"])
        self.assertEqual(offer["url"], offer["deadlineSource"])
        self.assertTrue(offer["url"].endswith("eventCd=2643345&rlsCd=001"))
        self.assertEqual((rows, 0), enrich(rows))
        seller = dict(offer, id="pia-direct-round",
                      url="https://t.pia.jp/pia/ticketInformation.do?eventCd=2643345&rlsCd=001",
                      applicationStatus="sold_out", soldOutObserved=True)
        self.assertEqual((source_rows + [seller], 1), enrich(rows + [seller]))
        incomplete = {**seller, "ticketProvider": None, "applyStart": None,
                      "applicationStatus": "open", "soldOutObserved": False}
        updated, changes = enrich(rows + [incomplete])
        self.assertEqual(1, changes)
        self.assertEqual(4, len(updated))
        self.assertEqual(("pia", "2026-12-07T18:00", "2026-12-13T23:59", "open"),
                         tuple(updated[-1][k] for k in ("ticketProvider", "applyStart", "applyEnd", "applicationStatus")))
        self.assertEqual((updated, 0), enrich(updated))

    def test_murakawa_ppv_retains_past_show_while_archive_sales_are_open(self):
        from apply_known_schedule_corrections import _attach_murakawa_birthday_ppv as enrich
        from performance_entities import build_public_events
        from build_schedule_snapshot import visible_event, current_offer_rows, parse_moment
        rows = []
        self.assertEqual(1, enrich(rows, as_of="2026-12-08T22:00"))
        self.assertEqual(0, enrich(rows, as_of="2026-12-08T22:00"))
        public, _ = build_public_events(rows)
        event, = public
        offer, = event["offers"]
        self.assertEqual("2026-12-03", event["eventDate"])
        self.assertEqual("2026-12-20T20:00", offer["applyEnd"])
        self.assertEqual("2026-12-20T23:59", offer["archiveViewEnd"])
        self.assertEqual("https://www.mellow-fan.com/ppv/murakawabibian2026", offer["url"])
        before = parse_moment("2026-12-20T19:59")
        after = parse_moment("2026-12-20T20:01")
        self.assertTrue(visible_event(event, before.date(), before))
        self.assertEqual(1, len(current_offer_rows(event, before)))
        self.assertFalse(visible_event(event, after.date(), after))
        self.assertEqual([], current_offer_rows(event, after))
        self.assertEqual(0, enrich([], as_of="2026-12-20T20:01"))

    def test_candy_circus_ppv_attaches_to_final_not_previous_day(self):
        from apply_known_schedule_corrections import _attach_candy_circus_final_ppv as enrich
        from performance_entities import build_public_events
        from build_schedule_snapshot import visible_event, current_offer_rows, parse_moment
        concert = dict(group="CANDY TUNE", title="CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
                       venue="東京都 東京ガーデンシアター", eventScope="kawaii-lab",
                       ticketType="当日引換券（先着）", sourceType="pia", applyEnd="2026-12-08T23:59")
        rows = [dict(concert, id="day1", eventDate="2026-12-08", startTime="19:00",
                     url="https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd=010"),
                dict(concert, id="day2", eventDate="2026-12-09", startTime="18:30", openTime="17:00",
                     url="https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd=011")]
        self.assertEqual(1, enrich(rows, as_of="2026-12-09T11:00"))
        self.assertEqual(0, enrich(rows, as_of="2026-12-09T11:00"))
        public, _ = build_public_events(rows)
        first, final = sorted(public, key=lambda r: r["eventDate"])
        self.assertEqual(1, len(first["offers"]))
        self.assertEqual(("2026-12-09", "17:00", "18:30"),
                         tuple(final[k] for k in ("eventDate", "openTime", "startTime")))
        self.assertEqual(2, len(final["offers"]))
        offer, = [o for o in final["offers"] if o["url"].endswith("/CANDY_CIRCUS")]
        self.assertEqual(("2026-12-08T22:00", "2026-12-31T20:00", "2026-12-31T23:59"),
                         tuple(offer[k] for k in ("applyStart", "applyEnd", "archiveViewEnd")))
        before, after = map(parse_moment, ("2026-12-31T19:59", "2026-12-31T20:01"))
        self.assertTrue(visible_event(final, before.date(), before))
        self.assertEqual(1, len(current_offer_rows(final, before)))
        self.assertEqual([], current_offer_rows(final, after))
        self.assertEqual(0, enrich([], as_of="2026-12-31T20:01"))

    def test_christmas_day1_counter_is_a_separate_in_person_notice(self):
        from apply_known_schedule_corrections import _attach_christmas_session_day1_counter as patch
        day1 = {"id": "day1", "group": "KAWAII LAB.合同", "title": "KAWAII LAB. Christmas SESSION 2026 Day1",
                "eventDate": "2026-12-12", "url": "https://t.pia.jp/pia/test",
                "venue": "有明アリーナ", "startTime": "17:00",
                "applicationStatus": "sold_out", "ticketType": "一般発売"}
        day2 = {**day1, "id": "day2", "eventDate": "2026-12-13", "title": day1["title"].replace("Day1", "Day2")}
        self.assertEqual(([day2], 0), patch([day2]))
        out, changed = patch([day1, day2])
        self.assertEqual(1, changed)
        self.assertEqual([day1, day2], out[:2])
        added = out[2]
        self.assertEqual(("2026-12-12", "2026-12-12T15:00", "notice-only"),
                         (added["eventDate"], added["applyStart"], added["applicationDisplayMode"]))
        self.assertNotIn("applyEnd", added)
        self.assertIn("10,500円", added["ticketType"])
        self.assertEqual((out, 0), patch(out))

    def test_christmas_session_ppv_only_appears_on_day2(self):
        from apply_known_schedule_corrections import _attach_christmas_session_day2_ppv as enrich
        from build_schedule_snapshot import visible_event, current_offer_rows, parse_moment

        base = "https://kawaiilab.asobisystem.com/live_information/detail/"
        seller = "https://www.mellow-fan.com/ppv/Christmas_SESSION26"
        pia = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2631397&rlsCd=001"
        rows = [
            dict(id=day, group="KAWAII LAB.合同", title="KAWAII LAB. Christmas SESSION 2026",
                 eventDate=day, startTime=starts, openTime=opened, venue="東京都 有明アリーナ",
                 url=pia, urls=[pia, base + article], sourceType="pia", ticketType="一般発売（先着）",
                 applyStart="2026-12-09T20:00", applyEnd="2026-12-12T23:59")
            for day, starts, opened, article in (
                ("2026-12-12", "17:00", "15:00", "44571"),
                ("2026-12-13", "16:00", "14:00", "44572"),
            )
        ]
        self.assertEqual(1, enrich(rows, as_of="2026-12-11T15:00"))
        self.assertEqual(0, enrich(rows, as_of="2026-12-11T15:00"))
        first, second = sorted(build_public_events(rows)[0], key=lambda e: e["eventDate"])
        self.assertEqual([pia], [o["url"] for o in first["offers"]])
        self.assertEqual({seller, pia}, {o["url"] for o in second["offers"]})
        offer, = [o for o in second["offers"] if o["url"] == seller]
        self.assertEqual(("2026-12-11T14:00", "2026-12-31T20:00", "2026-12-31T23:59"),
                         tuple(offer[k] for k in ("applyStart", "applyEnd", "archiveViewEnd")))
        before, after = map(parse_moment, ("2026-12-31T19:59", "2026-12-31T20:01"))
        self.assertTrue(visible_event(second, before.date(), before))
        self.assertEqual(1, len(current_offer_rows(second, before)))
        self.assertEqual([], current_offer_rows(second, after))
        self.assertEqual(0, enrich([], as_of="2026-12-31T20:01"))

    def test_christmas_session_ppv_survives_venue_row_aging_out(self):
        from apply_known_schedule_corrections import _attach_christmas_session_day2_ppv as enrich
        from build_schedule_snapshot import current_offer_rows, parse_moment, visible_event

        rows = []
        self.assertEqual(1, enrich(rows, as_of="2026-12-18T15:00", allow_missing_anchor=True))
        self.assertEqual(0, enrich(rows, as_of="2026-12-18T15:00", allow_missing_anchor=True))
        event, = build_public_events(rows)[0]
        self.assertEqual("2026-12-13", event["eventDate"])
        offer, = event["offers"]
        self.assertEqual("https://www.mellow-fan.com/ppv/Christmas_SESSION26", offer["url"])
        self.assertEqual("2026-12-31T20:00", offer["applyEnd"])
        self.assertEqual("2026-12-31T23:59", offer["archiveViewEnd"])
        before, after = map(parse_moment, ("2026-12-31T19:59", "2026-12-31T20:01"))
        self.assertTrue(visible_event(event, before.date(), before))
        self.assertEqual([], current_offer_rows(event, after))
        self.assertEqual(0, enrich([], as_of="2026-12-31T20:01", allow_missing_anchor=True))

    def test_more_star_showroom_bundle_is_one_offer_with_separate_archive_cutoff(self):
        from apply_known_schedule_corrections import _attach_more_star_anniversary_ppv as enrich
        from performance_entities import build_public_events
        from build_schedule_snapshot import visible_event, current_offer_rows, parse_moment
        show = dict(group="MORE STAR", title="MORE STAR 1st ANNIVERSARY LIVE「MORE and MORE」",
                    eventDate="2026-12-14", startTime="18:00", openTime="17:00",
                    venue="Zepp Shinjuku (TOKYO)", eventScope="kawaii-lab")
        venue = dict(show, id="pia", sourceType="pia", ticketType="一般発売",
                     applyStart="2026-12-07T18:00", applyEnd="2026-12-13T23:59",
                     url="https://t.pia.jp/pia/ticketInformation.do?eventCd=2643345&rlsCd=001")
        rows = [venue]
        self.assertEqual(1, enrich(rows, as_of="2026-12-09T05:00"))
        self.assertEqual(0, enrich(rows, as_of="2026-12-09T05:00"))
        event, = build_public_events(rows)[0]
        self.assertEqual(("2026-12-14", "17:00", "18:00"), tuple(event[k] for k in ("eventDate", "openTime", "startTime")))
        self.assertEqual(2, len(event["offers"]))
        offer, = [o for o in event["offers"] if o["ticketType"].startswith("SHOWROOM")]
        self.assertTrue(offer["url"].endswith("/E71612"))
        self.assertTrue(any(u.endswith("/U30136") for u in offer["urls"]))
        self.assertIn("12/16 18:00", offer["ticketType"])
        self.assertEqual("2026-12-08T18:00", offer["applyStart"])
        self.assertEqual("2027-01-03T19:59", offer["applyEnd"])
        self.assertEqual("2027-01-03T23:59", offer["archiveViewEnd"])
        before, after = map(parse_moment, ("2027-01-03T19:58", "2027-01-03T20:00"))
        self.assertTrue(visible_event(event, before.date(), before))
        self.assertEqual(1, len(current_offer_rows(event, before)))
        self.assertEqual([], current_offer_rows(event, after))
        self.assertEqual(0, enrich([], as_of="2027-01-03T20:00"))

    def test_shiraishi_ppv_does_not_replace_venue_ticket_or_create_another_performance(self):
        from apply_known_schedule_corrections import _attach_shiraishi_birthday_ppv as enrich
        from performance_entities import build_public_events
        base = dict(group="SWEET STEADY", title="SWEET STEADY 白石まゆみ BIRTHDAY LIVE 2026",
                    eventDate="2026-12-08", startTime="19:00", venue="SGCホール有明",
                    eventScope="kawaii-lab")
        official = dict(base, id="official", url="https://sweetsteady.asobisystem.com/live_information/detail/46635",
                        sourceType="official", primarySource="official")
        venue_sale = dict(base, id="pia", url="https://t.pia.jp/pia/ticketInformation.do?eventCd=2638738&rlsCd=002",
                          ticketType="一般発売", sourceType="pia",
                          applyStart="2026-11-23T10:00", applyEnd="2026-12-07T23:59")
        different_date = dict(official, id="other", eventDate="2026-12-09")
        original = [different_date, venue_sale, official]
        self.assertEqual(1, enrich(original, as_of="2026-12-08T18:00"))
        self.assertNotIn("offers", different_date)
        self.assertEqual(0, enrich(original, as_of="2026-12-08T18:00"))
        # The next refresh can drop the original official row and retain only an
        # auxiliary offer with the performer schedule in officialScheduleUrl.
        auxiliary = dict(base, id="cd", url="https://sweetsteady.asobisystem.com/news/detail/98658",
                         officialScheduleUrl=official["url"], ticketType="CD購入特別抽選会",
                         sourceType="official-ticket", applicationStatus="observed")
        refreshed = [auxiliary, venue_sale]
        self.assertEqual(1, enrich(refreshed, as_of="2026-12-09T16:00"))
        self.assertEqual(0, enrich(refreshed, as_of="2026-12-09T16:00"))
        rendered, _ = build_public_events(refreshed)
        self.assertEqual(1, len(rendered))
        event = rendered[0]
        self.assertEqual(("2026-12-08", "19:00"), (event["eventDate"], event["startTime"]))
        self.assertEqual(3, len(event["offers"]))
        ppv = next(o for o in event["offers"] if o["ticketType"].startswith("PPV"))
        self.assertEqual(("2026-12-07T17:00", "2026-12-27T20:00"),
                         (ppv["applyStart"], ppv["applyEnd"]))
        self.assertEqual("2026-12-27T23:59", ppv["archiveViewEnd"])
        self.assertIn("12/27 23:59", ppv["ticketType"])
        self.assertIn("mellow-fan.com/ppv/shiraishimayumi2026", ppv["url"])
        self.assertTrue(any(o["url"] == venue_sale["url"] for o in event["offers"]))

    def test_shiraishi_archive_survives_when_the_past_venue_row_disappears(self):
        from apply_known_schedule_corrections import _attach_shiraishi_birthday_ppv as enrich
        from performance_entities import build_public_events
        from build_schedule_snapshot import visible_event, current_offer_rows, parse_moment

        rows = []
        self.assertEqual(1, enrich(rows, allow_missing_anchor=True, as_of="2026-12-09T16:00"))
        self.assertEqual(0, enrich(rows, allow_missing_anchor=True, as_of="2026-12-09T16:00"))
        rendered, _ = build_public_events(rows)
        event, = rendered
        self.assertEqual("2026-12-08", event["eventDate"])
        before, after = map(parse_moment, ("2026-12-27T19:59", "2026-12-27T20:01"))
        self.assertTrue(visible_event(event, before.date(), before))
        (offer, state), = current_offer_rows(event, before)
        self.assertEqual("https://www.mellow-fan.com/ppv/shiraishimayumi2026", offer["url"])
        self.assertEqual("2026-12-27T23:59", event["offers"][0]["archiveViewEnd"])
        self.assertFalse(visible_event(event, after.date(), after))
        self.assertEqual([], current_offer_rows(event, after))
        self.assertEqual(0, enrich([], allow_missing_anchor=True, as_of="2026-12-27T20:01"))

    def test_sano_archive_is_one_distinct_offer_until_the_seller_deadline(self):
        from apply_known_schedule_corrections import _attach_sano_birthday_ppv as enrich
        from performance_entities import build_public_events
        from build_schedule_snapshot import current_offer_rows, parse_moment

        venue = dict(id="sano-pia", group="CUTIE STREET", title="CUTIE STREET 佐野愛花 生誕祭 2026",
                     eventScope="kawaii-lab", eventDate="2026-11-26", startTime="19:00",
                     venue="SGCホール有明", sourceType="pia", ticketType="一般発売",
                     url="https://t.pia.jp/pia/ticketInformation.do?eventCd=2636580&rlsCd=001",
                     applyEnd="2026-11-25T23:59")
        rows = [venue]
        self.assertEqual(1, enrich(rows, as_of="2026-12-09T16:00"))
        self.assertEqual(0, enrich(rows, as_of="2026-12-09T16:00"))
        event, = build_public_events(rows)[0]
        self.assertEqual("2026-11-26", event["eventDate"])
        self.assertEqual(2, len(event["offers"]))
        (ppv, state), = current_offer_rows(event, parse_moment("2026-12-13T19:59"))
        self.assertEqual("https://www.mellow-fan.com/ppv/sanoaika2026", ppv["url"])
        self.assertEqual("2026-12-13T23:59", ppv["archiveViewEnd"])
        self.assertEqual([], current_offer_rows(event, parse_moment("2026-12-13T20:01")))
        self.assertEqual(0, enrich([], as_of="2026-12-13T20:01"))

    def test_regular_correction_keeps_birthday_notices_without_new_sale_links(self):
        venue = dict(id="hayase", group="FRUITS ZIPPER", title="FRUITS ZIPPER 早瀬ノエル 生誕祭 2026",
                     eventDate="2026-12-17", venue="SGCホール有明", startTime="19:00",
                     url="https://fruitszipper.asobisystem.com/live_information/detail/46190")
        candy = dict(id="candy", group="CANDY TUNE", title="CANDY TUNE 福山梨乃 生誕祭 2026",
                     eventDate="2026-12-16", venue="東京都 SGCホール有明", startTime="19:00",
                     url="https://candytune.asobisystem.com/live_information/detail/45890")
        result, _ = apply_known_corrections([venue, candy])
        notices = {r["id"]: r for r in result if r.get("applicationDisplayMode") == "notice-only"}
        self.assertIn("13:30〜17:00", notices["fruits-hayase-20261217-venue-cd-lottery"]["ticketNotice"])
        self.assertIn("村川緋杏", notices["candy-fukuyama-birthday-20261216-lineup"]["ticketNotice"])
        self.assertIn("14:30〜17:00", notices["candy-fukuyama-birthday-20261216-venue-cd-lottery"]["ticketNotice"])
        self.assertTrue(all("applyEnd" not in r for r in notices.values()))
        repeated, _ = apply_known_corrections(result)
        self.assertEqual(3, sum(r.get("applicationDisplayMode") == "notice-only" for r in repeated))

    def test_fukuyama_ppv_and_lineup_preserve_the_venue_sale_and_distinct_cutoffs(self):
        from apply_known_schedule_corrections import (
            FUKUYAMA_BIRTHDAY_LINEUP, FUKUYAMA_BIRTHDAY_PPV, FUKUYAMA_BIRTHDAY_SCHEDULE,
            _attach_fukuyama_birthday_lineup_notice as lineup, _attach_fukuyama_birthday_ppv as ppv,
        )
        from build_schedule_snapshot import current_offer_rows, parse_moment

        venue = dict(id="fukuyama-pia", group="CANDY TUNE", title="CANDY TUNE 福山梨乃 生誕祭 2026",
                     eventScope="kawaii-lab", eventDate="2026-12-16", startTime="19:00",
                     venue="東京都 SGCホール有明", sourceType="pia", ticketType="一般発売",
                     url="https://t.pia.jp/pia/ticketInformation.do?eventCd=2637488&rlsCd=002",
                     urls=[FUKUYAMA_BIRTHDAY_SCHEDULE], applyEnd="2026-12-15T23:59")
        self.assertEqual(0, lineup([dict(venue, eventDate="2026-12-20")]))
        rows = [venue]
        for expected in (1, 0):
            self.assertEqual(expected, ppv(rows, as_of="2026-12-15T18:00"))
            self.assertEqual(expected, lineup(rows))
        event, = build_public_events(rows)[0]
        offers = {o["url"]: o for o in event["offers"]}
        self.assertEqual("2026-12-15T23:59", offers[venue["url"]]["applyEnd"])
        video = offers[FUKUYAMA_BIRTHDAY_PPV]
        self.assertEqual(("2026-12-15T17:00", "2027-01-03T20:00", "2027-01-03T23:59"),
                         (video["applyStart"], video["applyEnd"], video["archiveViewEnd"]))
        self.assertEqual("notice-only", offers[FUKUYAMA_BIRTHDAY_LINEUP]["applicationDisplayMode"])
        self.assertIn("村川緋杏", offers[FUKUYAMA_BIRTHDAY_LINEUP]["ticketNotice"])
        self.assertEqual([FUKUYAMA_BIRTHDAY_PPV], [
            item["url"] for item, _ in current_offer_rows(event, parse_moment("2027-01-03T19:59"))
        ])
        self.assertEqual([], current_offer_rows(event, parse_moment("2027-01-03T20:01")))
        self.assertEqual(1, ppv([], as_of="2027-01-03T19:59"))
        self.assertEqual(0, ppv([], as_of="2027-01-03T20:01"))

    def test_fukuyama_cd_lottery_is_anchored_idempotent_and_not_an_application(self):
        from apply_known_schedule_corrections import (
            FUKUYAMA_BIRTHDAY_SCHEDULE, _attach_fukuyama_birthday_cd_notice as notice,
        )
        article = "https://candytune.asobisystem.com/news/detail/99724"
        venue = dict(group="CANDY TUNE", title="CANDY TUNE 福山梨乃 生誕祭 2026",
                     eventDate="2026-12-16", startTime="19:00", venue="東京都 SGCホール有明",
                     eventScope="kawaii-lab", url=FUKUYAMA_BIRTHDAY_SCHEDULE,
                     ticketType="現在受付なし")
        wrong = dict(venue, eventDate="2026-12-17")
        malformed = dict(venue, url=article+"?ref=official", ticketType="一般発売",
                         applyEnd="2026-12-16T17:00")
        self.assertEqual(0, notice([wrong, malformed]))
        rows = [venue, malformed]
        self.assertEqual(1, notice(rows))
        self.assertEqual(0, notice(rows))
        event, = build_public_events(rows)[0]
        offer, = [o for o in event["offers"] if o["url"] == article]
        self.assertEqual("notice-only", offer["applicationDisplayMode"])
        self.assertIn("14:30〜17:00予定（公演券不要）", offer["ticketNotice"])
        self.assertNotIn("applyEnd", offer)
        self.assertEqual("observed", offer["applicationStatus"])

    def test_countdown_japan_keeps_stage_times_distinct_from_festival_and_resale(self):
        from apply_known_schedule_corrections import _attach_countdown_japan_2627_resale as enrich
        from build_schedule_snapshot import build_card
        base = dict(title="COUNTDOWN JAPAN 26/27", eventScope="external")
        sat = dict(base, group="KAWAII LAB.合同", participants=["FRUITS ZIPPER", "CANDY TUNE"],
                   eventDate="2026-12-26", url="https://candytune.asobisystem.com/live_information/detail/46912")
        sun = dict(base, group="CUTIE STREET", eventDate="2026-12-27",
                   url="https://cutiestreet.asobisystem.com/live_information/detail/46324")
        mismatch = dict(sun, eventDate="2026-12-26")
        self.assertEqual(2, enrich([sat, sun, mismatch]))
        self.assertEqual(0, enrich([sat, sun, mismatch]))
        for e in (sat, sun):
            self.assertEqual(("09:30", "12:00", "20:40"), (e["openTime"], e["startTime"], e["endTime"]))
            self.assertEqual("2026-12-07T16:00", e["offers"][0]["applyStart"])
            self.assertEqual("2026-12-14T16:00", e["offers"][0]["applyEnd"])
            self.assertEqual(1, len(e["offers"]))
        offer = sat["offers"][0]
        info = "https://countdownjapan.jp/2627/news/5987/"
        purchase = "https://countdownjapan.jp/2627/ticket/resale/applyticket/"
        self.assertEqual((purchase, [purchase, info], info),
                         (offer["url"], offer["urls"], offer["deadlineSource"]))
        offer.update(url=info, urls=[info], applicationStatus="closed")
        self.assertEqual(1, enrich([sat]))
        self.assertEqual((purchase, [purchase, info], "closed"),
                         (offer["url"], offer["urls"], offer["applicationStatus"]))
        self.assertEqual(0, enrich([sat]))
        self.assertNotIn("イベントホール", sat["venue"])
        self.assertIn("イベントホール", sun["venue"])
        self.assertNotIn("artistAppearances", mismatch)
        card = build_card(sat)
        self.assertIn("開催日時</b>2026/12/26 ／ 開場 09:30 ／ 開演 12:00 ／ 終演 20:40", card)
        self.assertIn("FRUITS ZIPPER 13:15（EARTH STAGE）", card)
        self.assertIn("CANDY TUNE 18:35（GALAXY STAGE）", card)
        self.assertIn("CUTIE STREET 13:10（GALAXY STAGE）", build_card(sun))

    def test_fruits_christmas_keeps_one_two_date_reception_and_official_links(self):
        from apply_known_schedule_corrections import _merge_fruits_christmas_online_schedule_aliases as merge
        base = dict(group="FRUITS ZIPPER", eventCategory="online-benefit")
        product = dict(base, id="retailer", url="https://sukisuki-shop.com/goods/6500000005940",
                       applyEnd="2026-12-06T23:59", eventDate="2026-12-17",
                       schedule=[dict(date=d, startTime="15:00") for d in ("2026-12-17", "2026-12-18")])
        aliases = [dict(base, eventDate=day, sourceType="official-schedule",
                        url=f"https://fruitszipper.asobisystem.com/live_information/detail/{code}")
                   for day, code in (("2026-12-17", "48370"), ("2026-12-18", "48371"))]
        other = dict(aliases[0], url="https://fruitszipper.asobisystem.com/live_information/detail/1")
        rows, count = merge([aliases[0], product, other, aliases[1]])
        self.assertEqual(2, count)
        self.assertEqual(2, len(rows))
        self.assertEqual(other, rows[1])
        self.assertEqual([product["url"], *(a["url"] for a in aliases)], rows[0]["urls"])
        self.assertEqual(product["schedule"], rows[0]["schedule"])
        self.assertEqual(product["applyEnd"], rows[0]["applyEnd"])
        self.assertEqual((rows, 0), merge(rows))
        self.assertEqual((aliases, 0), merge(aliases))
        self.assertEqual(([rows[0]], 0), merge([product]))

    def test_external_december_promoter_facts_use_the_exact_dates(self):
        grand = dict(id="grand", group="CANDY TUNE", eventDate="2026-12-29",
                     url="https://candytune.asobisystem.com/live_information/detail/47738", eventScope="external")
        wrong_day = dict(grand, id="other", eventDate="2026-12-30")
        ticket = dict(id="ssuggoi", group="KAWAII LAB.", eventDate="2026-12-10", startTime="11:30",
                      applyStart="2026-11-09T21:00", applyEnd="2026-12-09T23:59",
                      url="https://kawaiilab.asobisystem.com/live_information/detail/47375", eventScope="external")
        corrected, _ = apply_known_corrections([grand, wrong_day, ticket])
        by_id = {row["id"]: row for row in corrected}
        show = by_id["grand"]
        self.assertEqual(("19:40", "20:30", "external"),
                         (show["openTime"], show["startTime"], show["eventScope"]))
        priority, free_notice = show["offers"]
        self.assertEqual("2026-12-29T10:00", priority["applyStart"])
        self.assertNotIn("applyEnd", priority)
        self.assertIn("入園券別途", priority["ticketType"])
        self.assertEqual("sold_out", priority["applicationStatus"])
        self.assertTrue(priority["soldOutObserved"])
        self.assertIn("フリーエリア", free_notice["ticketNotice"])
        self.assertEqual("notice-only", free_notice["applicationDisplayMode"])
        self.assertNotIn("applyStart", free_notice)
        self.assertIn("https://entry.app.huistenbosch.co.jp/grand-finale-night/numbered-ticket/", priority["urls"])
        self.assertNotIn("applicationStatus", show)
        self.assertNotIn("offers", by_id["other"])
        sale = by_id["ssuggoi"]
        self.assertEqual("12:15", sale["startTime"])
        self.assertEqual("2026-12-09T23:59", sale["applyEnd"])
        self.assertEqual("https://ticketdive.com/event/1210_ssuggoi_8th_lovez", sale["url"])
        twice, _ = apply_known_corrections(corrected)
        self.assertEqual(corrected, twice)

    def test_osaka_benefit_onsite_lottery_is_separate_from_admission(self):
        osaka = {
            "id": "osaka", "group": "CUTIE STREET", "eventDate": "2026-12-06",
            "eventCategory": "large-benefit",
            "url": "https://cutiestreet.asobisystem.com/news/detail/96353",
            "parts": [{"part": "第1部", "start": "10:00"}], "ticketType": "現在受付なし",
            "offers": [{"url": "https://cutiestreet.asobisystem.com/news/detail/98519",
                        "applyStart": "2026-12-06T09:00", "applyEnd": "2026-12-06T18:30"}],
        }
        other_day = {**osaka, "id": "other-day", "eventDate": "2026-12-05", "offers": []}
        corrected, _ = apply_known_corrections([osaka, other_day])
        result = next(row for row in corrected if row["id"] == "osaka")
        self.assertEqual(osaka["parts"], result["parts"])
        self.assertEqual("現在受付なし", result["ticketType"])
        offer, = [item for item in result["offers"] if item["url"].endswith("/98516")]
        self.assertIn("参加券不要", offer["ticketType"])
        self.assertEqual(("2026-12-06T10:00", "2026-12-06T18:30"),
                         (offer["applyStart"], offer["applyEnd"]))
        day_offers = [item for item in result["offers"] if item["url"].endswith("/98519")]
        self.assertEqual(["11:40", "15:20", "16:50"],
                         [item["applyEnd"].split("T")[1] for item in day_offers])
        self.assertTrue(all(item["applyStart"] == "2026-12-06T09:00" for item in day_offers))
        self.assertEqual(["第2部", "第4部", "第5部"],
                         [item["ticketType"].split()[0] for item in day_offers])
        self.assertIn("板倉可奈は欠席", result["ticketBenefits"][0])
        self.assertIn("2129327880832491535", " ".join(result["urls"]))
        self.assertIn("12/6 23:59までにシリアルコード", result["ticketBenefits"][1])
        self.assertIn("第2・4・5部", result["ticketBenefits"][1])
        self.assertIn("2129520539555471726", " ".join(result["urls"]))
        self.assertFalse(any(item.get("applyEnd") == "2026-12-06T23:59" for item in result["offers"]))
        self.assertEqual(["真鍋凪咲", "梅田みゆ・真鍋凪咲", "梅田みゆ・真鍋凪咲"],
                         [item["purchaseMethod"].split("：")[1] for item in day_offers])
        day_offers[0]["purchaseMethod"] = "会場で対象CDを購入。当日販売対象：板倉可奈・真鍋凪咲"
        corrected, _ = apply_known_corrections(corrected)
        new_osaka = next(row for row in corrected if row["id"] == "osaka")
        self.assertNotIn("板倉可奈", next(o for o in new_osaka["offers"]
                                        if o.get("sourceRowId", "").endswith("-ticket-2"))["purchaseMethod"])
        self.assertFalse(next(row for row in corrected if row["id"] == "other-day").get("offers"))
        self.assertEqual(corrected, apply_known_corrections(corrected)[0])

    def test_candy_second_day_counter_notice_uses_own_article_and_keeps_web_rounds(self):
        from apply_known_schedule_corrections import _reconcile_candy_tokyo_counter_notice
        from performance_entities import build_public_events
        rows = [
            dict(id="dec8", group="CANDY TUNE", eventDate="2026-12-08",
                 url="https://candytune.asobisystem.com/news/detail/98831"),
            dict(id="exchange", group="CANDY TUNE", eventScope="kawaii-lab", eventDate="2026-12-09",
                 eventTitle="「CANDY TUNE JAPAN TOUR 2026 - AUTUMN -」東京公演",
                 startTime="18:30", openTime="17:00", venue="東京都 東京ガーデンシアター",
                 url="https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd=011",
                 urls=["https://candytune.asobisystem.com/live_information/detail/40743"],
                 ticketType="当日引換券", applyEnd="2026-12-08T23:59", ticketProvider="pia"),
        ]
        updated, count = _reconcile_candy_tokyo_counter_notice(rows, day="2026-12-09")
        self.assertEqual(1, count)
        self.assertEqual(rows, updated[:-1])
        row = updated[-1]
        self.assertEqual("2026-12-09T13:00", row["applyStart"])
        self.assertEqual("18:30", row["startTime"])
        self.assertEqual("https://candytune.asobisystem.com/news/detail/98960", row["url"])
        self.assertIn("注釈付き指定席", row["ticketType"])
        self.assertEqual("notice-only", row["applicationDisplayMode"])
        self.assertNotIn("applyEnd", row)
        public, _ = build_public_events(updated)
        offer, = [o for e in public if e["eventDate"] == "2026-12-09"
                  for o in e["offers"] if "98960" in str(o.get("url"))]
        self.assertEqual("notice-only", offer["applicationDisplayMode"])
        self.assertEqual((updated, 0), _reconcile_candy_tokyo_counter_notice(updated, day="2026-12-09"))

    def test_more_star_match_counter_sale_does_not_change_artist_time(self):
        performance = {
            "id": "more-star-fctokyo", "group": "MORE STAR", "eventDate": "2026-12-04",
            "url": "https://morestar.asobisystem.com/live_information/detail/47519",
            "eventScope": "external", "startTime": "18:30",
        }
        rows, _ = apply_known_corrections([performance])
        event, = rows
        self.assertEqual("18:15", event["startTime"])
        self.assertEqual("external", event["eventScope"])
        offer, = event["offers"]
        self.assertEqual(("2026-12-04T16:00", "2026-12-04T19:00"),
                         (offer["applyStart"], offer["applyEnd"]))
        self.assertEqual("https://www.fctokyo.co.jp/news/details/344907/", offer["url"])
        self.assertIn("試合の当日券", offer["ticketType"])
        self.assertEqual(rows, apply_known_corrections(rows)[0])

    def test_candy_tokyo_general_sale_uses_official_time_for_each_day(self):
        general_sale = {
            "id": "pia-multiday", "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 -AUTUMN- CANDY CIRCUS",
            "ticketType": "一般発売", "applyStart": "2026-10-24T10:00",
            "applyEnd": "2026-12-03T23:59",
            "eventDate": "2026-12-08", "eventEndDate": "2026-12-09",
            "eventDates": ["2026-12-08", "2026-12-09"],
            "venue": "東京都 東京ガーデンシアター",
            "openTime": "17:30", "startTime": "19:00",
            "schedule": [
                {"date": "2026-12-08", "venue": "東京都 東京ガーデンシアター"},
                {"date": "2026-12-09", "venue": "東京都 東京ガーデンシアター"},
            ],
            "url": "https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd=006",
            "urls": ["https://t.pia.jp/pia/event/event.do?eventBundleCd=b2669827"],
            "eventScope": "kawaii-lab",
        }
        official_day_two = {
            "id": "official-day-two", "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "ticketType": "現在受付なし", "eventDate": "2026-12-09",
            "venue": "東京都 東京ガーデンシアター",
            "openTime": "17:00", "startTime": "18:30",
            "url": "https://candytune.asobisystem.com/live_information/detail/40743",
            "eventScope": "kawaii-lab",
        }

        corrected, report = apply_known_corrections([general_sale, official_day_two])

        sale = next(row for row in corrected if row["id"] == "pia-multiday")
        self.assertEqual("18:30", sale["schedule"][1]["startTime"])
        self.assertEqual("17:00", sale["schedule"][1]["openTime"])
        self.assertEqual(1, report["candyTokyoGeneralSaleScheduleFixed"])
        public, _ = build_public_events(corrected)
        day_two = [row for row in public if row.get("eventDate") == "2026-12-09"]
        self.assertEqual(1, len(day_two))
        self.assertEqual("18:30", day_two[0]["startTime"])
        self.assertTrue(
            {"pia-multiday", "official-day-two"}.issubset(set(day_two[0]["sourceRowIds"]))
        )

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["candyTokyoGeneralSaleScheduleFixed"])

    def test_christmas_goods_keep_performance_and_four_distinct_windows(self):
        from apply_known_schedule_corrections import _upsert_christmas_session_goods as upsert
        from performance_entities import build_public_events
        anchor = dict(id="base", group="KAWAII LAB.合同", eventScope="kawaii-lab",
                      title="Christmas SESSION 2026 @有明アリーナ", venue="東京都 有明アリーナ")
        admission = [dict(anchor, id=f"base-{day}", eventDate=day, startTime=start,
                          url="https://kawaiilab.asobisystem.com/news/detail/95059", ticketType="一般発売",
                          applyStart="2026-11-01T12:00", applyEnd="2026-12-11T23:59")
                     for day, start in [("2026-12-12", "17:00"), ("2026-12-13", "16:00")]]
        corrected, count = upsert(admission)
        self.assertEqual(4, count)
        self.assertEqual(admission, corrected[:2])
        self.assertEqual((corrected, 0), upsert(corrected))
        self.assertEqual(0, upsert([dict(admission[0], group="MORE STAR")])[1])
        public, _ = build_public_events(corrected)
        self.assertEqual(2, len(public))
        for event in public:
            day = event["eventDate"]
            goods = [o for o in event["offers"] if o["ticketType"].startswith("会場物販")]
            self.assertEqual(2, len(goods))
            by_type = {o["ticketType"].startswith("会場物販整理券"): o for o in goods}
            self.assertEqual("2026-12-08T" + ("20:00" if day.endswith("12") else "22:00"),
                             by_type[False]["applyStart"])
            self.assertEqual("2026-12-10T23:59", by_type[False]["applyEnd"])
            self.assertEqual("2026-12-09T" + ("12:00" if day.endswith("12") else "20:00"),
                             by_type[True]["applyStart"])
            self.assertEqual(day + ("T13:30" if day.endswith("12") else "T13:00"),
                             by_type[True]["applyEnd"])
            self.assertTrue(by_type[True]["deadlineVerified"])
            self.assertEqual("https://kawaiilab.asobisystem.com/news/detail/98855",
                             by_type[True]["deadlineSource"])

    def test_candy_tokyo_goods_reservations_keep_each_day_and_no_guessed_end(self):
        anchor = {
            "id": "tour", "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
            "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
            "eventDate": "2026-12-08", "eventEndDate": "2026-12-09",
            "eventDates": ["2026-12-08", "2026-12-09"],
            "venue": "東京都 東京ガーデンシアター",
        }
        corrected, report = apply_known_corrections([anchor])
        rows = [row for row in corrected if row.get("url") == CANDY_TOKYO_GOODS_NEWS]
        self.assertEqual(2, len(rows))
        by_day = {row["eventDate"]: row for row in rows}
        self.assertEqual("2026-12-04T12:00", by_day["2026-12-08"]["applyStart"])
        self.assertEqual("2026-12-04T20:00", by_day["2026-12-09"]["applyStart"])
        self.assertIsNone(by_day["2026-12-08"]["applyEnd"])
        self.assertIsNone(by_day["2026-12-09"]["applyEnd"])
        self.assertIn("13:30〜15:30", by_day["2026-12-08"]["ticketType"])
        self.assertIn("13:00〜15:00", by_day["2026-12-09"]["ticketType"])
        self.assertEqual(2, report["candyTokyoGoodsReservationsUpserted"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["candyTokyoGoodsReservationsUpserted"])

    def test_cutie_generations_two_man_collapses_and_keeps_verified_times(self):
        rows = [
            {
                "id": "news", "group": "CUTIE STREET",
                "title": "2027年3月17日 GENERATIONS TWO MAN LIVE 2027 出演決定",
                "eventDate": "2027-03-17", "venue": "東京都 Zepp Haneda",
                "openTime": "17:30", "startTime": "17:30",
                "ticketType": "FC先行", "applyStart": "2026-11-30T15:00",
                "applyEnd": "2026-12-06T23:00", "url": CUTIE_GENERATIONS_NEWS,
            },
            {
                "id": "schedule", "group": "CUTIE STREET",
                "title": "GENERATIONS TWO MAN LIVE 2027 “OFF WE GO!!” @ Zepp Haneda",
                "eventDate": "2027-03-17", "venue": "東京都 Zepp Haneda",
                "openTime": "17:30", "startTime": "17:30",
                "url": CUTIE_GENERATIONS_SCHEDULE,
            },
        ]
        corrected, report = apply_known_corrections(rows)
        matches = [row for row in corrected if row.get("eventDate") == "2027-03-17"]
        self.assertEqual(1, len(matches))
        event = matches[0]
        self.assertEqual("17:30", event["openTime"])
        self.assertEqual("18:30", event["startTime"])
        self.assertEqual({CUTIE_GENERATIONS_NEWS, CUTIE_GENERATIONS_SCHEDULE, CUTIE_GENERATIONS_PROMOTER}, set(event["urls"]))
        self.assertEqual("2026-11-30T15:00", event["offers"][0]["applyStart"])
        self.assertEqual("2026-12-06T23:00", event["offers"][0]["applyEnd"])
        self.assertEqual(1, report["cutieGenerationsRowsCollapsed"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["cutieGenerationsRowsCollapsed"])

    def test_cutie_generations_tour_bundle_rows_are_offers_not_march_16_events(self):
        base = "https://l-tike.com/order/?gLcode=92313&gPfKey=20261207000002356035%2C20261207000002356034&gScheduleNo="
        def row(n, url):
            return {"id": n, "group": "CUTIE STREET", "title": "GENERATIONS from EXILE TRIBE",
                    "eventDate": "2027-03-16", "venue": "東京都 Zepp Haneda", "url": url}
        shadow1, shadow2 = row("shadow1", base + "1"), row("shadow2", base + "2")
        unrelated = row("outside", base.replace("92313", "99999") + "2")
        correct, _ = apply_known_corrections([shadow1, shadow2, unrelated], include_missing_verified=True)
        self.assertFalse({"shadow1", "shadow2"} & {e["id"] for e in correct})
        self.assertIn(unrelated, correct)
        public, _ = build_public_events(correct)
        e = next(e for e in public if e["id"] == "known-cutie-generations-two-man-20270317")
        self.assertEqual("2027-03-17", e["eventDate"])
        self.assertEqual(5, len(e["offers"]))
        sold, = [o for o in e["offers"] if o["ticketType"] == "ticketbook2次先行（先着）"]
        self.assertEqual(("sold_out", "2026-12-30T15:00", "2027-02-08T23:00"),
                         (sold["applicationStatus"], sold["applyStart"], sold["applyEnd"]))
        self.assertTrue(any("/30416/2611016-002/" in u for u in sold["urls"]))
        self.assertIsNone(sold.get("resultDate"))
        new = {o["ticketType"]: o for o in e["offers"] if o["applyStart"] == "2026-12-16T15:00"}
        self.assertEqual({"ローチケ LEncore先行", "ローチケ プレリク先行", "ticketbook先行（抽選）"}, set(new))
        self.assertTrue(all(o["applyEnd"] == "2026-12-20T23:00" for o in new.values()))
        self.assertTrue(all(o["resultDate"] == "2026-12-25" for o in new.values()))
        self.assertEqual(CUTIE_GENERATIONS_TICKETBOOK, new["ticketbook先行（抽選）"]["url"])
        self.assertEqual(correct, apply_known_corrections(correct, include_missing_verified=True)[0])

    def test_ticketbook_history_keeps_the_draw_and_sold_out_round_separate(self):
        from pathlib import Path
        import archive_ticket_history as history
        import json
        registry = json.loads((Path(__file__).resolve().parents[1] / "data/ticket-source-registry.json").read_text(encoding="utf-8"))
        self.assertIsNone(history.source_key_for_url("https://e-ticketbook.com/another-show/", registry))
        shows, _ = apply_known_corrections([], include_missing_verified=True)
        concert, = [e for e in shows if e.get("id") == "known-cutie-generations-two-man-20270317"]
        result = history.archive_payload({"publicEvents": [concert]}, {"entries": []}, registry, "2026-12-31T18:00:00+09:00")
        sales = [x for x in result["entries"] if x["sourceKey"] == "ticketbook-offwego"]
        self.assertEqual(2, len(sales))
        self.assertTrue(all(x["publishable"] and x["flowEligible"] for x in sales))
        sold, = [x for x in sales if x["applicationStatus"] == "sold_out"]
        self.assertEqual(("2027-03-17", "ticketbook2次先行（先着）", "2027-02-08T23:00"),
                         (sold["eventDate"], sold["ticketType"], sold["applyEnd"]))

    def test_cutie_generations_new_general_presale_is_offer_on_march_17_only(self):
        base = "https://l-tike.com/order/?gLcode=70484&gPfKey=20261207000002356035,20261207000002356034&gScheduleNo=1"
        shadow = {"id": "new-round", "group": "CUTIE STREET", "title": "GENERATIONS from EXILE TRIBE",
                  "eventDate": "2027-03-16", "venue": "・ 03.17 水曜日 東京都 Zepp Haneda(TOKYO)",
                  "url": base, "ticketType": "プレリク", "ticketProvider": "lawson",
                  "sourceType": "lawson", "applicationStatus": "open",
                  "applyStart": "2026-12-30T15:00", "applyEnd": "2027-01-17T23:59",
                  "applicationWindowVerified": True, "deadlineVerified": True}
        unrelated = dict(shadow, id="other", url=base.replace("70484", "99999"))
        rows, _ = apply_known_corrections([shadow, unrelated], include_missing_verified=True)
        self.assertNotIn("new-round", {e["id"] for e in rows})
        self.assertIn(unrelated, rows)
        canonical = next(e for e in rows if e["id"] == "known-cutie-generations-two-man-20270317")
        offers = [o for o in canonical["offers"] if "70484" in o["url"]]
        self.assertEqual(1, len(offers))
        self.assertEqual("2026-12-30T15:00", offers[0]["applyStart"])
        self.assertEqual("2027-01-17T23:59", offers[0]["applyEnd"])
        self.assertEqual("2027-01-20T15:00", offers[0]["resultDate"])
        self.assertEqual("https://l-tike.com/order/?gLcode=70484", offers[0]["resultDateSource"])
        self.assertEqual("15:00頃", offers[0]["resultDeliveryNotice"])
        self.assertIsNone(offers[0].get("paymentEnd"))
        for update, expected in ((dict(applyEnd="2027-01-19T23:59"), None),
                                 (dict(resultDate="2027-01-21T12:00"), "2027-01-21T12:00")):
            other, _ = apply_known_corrections([dict(shadow, **update)], include_missing_verified=True)
            show = next(e for e in other if e["id"] == canonical["id"])
            self.assertEqual(expected, next(o for o in show["offers"] if "70484" in o["url"]).get("resultDate"))
        self.assertEqual("open", offers[0]["applicationStatus"])
        self.assertEqual("2027-03-17", canonical["eventDate"])
        self.assertEqual("18:30", canonical["startTime"])
        self.assertEqual(6, len(canonical["offers"]))
        self.assertEqual(rows, apply_known_corrections(rows, include_missing_verified=True)[0])
        closed = dict(shadow, applicationStatus="sold_out")
        updated, _ = apply_known_corrections(rows + [closed], include_missing_verified=True)
        target = next(e for e in updated if e["id"] == canonical["id"])
        self.assertEqual("sold_out", next(o for o in target["offers"] if "70484" in o["url"])["applicationStatus"])

    def test_cutie_generations_two_man_is_upserted_when_collectors_miss_it(self):
        unrelated = {
            "id": "unrelated", "group": "CUTIE STREET",
            "title": "unrelated event", "eventDate": "2027-03-18",
            "venue": "東京都",
        }

        corrected, report = apply_known_corrections(
            [unrelated], include_missing_verified=True
        )
        matches = [row for row in corrected if row.get("eventDate") == "2027-03-17"]

        self.assertEqual(1, len(matches))
        event = matches[0]
        self.assertEqual("17:30", event["openTime"])
        self.assertEqual("18:30", event["startTime"])
        self.assertEqual({CUTIE_GENERATIONS_NEWS, CUTIE_GENERATIONS_SCHEDULE, CUTIE_GENERATIONS_PROMOTER}, set(event["urls"]))
        self.assertEqual("2026-11-30T15:00", event["offers"][0]["applyStart"])
        self.assertEqual("2026-12-06T23:00", event["offers"][0]["applyEnd"])
        self.assertEqual(1, report["cutieGenerationsRowsCollapsed"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["cutieGenerationsRowsCollapsed"])

    def test_sakurai_solo_is_schedule_only_and_yields_to_official_sale(self):
        rows, report = apply_known_corrections([], include_missing_verified=True)
        solo = next(row for row in rows if "櫻井優衣" in row.get("title", ""))
        self.assertEqual(1, report["sakuraiSecondSoloAdded"])
        self.assertEqual("2027-02-04", solo["eventDate"])
        self.assertEqual("東京都 東京国際フォーラム ホールA", solo["venue"])
        self.assertNotIn("startTime", solo)
        self.assertNotIn("applyStart", solo)
        self.assertEqual("schedule-only", solo["applicationDisplayMode"])
        self.assertEqual(rows, apply_known_corrections(rows, include_missing_verified=True)[0])
        official = {**solo, "id": "later-source", "startTime": "18:00"}
        corrected, _ = apply_known_corrections([*rows, official], include_missing_verified=True)
        self.assertEqual(["later-source"], [r["id"] for r in corrected if r.get("eventDate") == solo["eventDate"]])

    def test_sakurai_solo_has_one_annual_fc_round_and_preserves_distinct_later_round(self):
        from apply_known_schedule_corrections import _enrich_sakurai_solo_time_and_notice as enrich
        solo = dict(id="schedule", group="FRUITS ZIPPER", title="櫻井優衣 2nd ソロコンサート",
                    eventDate="2027-02-04", venue="東京都 東京国際フォーラム",
                    url="https://fruitszipper.asobisystem.com/live_information/detail/48487")
        self.assertEqual(1, enrich([solo]))
        self.assertEqual(0, enrich([solo]))
        self.assertEqual(("東京都 東京国際フォーラム ホールA", "16:30", "18:00"),
                         (solo["venue"], solo["openTime"], solo["startTime"]))
        offer, = solo["offers"]
        self.assertEqual(("2026-12-10T18:00", "2026-12-14T23:59", "offers"),
                         (offer["applyStart"], offer["applyEnd"], offer["applicationDisplayMode"]))
        self.assertEqual("https://fruitszipper.asobisystem.com/news/detail/98611", offer["deadlineSource"])
        self.assertIn("同行者も年会費コース", offer["ticketType"])
        first = dict(solo, id="first", ticketType="FC先行", offers=[],
                     url=offer["deadlineSource"], applyStart=offer["applyStart"], applyEnd=offer["applyEnd"])
        later = dict(solo, id="later", ticketType="全コースFC先行", offers=[],
                    url="https://fruitszipper.asobisystem.com/feature/later",
                    applyStart="2026-12-17T18:00", applyEnd="2026-12-21T23:59")
        enrich([solo, first, later])
        self.assertEqual([], solo["offers"])
        self.assertEqual("2026-12-14T23:59", first["applyEnd"])
        self.assertEqual(offer["url"], first["url"])
        self.assertEqual("2026-12-21T23:59", later["applyEnd"])
        self.assertEqual(0, enrich([solo, first, later]))

    def test_irc_2027_has_own_performance_distinct_from_evening_agestock(self):
        from apply_known_schedule_corrections import _upsert_irc_2027_spring as fix
        day = "2027-03-07"
        shadow = dict(id="cutie-calendar", group="CUTIE STREET", eventDate=day,
                      url="https://cutiestreet.asobisystem.com/live_information/detail/48719",
                      title="IDOL RUNWAY COLLECTION 2027", openTime="12:00", startTime="11:00")
        age = dict(id="agestock", group="CANDY TUNE", eventDate=day, title="AGESTOCK2027", startTime="18:00")
        rows, changed = fix([age, shadow], include_missing=False)
        self.assertEqual(1, changed)
        self.assertEqual(age, rows[0])
        irc = rows[1]
        self.assertEqual(("11:00", "12:00", "external"), (irc["openTime"], irc["startTime"], irc["eventScope"]))
        self.assertEqual(["FRUITS ZIPPER", "CUTIE STREET"], irc["participants"])
        rounds = irc["offers"]
        self.assertEqual(8, len(rounds))
        self.assertEqual("2026-12-31T23:59", rounds[0]["applyEnd"])
        self.assertEqual("2026-12-31T23:59:59", rounds[0]["applyEndExact"])
        self.assertEqual("https://idolrunwaycollection.jp/assets/data/tickets.json", rounds[0]["deadlineSource"])
        self.assertNotIn("applyEndExact", rounds[3])
        self.assertEqual(7, sum("applyEndExact" in item for item in rounds))
        self.assertIn("yoake-space.jp/ja/presale-tickets-irc2027ss", rounds[0]["url"])
        self.assertNotIn("applyEnd", rounds[3])
        self.assertIn("入金済み", rounds[4]["ticketType"])
        self.assertEqual((rows, 0), fix(rows, include_missing=True))
        seller = dict(shadow, id="pia", applyStart=rounds[2]["applyStart"],
                      url="https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=1")
        newer, _ = fix([*rows, seller], include_missing=True)
        self.assertEqual(2, len(newer))
        self.assertEqual(seller["url"], newer[-1]["offers"][2]["url"])
        self.assertEqual((newer, 0), fix(newer, include_missing=True))

    def test_irc_both_artist_schedules_survive_canonical_merge(self):
        from apply_known_schedule_corrections import _upsert_irc_2027_spring
        from reconcile_official_schedule_index import reconcile
        day = "2027-03-07"
        fruit = "https://fruitszipper.asobisystem.com/live_information/detail/48876"
        cutie = "https://cutiestreet.asobisystem.com/live_information/detail/48719"
        sources = [("FRUITS ZIPPER", fruit), ("CUTIE STREET", cutie)]
        rows = [dict(id=group, group=group, url=url, eventDate=day,
                     title="第5回 IDOL RUNWAY COLLECTION 2027 SPRING/SUMMER Supported by TGC")
                for group, url in sources]
        index = {"entries": [dict(date=day, group=group, url=url, representedBy=group,
                                  eventScope="external") for group, url in sources]}
        merged, _ = _upsert_irc_2027_spring(rows, include_missing=False)
        irc, = merged
        self.assertEqual(1, irc["urls"].count(fruit))
        self.assertEqual(1, irc["urls"].count(cutie))
        self.assertEqual(8, len(irc["offers"]))
        report = reconcile({"events": merged}, index, finalize=False)
        self.assertEqual(0, report["unresolvedCount"])
        self.assertEqual({irc["id"]}, {e["representedBy"] for e in index["entries"]})
        self.assertEqual((merged, 0), _upsert_irc_2027_spring(merged, include_missing=False))
        # A shared venue and a stale secondary URL must not swallow AGESTOCK.
        evening = dict(id="age", eventDate=day, title="AGESTOCK2027", startTime="18:00",
                       url="https://2027.agestock.jp/", urls=[fruit])
        alias = dict(rows[0], title="IRC 2027 S/S")
        combined, _ = _upsert_irc_2027_spring([evening, alias], include_missing=False)
        self.assertEqual([evening, irc], combined)

    def test_repairs_published_agestock_irc_crosslink(self):
        day = "2027-03-07"
        age_url = "https://candytune.asobisystem.com/live_information/detail/48449"
        irc_url = "https://cutiestreet.asobisystem.com/live_information/detail/48719"
        wrong = dict(id="age", group="KAWAII LAB.合同", eventDate=day, title="AGESTOCK2027 supported by TGC CAMPUS",
                     participants=["CANDY TUNE", "CUTIE STREET"], url=age_url, urls=[age_url, irc_url],
                     officialScheduleUrl=irc_url)
        rows, _ = apply_known_corrections([wrong], include_missing_verified=True)
        age, irc = [r for r in rows if r.get("eventDate") == day]
        self.assertEqual(("KAWAII LAB.合同", "18:00", age_url), (age["group"], age["startTime"], age["officialScheduleUrl"]))
        self.assertEqual(["CANDY TUNE", "SWEET STEADY", "MORE STAR"], age["participants"])
        self.assertNotIn(irc_url, age["urls"])
        self.assertEqual(2, len(age["offers"]))
        self.assertIn(irc_url, irc["urls"])

    def test_candy_host_admission_preserves_days_and_nonoverlapping_windows(self):
        from apply_known_schedule_corrections import _reconcile_candy_external_admission as fix
        candy = "https://candytune.asobisystem.com/live_information/detail/48756"
        old = {"id": "artist-day2", "group": "CANDY TUNE", "eventDate": "2027-01-16", "url": candy}
        other = dict(old, id="different-day", eventDate="2027-01-17")
        rows, changed = fix([old, other])
        self.assertEqual(changed, 2)
        self.assertEqual(len(rows), 3)
        self.assertIn(other, rows)
        nhk = next(r for r in rows if r["eventDate"] == "2027-01-24")
        ball = next(r for r in rows if r["eventDate"] == "2027-01-16")
        self.assertEqual((nhk["openTime"], nhk["startTime"]), ("11:00", "11:50"))
        self.assertEqual((ball["openTime"], ball["startTime"]), ("12:30", "14:00"))
        self.assertEqual(ball["url"], "https://www.bleague.jp/news_detail/id=668958")
        self.assertEqual(ball["url"], ball["eventScopeSourceUrl"])
        self.assertEqual(ball["url"], ball["festivalTimetableUrl"])
        self.assertEqual(ball["artistAppearances"], [{
            "group": "CANDY TUNE", "time": "ハーフタイム",
            "stage": "U18オールスター戦・試合開始17:10予定",
        }])
        self.assertNotIn("artistAppearances", nhk)
        self.assertNotIn("artistAppearances", other)
        self.assertIn(ball["url"], ball["performanceFactSources"])
        from reconcile_official_schedule_index import reconcile
        index = {"entries": [{"group": "CANDY TUNE", "date": "2027-01-16",
                              "url": candy, "representedBy": "0bdecace01391a7b",
                              "eventScope": "external"}]}
        candidate = {"events": rows}
        reconcile(candidate, index, source_data={"events": [dict(old, id="0bdecace01391a7b",
                                                                 eventScope="external")]})
        self.assertEqual([r for r in candidate["events"] if r["eventDate"] == "2027-01-16"], [ball])
        self.assertEqual(index["entries"][0]["representedBy"], ball["id"])
        self.assertEqual(nhk["offers"][0]["applyEnd"], "2026-12-15T23:59")
        self.assertNotIn("applyStart", nhk["offers"][0])
        self.assertTrue(nhk["offers"][0]["url"].endswith("id=4759"))
        self.assertEqual(ball["offers"][0]["applyStart"], "2026-12-02T19:15")
        self.assertNotIn("applyEnd", ball["offers"][0])
        self.assertEqual(fix(rows), (rows, 0))

    def test_nhk_takasaki_audience_history_and_result_delivery(self):
        from apply_known_schedule_corrections import _reconcile_candy_external_admission as fix
        import archive_ticket_history as history
        from pathlib import Path
        registry = history.load_json(Path(history.__file__).resolve().parents[1] / history.REGISTRY_PATH)
        # NHK 4756 is the show, 4759 is the audience form. The Jan 23
        # preliminary round and the Feb 28 broadcast are not the recording.
        url = "https://www.event.nhk.or.jp/e-portal/detail.html?id=4759"
        self.assertIsNone(history.source_key_for_url(url.replace("4759", "4756"), registry))
        self.assertIsNone(history.source_key_for_url(url + "0", registry))
        rows, _ = fix([])
        show, = [r for r in rows if r["eventDate"] == "2027-01-24"]
        self.assertEqual("https://www.event.nhk.or.jp/e-portal/detail.html?id=4756", show["url"])
        public, _ = build_public_events([show])
        self.assertEqual(1, len(public))
        now = "2027-01-02T15:00:00+09:00"
        live = {"events": [show], "publicEvents": public}
        archive = history.archive_payload(live, {"entries": []}, registry, now)
        entry, = archive["entries"]
        self.assertEqual((url, "end-only", "2026-12-15T23:59"),
                         (entry["sourceUrl"], entry["windowCompleteness"], entry["applyEnd"]))
        self.assertTrue(entry["publishable"] and entry["flowEligible"])
        self.assertFalse(entry["applyStart"] or entry["resultDate"] or entry["paymentEnd"])
        admission, = [o for o in public[0]["offers"] if o.get("applyEnd")]
        info, = [o for o in public[0]["offers"] if o.get("applicationDisplayMode") == "notice-only"]
        self.assertEqual(url, info["url"])
        self.assertEqual(admission["resultDeliveryNotice"], info["ticketNotice"])
        self.assertIn("1/6頃", info["ticketNotice"])
        self.assertIn("1/7 15:00以降", info["ticketNotice"])
        self.assertFalse(any(info.get(k) for k in ("applyStart", "applyEnd", "resultDate", "paymentEnd")))
        self.assertEqual((rows, 0), fix(rows))
        self.assertEqual(1, len(history.archive_payload(live, archive, registry, now)["entries"]))

    def test_organizer_windows_survive_after_live_application_buttons_expire(self):
        from apply_known_schedule_corrections import (
            _attach_cutie_korea_meet_greet, _kawacolle_shizuoka_offers, _upsert_central27_sweet_day_one,
        )
        import archive_ticket_history as history
        from pathlib import Path
        registry = history.load_json(Path(history.__file__).resolve().parents[1] / history.REGISTRY_PATH)
        meet = dict(group="CUTIE STREET", title="『MEET & GREET in Korea』", eventDate="2027-01-17",
                    url="https://cutiestreet.asobisystem.com/live_information/detail/49103")
        _attach_cutie_korea_meet_greet([meet])
        shizuoka = dict(group="KAWAII LAB.合同", eventDate="2027-01-10", title="KAWAII LAB. COLLECTION SHIZUOKA 2027",
                        offers=_kawacolle_shizuoka_offers())
        central, _ = _upsert_central27_sweet_day_one([], include_missing=True)
        live = {"publicEvents": [meet, shizuoka, *central]}
        now = "2027-01-12T08:00:00+09:00"
        result = history.archive_payload(live, {}, registry, now)
        repeated = history.archive_payload(live, result, registry, now)
        for key, day, deadline, count in (
            ("kawacolle-2027-general", "2027-01-10", "2027-01-09T23:59", 1),
            ("cutie-korea-20270117", "2027-01-17", "2027-01-09T23:59", 2),
            ("central-2027-nuro", "2027-04-03", "2027-01-11T23:59", 1),
        ):
            rows = [r for r in repeated["entries"] if r["sourceKey"] == key]
            self.assertEqual(count, len(rows), key)
            self.assertEqual(count, len({r["ticketType"] for r in rows}))
            for row in rows:
                self.assertTrue(row["publishable"] and row["flowEligible"])
                self.assertEqual((day, deadline), (row["eventDate"], row["applyEnd"]))
                self.assertIsNone(history.source_key_for_url(row["sourceUrl"] + "0", registry))

    def test_bleague_day2_sale_and_resale_share_a_page_not_a_status(self):
        from apply_known_schedule_corrections import _reconcile_candy_external_admission as fix
        from datetime import datetime, timedelta
        from pathlib import Path
        import archive_ticket_history as history
        import json
        url = "https://ticket.bleague.jp/clubs/bl/events/zimKhgBF9leQiBNBn6As"
        terms = "https://www.bleague.jp/all-stargame2027/ticket/"
        rows, _ = fix([])
        ball, = [r for r in rows if r["eventDate"] == "2027-01-16"]
        general, resale = ball["offers"]
        self.assertEqual("2026-12-02T19:15", general["applyStart"])
        self.assertEqual(timedelta(minutes=45), datetime.fromisoformat(resale["applyStart"])
                         - datetime.fromisoformat(general["applyStart"]))
        self.assertIn("出品時のみ", resale["ticketType"])
        for offer in ball["offers"]:
            self.assertEqual((url, terms, "start-only"),
                             (offer["url"], offer["applicationWindowSource"], offer["windowCompleteness"]))
            self.assertNotIn("applyEnd", offer)
        self.assertNotEqual(general["sourceRowId"], resale["sourceRowId"])
        general["applicationStatus"] = "sold_out"
        ball["offers"].append(dict(general, sourceRowId="future", applyStart="2027-01-04T10:00"))
        updated, _ = fix(rows)
        again, = [r for r in updated if r["eventDate"] == "2027-01-16"]
        self.assertEqual("sold_out", again["offers"][0]["applicationStatus"])
        self.assertNotIn("applicationStatus", again["offers"][1])
        self.assertEqual("future", again["offers"][2]["sourceRowId"])
        self.assertEqual((updated, 0), fix(updated))
        registry = json.loads((Path(__file__).resolve().parents[1] / "data/ticket-source-registry.json").read_text(encoding="utf-8"))
        self.assertIsNone(history.source_key_for_url(url + "x", registry))
        events, _ = fix([])
        result = history.archive_payload({"publicEvents": events}, {"entries": []}, registry,
                                         "2026-12-31T19:00:00+09:00")
        sales = [x for x in result["entries"] if x["sourceKey"] == "bleague-allstar-2027-day2"]
        self.assertEqual(3, len(sales))
        self.assertTrue(all(x["publishable"] and x["sourceUrl"] == url for x in sales))
        # https://www.bleague.jp/all-stargame2027/ticket/ lists Dec 1 for
        # the club and Dec 2 for general admission. Dec 10 was DAY3 only.
        self.assertEqual([s["applyStart"] for s in sales], [
            "2026-12-01T19:15", "2026-12-02T19:15", "2026-12-02T20:00"])
        self.assertIn("ドルフィンズFC", sales[0]["ticketType"])
        self.assertEqual(sales[0]["applicationStatus"], "presale_held")
        self.assertIsNone(sales[0]["applyEnd"])
        show, = [r for r in events if r["eventDate"] == "2027-01-16"]
        self.assertEqual(len(show["offers"]), 2)
        checked = "2027-01-01T15:59:00+09:00"
        prior = history.nagoya_day2_history(show, checked)
        self.assertEqual(history.nagoya_day2_history(prior, checked), prior)
        for change in ({"group": "CUTIE STREET"}, {"eventDate": "2027-01-17"}, {"startTime": "16:00"},
                       {"offers": [dict(show["offers"][0], url=url + "x")]}):
            other = dict(show, **change)
            self.assertIs(history.nagoya_day2_history(other, checked), other)

    def test_central27_only_sweet_day_one_and_keeps_distinct_passes(self):
        from apply_known_schedule_corrections import _upsert_central27_sweet_day_one as fix

        self.assertEqual(fix([], include_missing=False), ([], 0))
        rows, count = fix([], include_missing=True)
        self.assertEqual(count, 1)
        row, = rows
        self.assertEqual(row["eventDates"], ["2027-04-03"])
        self.assertEqual(row["eventScope"], "external")
        self.assertIn("出演ステージ未発表", row["venue"])
        self.assertEqual(row["group"], "SWEET STEADY")
        self.assertEqual(len(row["offers"]), 3)
        self.assertEqual({o["applyEnd"] for o in row["offers"]}, {"2027-01-11T23:59"})
        self.assertEqual({o["applyStart"] for o in row["offers"]}, {"2026-12-15T10:00"})
        self.assertTrue(row["offers"][0]["url"].split("?")[0].endswith("P021001"))
        self.assertTrue(row["offers"][1]["url"].split("?")[0].endswith("P021003"))
        self.assertIn("c27n1208", row["offers"][2]["url"])
        self.assertEqual(fix(rows, include_missing=True), (rows, 0))
        unrelated = dict(row, id="other-show", group="CANDY TUNE", offers=[])
        day_two = dict(row, id="day-two", eventDate="2027-04-04", eventDates=["2027-04-04"])
        later = dict(row["offers"][0], sourceRowId="later", url="https://eplus.jp/other-round", urls=[])
        row["offers"][0]["applicationStatus"] = "sold_out"
        row["offers"].append(later)
        result, _ = fix([row, unrelated, day_two], include_missing=True)
        self.assertIn(unrelated, result)
        self.assertIn(day_two, result)
        self.assertIn(later, result[-1]["offers"])
        self.assertEqual(result[-1]["offers"][0]["applicationStatus"], "sold_out")

    def test_okinawa_piafest_maps_day_one_only_and_keeps_another_round(self):
        from apply_known_schedule_corrections import _upsert_piafes_okinawa_day_one as fix
        shadow = dict(group="FRUITS ZIPPER", eventDate="2027-04-17",
                      title="ぴあふぇす ｉｎ ＯＫＩＮＡＷＡ ２０２７", id="shadow")
        other_day = dict(shadow, id="day-two", eventDate="2027-04-18", group="other")
        other_round = dict(shadow, id="next-round", applyStart="2026-12-26T12:00", url="https://example.com")
        rows, changed = fix([shadow, other_day, other_round], include_missing=False)
        self.assertEqual(1, changed)
        self.assertEqual([other_day, other_round], rows[:2])
        joint = rows[-1]
        self.assertEqual(["FRUITS ZIPPER", "CUTIE STREET"], joint["participants"])
        self.assertEqual(["2027-04-17"], joint["eventDates"])
        self.assertEqual("external", joint["eventScope"])
        from reconcile_official_schedule_index import event_matches_entry
        for group, url in (
            ("FRUITS ZIPPER", "https://fruitszipper.asobisystem.com/live_information/detail/48551"),
            ("CUTIE STREET", "https://cutiestreet.asobisystem.com/live_information/detail/48559"),
        ):
            entry = dict(group=group, date="2027-04-17", url=url)
            self.assertTrue(event_matches_entry(joint, entry))
            self.assertFalse(event_matches_entry(joint, {**entry, "date": "2027-04-18"}))
        self.assertNotIn("applyEnd", joint)
        offer, second = joint["offers"]
        self.assertEqual(("2026-12-10T18:00", "2026-12-21T23:59", "2026-12-23T18:00"),
                         (offer["applyStart"], offer["applyEnd"], offer["resultDate"]))
        self.assertTrue(second["url"].endswith("lotRlsCd=18620"))
        self.assertEqual(("2026-12-25T18:00", "2027-01-18T23:59", "2027-01-20T18:00"),
                         (second["applyStart"], second["applyEnd"], second["resultDate"]))
        self.assertEqual((rows, 0), fix(rows, include_missing=True))
        second["applicationStatus"] = "ended"
        next_offer = dict(url="https://example.com", applyStart="2026-12-26T12:00")
        joint["offers"].append(next_offer)
        self.assertEqual((rows, 0), fix(rows, include_missing=True))

    def test_sweet_tokyo_cd_lottery_is_an_onsite_notice_not_a_merch_sale(self):
        from apply_known_schedule_corrections import _add_sweet_tokyo_cd_lottery as enrich
        tokyo = dict(id="tokyo", group="SWEET STEADY", eventDate="2026-12-18",
                     url="https://sweetsteady.asobisystem.com/live_information/detail/43909")
        unrelated = dict(tokyo, id="other", eventDate="2026-12-06")
        self.assertEqual(([unrelated], 0), enrich([unrelated]))
        rows, changes = enrich([tokyo, unrelated])
        self.assertEqual(1, changes)
        self.assertEqual((rows, 0), enrich(rows))
        notice = rows[-1]
        self.assertEqual("notice-only", notice["applicationDisplayMode"])
        self.assertNotIn("applyStart", notice)
        self.assertNotIn("applyEnd", notice)
        self.assertIn("前売券", notice["ticketNotice"])
        self.assertIn("13:30〜16:30", notice["ticketNotice"])
        self.assertTrue(notice["url"].endswith("/99145"))
        later = dict(notice, id="new-tokyo", url="https://sweetsteady.asobisystem.com/news/detail/example")
        self.assertEqual([tokyo, unrelated, later], enrich([*rows, later])[0])

    def test_more_star_anniversary_cd_lottery_separate_from_admission_and_ppv(self):
        from apply_known_schedule_corrections import _add_more_star_anniversary_cd_lottery as enrich
        schedule = "https://morestar.asobisystem.com/live_information/detail/47281"
        article = "https://morestar.asobisystem.com/news/detail/99477"
        base = dict(id="more", group="MORE STAR", eventDate="2026-12-14",
                    title="MORE STAR 1st ANNIVERSARY LIVE「MORE and MORE」", url=schedule)
        admission = dict(base, id="admission", ticketType="一般発売", url="https://t.pia.jp/example",
                         applyEnd="2026-12-13T23:59")
        stream = dict(base, id="ppv", ticketType="SHOWROOM配信券", url="https://www.showroom-live.com/example")
        other = dict(base, id="other", eventDate="2026-12-15")
        wrong_title = dict(base, title="MORE STAR another performance")
        stale = dict(base, id="stale", url=article, ticketType="抽選受付", applyEnd="2026-12-14T18:00")
        self.assertEqual(([other, wrong_title], 0), enrich([other, wrong_title]))
        rows, n = enrich([base, admission, stream, other, stale])
        self.assertEqual(1, n)
        self.assertEqual([base, admission, stream, other], rows[:-1])
        notice = rows[-1]
        self.assertEqual(article, notice["url"])
        self.assertEqual("notice-only", notice["applicationDisplayMode"])
        self.assertNotIn("applyStart", notice)
        self.assertNotIn("applyEnd", notice)
        self.assertIn("14:30販売開始予定", notice["ticketNotice"])
        self.assertIn("先行販売は公演券不要", notice["ticketNotice"])
        self.assertIn("終演後30分以内", notice["ticketNotice"])
        self.assertIn("サマーゴー！！ / WITH KAWAII論", notice["ticketNotice"])
        self.assertIn("『5EVER KAWAII♡』は対象外", notice["ticketNotice"])
        self.assertIn("https://x.com/MORE_STAR_/status/2132381573987352899", notice["urls"])
        self.assertEqual((rows, 0), enrich(rows))

    def test_more_star_anniversary_counter_is_anchored_and_separate(self):
        from apply_known_schedule_corrections import _reconcile_more_star_anniversary_counter_notice as reconcile
        def fix(events):
            return reconcile(events, as_of="2026-12-14T17:45:00")
        schedule = "https://morestar.asobisystem.com/live_information/detail/47281"
        article = "https://morestar.asobisystem.com/news/detail/99495"
        day, title = "2026-12-14", "MORE STAR 1st ANNIVERSARY LIVE「MORE and MORE」"
        show = dict(id="show", group="MORE STAR", eventDate=day, title=title, url=schedule)
        ungrouped = dict(show, id="raw", url=article, title="12月14日(月) " + title + " 当日券販売のお知らせ")
        cd = dict(show, id="cd", url="https://morestar.asobisystem.com/news/detail/99477")
        ppv = dict(show, id="ppv", url="https://www.showroom-live.com/premium_live/morestar_1stanniversary/E71612")
        other = dict(show, id="other", eventDate="2026-12-15")
        self.assertEqual(([other, ungrouped], 0), fix([other, ungrouped]))
        rows, count = fix([show, cd, ppv, other, ungrouped])
        self.assertEqual(1, count)
        self.assertEqual([show, cd, ppv, other], rows[:-1])
        row = rows[-1]
        self.assertEqual((title, schedule, article), (row["eventTitle"], row["officialScheduleUrl"], row["url"]))
        self.assertEqual(("notice-only", day + "T17:30"), (row["applicationDisplayMode"], row["applyStart"]))
        self.assertNotIn("applyEnd", row)
        self.assertIn("現金のみ", row["ticketType"])
        self.assertIn("終演後の特典会に参加できません", row["ticketNotice"])
        self.assertEqual((rows, 0), fix(rows))
        closed = [show, dict(row, applicationStatus="sold_out")]
        self.assertEqual((closed, 0), fix(closed))
        finished = "2026-12-14T20:19:49"
        finalized, n = reconcile([*rows[:-1], ungrouped], as_of=finished)
        self.assertEqual(1, n)
        self.assertEqual(rows[:-1], finalized[:-1])
        ended = finalized[-1]
        self.assertEqual("ended", ended["applicationStatus"])
        self.assertIn("公演チケットの完売", ended["ticketNotice"])
        self.assertIn("2132435382574969185", ended["applicationCloseSource"])
        self.assertNotIn("applyEnd", ended)
        self.assertEqual((finalized, 0), reconcile(finalized, as_of=finished))

    def test_candy_december_lineup_notice_preserves_admission_and_verified_scope(self):
        from apply_known_schedule_corrections import _attach_candy_december_lineup_notice as attach
        product = "https://sukisuki-shop.com/goods/6500000005942"
        joint = "https://candytune.asobisystem.com/live_information/detail/46912"
        online = dict(group="CANDY TUNE", eventDate="2026-12-19", url=product,
                      applyStart="2026-12-12T14:00", applyEnd="2026-12-13T23:59")
        existing = dict(url="https://example.com/admit", applyEnd="2026-12-22T16:00")
        cdj = dict(group="KAWAII LAB.合同", participants=["CANDY TUNE","FRUITS ZIPPER"],
                   eventDate="2026-12-26", urls=[joint], offers=[existing])
        other_day = dict(cdj, eventDate="2026-12-27", offers=[])
        other_group = dict(cdj, group="FRUITS ZIPPER", participants=["FRUITS ZIPPER"], offers=[])
        rows = [online, cdj, other_day, other_group]
        self.assertEqual(2, attach(rows))
        self.assertIn("除く6名", rows[4]["ticketNotice"])
        self.assertEqual("notice-only", rows[4]["applicationDisplayMode"])
        notice = cdj["offers"][1]
        self.assertIn("当面", notice["ticketNotice"])
        self.assertEqual("notice-only", notice["applicationDisplayMode"])
        self.assertNotIn("applyEnd", notice)
        self.assertEqual(existing, cdj["offers"][0])
        self.assertEqual("2026-12-13T23:59", online["applyEnd"])
        self.assertEqual([], other_day["offers"])
        self.assertEqual([], other_group["offers"])
        self.assertEqual(0, attach(rows))

    def test_fruits_first_stream_delay_only_changes_december_17(self):
        from apply_known_schedule_corrections import _attach_fruits_christmas_day1_stream_change as fix
        first, second = "2026-12-17", "2026-12-18"
        site = "https://fruitszipper.asobisystem.com/live_information/detail/"
        sku = "https://sukisuki-shop.com/goods/6500000005941"
        today = dict(group="FRUITS ZIPPER", eventDate=first, eventCategory="online-benefit",
                     url=sku, urls=[sku, site+"48370"], applyEnd=first+"T17:00",
                     startTime="15:00", schedule=[dict(date=first,startTime="15:00")])
        legacy = dict(today, url=sku.replace("5941","5940"), applyEnd="2026-12-07T23:59",
                      schedule=[*today["schedule"], dict(date=second,startTime="12:00")])
        tomorrow = dict(today, eventDate=second, startTime="12:00",
                        schedule=[dict(date=second,startTime="12:00")], applyEnd=second+"T16:00")
        rows, changed = fix([today, legacy, tomorrow])
        self.assertEqual(3, changed)
        self.assertEqual(["16:00","16:00","12:00"], [r["startTime"] for r in rows[:3]])
        self.assertEqual(["16:00","12:00"], [r["startTime"] for r in rows[1]["schedule"]])
        self.assertEqual([today["applyEnd"], legacy["applyEnd"], tomorrow["applyEnd"]],
                         [r["applyEnd"] for r in rows[:3]])
        self.assertEqual(tomorrow, rows[2])
        self.assertEqual("notice-only", rows[3]["applicationDisplayMode"])
        self.assertIn("2133441895464632379", rows[3]["url"])
        self.assertEqual((rows,0), fix(rows))

    def test_fruits_bingo_shared_listing_uses_two_session_deadlines(self):
        from apply_known_schedule_corrections import _reconcile_fruits_christmas_bingo_deadlines as fix
        first, second = "2026-12-17", "2026-12-18"
        base = dict(id="combined-5941", group="FRUITS ZIPPER", eventCategory="online-benefit",
                    eventDate=first, eventEndDate=second, eventDates=[first, second],
                    schedule=[dict(date=d, startTime="15:00") for d in (first,second)],
                    url="https://sukisuki-shop.com/goods/6500000005941",
                    applyStart=first+"T16:00", applyEnd=second+"T16:00")
        old = dict(base, id="old-lottery", url=base["url"].replace("5941","5940"))
        rows, n = fix([base, old])
        self.assertEqual(2, n)
        self.assertEqual(old, rows[0])
        self.assertEqual([first+"T17:00", second+"T13:30"], [r["applyEnd"] for r in rows[1:]])
        self.assertTrue(all(r["applyStart"] == "2026-12-10T20:00" and len(r["eventDates"]) == 1 for r in rows[1:]))
        self.assertEqual((rows,0), fix(rows))

    def test_fifth_tour_kobe_lineup_notice_is_only_day_one(self):
        from apply_known_schedule_corrections import _attach_fifth_tour_kobe_lineup_notice as add
        first = dict(id="first", group="KAWAII LAB.合同", title="KAWAII LAB. 5th ANNIVERSARY TOUR",
                     eventDate="2027-03-20", venue="兵庫県 GLION ARENA KOBE",
                     url="https://kawaiilab.asobisystem.com/live_information/detail/46243")
        second = dict(first, id="second", eventDate="2027-03-21")
        self.assertEqual(0, add([second]))
        self.assertEqual(0, add([dict(first, url="https://example.org/")]))
        self.assertEqual(0, add([dict(first, venue="東京都 別会場")]))
        rows = [first, second]
        self.assertEqual(1, add(rows))
        self.assertEqual([first, second], rows[:2])
        self.assertEqual("2027-03-20", rows[2]["eventDate"])
        self.assertEqual("notice-only", rows[2]["applicationDisplayMode"])
        self.assertIn("真鍋凪咲を除く7名", rows[2]["ticketNotice"])
        self.assertNotIn("applyStart", rows[2])
        self.assertNotIn("applyEnd", rows[2])
        self.assertEqual(0, add(rows))

    def test_fruits_christmas_stream_change_is_member_and_day_specific(self):
        from apply_known_schedule_corrections import _attach_fruits_christmas_day2_stream_change as fix
        first, second = "2026-12-17", "2026-12-18"
        product = "https://sukisuki-shop.com/goods/650000000594"
        artist = "https://fruitszipper.asobisystem.com/live_information/detail/48371"
        day1 = dict(group="FRUITS ZIPPER", eventCategory="online-benefit", eventDate=first,
                    url=product+"1", startTime="15:00", applyEnd=first+"T16:00")
        day2 = dict(day1, eventDate=second, urls=[product+"1", artist],
                    applyEnd=second+"T16:00", schedule=[dict(date=second, startTime="15:00")])
        lottery = dict(day2, eventDate=first, url=product+"0", urls=[product+"0", artist],
                       applyEnd="2026-12-06T23:59",
                       schedule=[dict(date=d, startTime="15:00") for d in (first, second)])
        unrelated = dict(day2, url=product+"2")
        rows, n = fix([day1, day2, lottery, unrelated])
        self.assertEqual(3, n)
        self.assertEqual([day1, unrelated], [rows[0], rows[3]])
        self.assertEqual(("12:00", second+"T16:00"), (rows[1]["startTime"], rows[1]["applyEnd"]))
        self.assertEqual(["15:00", "12:00"], [p["startTime"] for p in rows[2]["schedule"]])
        self.assertEqual(lottery["applyEnd"], rows[2]["applyEnd"])
        self.assertEqual("notice-only", rows[4]["applicationDisplayMode"])
        self.assertNotIn("applyEnd", rows[4])
        self.assertIn("櫻井優衣 12:00", rows[4]["ticketNotice"])
        self.assertIn("早瀬ノエル 14:00", rows[4]["ticketNotice"])
        self.assertIn("13:30", rows[4]["ticketNotice"])
        self.assertEqual((rows, 0), fix(rows))

    def test_japan_jam_keeps_one_exact_external_performance_with_first_round(self):
        from apply_known_schedule_corrections import _attach_japan_jam_first_round as attach
        may1 = dict(id="original", group="CUTIE STREET", title="『JAPAN JAM 2027』",
                    eventDate="2027-05-01", venue="千葉県 千葉市蘇我スポーツ公園",
                    eventScope="external", url="https://cutiestreet.asobisystem.com/live_information/detail/48842")
        may2 = dict(may1, id="other", eventDate="2027-05-02")
        rows = [may1, may2]
        self.assertEqual(1, attach(rows))
        self.assertEqual(0, attach(rows))
        self.assertEqual(2, len(rows))
        self.assertNotIn("offers", may2)
        offer, = may1["offers"]
        self.assertEqual(("2026-12-18T15:00", "2026-12-21T16:00"),
                         (offer["applyStart"], offer["applyEnd"]))
        self.assertNotIn("startTime", may1)

    def test_candy_agestock2027_uses_external_schedule_with_verified_pia_round(self):
        rows, report = apply_known_corrections([], include_missing_verified=True)
        event = next(r for r in rows if r.get("id") == "known-candy-tune-agestock2027-20270307")
        self.assertEqual(1, report["candyAgestock2027Added"])
        self.assertEqual(("2027-03-07", "東京都 国立代々木競技場 第一体育館", "17:00", "18:00"),
                         (event["eventDate"], event["venue"], event["openTime"], event["startTime"]))
        self.assertEqual(("KAWAII LAB.合同", "external", "offers", "none"),
                         (event["group"], event["eventScope"], event["applicationDisplayMode"],
                          event["applicationStatus"]))
        self.assertNotIn("applyStart", event)
        self.assertNotIn("applyEnd", event)
        self.assertEqual("https://2027.agestock.jp/", event["url"])
        self.assertEqual(["CANDY TUNE", "SWEET STEADY", "MORE STAR"], event["participants"])
        offer, second = event["offers"]
        self.assertEqual(("2026-12-25T20:00", "2027-01-31T23:59", "pia"),
                         (second["applyStart"], second["applyEnd"], second["ticketProvider"]))
        self.assertEqual("https://t.pia.jp/pia/ticketInformation.do?eventCd=2643878&rlsCd=003", second["url"])
        from performance_entities import build_public_events
        from build_schedule_snapshot import current_offer_rows, parse_moment
        public, _ = build_public_events([event])
        self.assertEqual(1, len(public))
        self.assertEqual(["CANDY TUNE", "SWEET STEADY", "MORE STAR"], public[0]["participants"])
        self.assertEqual([second["url"]], [o["url"] for o, status in current_offer_rows(public[0], parse_moment("2026-12-26T16:00"))])

        self.assertEqual(("2026-12-12T12:00", "2026-12-20T23:59", "pia"),
                         (offer["applyStart"], offer["applyEnd"], offer["ticketProvider"]))
        self.assertEqual("https://t.pia.jp/pia/ticketInformation.do?eventCd=2643878&rlsCd=002", offer["url"])
        self.assertEqual(offer["url"], offer["deadlineSource"])
        self.assertIn("https://w.pia.jp/t/agestock2027/", offer["urls"])
        self.assertTrue(offer["applicationWindowVerified"])
        self.assertEqual(rows, apply_known_corrections(rows, include_missing_verified=True)[0])
        official = {**event, "id": "seller", "title": "ＡＧＥＳＴＯＣＫ ２０２７", "eventTitle": None,
                    "url": "https://t.pia.jp/example", "urls": [], "applyStart": "2026-12-20T18:00"}
        different = {**official, "id": "other-artist", "group": "CUTIE STREET", "participants": ["CUTIE STREET"]}
        self.assertIn(event, apply_known_corrections([event, different], include_missing_verified=True)[0])
        corrected, _ = apply_known_corrections([*rows, official], include_missing_verified=True)
        actual, = [r for r in corrected if r.get("eventDate") == event["eventDate"] and r.get("group") == "KAWAII LAB.合同" and r.get("id") == "seller"]
        self.assertEqual(official["id"], actual["id"])
        self.assertEqual([offer, second], actual["offers"])
        artist = {**event, "id": "artist", "url": "https://candytune.asobisystem.com/live_information/detail/48449",
                  "openTime": None, "startTime": None, "schedule": [{"date": event["eventDate"], "venue": event["venue"]}]}
        legacy_notice = {**offer, "url": event["url"], "applicationDisplayMode": "notice-only"}
        native = {**offer, "sourceRowId": "collector-round", "applicationStatus": "sold_out"}
        upgrade = {**offer, "sourceRowId": "upgrade", "url": "https://w.pia.jp/t/agestock2027/",
                   "applyStart": "2026-12-21T12:00", "ticketType": "アップグレード抽選"}
        artist["offers"] = [legacy_notice, native, upgrade]
        corrected, _ = apply_known_corrections([artist])
        updated = next(r for r in corrected if r["id"] == "artist")
        self.assertEqual([native, upgrade, second], updated["offers"])
        other_round = {**offer, "sourceRowId": "different-allotment", "url": offer["url"].replace("002", "003")}
        corrected, _ = apply_known_corrections([{**artist, "offers": [legacy_notice, other_round]}])
        updated = next(r for r in corrected if r["id"] == "artist")
        self.assertEqual(2, len(updated["offers"]))
        by_url = {o["url"]: o for o in updated["offers"]}
        self.assertEqual(offer, by_url[offer["url"]])
        self.assertEqual(second["applyEnd"], by_url[second["url"]]["applyEnd"])
        self.assertEqual(second["applyStart"], by_url[second["url"]]["applyStart"])
        self.assertEqual(("17:00", "18:00"), (updated["schedule"][0]["openTime"], updated["schedule"][0]["startTime"]))

    def test_agestock_native_second_sale_merges_with_formed_card_and_preserves_irc(self):
        from performance_entities import build_public_events
        day = "2027-03-07"
        artist = "https://candytune.asobisystem.com/live_information/detail/48449"
        seller = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2643878&rlsCd=003"
        anchor = dict(id="artist", group="CANDY TUNE", title="AGESTOCK2027", eventDate=day,
                      venue="東京都 国立代々木競技場 第一体育館", url=artist, sourceType="official-schedule",
                      ticketType="現在受付なし", applicationStatus="none")
        native = dict(id="native", group="CANDY TUNE", title="AGESTOCK2027", eventDate=day,
                      url=seller, sourceType="pia", ticketType="ぴあ先行", applicationStatus="open",
                      applyStart="2026-12-25T20:00", applyEnd="2027-01-05")
        mirror = dict(id="more-star-mirror", group="MORE STAR", title="AGESTOCK2027", eventDate=day,
                      url="https://morestar.asobisystem.com/live_information/detail/99999",
                      sourceType="official-schedule", ticketType="現在受付なし",
                      openTime="17:00", startTime="18:00", applicationStatus="none")
        rows, _ = apply_known_corrections([anchor, native, mirror], include_missing_verified=True)
        public, _ = build_public_events(rows)
        age, = [r for r in public if "AGESTOCK2027" in r.get("title", "")]
        irc, = [r for r in public if "IDOL RUNWAY COLLECTION" in r.get("title", "")]
        self.assertEqual(["CANDY TUNE", "SWEET STEADY", "MORE STAR"], age["participants"])
        self.assertEqual(["FRUITS ZIPPER", "CUTIE STREET"], irc["participants"])
        self.assertEqual(("18:00", "12:00"), (age["startTime"], irc["startTime"]))
        self.assertEqual(2, len(age["offers"]))
        self.assertIn(mirror["url"], age["urls"])
        self.assertIn("https://x.com/MORE_STAR_/status/2136779063985402178", age["urls"])
        offer, = [o for o in age["offers"] if o["url"] == seller]
        self.assertEqual(("2027-01-31T23:59", "open"), (offer["applyEnd"], offer["applicationStatus"]))
        again, _ = apply_known_corrections(rows, include_missing_verified=True)
        self.assertEqual(rows, again)

    def test_fifth_tour_pia_repair_scopes_stale_rows_to_exact_application(self):
        base = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd="
        fixture = {"group": "FRUITS ZIPPER", "title": "KAWAII LAB. 5th ANNIVERSARY TOUR",
                   "eventDate": "2027-01-30", "sourceType": "pia", "ticketType": "プレイガイド最速先行"}
        urls = [base + x for x in ("44981", "38202", "36564")]
        rows, _ = apply_known_corrections([{**fixture, "id": str(i), "url": url} for i, url in enumerate(urls)])
        by_url = {row["url"]: row for row in rows}
        self.assertEqual("プレリザーブ", by_url[urls[0]]["ticketType"])
        self.assertEqual("2026-12-17T23:59", by_url[urls[0]]["applyEnd"])
        self.assertEqual("2026-11-29T23:59", by_url[urls[1]]["applyEnd"])
        self.assertNotIn("applyEnd", by_url[urls[2]])
        self.assertEqual(rows, apply_known_corrections(rows)[0])

    def test_kawacolle_shizuoka_is_one_joint_performance_with_verified_rounds(self):
        rows = [
            {
                "id": "joint-news", "group": "KAWAII LAB.合同",
                "participants": ["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR"],
                "title": "KAWAII LAB. COLLECTION SHIZUOKA 2027 produced by TGC",
                "eventDate": "2027-01-10", "venue": "ツインメッセ静岡 北館大展示場",
                "openTime": "12:00", "startTime": "14:00",
                "url": "https://kawaiilab.asobisystem.com/news/detail/95751",
            },
            {
                "id": "cutie-wrong-time", "group": "CUTIE STREET",
                "title": "KAWAII LAB. COLLECTION SHIZUOKA 2027 produced by TGC",
                "eventDate": "2027-01-10", "venue": "静岡県 ツインメッセ静岡 北館大展示場",
                "openTime": "12:00", "startTime": "12:00",
                "url": "https://cutiestreet.asobisystem.com/live_information/detail/47607",
                "sourceType": "official-schedule",
            },
            {
                "id": "fruits-wrong-year", "group": "FRUITS ZIPPER",
                "title": "カワコレTGC静岡@ツインメッセ静岡 北館大展示場",
                "eventDate": "2027-01-10", "venue": "静岡県 ツインメッセ静岡 北館大展示場",
                "openTime": "12:00", "startTime": "14:00",
                "applyStart": "2027-11-17T18:00", "applyEnd": "2027-11-22T23:59",
                "url": "https://fruitszipper.asobisystem.com/live_information/detail/47619",
            },
        ]
        corrected, report = apply_known_corrections(rows)
        shizuoka = [event for event in corrected if event.get("eventDate") == "2027-01-10"]
        self.assertEqual(1, len(shizuoka))
        event = shizuoka[0]
        self.assertEqual("KAWAII LAB.合同", event["group"])
        self.assertEqual("12:00", event["openTime"])
        self.assertEqual("14:00", event["startTime"])
        self.assertEqual(7, len(event["participants"]))
        self.assertEqual(11, len(event["offers"]))
        self.assertEqual("現在受付なし", event["ticketType"])
        self.assertEqual("none", event["applicationStatus"])
        self.assertEqual("2026-11-17T18:00", event["offers"][0]["applyStart"])
        self.assertEqual("2026-12-06T23:59", event["offers"][-4]["applyEnd"])
        upgrade = event["offers"][-3]
        self.assertIn("先行購入者限定", upgrade["ticketType"])
        self.assertEqual("2026-12-05T18:00", upgrade["applyStart"])
        self.assertEqual("2026-12-11T23:59", upgrade["applyEnd"])
        self.assertEqual("2026-12-16T18:00", upgrade["resultDate"])
        self.assertEqual("https://kawaiilab.asobisystem.com/news/detail/98314", upgrade["url"])
        self.assertEqual("https://tgc.girlswalker.com/kawacolle/", upgrade["applicationWindowSource"])
        second = event["offers"][-2]
        self.assertNotEqual(second["sourceRowId"], upgrade["sourceRowId"])
        self.assertIn("第2弾", second["ticketType"])
        self.assertIn("未取得者限定", second["ticketType"])
        self.assertEqual(("2026-12-18T18:00", "2026-12-20T23:59", "2026-12-23T15:00"),
                         (second["applyStart"], second["applyEnd"], second["resultDate"]))
        self.assertEqual("https://kawaiilab.asobisystem.com/feature/a97f221cbd9315c5922ebd72334186da?_normalbrowse_=1", second["url"])
        self.assertEqual("https://kawaiilab.asobisystem.com/news/detail/99565", second["deadlineSource"])
        public, = [e for e in build_public_events(corrected)[0] if e.get("eventDate") == "2027-01-10"]
        self.assertEqual(1, sum(o["url"] == second["url"] and o["applyEnd"] == second["applyEnd"]
                                for o in public["offers"]))
        general = event["offers"][-1]
        self.assertEqual("2026-12-09T18:00", general["applyStart"])
        self.assertEqual("2027-01-09T23:59", general["applyEnd"])
        self.assertTrue(general["deadlineVerified"])
        self.assertIn("000001082.000007466", general["deadlineSource"])
        seller = "https://ticket.tickebo.jp/sn/kawacolle-shizuoka2027_ip"
        self.assertEqual(seller, general["url"])
        self.assertEqual(seller, general["urls"][0])
        self.assertIn("https://tgc.girlswalker.com/kawacolle/", general["urls"])
        self.assertIn("ticket board", general["ticketType"])
        self.assertEqual(2, report["kawacolleShizuokaRowsCollapsed"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(
            [event for event in corrected if event.get("eventDate") == "2027-01-10"],
            [event for event in again if event.get("eventDate") == "2027-01-10"],
        )
        self.assertEqual(0, second_report["kawacolleShizuokaRowsCollapsed"])

    def test_super_live_replaces_five_placeholders_with_six_exact_fc_routes(self):
        from apply_known_schedule_corrections import _reconcile_super_live_audience as enrich
        from performance_entities import build_public_events
        from build_schedule_snapshot import current_offer_rows, parse_moment
        from install_performance_public_view import _ticket_options_html
        rows = [dict(id=host, group=group, eventTitle=group, title="ミュージックステーション SUPER LIVE 2026",
                     eventDate="2026-12-25", startTime="16:30", eventScope="external",
                     venue="幕張メッセ イベントホール", applicationStatus="none",
                     url=f"https://{host}.asobisystem.com/news/detail/{article}")
                for group, host, article in [
                    ("FRUITS ZIPPER", "fruitszipper", "98738"), ("CANDY TUNE", "candytune", "98740"),
                    ("SWEET STEADY", "sweetsteady", "98741"), ("CUTIE STREET", "cutiestreet", "98742"),
                    ("MORE STAR", "morestar", "98743")]]
        other = dict(rows[0], id="separate", eventDate="2026-12-26")
        corrected, count = enrich([*rows, other])
        self.assertEqual(1, count)
        self.assertEqual(other, corrected[0])
        self.assertEqual((corrected, 0), enrich(corrected))
        self.assertEqual(([other], 0), enrich([other]))
        event, = build_public_events(corrected[1:])[0]
        self.assertEqual(("KAWAII LAB.合同", "external", "15:00", "16:30"),
                         tuple(event[k] for k in ("group", "eventScope", "openTime", "startTime")))
        self.assertEqual(5, len(event["participants"]))
        self.assertEqual({"98556", "98738", "98740", "98741", "98742", "98743"},
                          {o["url"].rsplit("/", 1)[1] for o in event["offers"]})
        for o in event["offers"]:
            self.assertFalse(o.get("applyStart"))
            self.assertEqual("2026-12-13T23:59", o["applyEnd"])
            self.assertTrue(o["deadlineVerified"])
            self.assertIn("有料会員本人・18歳以上", o["ticketType"])
        before, after = map(parse_moment, ("2026-12-13T23:58", "2026-12-14T00:01"))
        self.assertEqual(6, len(current_offer_rows(event, before)))
        self.assertEqual([], current_offer_rows(event, after))
        self.assertIn("98556", _ticket_options_html(event))

    def test_record_awards_public_audience_uses_noon_and_one_verified_tbs_route(self):
        from apply_known_schedule_corrections import _reconcile_record_awards_audience as enrich
        from performance_entities import build_public_events
        from build_schedule_snapshot import current_offer_rows, parse_moment
        from install_performance_public_view import _ticket_options_html

        placeholder = dict(id="fz-awards", group="FRUITS ZIPPER", eventDate="2026-12-30",
                           title="第68回 輝く！日本レコード大賞",
                           url="https://fruitszipper.asobisystem.com/news/detail/97197")
        other = dict(placeholder, id="other-edition", eventDate="2027-12-30")
        primary, count = enrich([])
        self.assertEqual(1, count)
        self.assertEqual((primary, 0), enrich(primary))
        self.assertEqual(([other, *primary], 1), enrich([placeholder, other]))
        event, = build_public_events(primary)[0]
        self.assertEqual(("external", "16:30", "17:30", "22:00"),
                         tuple(event[k] for k in ("eventScope", "openTime", "startTime", "endTime")))
        self.assertEqual({"FRUITS ZIPPER", "SWEET STEADY", "CUTIE STREET"}, set(event["participants"]))
        offer, = event["offers"]
        self.assertFalse(offer.get("applyStart"))
        self.assertEqual("2026-12-14T12:00", offer["applyEnd"])
        self.assertTrue(offer["deadlineVerified"])
        self.assertEqual("https://www.tbs.co.jp/kanran/check/26_68th_recordaward.html", offer["url"])
        soon, closed = map(parse_moment, ("2026-12-14T11:59", "2026-12-14T12:01"))
        self.assertEqual(1, len(current_offer_rows(event, soon)))
        self.assertEqual([], current_offer_rows(event, closed))
        self.assertIn("26_68th_recordaward.html", _ticket_options_html(event))

    def test_tgc_main_cast_separates_live_and_model_scope_from_next_day(self):
        from apply_known_schedule_corrections import _reconcile_tgc_shizuoka_main_cast as enrich
        anchor = "https://fruitszipper.asobisystem.com/live_information/detail/47463"
        base = dict(group="KAWAII LAB.合同", eventDate="2027-01-09", id="tgc-main",
                    title="SDGs推進 TGC しずおか 2027 by TOKYO GIRLS COLLECTION(鎮西・櫻井)",
                    url=anchor, startTime="14:00", openTime="12:30", eventScope="external",
                    participants=["FRUITS ZIPPER", "CANDY TUNE", "CUTIE STREET"],
                    offers=[dict(url="https://ticket.tickebo.jp/show/event.html?info=16467")])
        other = dict(base, eventDate="2027-01-10", title="KAWAII LAB. COLLECTION SHIZUOKA 2027",
                     url="https://tgc.girlswalker.com/kawacolle/")
        unverified = dict(base, url="https://example.org/")
        rows = [dict(base), dict(other), dict(unverified)]
        self.assertEqual(1, enrich(rows))
        self.assertEqual(0, enrich(rows))
        row, unchanged, unconfirmed = rows
        self.assertEqual(other, unchanged)
        self.assertEqual(unverified, unconfirmed)
        self.assertEqual((base["id"], base["offers"], base["openTime"], base["startTime"]),
                         (row["id"], row["offers"], row["openTime"], row["startTime"]))
        self.assertIn("SWEET STEADY", row["participants"])
        self.assertIn("ライブ：CUTIE STREET・櫻井優衣", row["displayTitle"])
        self.assertIn("モデル出演あり", row["displayTitle"])
        self.assertIn(anchor, row["urls"])

    def test_tgc_shizuoka_second_upgrades_keep_vendor_windows_and_dates(self):
        from apply_known_schedule_corrections import _add_tgc_shizuoka_second_upgrades as patch

        base = dict(id="tgc-main", group="KAWAII LAB.合同", eventDate="2027-01-09",
                    title="SDGs推進 TGC しずおか 2027", venue="ツインメッセ静岡 北館大展示場",
                    startTime="14:00", openTime="12:30", eventScope="external",
                    url="https://fruitszipper.asobisystem.com/live_information/detail/47463",
                    offers=[dict(ticketType="一般", url="https://ticket.tickebo.jp/show/event.html?info=16467")])
        kawacolle = {**base, "eventDate": "2027-01-10", "title": "KAWAII LAB. COLLECTION SHIZUOKA 2027"}
        wrong_source = {**base, "url": "https://example.org/tgc"}
        rows = [{**base}, {**kawacolle}, {**wrong_source}]
        self.assertEqual(1, patch(rows))
        self.assertEqual(0, patch(rows))
        self.assertEqual([kawacolle, wrong_source], rows[1:])
        general, board, d_ticket = rows[0]["offers"]
        self.assertEqual(base["offers"][0], general)
        self.assertEqual(("ticket-board", "d-ticket"), (board["provider"], d_ticket["provider"]))
        self.assertEqual("https://ticket.tickebo.jp/show/event.html?info=17238", board["url"])
        self.assertIn("/lottery/", d_ticket["url"])
        self.assertNotEqual(board["url"], general["url"])
        self.assertEqual("2026-12-11T18:00", board["applyStart"])
        self.assertEqual("2026-12-11T15:00", d_ticket["applyStart"])
        self.assertIn("販売元を確認", board["ticketType"])
        for offer in (board, d_ticket):
            self.assertEqual("2026-12-20T23:59", offer["applyEnd"])
            self.assertEqual("2026-12-23T15:00", offer["resultDate"])
        self.assertNotIn("paymentEnd", board)
        self.assertEqual("2026-12-24T22:00", d_ticket["paymentEnd"])

    def test_candy_kyushu_lawson_sales_are_backfilled_per_performance(self):
        performances = [
            {
                "id": f"candy-{day}", "group": "CANDY TUNE",
                "title": "CANDY TUNE JAPAN TOUR 2026 -AUTUMN- CANDY CIRCUS",
                "eventDate": day, "venue": details["venue"],
                "openTime": details["openTime"], "startTime": details["startTime"],
                "url": f"https://candytune.asobisystem.com/live_information/detail/{day}",
            }
            for day, details in CANDY_KYUSHU_LAWSON_SALES.items()
        ]
        corrected, report = apply_known_corrections(performances)
        lawson = [event for event in corrected if event.get("sourceType") == "lawson"]
        self.assertEqual(2, len(lawson))
        self.assertEqual(2, report["candyKyushuLawsonSalesUpserted"])
        self.assertEqual(
            ["2026-11-30", "2026-12-01"],
            sorted(event["eventDate"] for event in lawson),
        )
        self.assertEqual(
            {"sold_out", "observed"},
            {event["applicationStatus"] for event in lawson},
        )
        self.assertTrue(all(event["applyEnd"] == "2026-11-23T22:00" for event in lawson))

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(
            {event["url"] for event in lawson},
            {event["url"] for event in again if event.get("sourceType") == "lawson"},
        )
        self.assertEqual(0, second_report["candyKyushuLawsonSalesUpserted"])

    def test_polluted_fruits_ticket_summary_is_removed_without_removing_stadium_schedule(self):
        polluted = {
            "id": "polluted-summary",
            "group": "FRUITS ZIPPER",
            "title": "★FRUITS ZIPPER チケット先行情報★",
            "eventDate": "2027-01-30",
            "eventDates": ["2027-01-30", "2027-06-12", "2027-07-10"],
            "url": FRUITS_ROLLING_TICKET_SUMMARY,
            "urls": [
                FRUITS_ROLLING_TICKET_SUMMARY,
                "https://fruitszipper.asobisystem.com/live_information/detail/47569",
            ],
        }
        stadium = {
            "id": "stadium-kobe",
            "group": "FRUITS ZIPPER",
            "title": "5周年スタジアムツアー@ノエビアスタジアム神戸",
            "eventDate": "2027-06-12",
            "eventDates": ["2027-06-12", "2027-06-13"],
            "url": "https://fruitszipper.asobisystem.com/live_information/detail/47569",
        }
        corrected, report = apply_known_corrections([polluted, stadium])
        self.assertNotIn("polluted-summary", {event.get("id") for event in corrected})
        self.assertIn(stadium, corrected)
        self.assertEqual(1, report["pollutedFruitsTicketSummaryRemoved"])

        again, report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, report["pollutedFruitsTicketSummaryRemoved"])

    def test_rolling_ticket_summary_without_stadium_join_is_not_removed(self):
        legitimate = {
            "id": "older-summary-row",
            "group": "FRUITS ZIPPER",
            "title": "★FRUITS ZIPPER チケット先行情報★",
            "eventDate": "2026-11-21",
            "url": FRUITS_ROLLING_TICKET_SUMMARY,
        }
        corrected, report = apply_known_corrections([legitimate])
        self.assertIn(legitimate, corrected)
        self.assertEqual(0, report["pollutedFruitsTicketSummaryRemoved"])

    def test_rolling_ticket_summary_christmas_session_shadow_is_removed(self):
        shadow = {
            "id": "christmas-session-shadow",
            "group": "FRUITS ZIPPER",
            "title": "★FRUITS ZIPPER チケット先行情報★",
            "eventDate": "2026-12-13",
            "venue": "有明アリーナ",
            "openTime": "14:00",
            "startTime": "16:00",
            "url": FRUITS_ROLLING_TICKET_SUMMARY,
        }
        corrected, report = apply_known_corrections([shadow])
        self.assertEqual([], corrected)
        self.assertEqual(1, report["pollutedFruitsTicketSummaryRemoved"])

    def test_rolling_ticket_summary_cannot_bundle_unrelated_performances(self):
        polluted = {
            "id": "polluted-multi-event-summary",
            "group": "FRUITS ZIPPER",
            "title": "★FRUITS ZIPPER チケット先行情報★",
            "eventTitle": "FRUITS ZIPPERのオールナイトニッポンX in 横浜アリーナ",
            "eventDate": "2026-11-24",
            "eventDates": ["2026-11-24", "2026-12-17", "2027-01-23"],
            "url": FRUITS_ROLLING_TICKET_SUMMARY,
        }
        corrected, report = apply_known_corrections([polluted])
        self.assertEqual([], corrected)
        self.assertEqual(1, report["pollutedFruitsTicketSummaryRemoved"])

    def test_more_star_dreamy_online_clipped_retailer_title_is_repaired(self):
        stale = {
            "id": "special-c87bd8d1f175d457",
            "group": "MORE STAR",
            "title": "/18日 MORE STAR オンライン特典会",
            "eventDate": "2026-11-16",
            "eventCategory": "online-benefit",
            "officialScheduleUrl": MORE_STAR_DREAMY_ONLINE_SCHEDULE,
            "url": "https://sukisuki-shop.com/goods/6500000005430",
        }
        corrected, report = apply_known_corrections([stale])
        self.assertEqual(MORE_STAR_DREAMY_ONLINE_TITLE, corrected[0]["title"])
        self.assertEqual(MORE_STAR_DREAMY_ONLINE_TITLE, corrected[0]["eventTitle"])
        self.assertEqual(1, report["moreStarDreamyOnlineTitleFixed"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["moreStarDreamyOnlineTitleFixed"])

    def test_cutie_fukuoka_door_exchange_sales_are_one_offer_per_date(self):
        tour = {
            "id": "fukuoka-tour", "group": "CUTIE STREET",
            "title": "CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-",
            "eventDate": "2026-10-28", "eventEndDate": "2026-10-29",
            "eventDates": ["2026-10-28", "2026-10-29"],
            "url": CUTIE_FUKUOKA_TOUR,
            "urls": [details["schedule"] for details in CUTIE_FUKUOKA_DAYS.values()],
            "schedule": [
                {
                    "date": day, "venue": "福岡県 マリンメッセ福岡A館",
                    "openTime": details["openTime"], "startTime": details["startTime"],
                }
                for day, details in CUTIE_FUKUOKA_DAYS.items()
            ],
        }
        corrected, report = apply_known_corrections([tour])
        self.assertEqual(2, report["cutieFukuokaDoorExchangeOffersAdded"])
        offers = [row for row in corrected if row.get("ticketType") == "当日引換券"]
        self.assertEqual(["2026-10-28", "2026-10-29"], sorted(row["eventDate"] for row in offers))
        self.assertEqual(
            ["2026-10-27T23:59", "2026-10-28T23:59"],
            sorted(row["applyEnd"] for row in offers),
        )
        self.assertTrue(all(row["applyStart"] == "2026-10-21T10:00" for row in offers))
        self.assertTrue(all(row["url"] == CUTIE_FUKUOKA_PIA for row in offers))
        self.assertTrue(all(row["applicationWindowSource"] == CUTIE_FUKUOKA_TOUR for row in offers))
        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["cutieFukuokaDoorExchangeOffersAdded"])

    def test_candy_aichi_same_day_sale_is_scoped_to_one_tour_date(self):
        tour = {
            "id": "tour", "group": "CANDY TUNE", "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "eventDate": "2026-10-27", "eventEndDate": "2026-10-29",
            "eventDates": ["2026-10-27", "2026-10-29"],
            "url": "https://candytune.asobisystem.com/feature/tour",
            "urls": [CANDY_AICHI_SCHEDULE],
            "schedule": [
                {"date": "2026-10-27", "venue": "愛知県 愛知県芸術劇場 大ホール", "openTime": "17:30", "startTime": "18:30"},
                {"date": "2026-10-29", "venue": "三重県 三重県文化会館大ホール", "openTime": "17:30", "startTime": "18:30"},
            ],
        }
        corrected, report = apply_known_corrections([tour])
        self.assertEqual(1, report["candyAichiSameDayOfferAdded"])
        sale = next(row for row in corrected if row["id"] == "known-candy-aichi-20261027-same-day")
        self.assertEqual(["2026-10-27"], sale["eventDates"])
        self.assertEqual("2026-10-27T17:30", sale["applyStart"])
        self.assertIsNone(sale["applyEnd"])
        self.assertEqual(CANDY_AICHI_SAME_DAY_NEWS, sale["applicationWindowSource"])
        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["candyAichiSameDayOfferAdded"])

    def test_candy_aichi_generic_collector_row_is_upgraded_without_duplication(self):
        generic = {
            "id": "official-news-candy-aichi",
            "group": "CANDY TUNE",
            "title": "愛知公演 当日券販売のお知らせ",
            "eventDate": "2026-10-27",
            "startTime": "18:30",
            "ticketType": "当日券",
            "applyStart": "2026-10-27T17:30",
            "applyEnd": None,
            "url": CANDY_AICHI_SAME_DAY_NEWS,
        }
        corrected, report = apply_known_corrections([generic])
        self.assertEqual(1, len(corrected))
        self.assertEqual(1, report["candyAichiSameDayOfferFixed"])
        self.assertEqual(0, report["candyAichiSameDayOfferAdded"])
        sale = corrected[0]
        self.assertEqual("known-candy-aichi-20261027-same-day", sale["id"])
        self.assertEqual("当日券（注釈付き指定席・会場販売）", sale["ticketType"])
        self.assertTrue(sale["applicationWindowVerified"])
        self.assertEqual(CANDY_AICHI_SAME_DAY_NEWS, sale["applicationWindowSource"])
        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["candyAichiSameDayOfferFixed"])
        self.assertEqual(0, second_report["candyAichiSameDayOfferAdded"])

    def test_candy_fukuoka_same_day_sale_is_restored_with_distinct_queue_and_sale_times(self):
        performance = {
            "id": "fukuoka", "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "eventDate": "2026-11-30", "venue": "福岡サンパレス",
            "openTime": "17:30", "startTime": "18:30",
            "url": CANDY_FUKUOKA_SCHEDULE, "urls": [CANDY_FUKUOKA_SCHEDULE],
        }
        corrected, report = apply_known_corrections([performance])
        self.assertEqual(1, report["candyFukuokaSameDayOfferAdded"])
        sale = next(row for row in corrected if row["id"] == "known-candy-fukuoka-20261130-same-day")
        self.assertEqual("2026-11-30T17:00", sale["applyStart"])
        self.assertEqual("2026-11-30T17:30", sale["saleStart"])
        self.assertIsNone(sale["applyEnd"])
        self.assertEqual(CANDY_FUKUOKA_SAME_DAY_NEWS, sale["applicationWindowSource"])
        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["candyFukuokaSameDayOfferAdded"])
        self.assertEqual(0, second_report["candyFukuokaSameDayOfferFixed"])

    def test_candy_fukuoka_generic_collector_row_is_upgraded_without_duplication(self):
        generic = {
            "id": "official-news-candy-fukuoka", "group": "CANDY TUNE",
            "title": "福岡公演 当日券販売のお知らせ", "eventDate": "2026-11-30",
            "venue": "福岡サンパレス", "startTime": "18:30", "ticketType": "当日券",
            "applyStart": "2026-11-30T17:00", "applyEnd": None,
            "url": CANDY_FUKUOKA_SAME_DAY_NEWS,
        }
        corrected, report = apply_known_corrections([generic])
        sales = [row for row in corrected if CANDY_FUKUOKA_SAME_DAY_NEWS in (row.get("urls") or [row.get("url")])]
        self.assertEqual(1, len(sales))
        self.assertEqual(1, report["candyFukuokaSameDayOfferFixed"])
        self.assertEqual(0, report["candyFukuokaSameDayOfferAdded"])
        self.assertEqual("known-candy-fukuoka-20261130-same-day", sales[0]["id"])
        self.assertEqual("2026-11-30T17:30", sales[0]["saleStart"])

    def test_more_star_pacifico_hmv_reservation_is_restored_once(self):
        schedule_only = {
            "id": "official-more-star-pacifico", "group": "MORE STAR",
            "title": "MORE STAR 大特典@パシフィコ横浜展示ホールD",
            "eventDate": "2026-11-03", "venue": "神奈川県 パシフィコ横浜展示ホールD",
            "ticketType": "現在受付なし", "applicationStatus": "none",
            "url": MORE_STAR_PACIFICO_SCHEDULE, "urls": [MORE_STAR_PACIFICO_SCHEDULE],
            "sourceType": "official-schedule", "primarySource": "official",
            "eventCategory": "large-benefit", "specialDetailsStatus": "awaiting-details",
        }
        corrected, report = apply_known_corrections([schedule_only])
        self.assertEqual(1, report["moreStarPacificoHmvOfferAdded"])
        sale = next(row for row in corrected if row["id"] == "known-more-star-pacifico-20261103-hmv")
        self.assertEqual(MORE_STAR_PACIFICO_HMV, sale["url"])
        self.assertEqual(MORE_STAR_PACIFICO_NEWS, sale["applicationWindowSource"])
        self.assertEqual("2026-10-27T23:59", sale["applyEnd"])
        self.assertEqual(6, len(sale["parts"]))
        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["moreStarPacificoHmvOfferAdded"])

    def test_cutie_more_pacifico_rows_collapse_and_keep_second_sale(self):
        cutie = {
            "id": "cutie-schedule", "group": "CUTIE STREET", "eventCategory": "large-benefit",
            "title": "大特典会 in 神奈川", "eventDate": "2026-11-03",
            "venue": "神奈川県 パシフィコ横浜展示ホールD", "ticketType": "現在受付なし",
            "applicationStatus": "none", "url": CUTIE_PACIFICO_SCHEDULE,
        }
        goods = {
            "id": "cutie-goods", "group": "CUTIE STREET", "eventCategory": "large-benefit",
            "title": "CUTIE STREET 大特典会＠パシフィコ横浜【事前抽選会】",
            "eventDate": "2026-11-03", "venue": "オンライン（SUKISUKI）",
            "ticketType": "オンライン特典会", "ticketProvider": "sukisuki",
            "applyEnd": "2026-12-02", "url": "https://sukisuki-shop.com/goods/6500000004721",
        }
        more = {
            "id": "more-schedule", "group": "MORE STAR", "eventCategory": "large-benefit",
            "title": "MORE STAR 大特典@パシフィコ横浜展示ホールD",
            "eventDate": "2026-11-03", "venue": "神奈川県 パシフィコ横浜展示ホールD",
            "ticketType": "現在受付なし", "applicationStatus": "none",
            "url": MORE_STAR_PACIFICO_SCHEDULE,
        }
        result, report = apply_known_corrections([cutie, goods, more])
        joint = next(row for row in result if row["id"] == "known-cutie-more-pacifico-20261103")
        self.assertEqual(1, len(result))
        self.assertEqual(3, report["cutieMorePacificoRowsCollapsed"])
        self.assertEqual(["CUTIE STREET", "MORE STAR"], joint["participants"])
        self.assertEqual("10:00", joint["startTime"])
        second = next(offer for offer in joint["offers"] if offer["url"] == MORE_STAR_PACIFICO_SECOND_HMV)
        self.assertEqual("2026-10-29T21:00", second["applyStart"])
        self.assertEqual("2026-10-30T23:59", second["applyEnd"])
        lottery = next(offer for offer in joint["offers"] if "sukisuki-shop.com" in offer["url"])
        self.assertEqual("2026-10-27T20:00", lottery["applyStart"])
        self.assertEqual("2026-10-28T23:59", lottery["applyEnd"])
        again, second_report = apply_known_corrections(result)
        self.assertEqual(result, again)
        self.assertEqual(0, second_report["cutieMorePacificoRowsCollapsed"])

    def test_sweet_idol_halloween_event_span_is_not_published_as_sale_window(self):
        stale = {
            "id": "misread-festival-span",
            "group": "SWEET STEADY",
            "title": "『IDOL HALLOWEEN JAPAN 2026 Supported by Malymoon』",
            "eventDate": "2026-10-30",
            "venue": "埼玉県 埼玉スタジアム2002",
            "ticketType": "チケット受付",
            "applyStart": "2026-10-30",
            "applyEnd": "2026-11-01",
            "url": SWEET_IDOL_HALLOWEEN_SCHEDULE,
            "sourceType": "auto",
            "sourceChannel": "official-continuous",
            "applicationWindowVerified": True,
        }
        corrected, report = apply_known_corrections([stale])
        self.assertEqual(1, report["sweetIdolHalloweenSaleFixed"])
        self.assertEqual("一般発売", corrected[0]["ticketType"])
        self.assertEqual("2026-09-25T17:00", corrected[0]["applyStart"])
        self.assertEqual("2026-10-29T23:59", corrected[0]["applyEnd"])
        self.assertEqual(SWEET_IDOL_HALLOWEEN_TICKET, corrected[0]["url"])
        self.assertEqual(SWEET_IDOL_HALLOWEEN_OFFICIAL, corrected[0]["applicationWindowSource"])
        self.assertTrue(corrected[0]["deadlineVerified"])
        self.assertIn(SWEET_IDOL_HALLOWEEN_SCHEDULE, corrected[0]["urls"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["sweetIdolHalloweenSaleFixed"])

    def test_sweet_idol_halloween_verified_sale_is_restored_after_refresh_drops_it(self):
        schedule_only = {
            "id": "official-schedule-idol-halloween",
            "group": "SWEET STEADY",
            "title": "『IDOL HALLOWEEN JAPAN 2026 Supported by Malymoon』",
            "eventDate": "2026-10-30",
            "venue": "埼玉県 埼玉スタジアム2002",
            "ticketType": "現在受付なし",
            "applicationStatus": "none",
            "url": SWEET_IDOL_HALLOWEEN_SCHEDULE,
            "urls": [SWEET_IDOL_HALLOWEEN_SCHEDULE],
            "sourceType": "official-schedule",
            "primarySource": "official",
            "eventScope": "external",
        }
        corrected, report = apply_known_corrections([schedule_only])
        self.assertEqual(1, report["sweetIdolHalloweenSaleAdded"])
        relevant = [row for row in corrected if row.get("eventDate") == "2026-10-30"]
        self.assertEqual(2, len(relevant))
        sale = next(row for row in corrected if row["id"] == "known-sweet-idol-halloween-20261030-general")
        self.assertEqual("ticketdive", sale["ticketProvider"])
        self.assertEqual("2026-10-29T23:59", sale["applyEnd"])
        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["sweetIdolHalloweenSaleAdded"])

    def test_official_upgrade_title_overrides_misread_annual_course_eligibility(self):
        stale = {
            "id": "body-discovery-upgrade",
            "group": "CUTIE STREET",
            "title": "2026.10.09 「CUTIE STREET 古澤里紗 生誕祭 2026」 アップグレード抽選受付のお知らせ",
            "eventDate": "2026-11-09",
            "ticketType": "年会費コース会員先行",
            "primarySource": "official",
            "sourceType": "auto",
        }
        corrected, report = apply_known_corrections([stale])
        self.assertEqual("アップグレード抽選", corrected[0]["ticketType"])
        self.assertEqual(1, report["titleDeclaredUpgradeReceptionFixed"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["titleDeclaredUpgradeReceptionFixed"])

    def test_title_declared_upgrade_does_not_rewrite_unrelated_or_nonofficial_rows(self):
        from apply_known_schedule_corrections import repair_title_declared_upgrade_reception

        base = {
            "title": "アップグレード抽選受付のお知らせ",
            "ticketType": "年会費コース会員先行",
            "primarySource": "official",
        }
        for changes in (
            {"title": "年会費コース会員先行受付のお知らせ"},
            {"ticketType": "FC先行"},
            {"primarySource": "pia"},
        ):
            row = dict(base, **changes)
            self.assertEqual(row, repair_title_declared_upgrade_reception(row))

    def test_cutie_sano_upgrade_restores_verified_open_start_and_offer_kind(self):
        source = "https://cutiestreet.asobisystem.com/news/detail/93573"
        stale = {
            "id": "official-schedule-sano-birthday",
            "group": "CUTIE STREET",
            "title": "佐野愛花 生誕祭 2026 @SGCホール有明",
            "eventDate": "2026-11-26",
            "venue": "東京都 SGCホール有明",
            "startTime": "17:30",
            "ticketType": "年会費コース会員先行",
            "applyStart": "2026-10-26T12:00",
            "applyEnd": "2026-10-29T23:59",
            "urls": [source],
            "discoverySourceUrl": source,
        }
        corrected, report = apply_known_corrections([stale])
        self.assertEqual("アップグレード抽選", corrected[0]["ticketType"])
        self.assertEqual("17:30", corrected[0]["openTime"])
        self.assertEqual("19:00", corrected[0]["startTime"])
        self.assertEqual(1, report["cutieSanoUpgradeReceptionFixed"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["cutieSanoUpgradeReceptionFixed"])

    def test_cutie_sano_upgrade_offer_is_backfilled_on_verified_performance(self):
        performance = {
            "id": "sano-birthday-performance", "group": "CUTIE STREET",
            "title": "CUTIE STREET 佐野愛花 生誕祭 2026",
            "eventDate": "2026-11-26", "venue": "SGCホール有明",
            "openTime": "17:30", "startTime": "19:00",
            "ticketType": "現在受付なし", "eventScope": "kawaii-lab",
        }
        corrected, report = apply_known_corrections([performance])
        offer = next(row for row in corrected if row.get("id") == "known-cutie-sano-upgrade-20261126")
        self.assertEqual("アップグレード抽選", offer["ticketType"])
        self.assertEqual("2026-10-26T12:00", offer["applyStart"])
        self.assertEqual("2026-10-29T23:59", offer["applyEnd"])
        self.assertEqual(1, report["cutieSanoUpgradeOfferAdded"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["cutieSanoUpgradeOfferAdded"])

    def test_cutie_sano_official_schedule_start_is_reconciled_to_news(self):
        schedule = "https://cutiestreet.asobisystem.com/live_information/detail/46341"
        stale = {
            "id": "official-schedule-sano", "group": "CUTIE STREET",
            "title": "佐野愛花 生誕祭 2026 @SGCホール有明",
            "eventDate": "2026-11-26", "venue": "東京都 SGCホール有明",
            "startTime": "17:30", "ticketType": "現在受付なし", "url": schedule,
        }
        corrected, report = apply_known_corrections([stale])
        self.assertEqual("17:30", corrected[0]["openTime"])
        self.assertEqual("19:00", corrected[0]["startTime"])
        self.assertEqual(1, report["cutieSanoScheduleTimeFixed"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["cutieSanoScheduleTimeFixed"])

    def test_kawaiilab_free_live_keeps_one_performance_and_each_official_fc_route(self):
        from performance_entities import build_public_events

        seed = [
            {"id": group, "group": group, "url": "https://example.com/" + group}
            for group in ("CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR")
        ]
        corrected, report = apply_known_corrections(seed)
        self.assertEqual(1, report["kawaiilabFcFreeLiveAdded"])
        rows = [row for row in corrected if row.get("id") == "known-kawaiilab-fc-free-live-20261106"]
        self.assertEqual(1, len(rows))
        self.assertEqual(5, len(rows[0]["offers"]))
        self.assertEqual(
            {
                "CANDY TUNE FC先行", "SWEET STEADY FC先行", "CUTIE STREET FC先行",
                "MORE STAR FC先行", "KAWAII LAB. FC先行",
            },
            {offer["ticketType"] for offer in rows[0]["offers"]},
        )
        self.assertTrue(all("/feature/" in offer["url"] for offer in rows[0]["offers"]))
        self.assertTrue(all(offer["applicationWindowVerified"] is True for offer in rows[0]["offers"]))

        public, _ = build_public_events(corrected)
        free_live = [row for row in public if row.get("eventDate") == "2026-11-06"]
        self.assertEqual(1, len(free_live))
        self.assertEqual(5, len(free_live[0]["offers"]))
        self.assertEqual("複数受付", free_live[0]["ticketType"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["kawaiilabFcFreeLiveAdded"])
        self.assertEqual(0, second_report["kawaiilabFcFreeLiveOffersUpdated"])

    def test_kawaiilab_free_live_restores_official_title_on_collected_schedule_row(self):
        from performance_entities import build_public_events

        collected = {
            "id": "collector-free-live",
            "group": "KAWAII LAB.合同",
            "title": "KAWAII LAB.",
            "eventTitle": "KAWAII LAB. ファンクラブ限定フリーライブ",
            "eventDate": "2026-11-06",
            "eventDates": ["2026-11-06"],
            "venue": "東京都 東京ガーデンシアター",
            "openTime": "16:30",
            "startTime": "18:00",
            "url": "https://kawaiilab.asobisystem.com/news/detail/93695",
        }
        generic_schedule = {
            "id": "official-schedule-free-live",
            "group": "KAWAII LAB.",
            "title": "KAWAII LAB.",
            "eventTitle": "KAWAII LAB.",
            "eventDate": "2026-11-06",
            "eventDates": ["2026-11-06"],
            "venue": "東京都 東京ガーデンシアター",
            "openTime": "16:30",
            "startTime": "18:00",
            "sourceType": "official-schedule",
            "primarySource": "official",
            "url": "https://kawaiilab.asobisystem.com/live_information/detail/46689",
        }
        context = [
            {"id": group, "group": group, "url": "https://example.com/" + group}
            for group in ("CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR")
        ]
        corrected, report = apply_known_corrections([*context, collected, generic_schedule])
        row = next(item for item in corrected if item.get("id") == "collector-free-live")
        self.assertEqual("KAWAII LAB. ファンクラブ限定フリーライブ", row["title"])
        self.assertEqual(row["title"], row["eventTitle"])
        schedule_row = next(
            item for item in corrected if item.get("id") == "official-schedule-free-live"
        )
        self.assertEqual(row["title"], schedule_row["title"])
        self.assertEqual(row["eventTitle"], schedule_row["eventTitle"])
        self.assertEqual(1, report["kawaiilabFcFreeLiveOffersUpdated"])

        public, _ = build_public_events(corrected)
        free_live = [item for item in public if item.get("eventDate") == "2026-11-06"]
        self.assertEqual(1, len(free_live))
        self.assertEqual("KAWAII LAB. ファンクラブ限定フリーライブ", free_live[0]["title"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["kawaiilabFcFreeLiveOffersUpdated"])

    def test_kawaiilab_free_live_upgrades_single_candy_route_without_duplication(self):
        legacy = {
            "id": "known-kawaiilab-fc-free-live-20261106",
            "group": "KAWAII LAB.合同",
            "participants": ["CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR"],
            "title": "KAWAII LAB. ファンクラブ限定フリーライブ",
            "eventTitle": "KAWAII LAB. ファンクラブ限定フリーライブ",
            "eventDate": "2026-11-06",
            "eventDates": ["2026-11-06"],
            "venue": "東京都 東京ガーデンシアター",
            "startTime": "18:00",
            "ticketType": "FC先行",
            "applyStart": "2026-10-24T12:00",
            "applyEnd": "2026-10-26T23:59",
            "url": "https://candytune.asobisystem.com/news/detail/93706",
        }
        context = [
            {"id": group, "group": group, "url": "https://example.com/" + group}
            for group in ("CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR")
        ]
        corrected, report = apply_known_corrections([*context, legacy])
        rows = [row for row in corrected if "ファンクラブ限定フリーライブ" in str(row.get("title") or "")]
        self.assertEqual(1, len(rows))
        self.assertEqual(5, len(rows[0]["offers"]))
        self.assertNotIn("applyStart", rows[0])
        self.assertEqual(1, report["kawaiilabFcFreeLiveOffersUpdated"])

    def test_fruits_joy_fc_window_merges_into_the_known_performance(self):
        from performance_entities import build_public_events

        seed = {
            "id": "joy-performance",
            "group": "FRUITS ZIPPER",
            "title": "FRUITS ZIPPER FANCLUB LIVE -じょい！×３-",
            "eventDate": "2026-11-08",
            "venue": "東京都 東京ガーデンシアター",
            "openTime": "13:30",
            "startTime": "15:00",
            "ticketType": "現在受付なし",
            "applicationStatus": "none",
            "url": "https://fruitszipper.asobisystem.com/news/detail/93201",
            "eventScope": "kawaii-lab",
        }
        corrected, report = apply_known_corrections([seed])
        self.assertEqual(1, report["fruitsJoyFcOfferAdded"])
        offer_rows = [row for row in corrected if row.get("id") == "known-fruits-joy-fc-offer-20261108"]
        self.assertEqual(1, len(offer_rows))
        self.assertEqual("2026-10-24T12:00", offer_rows[0]["applyStart"])
        self.assertEqual("2026-10-27T23:59", offer_rows[0]["applyEnd"])
        self.assertEqual(
            "https://fruitszipper.asobisystem.com/news/detail/93670",
            offer_rows[0]["applicationWindowSource"],
        )

        public, _ = build_public_events(corrected)
        joy = next(row for row in public if row.get("eventDate") == "2026-11-08")
        self.assertEqual(1, len(joy["offers"]))
        self.assertEqual("FC先行", joy["offers"][0]["ticketType"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["fruitsJoyFcOfferAdded"])

    def test_sweetest_story_observed_parts_have_consistent_external_scope_and_verified_times(self):
        source = "https://sweetsteady.asobisystem.com/news/detail/92529"
        rows = [
            {"id": "observed-1", "group": "SWEET STEADY",
             "eventDate": "2026-11-15",
             "eventTitle": "SWEET STEADYのSWEETEST STORY 第1部",
             "venue": "東京都 お台場特設会場（フジテレビ湾岸スタジオ）",
             "openTime": "14:00", "startTime": "15:00",
             "schedule": [{"date": "2026-11-15", "startTime": "18:00", "openTime": "17:00"}],
             "url": source, "eventScope": "external", "ticketType": "現在受付なし"},
            {"id": "observed-2", "group": "SWEET STEADY",
             "eventDate": "2026-11-15",
             "eventTitle": "SWEET STEADYのSWEETEST STORY 第2部",
             "venue": "東京都 お台場特設会場（フジテレビ湾岸スタジオ）",
             "openTime": "17:00", "startTime": "18:00", "url": source,
             "eventScope": "kawaii-lab", "ticketType": "SWEET STEADY FC先行",
             "applyStart": "2026-10-15T10:00", "applyEnd": None},
        ]
        corrected, report = apply_known_corrections(rows)
        self.assertEqual(0, report["sweetestStoryPerformancesAdded"])
        kept = [r for r in corrected if r["id"].startswith("observed-")]
        self.assertEqual(2, len(kept))
        self.assertTrue(all(r["eventScope"] == "external" for r in kept))
        self.assertEqual({"15:00", "18:00"}, {r["startTime"] for r in kept})
        self.assertTrue(all(r["schedule"][0]["startTime"] == r["startTime"] for r in kept))
        self.assertEqual({"SWEET STEADY FC先行"}, {r["ticketType"] for r in kept})
        self.assertEqual({"2026-10-15T10:00"}, {r["applyStart"] for r in kept})
        self.assertEqual({"2026-10-18T23:59"}, {r["applyEnd"] for r in kept})
        # Archive must retain TWO separate ended-sale rows, not just the
        # evening show and not a duplicated single performance.
        import archive_ticket_history as ticket_history
        registry = {
            "version": 1,
            "sources": {"group-official": {"kind": "official", "publishPolicy": "direct"}},
            "hostRules": {"sweetsteady.asobisystem.com": "group-official"},
        }
        history = ticket_history.archive_payload(
            {"events": kept}, {"entries": []}, registry, "2026-10-26T00:00:00+09:00",
        )
        self.assertEqual({"15:00", "18:00"}, {r["startTime"] for r in history["entries"]})
        self.assertTrue(all(r["publishable"] for r in history["entries"]))
        self.assertEqual(2, len(history["entries"]))
        again, _ = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)

    def test_sweetest_story_keeps_two_future_starts_after_reception_ends(self):
        seed = {"id": "sweet", "group": "SWEET STEADY", "url": "https://sweetsteady.asobisystem.com/"}
        corrected, report = apply_known_corrections([seed])
        rows = [e for e in corrected if str(e.get("id")).startswith("known-sweetest-story")]
        self.assertEqual(report["sweetestStoryPerformancesAdded"], 2)
        self.assertEqual({(r["openTime"], r["startTime"]) for r in rows}, {("14:00", "15:00"), ("17:00", "18:00")})
        self.assertTrue(all(r["eventDate"] == "2026-11-15" and r["applyEnd"] == "2026-10-18T23:59" for r in rows))
        self.assertTrue(all(r["eventScope"] == "external" for r in rows))
        again, report = apply_known_corrections(corrected)
        self.assertEqual(again, corrected)
        self.assertEqual(report["sweetestStoryPerformancesAdded"], 0)
        # An actual collector occurrence replaces, rather than duplicates, one part.
        collected = {**rows[0], "id": "collector-part1"}
        corrected, report = apply_known_corrections([seed, collected])
        self.assertEqual(report["sweetestStoryPerformancesAdded"], 1)
        self.assertEqual(len(corrected), 3)

    def test_sweetest_story_december_keeps_two_parts_and_fc_offer(self):
        rows = [
            {
                "id": "schedule-first", "group": "SWEET STEADY",
                "title": "有料公開収録『SWEET STEADYのSWEETEST STORY』",
                "eventDate": "2026-12-26", "openTime": "14:30", "startTime": "15:30",
                "venue": "東京都 お台場特設会場(フジテレビ湾岸スタジオ)",
                "url": "https://sweetsteady.asobisystem.com/live_information/detail/47682",
                "ticketType": "現在受付なし", "applicationStatus": "none",
            },
            {
                "id": "news-second", "group": "SWEET STEADY",
                "title": "2026年12月26日「SWEET STEADYのSWEETEST STORY」開催決定!",
                "eventDate": "2026-12-26", "openTime": "17:30", "startTime": "18:30",
                "venue": "お台場特設会場(フジテレビ湾岸スタジオ)",
                "url": "https://sweetsteady.asobisystem.com/news/detail/96557",
                "ticketType": "SWEET STEADY FC先行",
                "applyStart": "2026-11-20T07:30", "applyEnd": "2026-11-23T23:59",
            },
        ]
        corrected, report = apply_known_corrections(rows)
        parts = [row for row in corrected if row.get("eventDate") == "2026-12-26"]
        self.assertEqual(2, report["sweetestStoryDecemberOffersFixed"])
        self.assertEqual({"15:30", "18:30"}, {row["startTime"] for row in parts})
        self.assertEqual({"第1部", "第2部"}, {row["title"].split()[-1] for row in parts})
        self.assertTrue(all(row["ticketType"] == "SWEET STEADY FC先行" for row in parts))
        self.assertTrue(all(row["applyStart"] == "2026-11-20T07:30" for row in parts))
        self.assertTrue(all(row["applyEnd"] == "2026-11-23T23:59" for row in parts))
        self.assertTrue(all(row["applicationWindowVerified"] for row in parts))
        self.assertTrue(all(row.get("applicationStatus") != "none" for row in parts))
        self.assertTrue(all(row["eventScope"] == "kawaii-lab" for row in parts))
        self.assertEqual(
            {
                "https://sweetsteady.asobisystem.com/feature/c096a1bd2a9d62d9f69bffa83187e511?_normalbrowse_=1",
                "https://sweetsteady.asobisystem.com/feature/c5e90b25a00125a27f203ce0ea10ffa3?_normalbrowse_=1",
            },
            {next(url for url in row["urls"] if "/feature/" in url) for row in parts},
        )
        from performance_entities import build_public_events
        public, _ = build_public_events(corrected)
        self.assertEqual(4, report["sweetestStoryDecemberPromoterOffersAdded"])
        actual = {
            (event["startTime"], o["ticketType"]): (o["url"], o["applyEnd"], o.get("resultDate"))
            for event in public for o in event.get("offers", [])
            if event.get("eventDate") == "2026-12-26"
        }
        for start, suffix, end in (("15:30", "1st", "16:00"), ("18:30", "2nd", "16:00")):
            url = f"https://livepocket.jp/e/sweetest_story_261226_{suffix}"
            self.assertEqual(
                (url, "2026-12-06T23:59", "2026-12-10T18:00"),
                actual[start, "オフィシャル先行（抽選）"],
            )
            self.assertEqual(
                (url, f"2026-12-26T{end}", None), actual[start, "一般発売（先着）"],
            )
            self.assertIn((start, "SWEET STEADY FC先行"), actual)
        self.assertEqual(6, len(actual))
        # A rebase that mixes nested offers must not expose the matinee
        # application link on the evening show (including same-window sales).
        part1 = next(row for row in parts if row["startTime"] == "15:30")
        part2 = next(row for row in parts if row["startTime"] == "18:30")
        contaminated = [{**row, "offers": [*row["offers"], *part1["offers"]]}
                        if row is part2 else row for row in corrected]
        repaired, repaired_report = apply_known_corrections(contaminated)
        self.assertEqual(corrected, repaired)
        self.assertEqual(2, repaired_report["sweetestStoryDecemberWrongPartOffersRemoved"])
        # A stale 19:00 offer from the promoter's generic rule must be
        # replaced by the 16:00 cutoff shown in the LivePocket widget.
        old_part2 = [{**row, "offers": [
            {**o, "applyEnd": "2026-12-26T19:00",
             "deadlineSource": "https://sweeteststory.jp/"}
            if o["sourceRowId"].endswith("-general") else o
            for o in row["offers"]
        ]} if row is part2 else row for row in corrected]
        repaired, repaired_report = apply_known_corrections(old_part2)
        self.assertEqual(corrected, repaired)
        self.assertEqual(1, repaired_report["sweetestStoryDecemberSellerWindowsFixed"])
        evening = next(row for row in repaired if row["startTime"] == "18:30")
        (general,) = [o for o in evening["offers"] if "一般" in o["ticketType"]]
        self.assertEqual(general["url"], general["deadlineSource"])
        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["sweetestStoryDecemberOffersFixed"])

    def test_sweetest_story_december_repairs_nested_time_and_removes_duplicate(self):
        news = "https://sweetsteady.asobisystem.com/news/detail/96557"
        schedule = "https://sweetsteady.asobisystem.com/live_information/detail/47682"
        rows = [
            {
                "id": "part1", "group": "SWEET STEADY",
                "title": "SWEET STEADYのSWEETEST STORY 第1部",
                "eventDate": "2026-12-26", "openTime": "14:30", "startTime": "15:30",
                "schedule": [{"date": "2026-12-26", "openTime": "14:30", "startTime": "15:30"}],
                "url": schedule, "ticketType": "SWEET STEADY FC先行",
            },
            {
                "id": "stale-top-level", "group": "SWEET STEADY",
                "title": "SWEET STEADYのSWEETEST STORY 第1部",
                "eventDate": "2026-12-26", "openTime": "14:30", "startTime": "15:30",
                "schedule": [{"date": "2026-12-26", "openTime": "17:30", "startTime": "18:30"}],
                "url": news, "ticketType": "現在受付なし",
            },
            {
                "id": "existing-part2", "group": "SWEET STEADY",
                "title": "SWEET STEADYのSWEETEST STORY 第2部",
                "eventDate": "2026-12-26", "openTime": "17:30", "startTime": "18:30",
                "schedule": [{"date": "2026-12-26", "openTime": "17:30", "startTime": "18:30"}],
                "url": news, "ticketType": "SWEET STEADY FC先行",
            },
        ]

        corrected, report = apply_known_corrections(rows)
        parts = [row for row in corrected if row.get("eventDate") == "2026-12-26"]
        self.assertEqual(2, len(parts))
        self.assertEqual(1, report["sweetestStoryDecemberDuplicatesRemoved"])
        self.assertEqual(
            {("第1部", "14:30", "15:30"), ("第2部", "17:30", "18:30")},
            {
                (row["title"].split()[-1], row["openTime"], row["startTime"])
                for row in parts
            },
        )
        self.assertTrue(
            all(row["schedule"][0]["startTime"] == row["startTime"] for row in parts)
        )
        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["sweetestStoryDecemberDuplicatesRemoved"])

    def test_candy_birthdays_fill_missing_facts_and_merge_without_losing_sales(self):
        from performance_entities import build_public_events
        for day, person, news, central in (("2026-12-03", "村川緋杏", "92278", "92965"), ("2026-12-16", "福山梨乃", "91454", "92964")):
            annual = {"id": "annual", "group": "CANDY TUNE", "eventDate": day,
                      "title": "CANDY TUNE " + person + " 生誕祭 2026",
                      "venue": None, "startTime": None, "eventScope": "kawaii-lab",
                      "url": "https://candytune.asobisystem.com/news/detail/" + news,
                      "ticketType": "FC先行", "applyStart": "2026-10-02T18:00", "applyEnd": "2026-10-07T23:59"}
            fc = {**annual, "id": "central", "url": "https://kawaiilab.asobisystem.com/news/detail/" + central,
                  "ticketType": "KAWAII LAB. FC先行", "applyStart": "2026-10-17T18:00", "applyEnd": "2026-10-22T23:59",
                  "schedule": [{"date": day, "venue": None}]}
            known = {**annual, "id": "known", "venue": "SGCホール有明", "openTime": "17:30", "startTime": "19:00"}
            corrected, report = apply_known_corrections([annual, fc, known])
            self.assertEqual(report["candyBirthdayFactsFilled"], 2)
            self.assertIsNone(annual["venue"])
            self.assertEqual(fc["applyEnd"], corrected[1]["applyEnd"])
            self.assertEqual("19:00", corrected[1]["schedule"][0]["startTime"])
            public, _ = build_public_events(corrected)
            self.assertEqual(len(public), 1)
            self.assertEqual(set(public[0]["sourceRowIds"]), {"annual", "central", "known"})
            self.assertEqual(len(public[0]["offers"]), 2)
            self.assertEqual(public[0]["startTime"], "19:00")
            again, report = apply_known_corrections(corrected)
            self.assertEqual(again, corrected)
            self.assertEqual(report["candyBirthdayFactsFilled"], 0)

    def test_candy_birthday_facts_do_not_override_conflicts_or_unknown_sources(self):
        row = {"id": "test", "group": "CANDY TUNE", "eventDate": "2026-12-03", "title": "村川緋杏 生誕祭 2026",
               "url": "https://candytune.asobisystem.com/news/detail/92278"}
        for changes in ({"startTime": "20:00"}, {"venue": "別会場"}, {"eventDate": "2026-12-04"},
                        {"group": "CUTIE STREET"}, {"url": "https://candytune.asobisystem.com/news/detail/99999"},
                        {"schedule": [{"date": "2026-12-03", "startTime": "15:00"}]},
                        {"eventDates": ["2026-12-03", "2026-12-04"]}):
            original = {**row, **changes}
            corrected, report = apply_known_corrections([original])
            self.assertEqual(corrected, [original])
            self.assertEqual(report["candyBirthdayFactsFilled"], 0)

    def test_joy_live_occurrence_stays_schedule_only_and_verified_offer_is_separate(self):
        seed = {"id": "fruits-official", "group": "FRUITS ZIPPER", "eventDate": "2026-10-26",
                "url": "https://fruitszipper.asobisystem.com/feature/2026tour_autumn"}
        events, report = apply_known_corrections([seed])
        joy = [e for e in events if e.get("id") == "known-fruits-joy-fanclub-live-20261108"]
        self.assertEqual(1, len(joy))
        self.assertEqual("2026-11-08", joy[0]["eventDate"])
        self.assertEqual("15:00", joy[0]["startTime"])
        self.assertNotIn("applyStart", joy[0])
        self.assertNotIn("applyEnd", joy[0])
        self.assertEqual("none", joy[0]["applicationStatus"])
        self.assertEqual(1, report["fruitsJoyFanclubLiveAdded"])
        offer = [e for e in events if e.get("id") == "known-fruits-joy-fc-offer-20261108"]
        self.assertEqual(1, len(offer))
        self.assertEqual("2026-10-24T12:00", offer[0]["applyStart"])
        self.assertEqual("2026-10-27T23:59", offer[0]["applyEnd"])
        again, report = apply_known_corrections(events)
        self.assertEqual(events, again)
        self.assertEqual(0, report["fruitsJoyFanclubLiveAdded"])
        self.assertEqual(0, report["fruitsJoyFcOfferAdded"])

    def test_joy_live_does_not_duplicate_a_collector_row(self):
        source = {"id": "collected-joy", "group": "FRUITS ZIPPER", "eventDate": "2026-11-08",
                  "title": "FRUITS ZIPPER FANCLUB LIVE -じょい！×３-",
                  "url": "https://fruitszipper.asobisystem.com/news/detail/93201",
                  "applyStart": "2026-10-21T12:00"}
        corrected, report = apply_known_corrections([source])
        self.assertEqual(source, corrected[0])
        self.assertEqual(2, len(corrected))
        self.assertEqual("known-fruits-joy-fc-offer-20261108", corrected[1]["id"])
        self.assertEqual(0, report["fruitsJoyFanclubLiveAdded"])
        self.assertEqual(1, report["fruitsJoyFcOfferAdded"])

    def test_hiroshima_retained_lot_uses_each_official_occurrence(self):
        row = {"id": "old-pia-hiroshima", "group": "CUTIE STREET",
               "title": "CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-",
               "eventDate": "2026-11-14", "eventDates": ["2026-11-14", "2026-11-15"],
               "schedule": [{"date": "2026-11-14", "venue": None}, {"date": "2026-11-15", "venue": None}],
               "venue": "複数会場（全2公演）", "openTime": "16:00", "startTime": "16:00",
               "ticketType": "現在受付なし", "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=88970"}
        corrected, report = apply_known_corrections([row])
        self.assertEqual(1, report["cutieHiroshimaPiaFixed"])
        event = corrected[0]
        self.assertEqual(["18:00", "16:30"], [r["startTime"] for r in event["schedule"]])
        self.assertTrue(all(r["venue"] == "広島県 広島グリーンアリーナ" for r in event["schedule"]))
        self.assertEqual(row["id"], event["id"])
        self.assertEqual(row["url"], event["url"])
        from performance_entities import build_public_events
        official = {**event, "id": "official", "url": "https://cutiestreet.asobisystem.com/news/detail/92733",
                    "ticketType": "アップグレード抽選", "applyEnd": "2026-10-20T23:59"}
        public, _ = build_public_events([event, official])
        self.assertEqual(2, len(public))
        self.assertEqual({"18:00", "16:30"}, {e["startTime"] for e in public})
        self.assertTrue(all(e["offers"][0]["applyEnd"] == "2026-10-20T23:59" for e in public))
        again, report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, report["cutieHiroshimaPiaFixed"])

    def test_hiroshima_repair_does_not_touch_a_different_lot_or_date(self):
        for lot, day in (("88971", "2026-11-14"), ("88970", "2026-12-14")):
            row = {"id": lot, "group": "CUTIE STREET", "eventDate": day,
                   "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=" + lot,
                   "startTime": "13:00"}
            corrected, report = apply_known_corrections([row])
            self.assertEqual(row, corrected[0])
            self.assertEqual(0, report["cutieHiroshimaPiaFixed"])

    def test_cutie_ig_current_pia_sale_uses_each_official_occurrence(self):
        row = {
            "id": "pia-ig-general",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-",
            "eventDate": "2026-11-28",
            "eventEndDate": "2026-11-29",
            "eventDates": ["2026-11-28", "2026-11-29"],
            "venue": "愛知県 IGアリーナ",
            "openTime": "16:00",
            "startTime": "18:00",
            "schedule": [
                {"date": "2026-11-28", "venue": "愛知県 IGアリーナ"},
                {"date": "2026-11-29", "venue": "愛知県 IGアリーナ"},
            ],
            "url": "https://t.pia.jp/pia/ticketInformation.do?eventCd=2635016&rlsCd=001",
        }
        corrected, report = apply_known_corrections([row])
        self.assertEqual(1, report["cutieIgFixed"])
        event = corrected[0]
        self.assertEqual(["18:00", "16:30"], [item["startTime"] for item in event["schedule"]])
        self.assertEqual(["16:00", "14:30"], [item["openTime"] for item in event["schedule"]])
        self.assertIn("https://cutiestreet.asobisystem.com/live_information/detail/40369", event["urls"])

        from performance_entities import build_public_events
        public, _ = build_public_events(corrected)
        self.assertEqual(
            [("2026-11-28", "18:00"), ("2026-11-29", "16:30")],
            sorted((item["eventDate"], item["startTime"]) for item in public),
        )

        again, report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(1, report["cutieIgFixed"])

    def test_cutie_ig_repair_does_not_touch_another_pia_sale(self):
        for url in (
            "https://t.pia.jp/pia/ticketInformation.do?eventCd=2635016&rlsCd=002",
            "https://t.pia.jp/pia/ticketInformation.do?eventCd=2635017&rlsCd=001",
        ):
            row = {
                "id": "pia-other",
                "group": "CUTIE STREET",
                "eventDate": "2026-11-29",
                "startTime": "16:30",
                "url": url,
            }
            corrected, report = apply_known_corrections([row])
            self.assertEqual([row], corrected)
            self.assertEqual(0, report["cutieIgFixed"])


    def test_cutie_makeup_notice_creates_two_showtimes_but_no_new_ticket_round(self):
        from apply_known_schedule_corrections import _reconcile_cutie_december_makeup_streams as enrich
        from performance_entities import build_public_events
        from build_schedule_snapshot import current_offer_rows, parse_moment

        notice = "https://x.com/CUTIE_STREET_/status/2130606638809936064"
        placeholder = dict(group="CUTIE STREET", eventDate="2026-12-10", startTime="13:00",
                           title="オンラインサイン会 振替", url=notice)
        past = dict(placeholder, eventDate="2026-11-20")
        other = dict(placeholder, url="https://sukisuki-shop.com/goods/6500000005987", startTime="15:00")
        fixed, count = enrich([placeholder, past, other])
        self.assertEqual(2, count)
        self.assertEqual((fixed, 0), enrich(fixed))
        self.assertIn(past, fixed)
        self.assertIn(other, fixed)
        self.assertNotIn(placeholder, fixed)
        events, _ = build_public_events([x for x in fixed if notice in x.get("urls", []) and x["eventDate"] == "2026-12-10"])
        self.assertEqual(["13:00", "14:30"], sorted(e["startTime"] for e in events))
        for event in events:
            self.assertIn(notice, event["urls"])
            self.assertFalse(event.get("applyStart") or event.get("applyEnd"))
            self.assertEqual([], current_offer_rows(event, parse_moment("2026-12-10T12:00")))
        early = next(e for e in events if e["startTime"] == "13:00")
        self.assertEqual("https://www.youtube.com/watch?v=mU7SaeNgE04", early["url"])
        late = next(e for e in events if e["startTime"] == "14:30")
        self.assertEqual("https://www.youtube.com/watch?v=kSJ8T57HBVE", late["url"])
        self.assertIn("佐野愛花／板倉可奈／増田彩乃", late["title"])

    def test_withdrawn_fruits_new_year_false_offer_is_removed_without_real_rounds(self):
        from apply_known_schedule_corrections import apply_known_corrections
        row = dict(id="false", group="FRUITS ZIPPER", eventDate="2027-01-16",
                   title="FRUITS ZIPPER 単独ライブ「お正月ZIPPER！2027」",
                   ticketType="チケット受付", url="https://fruitszipper.asobisystem.com/news/detail/99831",
                   sourceChannel="official-continuous", applyStart="2026-12-18", applyEnd="2027-01-03")
        annual = dict(row, id="annual", url="https://fruitszipper.asobisystem.com/news/detail/99774",
                      ticketType="年会費コース会員先行", applyEnd="2026-12-20T23:59")
        paid = dict(row, id="paid", url="https://fruitszipper.asobisystem.com/live_information/detail/48900",
                    ticketType="FC有料会員先行", applyEnd="2026-12-23T23:59")
        cleaned, report = apply_known_corrections([row, annual, paid])
        self.assertEqual(1, report["withdrawnFruitsNewYearOfferRemoved"])
        self.assertTrue({"annual", "paid"} <= {item["id"] for item in cleaned})
        self.assertNotIn("false", {item["id"] for item in cleaned})

    def test_dec20_online_benefit_times_are_scoped_and_dont_change_sales(self):
        from apply_known_schedule_corrections import _reconcile_dec20_online_benefit_times as fix
        day = "2026-12-20"
        def row(ident, group, goods, start):
            url = f"https://sukisuki-shop.com/goods/650000000{goods}"
            return dict(id=ident, group=group, eventCategory="online-benefit", eventDate=day,
                        url=url, startTime=start, schedule=[dict(date=day, startTime=start)],
                        offers=[dict(url=url, applyEnd="2026-12-20T18:00")])
        more = row("special-e77874535cd54629", "MORE STAR", 5949, "10:30")
        candy = row("special-bbba30600c15f3e2", "CANDY TUNE", 6015, "17:00")
        different = row("another", "MORE STAR", 5949, "10:30")
        self.assertEqual(fix([more, candy, different]), 2)
        self.assertEqual((more["endTime"], more["schedule"][0]["endTime"]), ("16:45:07", "16:45:07"))
        self.assertEqual((candy["startTime"], candy["schedule"][0]["startTime"]), ("17:30", "17:30"))
        self.assertEqual(candy["offers"][0]["applyEnd"], "2026-12-20T18:00")
        self.assertEqual((candy["endTime"], candy["schedule"][0]["endTime"]), ("20:30:29", "20:30:29"))
        same_canonical = row("special-1f0e5c7e36bfe26a", "CANDY TUNE", 6015, "17:30")
        self.assertEqual(1, fix([same_canonical]))
        self.assertEqual("20:30:29", same_canonical["endTime"])
        self.assertEqual("2026-12-27T23:59", same_canonical["publicViewingArchive"]["until"])
        self.assertNotIn("endTime", different)
        self.assertEqual(fix([more, candy, different]), 0)

    def test_dec15_online_benefit_viewing_has_no_sale_and_survives_collector_drop(self):
        from datetime import datetime
        from copy import deepcopy
        from apply_known_schedule_corrections import _attach_dec15_online_benefit_viewing as attach

        day = "2026-12-15"
        sweet, risa = ("https://sukisuki-shop.com/goods/650000000" + n for n in ("5946", "5988"))
        facts = dict(eventDate=day, startTime="15:00", entityType="special-event", eventCategory="online-benefit")
        one = dict(facts, group="SWEET STEADY", title="クリスマス オンライン特典会",
                   url=sweet, offers=[dict(url=sweet, applyEnd=day+"T15:00")])
        two = dict(facts, group="CUTIE STREET", title="古澤里紗 生誕 オンライン特典会",
                   url=risa, offers=[dict(url=risa, applyEnd=day+"T15:00")])
        other = dict(deepcopy(two), eventDate="2026-12-16")
        original_offers = [deepcopy(event["offers"]) for event in (one, two)]
        self.assertEqual(2, attach([one, two, other]))
        self.assertEqual(original_offers, [event["offers"] for event in (one, two)])
        self.assertNotIn("publicViewingArchive", other)
        self.assertTrue(one["publicViewingArchive"]["url"].endswith("kq76OEUHOvw"))
        self.assertTrue(two["publicViewingArchive"]["url"].endswith("J8CzHtImBoE"))
        self.assertEqual("2026-12-22T23:59", one["publicViewingArchive"]["until"])
        self.assertEqual("2026-12-22T15:00", two["publicViewingArchive"]["until"])
        self.assertEqual(0, attach([one, two]))
        recovered = []
        self.assertEqual(2, attach(recovered, datetime.fromisoformat("2026-12-16T10:00+09:00")))
        self.assertTrue(all(r["applicationDisplayMode"] == "schedule-only" and r["offers"] == []
                            for r in recovered))
        self.assertEqual(1, attach([], datetime.fromisoformat("2026-12-22T15:01+09:00")))
        self.assertEqual(0, attach([], datetime.fromisoformat("2026-12-23T00:00+09:00")))

    def test_dec17_cutie_online_viewing_does_not_extend_bingo_sales(self):
        from datetime import datetime
        from apply_known_schedule_corrections import _attach_dec17_cutie_online_benefit_viewing as attach

        product = "https://sukisuki-shop.com/goods/6500000005952"
        offer = dict(url=product, applyEnd="2026-12-17T13:30")
        event = dict(group="CUTIE STREET", eventDate="2026-12-17", startTime="12:30",
                     entityType="special-event", eventCategory="online-benefit",
                     title="CUTIE STREET クリスマス オンライン特典会", url=product, offers=[offer.copy()])
        lookalike = dict(event, url="https://example.com/other")
        self.assertEqual(1, attach([event, lookalike], datetime.fromisoformat("2026-12-17T13:00+09:00")))
        self.assertEqual([offer], event["offers"])
        self.assertNotIn("publicViewingArchive", lookalike)
        archive = event["publicViewingArchive"]
        self.assertTrue(archive["url"].endswith("5b52m3axCUQ"))
        self.assertEqual("2026-12-24T12:30", archive["until"])
        recovered = []
        self.assertEqual(1, attach(recovered, datetime.fromisoformat("2026-12-18T10:00+09:00")))
        self.assertEqual([], recovered[0]["offers"])
        self.assertEqual(archive, recovered[0]["publicViewingArchive"])
        self.assertEqual(0, attach([], datetime.fromisoformat("2026-12-24T12:31+09:00")))

    def test_fruits_dec17_viewing_does_not_leak_to_second_session_or_old_lottery(self):
        from datetime import datetime
        from apply_known_schedule_corrections import _attach_dec17_fruits_online_benefit_viewing as attach
        product = "https://sukisuki-shop.com/goods/6500000005941"
        offer = dict(url=product, applyEnd="2026-12-17T17:00")
        day1 = dict(group="FRUITS ZIPPER", eventDate="2026-12-17", startTime="16:00",
                    title="FRUITS ZIPPER クリスマス オンライン特典会", entityType="special-event",
                    eventCategory="online-benefit", url=product, offers=[offer.copy()])
        day2 = dict(day1, eventDate="2026-12-18", startTime="12:00",
                    offers=[dict(offer,applyEnd="2026-12-18T16:00")])
        wrong_goods = dict(day1, url=product.replace("5941","5940"))
        self.assertEqual(1, attach([day1, day2, wrong_goods]))
        self.assertEqual([offer], day1["offers"])
        self.assertNotIn("publicViewingArchive", day2)
        self.assertNotIn("publicViewingArchive", wrong_goods)
        self.assertEqual("2026-12-24T23:59", day1["publicViewingArchive"]["until"])
        self.assertTrue(day1["publicViewingArchive"]["url"].endswith("mgnc9XRN2gU"))
        recovered = []
        self.assertEqual(1, attach(recovered, datetime.fromisoformat("2026-12-18T16:00+09:00")))
        self.assertEqual([], recovered[0]["offers"])
        self.assertEqual(day1["publicViewingArchive"], recovered[0]["publicViewingArchive"])
        self.assertEqual(0, attach([], datetime.fromisoformat("2026-12-25T00:00+09:00")))

    def test_fruits_dec18_exact_viewing_does_not_reopen_ticket_sale(self):
        from datetime import datetime
        from apply_known_schedule_corrections import _attach_dec18_fruits_online_benefit_viewing as attach
        goods = "https://sukisuki-shop.com/goods/6500000005941"
        offer = dict(url=goods, applyEnd="2026-12-18T13:30")
        day2 = dict(group="FRUITS ZIPPER", eventDate="2026-12-18", startTime="12:00",
                    title="FRUITS ZIPPER クリスマス オンライン特典会", entityType="special-event",
                    eventCategory="online-benefit", url=goods, offers=[offer.copy()])
        day1 = dict(day2, eventDate="2026-12-17", startTime="16:00")
        self.assertEqual(1, attach([day1, day2]))
        self.assertEqual([offer], day2["offers"])
        self.assertNotIn("publicViewingArchive", day1)
        self.assertEqual("2026-12-25T23:59", day2["publicViewingArchive"]["until"])
        self.assertTrue(day2["publicViewingArchive"]["url"].endswith("p4HeNyRVGIo"))
        self.assertEqual(0, attach([], datetime.fromisoformat("2026-12-26T00:00+09:00")))

    def test_arai_viewing_does_not_reopen_two_ended_lotteries(self):
        from datetime import datetime
        from apply_known_schedule_corrections import _attach_arai_online_benefit_viewing as attach
        goods = "https://sukisuki-shop.com/goods/6500000006011"
        offer = dict(url=goods, applyEnd="2026-12-16T23:59", paymentEnd="2026-12-18T18:00")
        row = dict(id="special-e2d229e2134b641b", group="MORE STAR", eventDate="2026-12-18",
                   startTime="18:00", url=goods, offers=[offer.copy()])
        wrong = dict(row, group="CUTIE STREET")
        self.assertEqual(1, attach([row, wrong]))
        self.assertNotIn("publicViewingArchive", wrong)
        self.assertEqual([offer], row["offers"])
        archive = row["publicViewingArchive"]
        self.assertEqual("2026-12-18T18:00", archive["since"])
        self.assertEqual("2026-12-25T23:59", archive["until"])
        self.assertTrue(archive["url"].endswith("ElRbRDSs9uQ"))
        retained = []
        self.assertEqual(1, attach(retained, datetime.fromisoformat("2026-12-24T19:00+09:00")))
        self.assertEqual([], retained[0]["offers"])
        self.assertEqual(0, attach([], datetime.fromisoformat("2026-12-26T00:00+09:00")))

    def test_secret_code_ppv_survives_aged_out_venue_and_preserves_distinct_dates(self):
        from apply_known_schedule_corrections import _attach_fruits_secret_code_tokyo_ppv as attach
        other = dict(group="FRUITS ZIPPER", title="Secret Code", eventDate="2026-11-14")
        venue = dict(group="FRUITS ZIPPER", title="Secret Code", eventDate="2026-11-15",
                     ticketType="会場当日券")
        events = [other.copy(), venue.copy()]
        self.assertEqual(1, attach(events, as_of="2026-12-26T15:00"))
        self.assertEqual([other, venue], events[:2])
        offer = events[2]
        self.assertEqual("https://www.mellow-fan.com/ppv/Secret_Code", offer["url"])
        self.assertEqual(("2026-11-15", "16:00", "17:30"),
                         (offer["eventDate"], offer["openTime"], offer["startTime"]))
        self.assertEqual(("2026-12-23T21:00", "2027-01-24T20:00", "2027-01-24T23:59"),
                         (offer["applyStart"], offer["applyEnd"], offer["archiveViewEnd"]))
        from performance_entities import build_public_events
        from build_schedule_snapshot import current_offer_rows, parse_moment
        public, _ = build_public_events([offer])
        self.assertEqual(1, len(public))
        self.assertEqual(1, len(current_offer_rows(public[0], parse_moment("2026-12-26T15:00"))))
        self.assertEqual([], current_offer_rows(public[0], parse_moment("2027-01-24T20:01")))
        self.assertEqual(0, attach(events, as_of="2027-01-24T20:00"))
        self.assertEqual(0, attach([], as_of="2027-01-24T20:01"))

    def test_snow_sparkle_ppv_is_only_tokyo_and_keeps_separate_purchase_and_viewing_cutoffs(self):
        from apply_known_schedule_corrections import _attach_sweet_snow_sparkle_tokyo_ppv as attach
        seller = "https://www.mellow-fan.com/ppv/Snow_Sparkle"
        day = "2026-12-18"
        other = dict(group="SWEET STEADY", title="Snow Sparkle", eventDate="2026-12-06")
        counter = dict(group="SWEET STEADY", title="Snow Sparkle", eventDate=day, ticketType="会場当日券")
        events = [other.copy(), counter.copy()]
        self.assertEqual(0, attach(events, as_of="2026-12-18T18:00"))
        self.assertEqual(1, attach(events, as_of="2026-12-18T18:00", allow_missing_anchor=True))
        self.assertEqual([other, counter], events[:2])
        offer = events[2]
        self.assertEqual((seller, day, "18:30"), (offer["url"], offer["eventDate"], offer["startTime"]))
        self.assertEqual(("2026-12-17T17:00", "2027-01-10T20:00", "2027-01-10T23:59"),
                         (offer["applyStart"], offer["applyEnd"], offer["archiveViewEnd"]))
        self.assertEqual(0, attach(events, as_of="2027-01-10T20:00"))
        self.assertEqual(0, attach([], as_of="2027-01-10T20:01"))

    def test_shiraishi_benefit_viewing_is_not_a_ticket_offer(self):
        from copy import deepcopy
        from apply_known_schedule_corrections import _attach_shiraishi_online_benefit_viewing as attach
        from build_schedule_snapshot import current_offer_rows, parse_moment

        day = "2026-12-10"
        seller = "https://sukisuki-shop.com/goods/6500000005936"
        video = "https://www.youtube.com/watch?v=5AsLFJdaSeI"
        venue = "オンライン（SUKISUKI）"
        row = dict(group="SWEET STEADY", eventDate=day, entityType="special-event",
                   eventCategory="online-benefit", title="白石まゆみ 生誕 オンライン特典会",
                   url=seller, urls=[seller], venue=venue, startTime="15:00", venues=[venue],
                   schedule=[dict(date=day, venue=venue, startTime="15:00")],
                   offers=[dict(url=seller, provider="sukisuki", ticketType="先着販売",
                                applyStart="2026-12-09T15:00", applyEnd=day + "T15:00")])
        other = dict(deepcopy(row), eventDate="2026-12-08")
        before = deepcopy(row)
        self.assertEqual(1, attach([row, other]))
        self.assertEqual(video, row["url"])
        self.assertEqual([video, seller], row["urls"])
        self.assertEqual("オンライン（SWEET STEADY YouTube）", row["schedule"][0]["venue"])
        self.assertEqual(before["offers"], row["offers"])
        self.assertEqual(seller, other["url"])
        self.assertEqual(1, len(current_offer_rows(row, parse_moment(day + "T14:59"))))
        self.assertEqual([], current_offer_rows(row, parse_moment(day + "T15:01")))
        self.assertEqual(0, attach([row, other]))

    def test_tgc_spring_runway_keeps_five_future_rounds_and_separate_vendors(self):
        from apply_known_schedule_corrections import _reconcile_tgc_spring_runway
        from build_schedule_snapshot import current_offer_rows, parse_moment

        event = dict(id="tgc", group="CANDY TUNE", title="「マイナビ TGC 2027 S/S」",
                     eventDate="2027-03-06", eventScope="external",
                     venue="東京都 国立代々木競技場 第一体育館", openTime="12:00", startTime="14:00",
                     url="https://candytune.asobisystem.com/live_information/detail/47659")
        before = dict(event, id="unrelated", eventDate="2027-03-07")
        unrelated = dict(before)
        self.assertEqual(1, _reconcile_tgc_spring_runway([event, unrelated], as_of="2026-12-09T22:00"))
        self.assertEqual(before, unrelated)
        self.assertEqual(0, _reconcile_tgc_spring_runway([event], as_of="2026-12-09T22:00"))
        self.assertEqual("マイナビ TGC 2027 S/S（カワラボ5組スペシャルライブ／モデル出演：立花琴未・櫻井優衣・鎮西寿々歌）", event["displayTitle"])
        self.assertEqual("KAWAII LAB.合同", event["group"])
        self.assertEqual(["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR"], event["participants"])
        self.assertIn("https://tgc.girlswalker.com/27ss/artist/", event["performanceFactSources"])
        self.assertIn("https://tgc.girlswalker.com/27ss/model/", event["performanceFactSources"])
        self.assertEqual("external", event["eventScope"])
        public, _ = build_public_events([event])
        self.assertEqual(1, len(public))
        entity = public[0]
        offers = entity["offers"]
        official = dict(id="official-cutie-tgc", group="CUTIE STREET", sourceType="official-schedule",
                        title="第44回 マイナビ 東京ガールズコレクション 2027 SPRING / SUMMER",
                        eventDate="2027-03-06", venue="国立代々木競技場 第一体育館", startTime="14:00",
                        url="https://cutiestreet.asobisystem.com/live_information/detail/99999",
                        urls=["https://tgc.girlswalker.com/27ss/"])
        distinct = dict(official, id="separate-artist-time", startTime="16:00")
        rows = [event, official, distinct]
        self.assertEqual(1, _reconcile_tgc_spring_runway(rows, as_of="2026-12-09T22:00"))
        self.assertEqual([event, distinct], rows)
        self.assertIn(official["url"], event["performanceFactSources"])
        self.assertEqual(0, _reconcile_tgc_spring_runway(rows, as_of="2026-12-09T22:00"))
        self.assertEqual(12, len(offers))
        active = dict((o["ticketType"], state) for o, state in current_offer_rows(entity, parse_moment("2026-12-09T22:00")))
        self.assertEqual(6, len(active))
        self.assertEqual("受付中", active["TGC CARD先行（先着）"])
        self.assertEqual("受付予定", active["TGC公式LINE先行第一弾（抽選）"])
        line = [o for o in offers if "LINE先行" in o["ticketType"]]
        self.assertEqual(["2026-12-19T23:59", "2027-01-11T23:59"], sorted(o["applyEnd"] for o in line))
        general = [o for o in offers if "一般販売（先着）" in o["ticketType"]]
        self.assertEqual(2, len({o["url"] for o in general}))
        self.assertTrue(all(o["applyStart"] == "2027-01-23T10:00" and not o.get("applyEnd") for o in general))

    def test_tgc_spring_card_sellout_updates_existing_round_and_keeps_other_vendors(self):
        from copy import deepcopy
        from apply_known_schedule_corrections import _reconcile_tgc_spring_runway
        from build_schedule_snapshot import current_offer_rows, parse_moment

        seller = "https://www.aeon.co.jp/campaign/lp/tgc/ticket_presale/"
        label = "TGC CARD先行（先着）"
        row = dict(id="tgc", group="CANDY TUNE", title="マイナビ TGC 2027 S/S",
                   eventDate="2027-03-06", venue="国立代々木競技場 第一体育館",
                   url="https://candytune.asobisystem.com/live_information/detail/47659")
        old = dict(sourceRowId="tgc-spring-20270306-card", ticketType=label, url=seller,
                   applyStart="2026-11-28T10:00", applyEnd=None, applicationStatus="open")
        checked = "2027-01-01T03:55"
        for existing in ([], [old]):
            event = dict(row, offers=existing)
            self.assertEqual(1, _reconcile_tgc_spring_runway([event], as_of=checked))
            unchanged = deepcopy(event)
            self.assertEqual(0, _reconcile_tgc_spring_runway([event], as_of=checked))
            self.assertEqual(unchanged, event)
            public, _ = build_public_events([event])
            show, = public
            self.assertEqual(12, len(show["offers"]))
            card, = [o for o in show["offers"] if o["ticketType"] == label]
            self.assertEqual("sold_out", card["applicationStatus"])
            self.assertFalse(card.get("applyEnd"))
            self.assertIn(seller, card["urls"])
            self.assertTrue(any(u.endswith("/20261225/images/price_event-01_sp.png") for u in card["urls"]))
            active = {o["ticketType"]: state for o, state in current_offer_rows(show, parse_moment(checked))}
            self.assertNotIn(label, active)
            self.assertEqual(4, len(active))
            self.assertTrue(all(s == "受付予定" for s in active.values()))
            self.assertTrue({"ticket board 一般販売（先着）", "d ticket 一般販売（先着）"} <= active.keys())
        self.assertEqual("open", old["applicationStatus"])

    def test_tgc_spring_merged_schedule_restores_times_and_separate_premium_upgrade(self):
        from apply_known_schedule_corrections import _reconcile_tgc_spring_runway
        from build_schedule_snapshot import current_offer_rows, parse_moment

        # The FZ lead article omits the times; the organizer and CANDY TUNE
        # confirm doors/noon and show/14:00, not an artist-specific stage time.
        organizer = "https://tgc.girlswalker.com/27ss/"
        details = organizer + "ticket/"
        anchor = "https://candytune.asobisystem.com/live_information/detail/47659"
        row = dict(id="merged", group="KAWAII LAB.合同", title="マイナビ TGC 2027 S/S",
                   eventDate="2027-03-06", venue="東京都 国立代々木競技場 第一体育館",
                   url="https://fruitszipper.asobisystem.com/live_information/detail/48875",
                   urls=[anchor, organizer], sourceType="official-schedule")
        stale = dict(row)
        self.assertEqual(1, _reconcile_tgc_spring_runway([row], as_of="2026-12-31T14:50"))
        self.assertEqual(0, _reconcile_tgc_spring_runway([row], as_of="2026-12-31T14:50"))
        public, _ = build_public_events([row])
        event, = public
        self.assertEqual(("12:00", "14:00"), (event.get("openTime"), event.get("startTime")))
        self.assertIn(organizer, event["performanceFactSources"])
        self.assertIn(anchor, event["performanceFactSources"])
        upgrade, = [o for o in event["offers"] if "アップグレード" in o["ticketType"]]
        for term in ("TGC Premium", "先行購入", "抽選", "5,000円"):
            self.assertIn(term, upgrade["ticketType"])
        self.assertEqual(("2027-01-06T10:00", "2027-01-17T23:59", "2027-01-23T10:00"),
                         (upgrade["applyStart"], upgrade["applyEnd"], upgrade["resultDate"]))
        for key in ("url", "applicationWindowSource", "deadlineSource", "resultDateSource"):
            self.assertEqual(details, upgrade[key])
        self.assertFalse(upgrade.get("paymentEnd"))
        def visible(at):
            return {o["ticketType"]: status for o, status in current_offer_rows(event, parse_moment(at))}
        label = upgrade["ticketType"]
        self.assertEqual("受付予定", visible("2027-01-06T09:59")[label])
        both = visible("2027-01-06T10:01")
        self.assertEqual("受付中", both[label])
        self.assertEqual("受付中", both["TGC公式LINE先行第二弾（抽選）"])
        self.assertEqual("受付中", visible("2027-01-12T00:01")[label])
        self.assertNotIn(label, visible("2027-01-18T00:01"))

        # Preserve every round in the sales history without also authorizing
        # unrelated tickets on other TGC event pages (including Shizuoka).
        from pathlib import Path
        import archive_ticket_history as archive
        import audit_ticket_sources as audit

        registry = audit.load(Path(__file__).resolve().parents[1] / audit.REGISTRY_PATH)
        live = {"publicEvents": public}
        now = "2026-12-31T14:50:00+09:00"
        history = archive.archive_payload(live, {}, registry, now)
        self.assertEqual(12, len(history["entries"]))
        self.assertEqual({details}, {entry["sourceUrl"] for entry in history["entries"]})
        self.assertEqual([], audit.audit_history(registry, history)[0])
        # The archive job may see the previous, untimed public snapshot before
        # the new one is generated. Never archive an extra set with no startTime.
        stale["offers"] = [offer for offer in event["offers"] if offer != upgrade]
        prior = archive.archive_payload({"publicEvents": [stale]}, {}, registry, now)
        self.assertEqual({"14:00"}, {item["startTime"] for item in prior["entries"]})
        self.assertNotIn("startTime", stale)
        self.assertEqual(11, len(stale["offers"]))
        again = archive.archive_payload(live, prior, registry, now)
        self.assertEqual(12, len(again["entries"]))
        # An independently archived stale public snapshot must not reopen the allotment.
        card_label = "TGC CARD先行（先着）"
        card, = [o for o in again["entries"] if o["ticketType"] == card_label]
        self.assertNotEqual("sold_out", card.get("applicationStatus"))
        updated = archive.archive_payload(live, again, registry, "2027-01-01T03:55:50+09:00")
        self.assertEqual(12, len(updated["entries"]))
        sold, = [o for o in updated["entries"] if o["ticketType"] == card_label]
        self.assertEqual(card["id"], sold["id"])
        self.assertEqual("sold_out", sold["applicationStatus"])
        self.assertFalse(sold.get("applyEnd"))
        self.assertEqual([], audit.audit_history(registry, updated)[0])
        for other in (organizer, "https://tgc.girlswalker.com/shizuoka/2027/ticket/"):
            self.assertNotEqual("tgc-27ss", archive.source_key_for_url(other, registry))
            self.assertNotEqual("tgc-27ss", audit.mapped_source(other, registry))

    def test_candy_fourth_annual_presale_repairs_late_derived_artifact(self):
        from apply_known_schedule_corrections import repair_candy_fourth_annual_presale as repair
        from audit_discovery_publication import audit
        from performance_entities import build_public_events

        url = "https://candytune.asobisystem.com/news/detail/98744"
        name = "CANDY TUNE 4th ANNIVERSARY LIVE 2027"
        first, second = "2027-06-26", "2027-06-27"
        old = dict(id="late", group="CANDY TUNE", title=f"「{name}」@GMO 開催決定",
                   eventTitle=f"{name}」@GMO 開催決定", url=url, sourceType="derived",
                   venue="GMOアリーナさいたま", eventDate=first, eventDates=[first, second],
                   eventEndDate=second, startTime="17:00",
                   schedule=[dict(date=first, startTime="17:00"), dict(date=second, startTime="16:00")],
                   applyStart="2026-12-09T20:00", applyEnd="2026-12-21T23:59",
                   ticketType="CANDY TUNE FC先行", applicationWindowVerified=True)
        fixed = repair(old)
        self.assertEqual(name, fixed["eventTitle"])
        self.assertEqual("年会費コース会員先行", fixed["ticketType"])
        self.assertEqual(fixed, repair(fixed))
        new = dict(fixed, id="new", eventDates=[first], eventEndDate=first, schedule=old["schedule"][:1])
        public, _ = build_public_events([fixed, new])
        self.assertEqual([first, second], [r["eventDate"] for r in public])
        for row in public:
            self.assertEqual(1, len(row["offers"]))
            self.assertEqual(name, row["eventTitle"])
        expected = [dict(old, eventDate=first), dict(old, eventDate=second, startTime="16:00")]
        state = {"observations": [{"expectedOffers": expected}]}
        self.assertEqual([], audit(state, {"publicEvents": public}, today=date(2026, 12, 9))["missingOffers"])
        expected[1]["applyEnd"] = "2026-12-20T23:59"
        self.assertEqual(1, len(audit(state, {"publicEvents": public}, today=date(2026, 12, 9))["missingOffers"]))
        separate = dict(old, applyStart="2026-12-22T20:00", applyEnd="2026-12-29T23:59")
        self.assertEqual(separate, repair(separate))

    def test_verified_december9_pia_rounds_are_separate_from_fc_and_merch(self):
        from apply_known_schedule_corrections import _upsert_december9_pia_admissions as upsert
        from performance_entities import build_public_events
        from build_schedule_snapshot import parse_moment, current_offer_rows

        general = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2631397&rlsCd=001"
        more = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=47219"
        title = "KAWAII LAB. Christmas SESSION 2026 @有明アリーナ"
        common = dict(group="KAWAII LAB.合同", title=title, eventScope="kawaii-lab", venue="有明アリーナ")
        days = ["2026-12-12", "2026-12-13"]
        vals = [
            dict(common, id="sat", eventDate=days[0], startTime="17:00",
                 offers=[dict(ticketType="会場物販", url="https://kawaiilab.asobisystem.com/news/detail/98855",
                              applyStart="2026-12-08T20:00")]),
            dict(common, id="sun", eventDate=days[1], startTime="16:00",
                 offers=[dict(ticketType="一般発売", url=general, applicationStatus="sold-out")]),
            dict(common, id="bundle", eventDate=days[0], eventDates=days, eventEndDate=days[1],
                 url=general, ticketType="一般発売"),
            dict(id="more", group="MORE STAR", title="MORE STAR 単独ライブ 8th STAR〜きらきらクリスマス会☆〜",
                 eventDate="2026-12-22", eventScope="kawaii-lab", venue="ヒューリックホール東京",
                 url="https://kawaiilab.asobisystem.com/news/detail/98122", ticketType="KAWAII LAB. FC先行",
                 applyStart="2026-12-02T18:00", applyEnd="2026-12-06T23:59", startTime="18:00"),
        ]
        updated, changes = upsert(vals, as_of="2026-12-12T10:52")
        self.assertEqual(3, changes)
        self.assertNotIn("bundle", [e["id"] for e in updated])
        self.assertEqual((updated, 0), upsert(updated, as_of="2026-12-12T10:52"))
        public, _ = build_public_events(updated)
        self.assertEqual(3, len(public))
        for day in days:
            event = next(e for e in public if e["eventDate"] == day)
            offer, = [o for o in event["offers"] if o["url"] == general]
            self.assertEqual("2026-12-09T20:00", offer["applyStart"])
            self.assertEqual("2026-12-12T23:59", offer["applyEnd"])
            self.assertEqual(general, offer["deadlineSource"])
            self.assertTrue(offer["deadlineVerified"])
            self.assertFalse(any(o["url"] == general for o, _ in
                                 current_offer_rows(event, parse_moment("2026-12-13T00:01"))))
            self.assertEqual("sold_out" if day == days[1] else None, offer.get("applicationStatus"))
        event = next(e for e in public if e["eventDate"] == "2026-12-22")
        offer, = [o for o in event["offers"] if o["url"] == more]
        self.assertEqual(("2026-12-14T23:59", "2026-12-16T18:00"), (offer["applyEnd"], offer["resultDate"]))
        self.assertTrue(any(o["url"].endswith("98122") for o in event["offers"]))
        self.assertEqual([], current_offer_rows(event, parse_moment("2026-12-15T00:01")))

        sold, _ = upsert(vals, as_of="2026-12-12T10:54")
        sold_public, _ = build_public_events(sold)
        for day in days:
            event = next(e for e in sold_public if e["eventDate"] == day)
            offer, = [o for o in event["offers"] if o["url"] == general]
            self.assertEqual("sold_out", offer["applicationStatus"])
            self.assertEqual("2026-12-12T23:59", offer["applyEnd"])
            self.assertFalse(any(o["url"] == general for o, _ in
                                 current_offer_rows(event, parse_moment("2026-12-12T11:00"))))

    def test_ariake_verified_bundle_stays_single_lot_after_both_dates_sell_out(self):
        from apply_known_schedule_corrections import _upsert_december9_pia_admissions as upsert
        from performance_entities import build_public_events

        days = ["2026-12-12", "2026-12-13"]
        sale = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2631397&rlsCd=001"
        historical = {"ticketType": "先行", "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=30327"}
        bundle = dict(id="shared", group="KAWAII LAB.合同", title="Christmas SESSION 2026 @有明アリーナ",
                      venue="東京都 有明アリーナ", eventDate=days[0], eventDates=days, eventEndDate=days[1],
                      schedule=[dict(date=d, venue="東京都 有明アリーナ", startTime=t)
                                for d, t in zip(days, ["17:00", "16:00"])],
                      ticketType="一般発売", ticketProvider="pia", url=sale, sourceType="pia",
                      applyStart="2026-12-09T20:00", applyEnd="2026-12-12T23:59", offers=[historical])
        derived = [dict(bundle, id="known-christmas-session-" + d.replace("-", "") + "-pia-general",
                        eventDate=d, eventEndDate=d, eventDates=[d], offers=[]) for d in days]
        fixed, count = upsert([bundle, *derived], as_of="2026-12-12T10:54")
        self.assertEqual(1, count)
        self.assertEqual([dict(bundle, applicationStatus="sold_out")], fixed)
        self.assertEqual((fixed, 0), upsert(fixed, as_of="2026-12-12T10:55"))
        public, _ = build_public_events(fixed)
        self.assertEqual(days, sorted({d for row in public for d in row["eventDates"]}))
        for row in public:
            self.assertFalse(any(o["url"] == sale and o.get("applicationStatus") != "sold_out"
                                 for o in row["offers"]))

    def test_christmas_session_gets_current_pia_presale_on_both_days(self):
        events = [
            {
                "id": "christmas-" + day,
                "group": "KAWAII LAB.合同",
                "title": "KAWAII LAB. Christmas SESSION 2026",
                "eventDate": day,
                "url": "https://kawaiilab.asobisystem.com/news/detail/84218",
            }
            for day in ("2026-12-12", "2026-12-13")
        ]
        corrected, report = apply_known_corrections(events)
        self.assertEqual(4, report["christmasPiaPresaleOffersAdded"])
        self.assertEqual({"2026-12-12", "2026-12-13"}, {row["eventDate"] for row in corrected})
        for event in corrected:
            self.assertEqual(2, len(event["offers"]))
            presale3, presale4 = event["offers"]
            self.assertEqual("プレリザーブ3次", presale3["ticketType"])
            self.assertEqual("2026-10-21T18:00", presale3["applyStart"])
            self.assertEqual("2026-10-25T23:59", presale3["applyEnd"])
            self.assertEqual("2026-10-29T18:00", presale3["resultDate"])
            self.assertEqual("ended", presale3["applicationStatus"])
            self.assertEqual(
                "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=30327",
                presale3["url"],
            )
            self.assertEqual("プレリザーブ4次", presale4["ticketType"])
            self.assertEqual("2026-11-28T12:00", presale4["applyStart"])
            self.assertEqual("2026-12-02T23:59", presale4["applyEnd"])
            self.assertEqual("2026-12-05T18:00", presale4["resultDate"])
            self.assertEqual(
                "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=45715",
                presale4["url"],
            )

        again, report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, report["christmasPiaPresaleOffersAdded"])

    def test_christmas_pia_presale_does_not_touch_unrelated_event(self):
        unrelated = {
            "id": "other",
            "group": "KAWAII LAB.合同",
            "title": "KAWAII LAB. 5th ANNIVERSARY TOUR",
            "eventDate": "2026-12-12",
        }
        corrected, report = apply_known_corrections([unrelated])
        self.assertEqual([unrelated], corrected)
        self.assertEqual(0, report["christmasPiaPresaleOffersAdded"])

    def test_christmas_session_updates_ended_phase_and_adds_new_phase(self):
        event = {
            "id": "christmas-day1",
            "group": "KAWAII LAB.合同",
            "title": "KAWAII LAB. Christmas SESSION 2026",
            "eventDate": "2026-12-12",
            "offers": [{
                "sourceRowId": "known-kawaiilab-christmas-pia-presale3-2026",
                "ticketType": "プレリザーブ3次",
                "applicationStatus": "open",
            }],
        }
        corrected, report = apply_known_corrections([event])
        self.assertEqual(1, report["christmasPiaPresaleOffersAdded"])
        self.assertEqual("ended", corrected[0]["offers"][0]["applicationStatus"])
        self.assertEqual("プレリザーブ4次", corrected[0]["offers"][1]["ticketType"])

    def test_candy_online_official_and_sukisuki_rows_become_one_event(self):
        official = {
            "id": "official-online",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE オンライン特典会",
            "eventDate": "2026-10-20",
            "startTime": "17:00",
            "eventCategory": "online-benefit",
            "ticketType": "現在受付なし",
            "url": "https://candytune.asobisystem.com/live_information/detail/46277",
        }
        lottery = {
            "id": "sukisuki-lottery",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE オンライン特典会",
            "eventDate": "2026-10-20",
            "startTime": "17:00",
            "eventCategory": "online-benefit",
            "ticketType": "オンライン特典会・抽選販売",
            "applyStart": "2026-10-13T21:00",
            "applyEnd": "2026-10-14T23:59",
            "resultDate": "2026-10-15",
            "paymentEnd": "2026-10-17T23:59",
            "url": "https://sukisuki-shop.com/goods/6500000004622",
            "sourceType": "sukisuki",
        }
        first_come = {
            "id": "sukisuki-first-come",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE オンライン特典会",
            "eventDate": "2026-10-20",
            "startTime": "17:00",
            "eventCategory": "online-benefit",
            "ticketType": "オンライン特典会・先着販売",
            "applyStart": "2026-10-18T20:00",
            "applyEnd": "2026-10-20T17:00",
            "url": "https://sukisuki-shop.com/goods/6500000004623",
            "sourceType": "sukisuki",
        }
        corrected, report = apply_known_corrections([official, lottery, first_come])
        self.assertEqual(1, len(corrected))
        event = corrected[0]
        self.assertEqual("known-candy-tune-online-20261020", event["id"])
        self.assertEqual("複数受付", event["ticketType"])
        self.assertEqual(2, len(event["offers"]))
        self.assertEqual(
            {"オンライン特典会・抽選販売", "オンライン特典会・先着販売"},
            {offer["ticketType"] for offer in event["offers"]},
        )
        self.assertEqual(2, report["candyOnline20261020RowsCollapsed"])

    def test_more_star_seventh_uses_verified_single_performance_date(self):
        malformed = {
            "id": "more-star-7th",
            "group": "MORE STAR",
            "title": "MORE STAR 単独ライブ 7th STAR",
            "eventDate": "2026-11-12",
            "eventEndDate": "2026-11-25",
            "eventDates": ["2026-11-12", "2026-11-25"],
            "schedule": [
                {"date": "2026-11-12", "venue": "ヒューリックホール東京"},
                {"date": "2026-11-25", "venue": "ヒューリックホール東京"},
            ],
            "sourceStale": True,
        }
        corrected, report = apply_known_corrections([malformed])
        event = corrected[0]
        self.assertEqual("2026-11-25", event["eventDate"])
        self.assertEqual(["2026-11-25"], event["eventDates"])
        self.assertEqual(1, event["eventCount"])
        self.assertEqual("17:00", event["openTime"])
        self.assertEqual("18:00", event["startTime"])
        self.assertEqual("KAWAII LAB. FC先行", event["ticketType"])
        self.assertEqual("2026-10-17T18:00", event["applyStart"])
        self.assertEqual("2026-10-25T23:59", event["applyEnd"])
        self.assertIn("https://kawaiilab.asobisystem.com/news/detail/93036", event["urls"])
        self.assertNotIn("sourceStale", event)
        self.assertEqual(1, report["moreStarSeventhFixed"])

    def test_more_star_seventh_preserves_distinct_fc_reception_history(self):
        original = {
            "id": "original-fc",
            "group": "MORE STAR",
            "title": "2026.10.07 2026年11月25日（水）「MORE STAR 単独ライブ 7th STAR」開催決定！FC先行受付開始！",
            "eventDate": "2026-11-25",
            "ticketType": "FC先行",
            "applyStart": "2026-10-07T18:00",
            "applyEnd": "2026-10-12T23:59",
            "url": MORE_STAR_7TH_NEWS,
            "sourcePublishedAt": "2026-10-07",
            "discoverySourceUrl": MORE_STAR_7TH_NEWS,
        }
        kawaii_lab = {
            "id": "kawaii-lab-fc",
            "group": "MORE STAR",
            "title": "2026年11月25日（水）「MORE STAR 単独ライブ 7th STAR」開催決定！KAWAII LAB. OFFICIAL FANCLUB先行受付開始！",
            "eventDate": "2026-11-25",
            "ticketType": "KAWAII LAB. FC先行",
            "applyStart": "2026-10-17T18:00",
            "applyEnd": "2026-10-25T23:59",
            "url": MORE_STAR_7TH_NEWS,
            "sourcePublishedAt": "2026-10-17",
        }
        corrected, _ = apply_known_corrections([original, kawaii_lab])
        self.assertEqual(2, len(corrected))
        by_id = {event["id"]: event for event in corrected}
        self.assertEqual("2026-10-07T18:00", by_id["original-fc"]["applyStart"])
        self.assertEqual("2026-10-12T23:59", by_id["original-fc"]["applyEnd"])
        self.assertEqual(MORE_STAR_7TH_NEWS, by_id["original-fc"]["url"])
        self.assertNotIn(MORE_STAR_7TH_FC, by_id["original-fc"]["urls"])
        self.assertEqual("2026-10-17T18:00", by_id["kawaii-lab-fc"]["applyStart"])
        self.assertEqual("2026-10-25T23:59", by_id["kawaii-lab-fc"]["applyEnd"])
        self.assertEqual(MORE_STAR_7TH_FC, by_id["kawaii-lab-fc"]["applicationWindowSource"])

    def test_more_star_seventh_restores_missing_kawaii_lab_fc_reception(self):
        original = {
            "id": "original-fc",
            "group": "MORE STAR",
            "title": "MORE STAR 単独ライブ 7th STAR",
            "eventDate": "2026-11-25",
            "venue": "東京都 ヒューリックホール東京",
            "openTime": "17:00",
            "startTime": "18:00",
            "ticketType": "FC先行",
            "applyStart": "2026-10-07T18:00",
            "applyEnd": "2026-10-12T23:59",
            "url": MORE_STAR_7TH_NEWS,
            "urls": [MORE_STAR_7TH_NEWS, MORE_STAR_7TH_SCHEDULE],
            "applicationWindowSource": MORE_STAR_7TH_NEWS,
        }

        corrected, report = apply_known_corrections([original])

        self.assertEqual(2, len(corrected))
        restored = next(
            event for event in corrected
            if event.get("applyStart") == "2026-10-17T18:00"
        )
        self.assertEqual("KAWAII LAB. FC先行", restored["ticketType"])
        self.assertEqual("2026-10-25T23:59", restored["applyEnd"])
        self.assertEqual(MORE_STAR_7TH_FC, restored["applicationWindowSource"])
        self.assertIn(MORE_STAR_7TH_FC, restored["urls"])
        self.assertEqual(1, report["moreStarSeventhFcOfferAdded"])

    def test_more_star_seventh_collapses_only_duplicate_current_reception(self):
        original = {
            "id": "original-fc", "group": "MORE STAR",
            "title": "2026.10.07 2026年11月25日（水）「MORE STAR 単独ライブ 7th STAR」開催決定！FC先行受付開始！",
            "eventDate": "2026-11-25", "ticketType": "FC先行",
            "applyStart": "2026-10-07T18:00", "applyEnd": "2026-10-12T23:59",
            "url": MORE_STAR_7TH_NEWS, "sourcePublishedAt": "2026-10-07",
            "discoverySourceUrl": MORE_STAR_7TH_NEWS,
        }
        canonical = {
            "id": "canonical-current", "group": "MORE STAR",
            "title": "MORE STAR 単独ライブ 7th STAR", "eventDate": "2026-11-25",
            "ticketType": "KAWAII LAB. FC先行",
            "applyStart": "2026-10-17T18:00", "applyEnd": "2026-10-25T23:59",
            "url": MORE_STAR_7TH_FC,
        }
        announcement = {
            **canonical, "id": "announcement-current",
            "title": "2026年11月25日（水）「MORE STAR 単独ライブ 7th STAR」開催決定！KAWAII LAB. OFFICIAL FANCLUB先行受付開始！",
            "sourcePublishedAt": "2026-10-17",
        }
        corrected, report = apply_known_corrections([original, canonical, announcement])
        self.assertEqual(2, len(corrected))
        self.assertEqual(1, report["semanticTicketDuplicatesRemoved"])
        self.assertEqual(["canonical-current"], report["semanticTicketDuplicateIds"])
        self.assertEqual(
            {"original-fc", "announcement-current"},
            {event["id"] for event in corrected},
        )

    def test_more_star_eighth_restores_distinct_kawaii_lab_fc_reception(self):
        group_fc = {
            "id": "more-star-8th-group-fc",
            "group": "MORE STAR",
            "title": "MORE STAR 単独ライブ 8th STAR 〜きらきらクリスマス会☆〜",
            "eventTitle": "MORE STAR 単独ライブ 8th STAR 〜きらきらクリスマス会☆〜",
            "eventDate": "2026-12-22",
            "venue": "東京都 ヒューリックホール東京",
            "openTime": "17:00",
            "startTime": "18:00",
            "ticketType": "FC先行",
            "applyStart": "2026-11-25T20:00",
            "applyEnd": "2026-11-29T23:59",
            "url": MORE_STAR_8TH_NEWS,
        }

        corrected, report = apply_known_corrections([group_fc])

        self.assertEqual(2, len(corrected))
        umbrella = next(row for row in corrected if row.get("url") == MORE_STAR_8TH_FC)
        self.assertEqual("KAWAII LAB. FC先行", umbrella["ticketType"])
        self.assertEqual("2026-12-02T18:00", umbrella["applyStart"])
        self.assertEqual("2026-12-06T23:59", umbrella["applyEnd"])
        self.assertIsNone(umbrella.get("resultDate"))
        self.assertIsNone(umbrella.get("paymentEnd"))
        self.assertEqual(MORE_STAR_8TH_FC, umbrella["applicationWindowSource"])
        self.assertEqual(1, report["moreStarEighthFcOfferAdded"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["moreStarEighthFcOfferAdded"])

    def test_online_reschedules_are_schedule_only_on_full_calendar(self):
        groups = ["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR"]
        calendar = [
            {
                "id": f"fixture-{index}",
                "group": groups[index % len(groups)],
                "title": f"Fixture {index}",
                "eventDate": "2027-12-31",
                "ticketType": "現在受付なし",
                "applicationStatus": "none",
            }
            for index in range(50)
        ]

        corrected, report = apply_known_corrections(calendar)

        rescheduled = next(row for row in corrected if row.get("url") == CANDY_ONLINE_RESCHEDULE_BROADCAST)
        self.assertEqual("2026-12-07", rescheduled["eventDate"])
        self.assertEqual("18:00", rescheduled["startTime"])
        self.assertEqual("オンライン", rescheduled["venue"])
        self.assertEqual("振替実施（既存購入者対象）", rescheduled["ticketType"])
        self.assertEqual("schedule-only", rescheduled["applicationDisplayMode"])
        self.assertNotIn("applyStart", rescheduled)
        self.assertNotIn("applyEnd", rescheduled)
        self.assertIn("桐原美月／村川緋杏の再振替は未定", rescheduled["title"])
        self.assertEqual([CANDY_ONLINE_RESCHEDULE_BROADCAST, CANDY_ONLINE_RESCHEDULE_BROADCAST_NOTICE,
                          CANDY_ONLINE_RESCHEDULE_ABSENCE], rescheduled["urls"])
        self.assertEqual(CANDY_ONLINE_RESCHEDULE_NEWS, rescheduled["rescheduleOriginalNotice"])
        stale = dict(rescheduled, title="振替（村川緋杏・桐原美月）",
                     eventTitle="振替（村川緋杏・桐原美月）",
                     url=CANDY_ONLINE_RESCHEDULE_NEWS, urls=[CANDY_ONLINE_RESCHEDULE_NEWS])
        self.assertEqual([rescheduled], apply_known_corrections([stale])[0])
        self.assertEqual(1, report["candyOnlineRescheduleUpserted"])

        makeup = [row for row in corrected if row.get("url") == MORE_STAR_DREAMY_BROADCAST_NOTICE]
        self.assertEqual(1, len(makeup))
        row = makeup[0]
        self.assertEqual(("MORE STAR", "2026-12-07", "14:00", "オンライン"),
                         (row["group"], row["eventDate"], row["startTime"], row["venue"]))
        self.assertIn("森田あみ", row["title"])
        self.assertEqual(("none", "schedule-only"),
                         (row["applicationStatus"], row["applicationDisplayMode"]))
        self.assertNotIn("applyStart", row)
        self.assertNotIn("applyEnd", row)
        self.assertEqual([MORE_STAR_DREAMY_BROADCAST_NOTICE], row["urls"])
        self.assertEqual(1, report["moreStarDreamyRescheduleUpserted"])
        old_row = {
            **row,
            "url": MORE_STAR_DREAMY_RESCHEDULE_NOTICE,
            "urls": [MORE_STAR_DREAMY_RESCHEDULE_NOTICE, MORE_STAR_DREAMY_ONLINE_SCHEDULE],
        }
        repaired, _ = apply_known_corrections([old_row])
        self.assertEqual([row], repaired)

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["candyOnlineRescheduleUpserted"])
        self.assertEqual(0, second_report["moreStarDreamyRescheduleUpserted"])

    def test_disaster_relief_concert_gets_verified_joint_facts_and_reception(self):
        row = {
            "id": "charity", "group": "FRUITS ZIPPER",
            "title": "災害支援基金コンサート",
            "eventDate": "2027-01-19", "url": DISASTER_RELIEF_NEWS,
        }
        corrected, report = apply_known_corrections([row])
        event = corrected[0]
        self.assertEqual("KAWAII LAB.合同", event["group"])
        self.assertEqual(["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY"], event["participants"])
        self.assertEqual(("17:00", "18:00"), (event["openTime"], event["startTime"]))
        self.assertEqual(DISASTER_RELIEF_PIA, event["url"])
        self.assertEqual("pia", event["ticketProvider"])
        self.assertEqual(["official", "pia"], event["sourceCandidates"])
        self.assertTrue(event["applicationWindowVerified"])
        self.assertTrue(event["deadlineVerified"])
        self.assertEqual("2026-11-01T23:59", event["applyEnd"])
        self.assertEqual(1, report["disasterReliefConcertFixed"])

        duplicate = {**row, "id": "charity-schedule", "group": "SWEET STEADY",
                     "title": "『日本災害支援基金 コンサート』",
                     "openTime": "17:00", "startTime": "17:00",
                     "sourceType": "official-schedule",
                     "url": "https://sweetsteady.asobisystem.com/live_information/detail/47118"}
        corrected, report = apply_known_corrections([row, duplicate])
        self.assertEqual(6, len(corrected))
        self.assertEqual(1, report["disasterReliefConcertRowsCollapsed"])
        legacy = next(event for event in corrected if event.get("applyEnd") == "2026-11-01T23:59")
        self.assertEqual("KAWAII LAB.合同", legacy["group"])
        self.assertEqual(("17:00", "18:00"), (legacy["openTime"], legacy["startTime"]))
        self.assertIn("https://sweetsteady.asobisystem.com/live_information/detail/47118", legacy["urls"])

    def test_disaster_relief_pia_second_phase_is_separate_and_no_stale_general_cta(self):
        from apply_known_schedule_corrections import _reconcile_disaster_relief_pia_second_sale as patch
        first = {"id": "pia-first", "group": "KAWAII LAB.合同", "title": "災害支援基金コンサート",
                 "eventDate": "2027-01-19", "ticketProvider": "pia", "ticketType": "一般発売",
                 "url": "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2671791",
                 "applicationStatus": "open", "applyStart": "2026-11-21T10:00", "applyEnd": "2027-01-07T23:59"}
        native = {**first, "id": "native-second", "ticketType": "2次特別受付",
                  "url": "https://t.pia.jp/pia/ticketInformation.do?eventCd=2690954&rlsCd=002",
                  "applyStart": "2026-12-12T10:00", "applyEnd": "2026-12-20T23:59"}
        other = {**native, "id": "eplus-second", "ticketProvider": "eplus", "url": "https://eplus.jp/example"}
        out, count = patch([first, native, other])
        self.assertEqual(1, count)
        general, eplus, pia = out
        self.assertEqual("closed", general["applicationStatus"])
        self.assertEqual(("2026-12-10T18:00", "2027-01-07T23:59"),
                         (general["applicationClosedAt"], general["applyEnd"]))
        self.assertEqual(other, eplus)
        self.assertEqual(("2027-01-19", "2026-12-12T10:00", "2026-12-20T23:59",
                          "https://w.pia.jp/t/cc2027-soluna/"),
                         (pia["eventDate"], pia["applyStart"], pia["applyEnd"], pia["url"]))
        self.assertEqual((out, 0), patch(out))
        from audit_schedule_release import source_evidence_for_deadline
        self.assertEqual("ended", pia["applicationStatus"])
        self.assertTrue(source_evidence_for_deadline(pia))
        self.assertFalse(source_evidence_for_deadline(dict(pia, eventDate="2027-01-20")))
        self.assertFalse(source_evidence_for_deadline(dict(pia, applyEnd="2026-12-21T23:59")))
        self.assertFalse(source_evidence_for_deadline(dict(pia, applicationStatus="open")))

    def test_disaster_relief_news77_rounds_survive_index_miss_and_yield_to_sellers(self):
        import json
        from pathlib import Path
        from archive_ticket_history import choose_direct_source
        from normalize_external_event_public_view import normalize_public_events

        notice = "https://hearts-as-one.jp/news/77/"
        lot = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2640190&rlsCd=005"
        day1 = dict(id="jan19", group="FRUITS ZIPPER", title="災害支援基金コンサート",
                    eventDate="2027-01-19", url=DISASTER_RELIEF_NEWS, eventScope="external")
        other = dict(day1, id="lawson", ticketProvider="lawson", sourceType="lawson",
                     ticketType="先着受付", applyStart="2026-12-25T10:00", applyEnd="2027-01-04T23:59",
                     url="https://l-tike.com/order/?gLcode=70378")
        out, _ = apply_known_corrections([day1, other])
        again, _ = apply_known_corrections(out)
        third, = [r for r in again if r.get("url") == lot]
        self.assertEqual(("pia", "2026-12-23T18:00", "2027-01-04T23:59", lot),
                         tuple(third[k] for k in ("ticketProvider", "applyStart", "applyEnd", "deadlineSource")))
        self.assertIn(notice, third["urls"])
        second, = [r for r in again if r.get("applyStart") == "2027-01-06T10:00"]
        self.assertEqual("一般2次発売", second["ticketType"])
        self.assertEqual(notice, second["applicationWindowSource"])
        self.assertTrue(second["applicationStartVerified"])
        self.assertIsNone(second.get("applyEnd"))
        self.assertFalse(second.get("deadlineVerified"))
        registry = json.loads((Path(__file__).resolve().parents[1] / "data/ticket-source-registry.json").read_text())
        self.assertEqual((notice, "hearts-as-one"), choose_direct_source(second, registry))
        public, _ = normalize_public_events(build_public_events(again)[0])
        show, = [e for e in public if e.get("eventDate") == "2027-01-19"]
        self.assertEqual(["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY"], show["participants"])
        self.assertEqual({"pia", "lawson"}, {o["provider"] for o in show["offers"]
                                               if o.get("applyEnd") == "2027-01-04T23:59"})
        self.assertEqual(1, sum(o.get("ticketType") == "一般2次発売" for o in show["offers"]))
        from apply_known_schedule_corrections import _reconcile_disaster_relief_dec23_sales as reconcile
        for at, status in [("2026-12-31T12:00", "open"), ("2027-01-05T00:00", "ended")]:
            timed, _ = reconcile([day1], as_of=at)
            self.assertEqual([status], [r["applicationStatus"] for r in timed if r.get("url") == lot])
        sold = dict(third, id="native-pia", applicationStatus="sold_out", sourceChannel="playguide")
        later = dict(other, id="native-next", applyStart="2027-01-06T10:00",
                     applyEnd="2027-01-15T23:59", ticketType="一般発売", applicationWindowVerified=True)
        updated, _ = apply_known_corrections([*again, sold, later])
        self.assertEqual(["sold_out"], [r["applicationStatus"] for r in updated if r.get("url") == lot])
        self.assertEqual(["native-next"], [r["id"] for r in updated if r.get("applyStart") == later["applyStart"]])
        self.assertFalse(any(r.get("url") == lot for r in
                             apply_known_corrections([dict(day1, eventDate="2027-01-20")])[0]))

    def test_disaster_relief_general_sales_stay_on_day1_and_day2_pollution_is_removed(self):
        base = {
            "id": "charity", "group": "FRUITS ZIPPER", "title": "災害支援基金コンサート",
            "eventDate": "2027-01-19", "url": DISASTER_RELIEF_NEWS,
        }
        polluted = [
            {
                "id": f"bad-{group}", "group": group, "title": "災害支援基金コンサート",
                "ticketType": "先着 ★<1/20公演>一般発売", "ticketProvider": "eplus",
                "applyStart": "2026-11-21T10:00", "applyEnd": "2027-01-15T18:00",
                "eventDate": "2027-01-20", "url": "https://eplus.jp/sf/detail/4639060001-P0030001P021002",
            }
            for group in ("FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "KAWAII LAB.合同")
        ]
        corrected, report = apply_known_corrections([base, *polluted])
        disaster = [row for row in corrected if "災害支援基金コンサート" in row.get("title", "")]
        self.assertTrue(disaster)
        self.assertTrue(all(row["eventDate"] == "2027-01-19" for row in disaster))
        general = [row for row in disaster if row.get("ticketType") == "一般発売"]
        self.assertEqual({"pia", "eplus"}, {row["ticketProvider"] for row in general})
        self.assertEqual(4, report["disasterReliefConcertWrongDayRowsRemoved"])
        self.assertEqual(2, report["disasterReliefConcertGeneralSalesAdded"])

    def test_disaster_relief_general_sale_fallback_yields_to_collected_reception(self):
        base = {
            "id": "charity", "group": "FRUITS ZIPPER", "title": "災害支援基金コンサート",
            "eventDate": "2027-01-19", "url": DISASTER_RELIEF_NEWS,
        }
        collected_eplus = {
            "id": "collected-eplus", "group": "KAWAII LAB.合同",
            "title": "災害支援基金コンサート", "eventDate": "2027-01-19",
            "ticketType": "先着 ★<1/19公演>一般発売", "ticketProvider": "eplus",
            "applyStart": "2026-11-21T10:00", "applyEnd": "2027-01-15T18:00",
            "url": "https://eplus.jp/sf/detail/4639060001-P0030001P021001?P1=0175",
        }
        repeated_eplus = {
            **collected_eplus,
            "id": "collected-eplus-repeat",
            "url": "https://eplus.jp/sf/detail/4639060001-P0030001P021001",
        }
        persisted_fallback = next(
            row for row in _disaster_relief_general_sales()
            if row["ticketProvider"] == "eplus"
        )

        corrected, report = apply_known_corrections([
            base, collected_eplus, repeated_eplus, persisted_fallback,
        ])
        eplus_general = [
            row for row in corrected
            if row.get("ticketProvider") == "eplus"
            and "一般発売" in row.get("ticketType", "")
        ]
        self.assertEqual(["collected-eplus"], [row["id"] for row in eplus_general])
        self.assertEqual(1, report["disasterReliefConcertGeneralSalesAdded"])

        again, report = apply_known_corrections(corrected)
        self.assertEqual(
            ["collected-eplus"],
            [
                row["id"] for row in again
                if row.get("ticketProvider") == "eplus"
                and "一般発売" in row.get("ticketType", "")
            ],
        )
        self.assertEqual(0, report["disasterReliefConcertGeneralSalesAdded"])

    def test_removes_birthday_row_whose_event_year_contradicts_title(self):
        impossible = {
            "id": "bad-year", "group": "CANDY TUNE",
            "title": "CANDY TUNE 小川奈々子 生誕祭 2026",
            "eventDate": "2027-08-26",
        }
        corrected, report = apply_known_corrections([impossible])
        self.assertEqual([], corrected)
        self.assertEqual(1, report["impossibleBirthdayYearRowsRemoved"])

    def test_more_star_gift_requires_verified_discovered_anchor(self):
        unrelated = [{
            "id": "other",
            "group": "CANDY TUNE",
            "title": "Other event",
            "eventDate": "2026-11-28",
        }]
        corrected, report = apply_known_corrections(unrelated)
        self.assertEqual(["other"], [row["id"] for row in corrected])
        self.assertEqual(0, report["giftMoreStarAdded"])

        anchor = {
            "id": "gift-candy",
            "group": "CANDY TUNE",
            "title": "GIFT 〜Girls Idol Festival Tokyo〜",
            "eventDate": "2026-11-28",
            "url": "https://www.gift-idol.jp/",
        }
        corrected, report = apply_known_corrections([anchor])
        self.assertEqual(
            {"gift-candy", "known-gift-more-star-20261128"},
            {row["id"] for row in corrected},
        )
        self.assertEqual(1, report["giftMoreStarAdded"])

    def test_verified_corrections_and_semantic_dedupe(self):
        events = [
            {
                "id": "hakata",
                "group": "CUTIE STREET",
                "title": "CUTIE STREET大特典会＠博多国際展示場【FC限定 1部・3部・6部】",
                "eventDate": "2026-09-27",
                "venue": "オンライン（SUKISUKI）",
                "eventCategory": "large-benefit",
                "offers": [{"provider": "sukisuki", "ticketType": "オンライン特典会", "url": "https://sukisuki-shop.com/goods/x"}],
            },
            {
                "id": "bad-pia-bundle",
                "group": "CUTIE STREET",
                "title": "CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-",
                "eventDate": "2026-09-23",
                "eventDates": ["2026-09-23", "2026-11-28", "2026-11-29"],
                "url": "https://t.pia.jp/pia/ticketInformation.do?eventCd=2635331&rlsCd=001",
            },
            {
                "id": "obsolete-pia",
                "group": "CUTIE STREET",
                "title": "CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-",
                "eventDate": "2026-09-23",
                "sourceChannel": "pia-ended-sale",
                "applicationStatus": "ended",
                "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=95188",
            },
            {
                "id": "ig",
                "group": "CUTIE STREET",
                "title": "【CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-】@IGアリーナ",
                "eventDate": "2026-11-28",
                "venue": "複数会場（全2公演）",
                "openTime": "16:00",
                "startTime": "16:00",
                "schedule": [{"date": "2026-11-28"}, {"date": "2026-11-29"}],
                "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=52216",
            },
            {
                "id": "joint-xmas",
                "group": "KAWAII LAB.合同",
                "title": "KAWAII LAB. Christmas SESSION 2026",
                "eventDate": "2026-12-12",
                "participants": ["MORE STAR"],
            },
            {
                "id": "stale-more-xmas",
                "group": "MORE STAR",
                "title": "KAWAII LAB. Christmas SESSION 2026",
                "eventDate": "2026-12-12",
                "sourceStale": True,
            },
            {
                "id": "fm",
                "group": "SWEET STEADY",
                "title": "『FM AICHI 公開録音 SWEET STEADY SPECIAL LIVE』",
                "eventDate": "2026-10-18",
                "openTime": "12:00",
                "startTime": "12:00",
                "eventScope": "kawaii-lab",
                "schedule": [{"date": "2026-10-18", "openTime": "12:00", "startTime": "12:00"}],
            },
            {
                "id": "sweet-wrong",
                "group": "SWEET STEADY",
                "title": "「SWEET STEADY JAPAN TOUR 2026 -WINTER-」 開催決定！FC2次先行開始！",
                "eventDate": "2026-11-13",
                "startTime": "18:30",
                "ticketType": "FC先行",
                "applyStart": "2026-09-19T12:00",
                "applyEnd": "2026-09-28T23:59",
                "url": "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026",
                "urls": ["https://sweetsteady.asobisystem.com/news/detail/89498"],
            },
            {
                "id": "sweet-correct",
                "group": "SWEET STEADY",
                "title": "「SWEET STEADY JAPAN TOUR 2026 -WINTER-」 開催決定！FC2次先行開始！",
                "eventDate": "2026-11-13",
                "startTime": "18:30",
                "ticketType": "FC先行",
                "applyStart": "2026-09-19T20:00",
                "applyEnd": "2026-09-28T23:59",
                "url": "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026",
                "urls": ["https://sweetsteady.asobisystem.com/news/detail/89498"],
                "applicationWindowVerified": True,
            },
            {
                "id": "resale-auto",
                "group": "FRUITS ZIPPER",
                "title": "tour resale",
                "eventDate": "2026-11-05",
                "startTime": "18:30",
                "ticketType": "リセール",
                "applyStart": "2026-11-03T10:00",
                "applyEnd": "2026-11-04T23:59",
                "url": "https://fruitszipper.asobisystem.com/feature/2026tour_autumn",
                "sourceType": "auto",
            },
            {
                "id": "resale-official",
                "group": "FRUITS ZIPPER",
                "title": "tour resale",
                "eventDate": "2026-11-05",
                "startTime": "18:30",
                "ticketType": "公式リセール",
                "applyStart": "2026-11-03T10:00",
                "applyEnd": "2026-11-04T23:59",
                "url": "https://fruitszipper.asobisystem.com/feature/2026tour_autumn",
                "sourceType": "resale-official",
                "sourceChannel": "kawaii-lab-resale",
                "applicationWindowVerified": True,
            },
        ]

        corrected, report = apply_known_corrections(events)
        by_id = {row["id"]: row for row in corrected}

        hakata = by_id["hakata"]
        self.assertEqual(hakata["venue"], "福岡県 博多国際展示場＆カンファレンスセンター 3F")
        self.assertEqual(hakata["startTime"], "10:00")
        self.assertEqual(len(hakata["parts"]), 6)
        self.assertEqual(hakata["offers"], [])
        self.assertNotIn("bad-pia-bundle", by_id)
        self.assertNotIn("obsolete-pia", by_id)

        ig = by_id["ig"]
        self.assertEqual(ig["venue"], "愛知県 IGアリーナ")
        self.assertEqual(ig["schedule"][0]["startTime"], "18:00")
        self.assertEqual(ig["schedule"][1]["openTime"], "14:30")
        self.assertEqual(ig["schedule"][1]["startTime"], "16:30")

        self.assertIn("joint-xmas", by_id)
        self.assertNotIn("stale-more-xmas", by_id)

        fm = by_id["fm"]
        self.assertEqual(fm["startTime"], "13:00")
        self.assertEqual(fm["eventScope"], "external")
        self.assertEqual(fm["organizer"], "FM AICHI")

        sweet = [row for row in corrected if row.get("group") == "SWEET STEADY"
                 and row.get("ticketType") == "FC先行" and row.get("applyEnd") == "2026-09-28T23:59"]
        self.assertEqual(len(sweet), 1)
        self.assertEqual(sweet[0]["applyStart"], "2026-09-19T20:00")

        resale = [row for row in corrected if row.get("group") == "FRUITS ZIPPER" and "リセール" in str(row.get("ticketType") or "")]
        self.assertEqual(len(resale), 1)
        self.assertEqual(resale[0]["id"], "resale-official")

        self.assertEqual(report["hakataSpecialFixed"], 1)
        self.assertEqual(report["cutieWrongPiaBundleRemoved"], 1)
        self.assertEqual(report["cutieObsoletePiaRowsRemoved"], 1)
        self.assertEqual(report["cutieIgFixed"], 1)
        self.assertEqual(report["staleChristmasRowsRemoved"], 1)
        self.assertEqual(report["fmAichiFixed"], 1)
        self.assertEqual(report["sweetFcSecondStartFixed"], 1)
        self.assertEqual(report["semanticTicketDuplicatesRemoved"], 2)


class CutieUpgradeReceptionTests(unittest.TestCase):
    def test_candy_tokyo_presale_is_two_occurrences_and_idempotent(self):
        anchor = {"id": "tour", "group": "CANDY TUNE", "eventDate": "2026-12-08",
                  "url": "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026"}
        result, report = apply_known_corrections([anchor])
        additions = [row for row in result if row.get("ticketType") == "プリセール（先着先行）"]
        self.assertEqual(2, report["candyTokyoPresaleAdded"])
        self.assertEqual([("2026-12-08", "19:00"), ("2026-12-09", "18:30")],
                         [(row["eventDate"], row["startTime"]) for row in additions])
        self.assertTrue(all(row["applyStart"] == "2026-10-17T12:00"
                            and row["applyEnd"] == "2026-10-22T23:59" for row in additions))
        again, report = apply_known_corrections(result)
        self.assertEqual(0, report["candyTokyoPresaleAdded"])
        self.assertEqual(result, again)
        _, report = apply_known_corrections([dict(anchor, group="SWEET STEADY")])
        self.assertEqual(0, report["candyTokyoPresaleAdded"])

    def test_collector_tokyo_presale_prevents_known_duplicate(self):
        event = {"id": "from-pia", "group": "CANDY TUNE", "eventDate": "2026-12-08",
                 "url": "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026",
                 "ticketType": "プリセール", "applyStart": "2026-10-17T12:00",
                 "applyEnd": "2026-10-22T23:59"}
        result, report = apply_known_corrections([event])
        self.assertEqual(1, report["candyTokyoPresaleAdded"])
        self.assertIn("from-pia", [row["id"] for row in result])
        self.assertNotIn("known-candy-tokyo-presale-20261208", [row["id"] for row in result])

    def fixture(self, day="2026-11-14"):
        return {
            "id": "retained-" + day, "group": "CUTIE STREET",
            "title": "広島・愛知 アップグレード抽選受付のお知らせ",
            "eventDate": day, "startTime": "18:00",
            "ticketType": "年会費コース会員先行",
            "applyStart": "2026-10-15T12:00", "applyEnd": "2026-10-20T23:59",
            "urls": ["https://cutiestreet.asobisystem.com/news/detail/92733"],
        }

    def test_four_occurrences_are_corrected_without_changing_identity_or_window(self):
        from apply_known_schedule_corrections import repair_cutie_upgrade_reception
        for day in ("2026-11-14", "2026-11-15", "2026-11-28", "2026-11-29"):
            original = self.fixture(day)
            expected = dict(original, ticketType="アップグレード抽選")
            self.assertEqual(expected, repair_cutie_upgrade_reception(original))
            self.assertEqual("年会費コース会員先行", original["ticketType"])
        result, report = apply_known_corrections([self.fixture()])
        self.assertEqual("アップグレード抽選", result[0]["ticketType"])
        self.assertEqual(1, report["cutieUpgradeReceptionFixed"])
        _, again = apply_known_corrections(result)
        self.assertEqual(0, again["cutieUpgradeReceptionFixed"])

    def test_other_articles_dates_windows_and_sale_types_are_untouched(self):
        from apply_known_schedule_corrections import repair_cutie_upgrade_reception
        for changes in (
            {"urls": ["https://cutiestreet.asobisystem.com/news/detail/other"]},
            {"eventDate": "2026-11-30"}, {"applyEnd": "2026-10-21T23:59"},
            {"applyStart": None}, {"ticketType": "一般販売"}, {"group": "CANDY TUNE"},
        ):
            event = dict(self.fixture(), **changes)
            self.assertEqual(event, repair_cutie_upgrade_reception(event))


class CandyOitaEplusLinkTests(unittest.TestCase):
    def test_only_verified_occurrence_provider_and_window_are_corrected(self):
        from apply_known_schedule_corrections import repair_candy_oita_eplus_link
        wrong = "https://eplus.jp/sf/detail/3923750001-P0030012P021001"
        correct = "https://eplus.jp/sf/detail/3923750001-P0030013P021001"
        row = {"id": "keep-id", "group": "CANDY TUNE", "eventDate": "2026-12-01", "startTime": "18:30",
               "url": wrong, "urls": [wrong, correct], "primarySource": "eplus", "ticketType": "先着 ★一般発売",
               "applyStart": "2026-09-26T10:00", "applyEnd": "2026-11-29T20:00",
               "applicationWindowSource": wrong, "deadlineSource": wrong}
        fixed = repair_candy_oita_eplus_link(row, row["group"], row["eventDate"], row["startTime"])
        self.assertEqual(correct, fixed["url"])
        self.assertEqual([correct], fixed["urls"])
        self.assertEqual(correct, fixed["deadlineSource"])
        self.assertEqual("keep-id", fixed["id"])
        self.assertEqual(wrong, row["url"])
        rows, report = apply_known_corrections([row])
        self.assertEqual(correct, rows[0]["url"])
        self.assertEqual(1, report["candyOitaEplusLinkFixed"])
        for changes in ({"eventDate": "2026-11-30"}, {"eventDate": "2026-12-02"},
                        {"startTime": "15:00"}, {"group": "CUTIE STREET"},
                        {"applyEnd": "2026-11-30T20:00"}, {"primarySource": "pia"},
                        {"ticketType": "抽選 プレオーダー受付"}, {"url": "https://example.com/other"}):
            other = dict(row, **changes)
            self.assertEqual(other, repair_candy_oita_eplus_link(other, other["group"], other["eventDate"], other["startTime"]))


class SweetCentralFcReceptionTests(unittest.TestCase):
    def fixture(self):
        return {"id": "recent-body", "group": "SWEET STEADY",
                "title": "SWEET STEADY 白石まゆみ BIRTHDAY LIVE 2026",
                "eventDate": "2026-12-08", "startTime": "19:00", "ticketType": "FC先行",
                "url": "https://kawaiilab.asobisystem.com/news/detail/92282",
                "applyStart": "2026-10-14T12:00", "applyEnd": "2026-10-20T23:59"}

    def test_exact_central_sale_label_is_corrected_and_idempotent(self):
        from apply_known_schedule_corrections import repair_sweet_shiraishi_central_fc
        original = self.fixture()
        corrected = repair_sweet_shiraishi_central_fc(original)
        self.assertEqual(dict(original, ticketType="KAWAII LAB. FC先行"), corrected)
        self.assertEqual("FC先行", original["ticketType"])
        self.assertEqual(corrected, repair_sweet_shiraishi_central_fc(corrected))
        rows, report = apply_known_corrections([original])
        self.assertEqual(1, report["sweetShiraishiCentralFcFixed"])
        self.assertEqual("KAWAII LAB. FC先行", rows[0]["ticketType"])

    def test_group_fc_and_other_times_windows_and_articles_remain_separate(self):
        from apply_known_schedule_corrections import repair_sweet_shiraishi_central_fc
        for changes in ({"url": "https://sweetsteady.asobisystem.com/news/detail/90613"},
                        {"eventDate": "2026-12-09"}, {"startTime": "15:00"},
                        {"group": "CANDY TUNE"}, {"applyStart": "2026-09-29T12:00"},
                        {"applyEnd": "2026-10-21T23:59"}, {"ticketType": "一般発売"}):
            row = dict(self.fixture(), **changes)
            self.assertEqual(row, repair_sweet_shiraishi_central_fc(row))


class SweetOnlineReceptionRoundsTests(unittest.TestCase):
    def test_ebichu_schedule_and_ended_fc_are_one_external_performance(self):
        from apply_known_schedule_corrections import _collapse_sweet_ebichu_20261116
        base = {"id": "schedule", "group": "SWEET STEADY", "eventDate": "2026-11-16",
                "startTime": "18:30", "openTime": "17:30", "eventScope": "external",
                "title": "私立恵比寿中学 放課後ロッケンロール -HYPER- 2026",
                "url": "https://sweetsteady.asobisystem.com/news/detail/91244",
                "ticketType": "現在受付なし"}
        receipt = dict(base, id="receipt", ticketType="チケット受付",
                       applyStart="2026-09-29T18:00", applyEnd="2026-10-04T23:59")
        result, count = _collapse_sweet_ebichu_20261116([base, receipt])
        self.assertEqual((1, 1), (count, len(result)))
        self.assertEqual("external", result[0]["eventScope"])
        self.assertEqual(["schedule", "receipt"], result[0]["sourceRowIds"])
        self.assertEqual("2026-10-04T23:59", result[0]["offers"][0]["applyEnd"])
        self.assertEqual((result, 0), _collapse_sweet_ebichu_20261116(result))
        again, _ = _collapse_sweet_ebichu_20261116([*result, base, receipt])
        self.assertEqual(1, len(again))
        self.assertEqual(1, len(again[0]["offers"]))
        for change in ({"eventDate": "2026-11-17"}, {"startTime": "19:00"},
                       {"url": "https://sweetsteady.asobisystem.com/news/detail/other"}):
            untouched = [base, dict(receipt, **change)]
            self.assertEqual((untouched, 0), _collapse_sweet_ebichu_20261116(untouched))

    def rows(self):
        common = {"group": "SWEET STEADY", "title": "SWEET STEADY オンライン特典会",
                  "eventDate": "2026-10-23", "startTime": "15:00", "eventCategory": "online-benefit",
                  "ticketType": "オンライン特典会・抽選販売", "sourceType": "sukisuki"}
        return [dict(common, id="first", url="https://sukisuki-shop.com/goods/6500000004624",
                     applyStart="2026-10-13T15:00", applyEnd="2026-10-14T23:59",
                     resultDate="2026-10-15", paymentEnd="2026-10-17T23:59"),
                dict(common, id="second", url="https://sukisuki-shop.com/goods/6500000004625",
                     applyStart="2026-10-18T15:00", applyEnd="2026-10-19T23:59",
                     resultDate="2026-10-20", paymentEnd="2026-10-21T23:59")]

    def test_same_stream_is_one_event_with_both_receipts_and_milestones(self):
        rows = self.rows()
        result, report = apply_known_corrections(rows)
        self.assertEqual(1, len(result))
        self.assertEqual(1, report["sweetOnline20261023RowsCollapsed"])
        self.assertEqual(["first", "second"], result[0]["sourceRowIds"])
        self.assertEqual(["2026-10-15", "2026-10-20"], [o["resultDate"] for o in result[0]["offers"]])
        self.assertEqual(["2026-10-17T23:59", "2026-10-21T23:59"], [o["paymentEnd"] for o in result[0]["offers"]])
        for key in ("applyStart", "applyEnd", "resultDate", "paymentEnd"):
            self.assertNotIn(key, result[0])
        self.assertEqual("オンライン特典会・抽選販売", rows[0]["ticketType"])
        again, report = apply_known_corrections(result)
        self.assertEqual(result, again)
        self.assertEqual(0, report["sweetOnline20261023RowsCollapsed"])
        refreshed, _ = apply_known_corrections([*result, *rows])
        self.assertEqual(1, len(refreshed))
        self.assertEqual(2, len(refreshed[0]["offers"]))

    def test_other_times_dates_goods_or_groups_are_never_forced_together(self):
        for change in ({"startTime": "18:00"}, {"eventDate": "2026-10-24"},
                       {"group": "CANDY TUNE"}, {"url": "https://sukisuki-shop.com/goods/unknown"}):
            rows = self.rows()
            rows[1].update(change)
            result, report = apply_known_corrections(rows)
            self.assertEqual(2, len(result))
            self.assertEqual(0, report["sweetOnline20261023RowsCollapsed"])


class PiaNoticeAndSweetWinterUpgradeTests(unittest.TestCase):
    def test_candy_niigata_official_and_playguide_rows_merge_into_one_performance(self):
        from performance_entities import build_public_events

        official = {
            "id": "official-niigata", "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "eventDate": "2026-11-17", "venue": "新潟県 新潟県民会館",
            "openTime": None, "startTime": None,
            "ticketType": "現在受付なし", "eventScope": "kawaii-lab",
            "url": "https://candytune.asobisystem.com/live_information/detail/40736",
            "schedule": [{"date": "2026-11-17", "venue": "新潟県 新潟県民会館",
                          "openTime": "17:30", "startTime": "18:30"}],
        }
        playguide = {
            "id": "eplus-niigata", "group": "CANDY TUNE",
            "title": "JAPAN TOUR 2026 - AUTUMN",
            "eventDate": "2026-11-17", "venue": "新潟県民会館 大ホール",
            "openTime": "17:30", "startTime": "18:30",
            "ticketType": "先着 ★一般発売", "applyStart": "2026-09-19T10:00",
            "applyEnd": "2026-11-15T18:00", "eventScope": "kawaii-lab",
            "url": "https://eplus.jp/sf/detail/3923750001",
        }
        bundled = {
            "id": "eplus-bundle", "group": "CANDY TUNE", "title": "CANDY TUNE",
            "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "eventDate": "2026-11-17", "eventEndDate": "2026-11-19",
            "venue": "複数会場（全2公演）", "startTime": "18:30",
            "venues": ["新潟県民会館 大ホール", "本多の森北電ホール"],
            "schedule": [
                {"date": "2026-11-17", "venue": "新潟県民会館 大ホール",
                 "openTime": "17:30", "startTime": "18:30"},
                {"date": "2026-11-19", "venue": "本多の森北電ホール",
                 "openTime": "17:30", "startTime": "18:30"},
            ],
            "ticketType": "現在受付なし", "eventScope": "kawaii-lab",
            "url": "https://eplus.jp/sf/detail/3923750001",
        }

        corrected, report = apply_known_corrections([official, playguide, bundled])
        public, _ = build_public_events(corrected)
        niigata = [row for row in public if row.get("eventDate") == "2026-11-17"]

        self.assertEqual(3, report["candyNiigataVenueFixed"])
        self.assertEqual(1, len(niigata))
        self.assertEqual("新潟県 新潟県民会館 大ホール", niigata[0]["venue"])
        self.assertEqual(1, len(niigata[0]["offers"]))
        self.assertEqual("先着 ★一般発売", niigata[0]["offers"][0]["ticketType"])

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["candyNiigataVenueFixed"])

    def test_exact_pia_notice_offers_gain_result_time_without_new_band(self):
        row = {
            "id": "noel", "group": "FRUITS ZIPPER",
            "title": "FRUITS ZIPPER 早瀬ノエル 生誕祭 2026",
            "eventDate": "2026-12-17", "startTime": "19:00",
            "ticketType": "FC先行", "applyStart": "2026-10-09T12:00",
            "applyEnd": "2026-10-15T23:59",
            "url": "https://fruitszipper.asobisystem.com/news/detail/92290",
        }
        result, report = apply_known_corrections([row])
        corrected = next(item for item in result if item.get("id") == "noel")
        self.assertEqual(1, report["piaResultNoticesAttached"])
        self.assertEqual("2026-10-22T20:00", corrected["resultDate"])
        self.assertIn("https://kawaiilab.asobisystem.com/news/detail/93888", corrected["urls"])
        again, report = apply_known_corrections(result)
        self.assertEqual(result, again)
        self.assertEqual(0, report["piaResultNoticesAttached"])

    def test_pia_notice_result_metadata_survives_public_offer_generation(self):
        from performance_entities import build_public_events

        row = {
            "id": "noel", "group": "FRUITS ZIPPER",
            "title": "FRUITS ZIPPER 早瀬ノエル 生誕祭 2026",
            "eventDate": "2026-12-17", "startTime": "19:00", "venue": "Zepp Shinjuku",
            "eventScope": "kawaii-lab", "ticketType": "FC先行",
            "applyStart": "2026-10-09T12:00", "applyEnd": "2026-10-15T23:59",
            "url": "https://fruitszipper.asobisystem.com/news/detail/92290",
        }
        corrected, _ = apply_known_corrections([row])
        public, _ = build_public_events(corrected)
        performance = next(item for item in public if item.get("eventDate") == "2026-12-17")
        offer = performance["offers"][0]
        self.assertEqual("2026-10-22T20:00", offer["resultDate"])
        self.assertEqual("https://kawaiilab.asobisystem.com/news/detail/93888", offer["resultDateSource"])
        self.assertIn("マイページ", offer["resultDeliveryNotice"])

    def test_pia_notice_enriches_fifth_anniversary_tour(self):
        row = {
            "id": "tour", "group": "KAWAII LAB.合同", "eventDate": "2027-01-30",
            "eventTitle": "KAWAII LAB. 5th ANNIVERSARY TOUR", "ticketType": "FC先行",
            "applyStart": "2026-10-12T18:30", "applyEnd": "2026-10-18T23:59",
            "url": "https://kawaiilab.asobisystem.com/news/detail/92410",
        }
        corrected, report = apply_known_corrections([row])
        self.assertEqual("2026-10-23T18:00", corrected[0]["resultDate"])
        self.assertEqual(1, report["piaResultNoticesAttached"])

    def test_itakura_official_resale_sources_are_merged(self):
        legacy = {
            "id": "legacy", "group": "CUTIE STREET",
            "title": "板倉可奈 生誕祭 2026", "eventDate": "2026-11-11",
            "startTime": "19:00", "ticketType": "リセール",
            "applyStart": "2026-11-09T10:00", "applyEnd": "2026-11-10T23:59",
            "url": "https://cutiestreet.asobisystem.com/live_information/detail/46338",
            "urls": [
                "https://cutiestreet.asobisystem.com/live_information/detail/46338",
                "https://cutiestreet.asobisystem.com/news/detail/94166",
            ],
        }
        current = {
            "id": "current", "group": "CUTIE STREET",
            "title": "板倉可奈 生誕祭 2026", "eventDate": "2026-11-11",
            "startTime": "19:00", "ticketType": "公式リセール",
            "applyStart": "2026-11-09T10:00", "applyEnd": "2026-11-10T23:59",
            "url": "https://kawaiilab.asobisystem.com/news/detail/95013",
        }
        result, report = apply_known_corrections([legacy, current])
        resales = [row for row in result if "リセール" in str(row.get("ticketType") or "")]
        self.assertEqual(1, len(resales))
        self.assertEqual("公式リセール", resales[0]["ticketType"])
        self.assertIn("https://kawaiilab.asobisystem.com/news/detail/95013", resales[0]["urls"])
        self.assertIn("https://cutiestreet.asobisystem.com/news/detail/94166", resales[0]["urls"])
        self.assertEqual(2, report["itakuraOfficialResaleFixed"])
        self.assertEqual(1, report["semanticTicketDuplicatesRemoved"])
        again, report = apply_known_corrections(result)
        self.assertEqual(result, again)
        self.assertEqual(0, report["itakuraOfficialResaleFixed"])
        self.assertEqual(0, report["semanticTicketDuplicatesRemoved"])

    def test_sweet_winter_upgrade_is_one_offer_per_occurrence(self):
        source = "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026"
        seed = {"id": "tour", "group": "SWEET STEADY",
                "title": "SWEET STEADY JAPAN TOUR 2026 -WINTER-",
                "eventDate": "2026-11-13", "eventEndDate": "2026-12-18",
                "startTime": "18:30", "url": source, "ticketType": "現在受付なし"}
        result, report = apply_known_corrections([seed])
        upgrades = [row for row in result if row.get("ticketType") == "アップグレード抽選"]
        self.assertEqual(4, report["sweetWinterUpgradeOffersAdded"])
        self.assertEqual({"2026-11-13", "2026-12-03", "2026-12-06", "2026-12-18"},
                         {row["eventDate"] for row in upgrades})
        self.assertTrue(all(row["applyStart"] == "2026-10-23T18:00" and
                            row["applyEnd"] == "2026-10-26T23:59" for row in upgrades))
        self.assertTrue(all("https://sweetsteady.asobisystem.com/news/detail/93491" in row["urls"]
                            for row in upgrades))
        again, report = apply_known_corrections(result)
        self.assertEqual(result, again)
        self.assertEqual(0, report["sweetWinterUpgradeOffersAdded"])

    def test_sweet_winter_resale_without_time_joins_verified_occurrence(self):
        from performance_entities import build_public_events

        feature = "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026"
        official = {
            "id": "osaka-official", "group": "SWEET STEADY",
            "title": "SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle",
            "eventDate": "2026-12-03", "venue": "大阪府 フェニーチェ堺 大ホール",
            "openTime": "17:30", "startTime": "18:30", "url": feature,
            "ticketType": "現在受付なし", "eventScope": "kawaii-lab",
        }
        resale = {
            "id": "resale", "group": "SWEET STEADY",
            "title": "『SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle』公演 リセールサービスのお知らせ",
            "eventDate": "2026-12-03", "ticketType": "公式リセール",
            "applyStart": "2026-12-01T10:00", "applyEnd": "2026-12-02T23:59",
            "url": "https://sweetsteady.asobisystem.com/news/detail/92636",
            "sourceType": "resale-official", "eventScope": "kawaii-lab",
        }

        corrected, report = apply_known_corrections([official, resale])
        repaired = next(row for row in corrected if row.get("id") == "resale")
        self.assertEqual("18:30", repaired["startTime"])
        self.assertEqual("大阪府 フェニーチェ堺 大ホール", repaired["venue"])
        self.assertEqual("resale", repaired["ticketProvider"])
        self.assertEqual("resale", repaired["saleFamily"])
        public, _ = build_public_events(corrected)
        performances = [row for row in public if row.get("group") == "SWEET STEADY"
                        and row.get("eventDate") == "2026-12-03"]
        self.assertEqual(1, len(performances))
        self.assertIn("公式リセール", [offer["ticketType"] for offer in performances[0]["offers"]])
        self.assertGreaterEqual(report["sweetWinterTicketFactsFixed"], 1)

    def test_sweet_winter_repairs_fc_deadline_title_and_current_presale(self):
        source = "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026"
        seed = {
            "id": "tour", "group": "SWEET STEADY",
            "title": "「SWEET STEADY JAPAN TOUR 2026 -WINTER-」 開催決定!FC先行開始!",
            "eventTitle": "SWEET STEADY JAPAN TOUR 2026 -WINTER-」 開催決定",
            "eventDate": "2026-11-13", "eventEndDate": "2026-12-18",
            "venue": "複数会場（全4公演）", "startTime": "18:30",
            "url": source, "urls": [source], "ticketType": "SWEET STEADY FC先行",
            "applyStart": "2026-08-23T20:00", "applyEnd": "2026-11-13",
        }
        result, report = apply_known_corrections([seed])
        repaired = next(row for row in result if row.get("id") == "tour")
        self.assertEqual("2026-09-13T23:59", repaired["applyEnd"])
        self.assertEqual(
            "SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle",
            repaired["eventTitle"],
        )
        presales = [row for row in result if row.get("ticketType") == "プレリザーブ"]
        self.assertEqual(4, report["sweetWinterPresaleOffersAdded"])
        self.assertEqual(
            {"2026-11-13", "2026-12-03", "2026-12-06", "2026-12-18"},
            {row["eventDate"] for row in presales},
        )
        self.assertTrue(all(row["applyStart"] == "2026-10-25T12:00" and
                            row["applyEnd"] == "2026-10-28T23:59" for row in presales))
        self.assertTrue(all(row["url"] == "https://w.pia.jp/t/sweetsteady-winter2026/"
                            for row in presales))
        again, report = apply_known_corrections(result)
        self.assertEqual(result, again)
        self.assertEqual(0, report["sweetWinterPresaleOffersAdded"])

    def test_sweet_winter_second_presale_is_one_offer_per_occurrence(self):
        source = "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026"
        seed = {"id": "tour", "group": "SWEET STEADY",
                "title": "SWEET STEADY JAPAN TOUR 2026 -WINTER-",
                "eventDate": "2026-11-13", "eventEndDate": "2026-12-18",
                "startTime": "18:30", "url": source, "ticketType": "現在受付なし"}
        result, report = apply_known_corrections([seed])
        presales = [row for row in result if row.get("ticketType") == "プレリザーブ2次"]
        self.assertEqual(4, report["sweetWinterPresale2OffersAdded"])
        self.assertEqual({"2026-11-13", "2026-12-03", "2026-12-06", "2026-12-18"},
                         {row["eventDate"] for row in presales})
        self.assertTrue(all(row["applyStart"] == "2026-11-07T11:00" and
                            row["applyEnd"] == "2026-11-15T23:59" for row in presales))
        self.assertTrue(all(row["url"] == "https://w.pia.jp/t/sweetsteady-winter2026/"
                            for row in presales))
        again, report = apply_known_corrections(result)
        self.assertEqual(result, again)
        self.assertEqual(0, report["sweetWinterPresale2OffersAdded"])

    def test_sweet_winter_incomplete_multiday_presale_does_not_create_false_time(self):
        feature = "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026"
        pia = "https://w.pia.jp/t/sweetsteady-winter2026/"
        official = {"id": "tour", "group": "SWEET STEADY",
                    "title": "SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle",
                    "eventDate": "2026-11-13", "eventEndDate": "2026-12-18",
                    "url": feature, "ticketType": "現在受付なし"}
        incomplete = {"id": "legacy", "group": "SWEET STEADY",
                      "title": "SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle",
                      "eventDate": "2026-12-03", "eventEndDate": "2026-12-18",
                      "eventDates": ["2026-12-03", "2026-12-06", "2026-12-18"],
                      "startTime": "18:30", "ticketType": "プレリザーブ2次",
                      "applyStart": None, "applyEnd": "2026-11-15T23:59",
                      "url": pia, "urls": [pia, feature]}
        result, report = apply_known_corrections([official, incomplete])
        self.assertNotIn("legacy", [row.get("id") for row in result])
        self.assertEqual(1, report["sweetWinterIncompletePresaleRowsRemoved"])

    def test_sweet_winter_atsugi_upgrade_merges_with_the_official_performance(self):
        from performance_entities import build_public_events

        source = "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026"
        official = {
            "id": "atsugi-official", "group": "SWEET STEADY",
            "title": "SWEET STEADY JAPAN TOUR 2026 -WINTER-",
            "eventDate": "2026-11-13", "venue": "神奈川県 厚木市文化会館 大ホール",
            "openTime": "17:30", "startTime": "18:30", "url": source,
            "ticketType": "現在受付なし", "eventScope": "kawaii-lab",
            "primarySource": "official",
        }
        legacy_upgrade = {
            "id": "known-sweet-winter-upgrade-20261113", "group": "SWEET STEADY",
            "title": "SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle",
            "eventDate": "2026-11-13", "venue": "神奈川県 厚木市文化会館",
            "openTime": "17:30", "startTime": "18:30", "url": source,
            "urls": [source, "https://sweetsteady.asobisystem.com/news/detail/93491"],
            "ticketType": "アップグレード抽選", "applyStart": "2026-10-23T18:00",
            "applyEnd": "2026-10-26T23:59", "eventScope": "kawaii-lab",
            "primarySource": "official",
        }
        corrected, report = apply_known_corrections([official, legacy_upgrade])
        public, _ = build_public_events(corrected)
        atsugi = [row for row in public if row.get("eventDate") == "2026-11-13"]

        self.assertEqual(1, report["sweetWinterUpgradeOffersFixed"])
        self.assertEqual(1, len(atsugi))
        self.assertEqual("神奈川県 厚木市文化会館 大ホール", atsugi[0]["venue"])
        self.assertEqual(3, len(atsugi[0]["offers"]))
        self.assertEqual(
            {"アップグレード抽選", "プレリザーブ", "プレリザーブ2次"},
            {offer["ticketType"] for offer in atsugi[0]["offers"]},
        )

    def test_cutie_pacifico_fc_lottery_repairs_occurrence_and_payment_deadline(self):
        row = {
            "id": "fc-lottery", "group": "CUTIE STREET",
            "title": "11/3 CUTIE STREET大特典会",
            "eventCategory": "large-benefit", "eventDate": "2026-11-03",
            "venue": "パシフィコ横浜",
            "schedule": [{"date": "2026-11-03", "venue": "パシフィコ横浜", "startTime": "11:20"}],
            "ticketType": "FC限定・対象商品応募（抽選）",
            "resultDate": "2026-10-27", "paymentEnd": "2026-12-02",
            "url": "https://cutiestreet.asobisystem.com/news/detail/93831",
        }
        result, report = apply_known_corrections([row])
        self.assertEqual(1, report["cutiePacificoFcLotteryFixed"])
        self.assertEqual("神奈川県 パシフィコ横浜 展示ホールD", result[0]["venue"])
        self.assertEqual(result[0]["venue"], result[0]["schedule"][0]["venue"])
        self.assertEqual("2026-10-28T23:59", result[0]["paymentEnd"])
        again, report = apply_known_corrections(result)
        self.assertEqual(result, again)
        self.assertEqual(0, report["cutiePacificoFcLotteryFixed"])

    def test_unrelated_rows_do_not_gain_notice_or_upgrade(self):
        unrelated = {"id": "other", "group": "CANDY TUNE", "eventDate": "2026-12-17",
                     "title": "Other", "ticketType": "FC先行",
                     "applyStart": "2026-10-09T12:00", "applyEnd": "2026-10-15T23:59",
                     "url": "https://candytune.asobisystem.com/news/detail/other"}
        result, report = apply_known_corrections([unrelated])
        self.assertEqual([unrelated], result)
        self.assertEqual(0, report["piaResultNoticesAttached"])
        self.assertEqual(0, report["sweetWinterUpgradeOffersAdded"])



    def test_cutie_asia_tour_reconnects_date_specific_schedule_links(self):
        from apply_known_schedule_corrections import _upsert_cutie_asia_tour
        from reconcile_official_schedule_index import reconcile
        base = "https://cutiestreet.asobisystem.com/live_information/detail/"
        news = "https://cutiestreet.asobisystem.com/news/detail/98036"
        # A bundled collector row retained Hong Kong as Yokohama's detail.
        dates = {"2027-04-24": base + "48079", "2027-05-09": base + "48080",
                 "2027-05-22": base + "48081"}
        seed = dict(id="bundle", group="CUTIE STREET", title="CUTIE STREET 1st ASIA TOUR 2027",
                    eventDate="2027-04-24", eventDates=list(dates), url=news,
                    urls=[news, *dates.values()], officialScheduleUrl=base + "48081",
                    venues=["ぴあアリーナMM", "Zepp New Taipei", "香港 TBA"])
        rows, _ = _upsert_cutie_asia_tour([seed])
        self.assertEqual(3, len(rows))
        index = {"entries": [dict(date=day, group="CUTIE STREET", url=url, representedBy="bundle")
                             for day, url in dates.items()]}
        for row in rows:
            url = dates[row["eventDate"]]
            self.assertEqual(url, row["officialScheduleUrl"])
            self.assertEqual([news, url], row["urls"])
            self.assertEqual([row["venue"]], row.get("venues", [row["venue"]]))
            self.assertNotIn("applyStart", row)
        report = reconcile({"events": rows}, index, finalize=False)
        self.assertEqual(0, report["unresolvedCount"])
        self.assertEqual([r["id"] for r in rows], [e["representedBy"] for e in index["entries"]])
        self.assertEqual((rows, 0), _upsert_cutie_asia_tour(rows))

    def test_cutie_asia_tour_occurrences_are_added_once_without_guessed_times(self):
        seed = {
            "id": "collector-anchor",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET 1st ASIA TOUR 2027",
            "eventDate": "2027-04-24",
            "venue": "ぴあアリーナMM",
            "url": "https://cutiestreet.asobisystem.com/news/detail/98036",
        }
        corrected, report = apply_known_corrections([seed])
        asia = [row for row in corrected if "ASIA TOUR 2027" in row.get("title", "")]
        self.assertEqual(3, report["cutieAsiaTourPerformancesAdded"])
        self.assertEqual(
            ["2027-04-24", "2027-05-09", "2027-05-22"],
            [row["eventDate"] for row in asia],
        )
        self.assertEqual(
            ["神奈川県 ぴあアリーナMM", "台湾 Zepp New Taipei", "香港（会場後日発表）"],
            [row["venue"] for row in asia],
        )
        self.assertTrue(all("openTime" not in row and "startTime" not in row for row in asia))
        self.assertTrue(all(row["ticketType"] == "受付情報未発表" for row in asia))
        self.assertTrue(all(row["applicationDisplayMode"] == "schedule-only" for row in asia))

        again, second_report = apply_known_corrections(corrected)
        self.assertEqual(corrected, again)
        self.assertEqual(0, second_report["cutieAsiaTourPerformancesAdded"])


class FruitsSynergyOnlineTests(unittest.TestCase):
    def test_two_reception_rounds_are_one_online_event_with_two_offers(self):
        official = "https://fruitszipper.asobisystem.com/live_information/detail/44318"
        first_goods = "https://sukisuki-shop.com/goods/6500000004023"
        second_goods = "https://sukisuki-shop.com/goods/6500000004943"
        common = {
            "group": "FRUITS ZIPPER",
            "title": "FRUITS ZIPPER 4th Anniversary 写真集 『SYNERGY』オンライン特典会",
            "eventDate": "2026-11-01", "startTime": "18:00",
            "venue": "オンライン（SUKISUKI）", "eventCategory": "online-benefit",
        }
        rows = [
            {"id": "official", "group": "FRUITS ZIPPER",
             "title": "FRUITS ZIPPER 4th Anniversary写真集 オンライン特典会",
             "eventTitle": "FRUITS ZIPPER 4th Anniversary写真集 オンライン特典会",
             "eventDate": "2026-11-01", "venue": "その他 オンライン",
             "eventCategory": "online-benefit", "ticketType": "現在受付なし",
             "url": official, "urls": [official]},
            {**common, "id": "initial", "ticketType": "オンライン特典会",
             "applyStart": "2026-08-28T18:00", "applyEnd": "2026-09-03T23:59",
             "resultDate": "2026-09-30", "url": first_goods, "urls": [first_goods]},
            {**common, "id": "additional", "ticketType": "オンライン特典会・先着販売",
             "applyStart": "2026-10-23T20:00", "applyEnd": "2026-11-01T18:30",
             "url": second_goods, "urls": [second_goods]},
        ]
        result, report = apply_known_corrections(rows)
        self.assertEqual(2, report["fruitsSynergy20261101RowsCollapsed"])
        synergy = [row for row in result if row.get("id") == "known-fruits-synergy-online-20261101"]
        self.assertEqual(1, len(synergy))
        self.assertEqual(official, synergy[0]["url"])
        self.assertEqual(2, len(synergy[0]["offers"]))
        self.assertEqual({first_goods, second_goods}, {offer["url"] for offer in synergy[0]["offers"]})
        self.assertEqual("2026-09-30", synergy[0]["offers"][0]["resultDate"])
        again, second_report = apply_known_corrections(result)
        self.assertEqual(result, again)
        self.assertEqual(0, second_report["fruitsSynergy20261101RowsCollapsed"])

    def test_different_online_event_is_not_collapsed(self):
        unrelated = {
            "id": "other", "group": "FRUITS ZIPPER", "title": "別のオンライン特典会",
            "eventDate": "2026-11-01", "startTime": "18:00",
            "venue": "オンライン（SUKISUKI）", "eventCategory": "online-benefit",
            "ticketType": "オンライン特典会", "url": "https://sukisuki-shop.com/goods/other",
        }
        result, report = apply_known_corrections([unrelated])
        self.assertEqual([unrelated], result)
        self.assertEqual(0, report["fruitsSynergy20261101RowsCollapsed"])


class December4VerifiedOffersTest(unittest.TestCase):
    def test_separate_occurrences_and_vendor_windows(self):
        from apply_known_schedule_corrections import _upsert_december4_verified_offers as update

        eplus = {"id": "eplus", "group": "FRUITS ZIPPER",
                 "title": "HIROSHIMA CONTI-NeW FeS 2026", "eventDate": "2026-12-05",
                 "url": "https://eplus.jp/festival", "applyEnd": "2026-12-04T20:00"}
        next_day = dict(eplus, id="sunday", eventDate="2026-12-06")
        fc = {"id": "group-fc", "group": "SWEET STEADY",
              "title": "SWEET STEADY 山内咲奈 BIRTHDAY LIVE 2027",
              "eventDate": "2027-02-28", "ticketType": "FC先行",
              "url": "https://sweetsteady.asobisystem.com/news/detail/96996"}
        lottery = {"id": "merged-lottery", "group": "CANDY TUNE",
                   "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN",
                   "eventDate": "2026-12-08", "eventDates": ["2026-12-08", "2026-12-09"],
                   "url": "https://candytune.asobisystem.com/news/detail/98561",
                   "ticketType": "特別抽選会"}
        corrected, count = update([eplus, next_day, fc, lottery])
        self.assertEqual(4, count)
        by_id = {row["id"]: row for row in corrected}
        for unchanged in (eplus, next_day, fc):
            self.assertEqual(unchanged, by_id[unchanged["id"]])
        self.assertNotIn(lottery["id"], by_id)
        pia = by_id["hiroshima-continew-20261205-pia-general"]
        self.assertEqual(("2026-12-05", "2026-12-04T23:59", "pia"),
                         (pia["eventDate"], pia["applyEnd"], pia["primarySource"]))
        sakina = by_id["sweet-sakina-central-fc-20270228"]
        self.assertEqual(("KAWAII LAB. FC先行", "2026-12-04T12:00", "2026-12-09T23:59"),
                         (sakina["ticketType"], sakina["applyStart"], sakina["applyEnd"]))
        self.assertNotIn("resultDate", sakina)
        for day, times in (("08", ("13:30", "17:00")), ("09", ("13:00", "16:30"))):
            item = by_id[f"candy-tokyo-cd-lottery-202612{day}"]
            self.assertEqual(f"2026-12-{day}T{times[0]}", item["applyStart"])
            self.assertIn("〜" + times[1], item["ticketType"])
            self.assertIsNone(item["applyEnd"])
        self.assertEqual((corrected, 0), update(corrected))
        self.assertEqual(([next_day], 0), update([next_day]))


    def test_sweet_aichi_cd_lottery_is_not_admission_or_a_fixed_deadline(self):
        from apply_known_schedule_corrections import _upsert_december4_verified_offers as update

        anchor = {"id": "aichi-resale", "group": "SWEET STEADY",
                  "title": "SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle",
                  "venue": "愛知県 Niterra日本特殊陶業市民会館フォレストホール",
                  "eventDate": "2026-12-06", "ticketType": "公式リセール",
                  "applyEnd": "2026-12-05T23:59"}
        tokyo = dict(anchor, id="tokyo", eventDate="2026-12-18", venue="東京都 SGCホール有明")
        stale = dict(anchor, id="early-close-misread", ticketType="特別抽選会",
                     url="https://sweetsteady.asobisystem.com/news/detail/98220",
                     applyEnd="2026-12-06T15:30")
        self.assertEqual(([tokyo], 0), update([tokyo]))
        rows, count = update([anchor, tokyo, stale])
        self.assertEqual(1, count)
        self.assertEqual([anchor, tokyo], rows[:-1])
        lottery = rows[-1]
        self.assertEqual(("2026-12-06T12:00", None, "offers", "observed"),
                         (lottery["applyStart"], lottery["applyEnd"],
                          lottery["applicationDisplayMode"], lottery["applicationStatus"]))
        self.assertNotIn("deadlineVerified", lottery)
        self.assertIn("12:00〜15:30予定", lottery["ticketType"])
        self.assertIn("S賞は前売券所持者のみ", lottery["ticketType"])
        self.assertIn("https://sweetsteady.asobisystem.com/news/detail/96141", lottery["urls"])
        self.assertIn("https://x.com/SWEET_STEADY/status/2129406542512562433", lottery["urls"])
        self.assertIn("公演は完売・当日券なし", lottery["ticketType"])
        self.assertEqual((rows, 0), update(rows))

    def test_shiraishi_venue_lottery_does_not_change_admission_or_invent_deadline(self):
        from apply_known_schedule_corrections import _upsert_december4_verified_offers as update

        admission = {"id": "pia", "group": "SWEET STEADY",
                     "title": "SWEET STEADY 白石まゆみ BIRTHDAY LIVE 2026",
                     "eventDate": "2026-12-08", "ticketType": "一般発売"}
        url = "https://sweetsteady.asobisystem.com/news/detail/98658"
        misread = dict(admission, id="lottery", url=url, ticketType="特別抽選会",
                       applyEnd="2026-12-08T17:00")
        rows, count = update([admission, misread])
        self.assertEqual(1, count)
        self.assertEqual(admission, rows[0])
        self.assertEqual(2, len(rows))
        lottery = rows[1]
        self.assertEqual(url, lottery["url"])
        self.assertEqual("2026-12-08T14:30", lottery["applyStart"])
        self.assertIsNone(lottery["applyEnd"])
        self.assertIn("先行は公演券不要", lottery["ticketType"])
        self.assertEqual((rows, 0), update(rows))

    def test_closed_candy_general_is_not_an_open_promoter_offer(self):
        from apply_known_schedule_corrections import _reconcile_candy_tokyo_ended_general_sales as update

        old = {"id": "promoter-summary", "group": "CANDY TUNE",
               "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
               "venue": "東京都 東京ガーデンシアター", "eventDate": "2026-12-08",
               "eventDates": ["2026-12-08", "2026-12-09"], "ticketType": "一般発売",
               "sourceChannel": "promoter-general-sale", "ticketProvider": "promoter",
               "applyStart": "2026-10-24T10:00",
               "url": "https://red-hot.ne.jp/play/detail.php?pid=py28329"}
        other = dict(old, id="other-vendor", url="https://example.com/other", ticketProvider="lawson")
        resale = dict(old, id="resale", ticketType="公式リセール")
        rows, count = update([old, other, resale])
        self.assertEqual(3, count)
        self.assertIn(other, rows)
        self.assertIn(resale, rows)
        self.assertNotIn(old, rows)
        updates = [r for r in rows if r["id"].startswith("candy-tokyo-pia-general-")]
        self.assertEqual(["006", "007"], [r["url"][-3:] for r in updates])
        self.assertEqual(["19:00", "18:30"], [r["startTime"] for r in updates])
        self.assertTrue(all(r["applyEnd"] == "2026-12-03T23:59"
                            and r["applicationStatus"] == "ended" for r in updates))
        self.assertEqual((rows, 0), update(rows))


    def test_fukuyama_deadline_and_earlier_rounds_are_separate(self):
        from apply_known_schedule_corrections import _reconcile_candy_fukuyama_birthday_offers as reconcile

        promoter = {"id": "old", "group": "CANDY TUNE", "title": "福山梨乃 生誕祭",
                    "eventDate": "2026-12-16", "url": "https://red-hot.ne.jp/play/detail.php?pid=py28763",
                    "ticketProvider": "pia", "ticketType": "一般発売", "applyStart": "2026-11-15T10:00"}
        other = dict(promoter, id="other", eventDate="2026-12-17")
        rows, n = reconcile([promoter, other])
        self.assertEqual(6, n)
        self.assertNotIn(promoter, rows)
        self.assertIn(other, rows)
        offers = {r["ticketType"]: r for r in rows if r is not other}
        self.assertEqual("2026-12-10T23:59", offers["一般発売"]["applyEnd"])
        self.assertEqual("2026-11-07T20:00", offers["プレリザーブ"]["resultDate"])
        self.assertEqual("2026-11-16T23:59", offers["アップグレード抽選"]["applyEnd"])
        self.assertEqual("2026-10-22T23:59", offers["KAWAII LAB. FC先行"]["applyEnd"])
        self.assertEqual("2026-10-14T23:59", offers["FC先行"]["applyEnd"])
        current = offers["一般発売（12/15締切分）"]
        self.assertEqual("2026-12-15T23:59", current["applyEnd"])
        self.assertTrue(offers["一般発売"]["url"].endswith("rlsCd=001"))
        self.assertTrue(current["url"].endswith("rlsCd=002"))
        self.assertIn("2132347350823899275", " ".join(current["urls"]))
        self.assertEqual((rows, 0), reconcile(rows))
        closed_002 = dict(current, id="collected", url=current["url"] + "&lotRlsCd=",
                          applicationStatus="sold_out", applyStart=None)
        closed, _ = reconcile([*rows, closed_002])
        final_002, = [r for r in closed if r.get("url") == current["url"]]
        self.assertEqual("sold_out", final_002["applicationStatus"])
        self.assertEqual((closed, 0), reconcile(closed))


    def test_cutie_korea_meet_and_greet_keeps_two_purchase_lotteries(self):
        from apply_known_schedule_corrections import _attach_cutie_korea_meet_greet as attach
        from normalize_external_event_public_view import normalize_public_events
        anchor = "https://cutiestreet.asobisystem.com/live_information/detail/49103"
        row = {"id": "8795939fd23620b4", "group": "CUTIE STREET", "eventDate": "2027-01-17",
               "title": "『MEET & GREET in Korea』", "venue": "その他 韓国", "url": anchor,
               "sourceType": "official-schedule", "eventScope": "external",
               "ticketType": "現在受付なし", "applicationStatus": "none"}
        unrelated = dict(row, id="other", url=anchor.replace("49103", "42855"))
        other_day = dict(row, id="other-day", eventDate="2027-01-23")
        other_group = dict(row, id="other-group", group="CANDY TUNE")
        self.assertEqual(1, attach([row, unrelated, other_day, other_group]))
        self.assertEqual("15:00", row["startTime"])
        self.assertEqual("offers", row["applicationDisplayMode"])
        self.assertNotIn("openTime", row)
        self.assertNotIn("offers", unrelated)
        self.assertNotIn("offers", other_day)
        self.assertNotIn("offers", other_group)
        offers = {o["sourceRowId"]: o for o in row["offers"]}
        self.assertEqual(2, len(offers))
        for o in offers.values():
            self.assertEqual("2026-12-28T11:00", o["applyStart"])
            self.assertEqual("2027-01-09T23:59", o["applyEnd"])
            self.assertEqual("2027-01-10T12:00", o["resultDate"])
            self.assertTrue(o["deadlineVerified"])
            self.assertIn("SIGN20270117.jpg", o["deadlineSource"])
        self.assertIn("15:00", offers["cutie-korea-20270117-video"]["ticketType"])
        self.assertIn("16:15", offers["cutie-korea-20270117-sign"]["ticketType"])
        self.assertIn("/Search/Product/result/keyword/CUTIE+STREET", offers["cutie-korea-20270117-video"]["url"])
        self.assertIn("126935", offers["cutie-korea-20270117-sign"]["url"])
        self.assertEqual(0, attach([row, unrelated, other_day, other_group]))
        public, _ = normalize_public_events(build_public_events([row])[0])
        self.assertEqual(1, len(public))
        self.assertEqual(2, len(public[0]["offers"]))
        row["offers"][0]["applicationStatus"] = "closed"
        self.assertEqual(0, attach([row]))
        self.assertEqual("closed", row["offers"][0]["applicationStatus"])

    def test_korea_keeps_one_occurrence_and_distinct_seller_windows(self):
        from apply_known_schedule_corrections import _attach_cutie_korea_ticket_offers as attach
        row = {"id": "korea", "group": "CUTIE STREET", "eventDate": "2027-01-23", "venue": "KINTEX Hall 9A",
               "url": "https://cutiestreet.asobisystem.com/live_information/detail/42855", "eventScope": "kawaii-lab"}
        local = dict(row, id="other", url="https://cutiestreet.asobisystem.com/live_information/detail/42856")
        self.assertEqual(1, attach([row, local]))
        self.assertEqual("18:00", row["startTime"])
        self.assertNotIn("openTime", row)
        self.assertNotIn("offers", local)
        offers = {o["sourceRowId"].removeprefix("cutie-korea-20270123-"): o for o in row["offers"]}
        self.assertEqual(4, len(offers))
        self.assertEqual("2027-01-22T11:00", offers["melon-general"]["applyEnd"])
        self.assertIn("prodId=213705", offers["melon-general"]["deadlineSource"])
        self.assertEqual("2026-08-13T19:00", offers["weverse-fc-lottery"]["resultDate"])
        self.assertEqual("2026-08-23T23:59", offers["melon-fc-sale"]["applyEnd"])
        self.assertEqual("2026-09-15T23:59", offers["jtb-ticket-package"]["paymentEnd"])
        self.assertEqual(0, attach([row, local]))




class SsuggoiLovezDayTicketTest(unittest.TestCase):
    def test_door_notice_does_not_reopen_advance_sale(self):
        from apply_known_schedule_corrections import _add_ssuggoi_lovez_day_ticket as add
        from normalize_external_event_public_view import normalize_public_events

        anchor = dict(id="lovez", group="MORE STAR", eventDate="2026-12-10",
                      venue="東京都 渋谷LOVEZ", startTime="12:15",
                      title="ッスッゴイライブ -8th Anniversary SP-",
                      url="https://morestar.asobisystem.com/live_information/detail/47350",
                      ticketType="現在受付なし", applicationDisplayMode="schedule-only")
        advance = dict(anchor, id="advance", ticketType="一般販売", ticketProvider="ticketdive",
                       url="https://ticketdive.com/event/1210_ssuggoi_8th_lovez",
                       applyStart="2026-11-09T21:00", applyEnd="2026-12-09T23:59",
                       applicationDisplayMode="offers")
        self.assertEqual(add([advance]), ([advance], 0))
        corrected, count = add([anchor, advance])
        self.assertEqual(count, 1)
        self.assertEqual(add(corrected), (corrected, 0))
        public, _ = normalize_public_events(build_public_events(corrected)[0])
        self.assertEqual(len(public), 1)
        self.assertEqual(public[0]["performanceTime"], "18:10")
        self.assertEqual(len(public[0]["offers"]), 2)
        presale = next(o for o in public[0]["offers"] if o.get("provider") == "ticketdive")
        self.assertEqual(presale["applyEnd"], "2026-12-09T23:59")
        notice = next(o for o in public[0]["offers"] if o.get("provider") == "official")
        self.assertEqual(notice["applicationDisplayMode"], "notice-only")
        self.assertTrue(notice["url"].endswith("2130804999240454318"))
        self.assertNotIn("applyStart", notice)
        self.assertNotIn("applyEnd", notice)


if __name__ == "__main__":
    unittest.main()


class OsakaExpoScheduleTests(unittest.TestCase):
    def test_same_external_performance_keeps_only_exact_first_lottery_and_later_rounds(self):
        from apply_known_schedule_corrections import _reconcile_asobiexpo_osaka_2027
        from update_live_events import extract_ticket_type
        self.assertEqual(extract_ticket_type("チケット最速先行受付開始！", "リセールで購入した方も..."), "最速先行")
        show = {"eventDate": "2027-04-27", "venue": "大阪府 大阪城ホール", "title": "ASOBIEXPO OSAKA 2027"}
        wrong = {**show, "group":"FRUITS ZIPPER", "ticketType":"リセール", "applyStart":"2026-12-22T12:00",
                 "url":"https://fruitszipper.asobisystem.com/news/detail/100234", "eventScope":"kawaii-lab"}
        cutie = {**show, "group":"CUTIE STREET", "url":"https://cutiestreet.asobisystem.com/live_information/detail/48969"}
        later = {**show, "ticketType":"一般発売", "applyStart":"2027-02-01T10:00", "url":"https://example.com/later"}
        other = {**show,"eventDate":"2027-04-28"}
        rows, n = _reconcile_asobiexpo_osaka_2027([wrong, cutie, later, other])
        self.assertEqual((len(rows),n), (2,1))
        self.assertIn(other, rows)
        event = rows[-1]
        self.assertEqual(event["eventScope"], "external")
        self.assertEqual(event["participants"], ["FRUITS ZIPPER", "CUTIE STREET"])
        self.assertEqual(event["offers"][0]["applyEnd"], "2027-01-05T23:59")
        self.assertEqual(event["offers"][0]["resultDate"], "2027-01-07T18:00")
        self.assertIn("lotRlsCd=28460", event["offers"][0]["url"])
        self.assertEqual([o["ticketType"] for o in event["offers"]], ["最速先行（オフィシャル抽選）", "一般発売"])
        self.assertEqual(_reconcile_asobiexpo_osaka_2027(rows), (rows,0))
        from audit_discovery_publication import _verified_replacement_represented
        self.assertTrue(_verified_replacement_represented(wrong, [event]))
        wrong_deadline = {**wrong, "applyEnd": "2027-01-09T23:59"}
        self.assertFalse(_verified_replacement_represented(wrong_deadline, [event]))

