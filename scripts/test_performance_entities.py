#!/usr/bin/env python3
from __future__ import annotations

import json
import unittest
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from performance_entities import _provider_id, build_public_events
from normalize_external_event_public_view import normalize_public_events


class PerformanceEntitiesTest(unittest.TestCase):
    def test_candy_fourth_pia_premium_bundle_joins_each_official_show(self):
        title = "CANDY TUNE 4th ANNIVERSARY LIVE 2027"
        news = "https://candytune.asobisystem.com/news/detail/98744"
        page = "https://t.pia.jp/pia/event/event.do?eventCd=2691045"
        lot = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=24656"
        days = ["2027-06-26", "2027-06-27"]
        official = [dict(id=day, group="CANDY TUNE", title=title, eventDate=day,
                         eventScope="kawaii-lab", venue="埼玉県 GMOアリーナさいたま（さいたまスーパーアリーナ）",
                         sourceType="official", url=news, ticketType="FC先行",
                         applyStart="2026-12-09T20:00", applyEnd="2026-12-21T23:59")
                    for day in days]
        pia = dict(id="premium", group="CANDY TUNE", title=title, eventDate=days[0], eventDates=days,
                   schedule=[dict(date=day, venue="GMOアリーナさいたま") for day in days],
                   sourceType="pia", url=lot, urls=[lot, page], ticketType="いち早プレリザーブ",
                   applyStart="2026-12-26T12:00", applyEnd="2027-01-24T23:59",
                   resultDate="2027-01-29T20:00")
        public, _ = build_public_events([*official, pia])
        self.assertEqual(2, len(public))
        self.assertEqual(days, [e["eventDate"] for e in public])
        self.assertEqual(["17:00", "16:00"], [e["startTime"] for e in public])
        for event in public:
            self.assertEqual(2, len(event["offers"]))
            premium, = [o for o in event["offers"] if o["url"] == lot]
            self.assertEqual("2027-01-24T23:59", premium["applyEnd"])

    def test_candy_fourth_new_group_and_central_fc_join_existing_shows(self):
        title = "CANDY TUNE 4th ANNIVERSARY LIVE 2027"
        days = ("2027-06-26", "2027-06-27")
        group_news = "https://candytune.asobisystem.com/news/detail/100379"
        central_news = "https://kawaiilab.asobisystem.com/news/detail/100385"
        annual = "https://candytune.asobisystem.com/news/detail/98744"
        pia = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=24656"
        bundle = "https://t.pia.jp/pia/event/event.do?eventCd=2691045"
        rows = []
        for day, start, opened in zip(days, ("17:00", "16:00"), ("15:00", "14:00")):
            common = dict(group="CANDY TUNE", eventTitle=title, eventDate=day,
                          eventScope="kawaii-lab", primarySource="official",
                          openTime=opened, startTime=start)
            rows.append(dict(common, id=day+"-annual", title=title, url=annual,
                             venue="埼玉県 GMOアリーナさいたま（さいたまスーパーアリーナ）",
                             ticketType="年会費コース会員先行", applyStart="2026-12-09T20:00",
                             applyEnd="2026-12-21T23:59", applicationWindowVerified=True,
                             deadlineVerified=True))
            rows.append(dict(common, id=day+"-pia", title=title, url=pia, urls=[pia,bundle],
                             venue="GMOアリーナさいたま", primarySource="pia",
                             ticketType="いち早プレリザーブ", applyStart="2026-12-26T12:00",
                             applyEnd="2027-01-24T23:59"))
            for url, kind, end in ((group_news, "CANDY TUNE FC先行", "2027-01-07T23:59"),
                                   (central_news, "KAWAII LAB. FC先行", "2027-01-14T23:59")):
                rows.append(dict(common, id=day+url, title=title+"＠GMOアリーナさいたま 開催決定",
                                 venue="GMOアリーナさいたま", url=url,
                                 ticketType=kind, applyStart="2026-12-26T18:00",
                                 applyEnd=end, applicationWindowVerified=True, deadlineVerified=True))
        playguide = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=27443"
        rows.append(dict(id="playguide-bundle", group="CANDY TUNE", title=title,
                         eventTitle=title, eventDate=days[0], eventDates=list(days),
                         schedule=[dict(date=day, venue="GMOアリーナさいたま") for day in days],
                         venue="GMOアリーナさいたま", sourceType="pia", url=playguide,
                         urls=[playguide, bundle], ticketType="プレイガイド最速先行",
                         applyStart="2026-12-28T12:00", applyEnd="2027-01-31T23:59",
                         resultDate="2027-02-06T20:00", applicationStatus="open",
                         applicationWindowVerified=True, deadlineVerified=True))
        before = deepcopy(rows)
        public, _ = build_public_events(rows)
        self.assertEqual(rows, before)
        self.assertEqual(2, len(public))
        self.assertEqual(list(days), [r["eventDate"] for r in public])
        self.assertEqual(2, len({r["id"] for r in public}))
        for result in public:
            self.assertEqual(5, len(result["offers"]))
            by_url = {o["url"]: o for o in result["offers"]}
            self.assertEqual("2027-01-07T23:59", by_url[group_news]["applyEnd"])
            self.assertEqual("2027-01-14T23:59", by_url[central_news]["applyEnd"])
            self.assertEqual("2027-01-24T23:59", by_url[pia]["applyEnd"])
            self.assertEqual("2026-12-21T23:59", by_url[annual]["applyEnd"])
            self.assertEqual("2027-01-31T23:59", by_url[playguide]["applyEnd"])
            self.assertEqual("2027-02-06T20:00", by_url[playguide]["resultDate"])
            self.assertEqual("open", by_url[playguide]["applicationStatus"])
        self.assertEqual(["17:00", "16:00"], [r["startTime"] for r in public])
        self.assertEqual(["15:00", "14:00"], [r["openTime"] for r in public])
        # A different unverified lot must not borrow the timings.
        unknown = dict(rows[-1], url="https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=99999",
                       urls=["https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=99999", bundle])
        unknown_output, _ = build_public_events([unknown])
        self.assertTrue(all(not e.get("startTime") for e in unknown_output))
        unrelated = dict(rows[-1], url="https://example.com/unrelated",
                         group="SWEET STEADY", title="別公演", eventTitle="別公演")
        output, _ = build_public_events(rows+[unrelated])
        self.assertEqual(3, len(output))

    def test_detail_uses_paired_public_article_not_fc_login(self):
        host = "https://kawaiilab.asobisystem.com"
        direct = host + "/feature/646c86567052820b9c4e7c1d730e2b2d?_normalbrowse_=1"
        news = host + "/news/detail/95344"
        row = dict(id="okuda-fc", group="SWEET STEADY", eventDate="2027-01-07",
                   title="SWEET STEADY 奥田彩友 BIRTHDAY LIVE 2027", eventScope="kawaii-lab",
                   venue="SGCホール有明", startTime="19:00", primarySource="official",
                   ticketType="FC先行", url=direct, urls=[direct, news],
                   applyStart="2026-11-10T12:00", applicationWindowSource=news)
        public, _ = build_public_events([row])
        show, = public
        self.assertEqual(news, show["url"])
        self.assertEqual(direct, show["offers"][0]["url"])
        self.assertIn(direct, show["urls"])
        self.assertEqual(news, build_public_events(public)[0][0]["url"])
        other = "https://sweetsteady.asobisystem.com/news/detail/94087"
        for replacement in (dict(applicationWindowSource=None),
                            dict(urls=[direct]),
                            dict(urls=[direct, other], applicationWindowSource=other),
                            dict(url=host + "/feature/public-tour", urls=[news])):
            altered = dict(row, **replacement)
            self.assertEqual(altered["url"], build_public_events([altered])[0][0]["url"])

    def test_solo_pia_is_one_external_performance_with_fc_and_lottery(self):
        from performance_entities import build_public_events
        day = "2027-02-04"
        base = dict(group="FRUITS ZIPPER", title="櫻井優衣 2nd ソロコンサート", eventDate=day,
                    startTime="18:00", openTime="16:30", venue="東京国際フォーラム ホールA",
                    eventScope="external")
        page = "https://t.pia.jp/pia/event/event.do?eventCd=2691027"
        detail = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=13793"
        anchor = dict(base, id="official", entityType="performance", applicationStatus="none",
                      url="https://fruitszipper.asobisystem.com/news/detail/99549",
                      urls=["https://fruitszipper.asobisystem.com/live_information/detail/48487"],
                      offers=[dict(ticketType="年会費コース先行", url="https://fruitszipper.asobisystem.com/news/detail/98611")])
        lot = dict(base, id="lot", sourceType="pia", url=detail, urls=[detail, page],
                   ticketType="プレイガイド最速先行（抽選）", applicationStatus="open",
                   applyStart="2026-12-25T12:00", applyEnd="2027-01-06T23:59", resultDate="2027-01-14T20:00")
        rows, _ = build_public_events([lot, anchor])
        merged, = rows
        self.assertEqual("external", merged["eventScope"])
        self.assertEqual(anchor["url"], merged["url"])
        self.assertEqual(1, len(anchor["offers"]))
        self.assertEqual(2, len(merged["offers"]))
        pia = merged["offers"][1]
        self.assertEqual((detail, "pia", "lot", lot["applyEnd"], lot["resultDate"]),
                         (pia["url"], pia["provider"], pia["sourceRowId"], pia["applyEnd"], pia["resultDate"]))
        updated, _ = build_public_events([merged, dict(lot, applicationStatus="ended")])
        self.assertEqual(["ended"], [o["applicationStatus"] for o in updated[0]["offers"] if o["url"] == detail])
        for other in (dict(lot, startTime="12:00"), dict(lot, url=detail+"0"), dict(lot, urls=[detail])):
            self.assertEqual(2, len(build_public_events([anchor, other])[0]))

    def test_solo_recent_news_publisher_keeps_distinct_fc_rounds_on_one_forum_show(self):
        from performance_entities import build_public_events
        host = "https://fruitszipper.asobisystem.com"
        base = dict(group="FRUITS ZIPPER", title="櫻井優衣 2nd ソロコンサート", eventDate="2027-02-04",
                    startTime="18:00", venue="東京国際フォーラム ホールA", eventScope="external")
        anchor = dict(base, id="show", entityType="performance", url=host + "/news/detail/99549",
                      urls=[host + "/live_information/detail/48487"])
        annual = dict(base, id="annual", ticketType="年会費コース先行", urls=[host + "/news/detail/98611"],
                      url=host + "/feature/ea34d6e27308eecd081c73e9e195b698?_normalbrowse_=1",
                      applyStart="2026-12-10T18:00", applyEnd="2026-12-14T23:59")
        fc = dict(base, id="fc", ticketType="FC先行", urls=[anchor["url"]],
                  url=host + "/feature/2a033fee68c98cd7df6217753bba84c6?_normalbrowse_=1",
                  applyStart="2026-12-17T12:00", applyEnd="2026-12-21T23:59")
        merged, = build_public_events([fc, anchor, annual])[0]
        self.assertEqual(["annual", "fc"], [o["sourceRowId"] for o in merged["offers"]])
        self.assertEqual({"show", "annual", "fc"}, set(merged["sourceRowIds"]))
        self.assertEqual([merged], build_public_events([merged, fc, annual])[0])
        self.assertNotIn("offers", anchor)
        for other in (dict(fc, urls=[]), dict(fc, applyEnd="2026-12-22T23:59"),
                      dict(fc, startTime="14:00"), dict(fc, url=fc["url"]+"0")):
            self.assertEqual(2, len(build_public_events([anchor, other])[0]))

    def test_sakurai_birthday_annual_limit_is_for_dec24_round_only(self):
        from audit_discovery_publication import audit

        news = "https://fruitszipper.asobisystem.com/news/detail/99569"
        direct = "https://fruitszipper.asobisystem.com/feature/099765f9198e774feb7f3e14e563d214?_normalbrowse_=1"
        row = dict(id="sakurai", group="FRUITS ZIPPER", eventDate="2027-03-03",
                   title="FRUITS ZIPPER 櫻井優衣 生誕祭 2027", eventScope="kawaii-lab",
                   venue="SGCホール有明", startTime="19:00", primarySource="official",
                   ticketType="FC先行", url=direct, urls=[direct, news],
                   applyStart="2026-12-24T18:00", applyEnd="2027-01-07T23:59",
                   applicationWindowSource=news)
        public, _ = build_public_events([row])
        offer, = public[0]["offers"]
        self.assertEqual("年会費コース会員先行（同行者も年会費コース）", offer["ticketType"])
        self.assertEqual(news, public[0]["url"])
        self.assertEqual(direct, offer["url"])
        self.assertEqual(news, offer["deadlineSource"])
        state = {"observations": [{"expectedOffers": [row]}]}
        self.assertEqual([], audit(state, {"publicEvents": public}, today=date(2026, 12, 31))["missingOffers"])
        for replacement in (dict(applyEnd="2027-01-08T23:59"), dict(urls=[direct]),
                            dict(url="https://fruitszipper.asobisystem.com/feature/other"),
                            dict(eventDate="2027-03-04")):
            other, _ = build_public_events([dict(row, **replacement)])
            self.assertEqual("FC先行", other[0]["offers"][0]["ticketType"])
        offer["deadlineSource"] = "https://example.com/unrelated"
        self.assertEqual(1, len(audit(state, {"publicEvents": public},
                                      today=date(2026, 12, 31))["missingOffers"]))

    def test_candy_birthday_annual_course_eligibility_refined_from_verified_news(self):
        from audit_discovery_publication import audit

        rows = []
        for day, name, news_id, feature in (
            ("2027-03-17", "南なつ", "100223", "da96e61ebd1fbc0350cc8476e6c145ac"),
            ("2027-03-24", "桐原美月", "100219", "11ff22c9527e28213feec57fb593833d"),
        ):
            news = f"https://candytune.asobisystem.com/news/detail/{news_id}"
            direct = f"https://candytune.asobisystem.com/feature/{feature}?_normalbrowse_=1"
            rows.append(dict(id=day, group="CANDY TUNE", title=f"CANDY TUNE {name} 生誕祭 2027",
                         eventDate=day, eventScope="kawaii-lab", venue="東京都 SGCホール有明",
                         startTime="19:00", openTime="17:30", sourceType="auto", primarySource="official",
                         ticketType="FC先行", url=direct, urls=[direct, news],
                         applicationWindowSource=news, applyStart="2026-12-24T18:00",
                         applyEnd="2027-01-07T23:59"))
        before = deepcopy(rows)
        public, _ = build_public_events(rows)
        self.assertEqual(before, rows)
        self.assertEqual(2, len(public))
        for row, entity in zip(rows, public):
            offer, = entity["offers"]
            self.assertEqual("年会費コース会員先行（同行者も年会費コース）", offer["ticketType"])
            self.assertEqual(row["url"], offer["url"])
            self.assertEqual(row["applyEnd"], offer["applyEnd"])
            self.assertEqual(row["applicationWindowSource"], offer["deadlineSource"])
            self.assertTrue(offer["applicationWindowVerified"])
        state = {"observations": [{"expectedOffers": rows}]}
        self.assertEqual([], audit(state, {"publicEvents": public}, today=date(2026, 12, 28))["missingOffers"])
        wrong = deepcopy(rows)
        wrong[0]["applyEnd"] = "2027-01-08T23:59"
        self.assertEqual(1, len(audit({"observations": [{"expectedOffers": wrong}]},
                                     {"publicEvents": public}, today=date(2026, 12, 28))["missingOffers"]))
        later = dict(rows[0], id="later", applyStart="2027-01-08T18:00", applyEnd="2027-01-14T23:59")
        other, _ = build_public_events([later])
        self.assertEqual("FC先行", other[0]["offers"][0]["ticketType"])
        unverified = dict(rows[0], urls=[rows[0]["url"]], applicationWindowSource=None)
        other, _ = build_public_events([unverified])
        self.assertEqual("FC先行", other[0]["offers"][0]["ticketType"])

    def test_fruits_stadium_detail_follows_the_performance_not_the_bundle(self):
        root = "https://fruitszipper.asobisystem.com/live_information/detail/"
        news = "https://fruitszipper.asobisystem.com/news/detail/100377"
        days = ["2027-06-12", "2027-06-13", "2027-07-10", "2027-07-11"]
        pages = [root + n for n in ("47569", "47570", "47571", "47572")]
        schedule = [dict(date=day, startTime="17:30" if day == "2027-06-13" else "18:00",
                         venue="ノエビアスタジアム神戸" if day < "2027-07" else "MUFGスタジアム(国立競技場)")
                    for day in days]
        bundle = dict(id="stadium", group="FRUITS ZIPPER", eventScope="kawaii-lab",
                      eventDate=days[0], title="5周年スタジアムツアー", schedule=schedule,
                      url=pages[0], urls=[*pages, news], primarySource="official", ticketType="現在受付なし")
        events, _ = build_public_events([bundle])
        self.assertEqual(dict(zip(days, pages)), {e["eventDate"]: e["url"] for e in events})
        self.assertEqual(pages, [e["officialScheduleUrl"] for e in events])
        self.assertTrue(all(news in e["urls"] for e in events))
        self.assertEqual(pages[0], bundle["url"])

    def test_fruits_stadium_annual_course_one_reception_per_show(self):
        from performance_entities import _collapse_fruits_stadium_annual_reception as collapse
        news = "https://fruitszipper.asobisystem.com/news/detail/100377"
        direct = "https://fruitszipper.asobisystem.com/feature/299a402094c20d8fc70a07150cc2b08e?_normalbrowse_=1"
        period = dict(provider="official", applyStart="2026-12-25T12:00", applyEnd="2027-02-01T23:59")
        generic = dict(period, ticketType="FC先行", url=direct, urls=[direct, news])
        annual = dict(period, ticketType="年会費コース会員先行", url=news, urls=[news], applicationWindowVerified=True)
        different = dict(period, ticketType="FC先行", url="https://example.com/other", urls=[news])
        for day in ("2027-06-12", "2027-06-13", "2027-07-10", "2027-07-11"):
            offers = collapse([generic, annual, different], "FRUITS ZIPPER", day)
            self.assertEqual(2, len(offers))
            self.assertEqual(different, offers[0])
            self.assertEqual(direct, offers[1]["url"])
            self.assertEqual("年会費コース会員先行（同行者も年会費コース）", offers[1]["ticketType"])
            self.assertTrue(offers[1]["deadlineVerified"])
            self.assertEqual(offers, collapse(offers, "FRUITS ZIPPER", day))
        self.assertEqual([generic, annual], collapse([generic, annual], "FRUITS ZIPPER", "2027-06-14"))
        self.assertEqual([generic, annual], collapse([generic, annual], "CANDY TUNE", "2027-06-12"))

    def test_more_star_dated_tour_mirrors_keep_distinct_venues_and_reject_copied_window(self):
        from performance_entities import _reconcile_verified_more_star_first_tour

        root = "https://morestar.asobisystem.com/live_information/detail/"
        facts = (
            ("48831", "2027-06-22", "愛知県 DIAMOND HALL", "18:30"),
            ("48832", "2027-06-29", "大阪府 なんばHatch", "18:30"),
            ("48833", "2027-07-07", "東京都 豊洲PIT", "18:00"),
        )
        for number, date, venue, start in facts:
            url = root + number
            row = dict(group="MORE STAR", title="MORE STAR 1st TOUR 2027",
                       eventDate="2027-06-22", venue="複数会場（全3公演）", url=url,
                       officialScheduleUrl=root + "48833", urls=[url, root + "48833"],
                       eventScope="external", ticketType="FC先行", applyStart="2027-12-22T23:59",
                       applyEnd="2028-06-22", applicationWindowSource=url)
            genuine = dict(row, applyStart="2027-03-01T18:00", applyEnd="2027-03-07T23:59")
            _reconcile_verified_more_star_first_tour(row)
            self.assertEqual((row["eventDate"], row["venue"], row["startTime"]), (date, venue, start))
            self.assertEqual(row["officialScheduleUrl"], url)
            self.assertEqual(row["applicationDisplayMode"], "schedule-only")
            self.assertNotIn("applyEnd", row)
            _reconcile_verified_more_star_first_tour(genuine)
            self.assertEqual(genuine["applyEnd"], "2027-03-07T23:59")

    def test_schedule_only_public_archive_keeps_empty_canonical_offers(self):
        row = {
            "id": "special-archive-schedule-schedule",
            "group": "SWEET STEADY",
            "title": "クリスマス オンライン特典会",
            "eventDate": "2026-12-15",
            "entityType": "special-event",
            "applicationDisplayMode": "schedule-only",
            "_expandedSpecialEntity": True,
            "publicViewingArchive": {
                "url": "https://www.youtube.com/watch?v=kq76OEUHOvw",
                "source": "https://sukisuki-shop.com/goods/6500000005946",
                "announcement": "https://x.com/SWEET_STEADY/status/2132656895852970304",
                "since": "2026-12-15T15:00",
                "until": "2026-12-22T15:00",
            },
        }
        incomplete = dict(row, id="incomplete", publicViewingArchive={"url": "https://example.com"})
        ordinary = {key: value for key, value in row.items() if key != "publicViewingArchive"}
        ordinary["id"] = "ordinary"
        ordinary["eventDate"] = "2026-12-20"
        events, _ = build_public_events([row, incomplete, ordinary])
        by_id = {event["id"]: event for event in events}
        self.assertEqual(by_id[row["id"]]["offers"], [])
        self.assertEqual(by_id[row["id"]]["publicViewingArchive"], row["publicViewingArchive"])
        self.assertEqual(by_id[row["id"]]["applicationDisplayMode"], "schedule-only")
        self.assertNotIn("offers", row)
        self.assertNotIn("offers", by_id["incomplete"])
        self.assertNotIn("offers", by_id["ordinary"])

    def test_candy_fourth_news_and_official_schedule_are_one_card_per_day(self):
        news = "https://candytune.asobisystem.com/news/detail/98744"
        root = "https://candytune.asobisystem.com/live_information/detail/"
        name = "CANDY TUNE 4th ANNIVERSARY LIVE 2027"
        sat, sun = "2027-06-26", "2027-06-27"
        shared = dict(group="CANDY TUNE", eventScope="kawaii-lab")
        article = dict(shared, id="news", title=name + " 開催決定 年会費コース会員先行",
                       eventDate=sat, eventDates=[sat, sun], url=news,
                       venue="GMOアリーナさいたま", primarySource="official",
                       schedule=[dict(date=sat, startTime="17:00"), dict(date=sun, startTime="16:00")],
                       ticketType="年会費コース会員先行", applyStart="2026-12-09T20:00",
                       applyEnd="2026-12-21T23:59", applicationWindowVerified=True)
        mirrors = [dict(shared, id=n, url=root + n, title=name + " GMOアリーナさいたま Day" + str(i),
                        sourceType="official-schedule", primarySource="official", eventDate=day,
                        venue="埼玉県 GMOアリーナさいたま(さいたまスーパーアリーナ)",
                        ticketType="現在受付なし") for i, (day, n) in enumerate(
                            [(sat, "48513"), (sun, "48514")], 1)]
        article["deadlineVerified"] = True
        generic = dict(article, id="generic", ticketType="FC先行",
                       applicationWindowVerified=None, deadlineVerified=None,
                       sourceChannel="recent-official-body")
        other_round = dict(generic, id="different-round", eventDates=[sat], schedule=article["schedule"][:1],
                           applyStart="2026-12-22T12:00", applyEnd="2026-12-23T23:59",
                           ticketType="別日程のFC先行")
        original = [generic, article, other_round, *mirrors]
        before = deepcopy(original)
        public, _ = build_public_events(original)
        self.assertEqual(before, original)
        self.assertEqual([sat, sun], [r["eventDate"] for r in public])
        for result, (_, opened, start, url) in zip(public, [
            (sat, "15:00", "17:00", root + "48513"), (sun, "14:00", "16:00", root + "48514")
        ]):
            self.assertEqual((name, opened, start), (result["eventTitle"], result["openTime"], result["startTime"]))
            self.assertIn(url, result["urls"])
            offer, = [o for o in result["offers"] if o["applyEnd"] == "2026-12-21T23:59"]
            self.assertEqual((news, "2026-12-21T23:59"), (offer["url"], offer["applyEnd"]))
            self.assertEqual("年会費コース会員先行（同行者も年会費コース）", offer["ticketType"])
            self.assertEqual("news", offer["sourceRowId"])
            self.assertTrue(offer["deadlineVerified"])
            self.assertIn("generic", result["sourceRowIds"])
            self.assertEqual(2 if result["eventDate"] == sat else 1, len(result["offers"]))

    def test_arai_online_birthday_keeps_vendor_sale_and_official_mirror_provenance(self):
        sale = "https://sukisuki-shop.com/goods/6500000006010"
        source = "https://morestar.asobisystem.com/live_information/detail/48519"
        base = dict(group="MORE STAR", eventDate="2026-12-18", eventScope="kawaii-lab")
        vendor = dict(base, id="sale", title="新井心菜 生誕 オンライン特典会",
                      url=sale, eventCategory="online-benefit", sourceType="sukisuki",
                      venue="オンライン（SUKISUKI）", applyStart="2026-12-09T15:00",
                      applyEnd="2026-12-10T23:59", ticketType="オンライン特典会・抽選販売")
        mirror = dict(base, id="official", title="🧡新井心菜生誕オン特🎂", url=source,
                      sourceType="official-schedule", ticketType="現在受付なし",
                      venue="東京都 MORE STAR YouTube")
        kept, = build_public_events([mirror, vendor])[0]
        self.assertEqual(sale, kept["url"])
        self.assertEqual([sale, source], kept["urls"])
        self.assertEqual(["sale", "official"], kept["sourceRowIds"])
        self.assertEqual("2026-12-10T23:59", kept["applyEnd"])
        self.assertEqual(("オンライン（MORE STAR YouTube）", "18:00"), (kept["venue"], kept["startTime"]))
        self.assertEqual(source, build_public_events([mirror])[0][0]["url"])
        different = dict(mirror, id="different", url=source + "0")
        self.assertEqual(2, len(build_public_events([vendor, different])[0]))

    def test_hiroshima_day_ticket_keeps_sale_hours_unknown_and_counts_once(self):
        a = {"id": "fes-sat", "group": "FRUITS ZIPPER", "title": "HIROSHIMA CONTI-NeW FeS 2026",
             "eventDate": "2026-12-05", "url": "https://hiroshima-continew.com/music/"}
        b = {**a, "id": "fes-sun", "eventDate": "2026-12-06"}
        data, _ = normalize_public_events([a, b])
        show, = data
        self.assertEqual("2026-12-05", show["eventDate"])
        self.assertEqual("external", show["eventScope"])
        sale, = [x for x in show["offers"] if x.get("sourceRowId") == "hiroshima-continew-20261205-arena-door"]
        self.assertEqual("2026-12-05", sale["applyStart"])
        self.assertNotIn("applyEnd", sale)
        self.assertTrue(sale["url"].endswith("/2128685736626921605"))
        again, _ = normalize_public_events(data)
        self.assertEqual(show["offers"], again[0]["offers"])

    def test_hbc_winter_artist_and_lawson_share_one_external_card(self):
        artist = "https://morestar.asobisystem.com/live_information/detail/47090"
        lawson = "https://l-tike.com/order/?gLcode=11338"
        organizer = "https://www.hbc.co.jp/event/idolfes/"
        title = "Pococha presents HBCアイドル祭り2027 なまら推ささるアイドルWinter"
        base = dict(group="MORE STAR", eventDate="2027-02-11", title=title, venue="Zepp Sapporo")
        rows = [dict(base, id="artist", url=artist, sourceType="official-schedule", ticketType="現在受付なし"),
                dict(base, id="sale", url=lawson + "&gPfName=misencoded", sourceType="lawson",
                     ticketType="一般発売", applyStart="2026-12-08T10:00", applyEnd="2027-02-10T23:59")]
        show, = normalize_public_events(rows)[0]
        self.assertEqual(("external", organizer, "16:15", "17:00"),
                         (show["eventScope"], show["url"], show["openTime"], show["startTime"]))
        self.assertEqual({organizer, artist, lawson}, set(show["urls"]))
        self.assertEqual(3, len(show["offers"]))
        self.assertTrue(all(o["url"] == lawson for o in show["offers"]))
        self.assertEqual(["2026-11-19T23:59", "2026-12-01T23:59", "2027-02-10T23:59"],
                         [o["applyEnd"] for o in show["offers"]])
        self.assertEqual(show["offers"], normalize_public_events([show])[0][0]["offers"])

    def test_annx_same_day_external_rounds_join_one_performance(self):
        title = "FRUITS ZIPPERのオールナイトニッポンX in 横浜アリーナ"
        base = {"group": "FRUITS ZIPPER", "title": title, "eventDate": "2027-01-23",
                "venue": "横浜アリーナ", "eventScope": "external", "startTime": "16:30"}
        rows = [
            {**base, "id": "schedule", "ticketType": "現在受付なし"},
            {**base, "id": "final", "sourceType": "pia", "ticketType": "最終先行",
             "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=46654",
             "applyStart": "2026-12-08T00:00", "applyEnd": "2026-12-22T01:00"},
            {**base, "id": "third", "sourceType": "pia", "ticketType": "3次先行",
             "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=36115",
             "applyStart": "2026-11-10T00:00", "applyEnd": "2026-11-24T01:00"},
            {**base, "id": "unrelated", "eventDate": "2027-01-24"},
        ]
        result, _ = normalize_public_events(rows)
        self.assertEqual(2, len(result))
        first, unrelated = result
        self.assertEqual("unrelated", unrelated["id"])
        self.assertEqual("external", first["eventScope"])
        self.assertEqual("https://event.1242.com/events/fzannx/", first["url"])
        self.assertEqual(["最終先行", "3次先行"], [a["ticketType"] for a in first["offers"]])

    def test_verified_gift_group_rows_collapse_by_official_day(self):
        candy = {
            "id": "gift-candy", "group": "CANDY TUNE",
            "title": "GIFT 〜Girls Idol Festival Tokyo〜",
            "eventDate": "2026-11-28", "venue": "SGCホール有明・TOYOTA ARENA TOKYO",
            "openTime": "11:30", "startTime": "13:00", "eventScope": "external",
            "url": "https://candytune.asobisystem.com/live_information/detail/45190",
        }
        more = {
            "id": "gift-more", "group": "MORE STAR",
            "title": "GIFT〜Girls Idol Festival Tokyo〜 DAY2",
            "eventDate": "2026-11-28", "venue": "複数会場（SGCホール有明・TOYOTA ARENA TOKYO）",
            "openTime": "11:30", "startTime": "13:00", "eventScope": "external",
            "url": "https://morestar.asobisystem.com/live_information/detail/47367",
        }

        normalized, report = normalize_public_events([candy, more])

        self.assertEqual(1, len(normalized))
        self.assertEqual(1, report["publicRowsCollapsed"])
        event = normalized[0]
        self.assertEqual("KAWAII LAB.合同", event["group"])
        self.assertEqual(["CANDY TUNE", "MORE STAR"], event["participants"])
        self.assertEqual(("11:30", "13:00"), (event["openTime"], event["startTime"]))
        self.assertEqual("https://www.gift-idol.jp/outline.html", event["url"])

    def test_verified_ssuggoi_rows_collapse_and_repair_start_time(self):
        central = {
            "id": "ssuggoi-central", "group": "KAWAII LAB.",
            "participants": ["KAWAII LAB."],
            "title": "ッスッゴイライブ -8th Anniversary SP-@渋谷LOVEZ",
            "eventDate": "2026-12-10", "venue": "東京都 渋谷LOVEZ",
            "openTime": "11:30", "startTime": "11:30", "eventScope": "external",
            "ticketType": "チケット受付", "applyStart": "2026-11-09T21:00",
            "applyEnd": "2026-12-09T23:59",
            "url": "https://kawaiilab.asobisystem.com/live_information/detail/47375",
        }
        more = {
            "id": "ssuggoi-more", "group": "MORE STAR",
            "title": "ッスッゴイライブ-8th Annivarsry SP-",
            "eventDate": "2026-12-10", "venue": "東京都 渋谷LOVEZ",
            "openTime": "11:30", "startTime": "12:15", "eventScope": "external",
            "url": "https://morestar.asobisystem.com/live_information/detail/47350",
        }

        normalized, report = normalize_public_events([central, more])

        self.assertEqual(1, len(normalized))
        self.assertEqual(1, report["publicRowsCollapsed"])
        event = normalized[0]
        self.assertEqual("MORE STAR", event["group"])
        self.assertEqual(["MORE STAR"], event["participants"])
        self.assertEqual(("11:15", "12:15"), (event["openTime"], event["startTime"]))
        self.assertEqual(("18:10", "18:35"), (event["performanceTime"], event["performanceEndTime"]))
        self.assertEqual({"startTime": "18:45", "endTime": "19:45", "area": "A"},
                         event["artistBenefitTime"])
        self.assertEqual("https://x.com/ssuggoi_live/status/2128459240415322301", event["url"])
        sale, = event["offers"]
        self.assertEqual("2026-12-09T23:59", sale["applyEnd"])
        self.assertEqual("ticketdive", sale["provider"])
        self.assertEqual("https://ticketdive.com/event/1210_ssuggoi_8th_lovez", sale["url"])
        again, _ = normalize_public_events(normalized)
        for key in ("url", "openTime", "startTime", "performanceTime", "artistBenefitTime", "offers"):
            self.assertEqual(event[key], again[0][key])

    def test_verified_disaster_relief_rows_collapse_and_repair_time(self):
        joint = {
            "id": "relief-joint", "group": "KAWAII LAB.合同",
            "participants": ["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY"],
            "title": "災害支援基金コンサート", "eventDate": "2027-01-19",
            "venue": "東京都 日本武道館", "openTime": "17:00", "startTime": "18:00",
            "eventScope": "external", "url": "https://w.pia.jp/t/charityconcert2027/",
        }
        sweet = {
            "id": "relief-sweet", "group": "SWEET STEADY",
            "title": "『日本災害支援基金 コンサート』", "eventDate": "2027-01-19",
            "venue": "東京都 日本武道館", "openTime": "17:00", "startTime": "17:00",
            "eventScope": "external",
            "url": "https://sweetsteady.asobisystem.com/live_information/detail/47118",
        }

        normalized, report = normalize_public_events([joint, sweet])

        self.assertEqual(1, len(normalized))
        self.assertEqual(1, report["publicRowsCollapsed"])
        event = normalized[0]
        self.assertEqual("KAWAII LAB.合同", event["group"])
        self.assertEqual(["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY"], event["participants"])
        self.assertEqual(("17:00", "18:00"), (event["openTime"], event["startTime"]))
        self.assertEqual(
            "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2671791",
            event["url"],
        )

    def test_yonago_vendor_venue_aliases_merge_into_one_performance(self):
        eplus = {
            "id": "eplus", "group": "CANDY TUNE", "title": "CANDY TUNE",
            "eventDate": "2026-11-10", "venue": "米子コンベンションセンター BiG SHiP",
            "openTime": "17:30", "startTime": "18:30", "eventScope": "external",
            "ticketType": "先着 ★一般発売", "ticketProvider": "eplus",
            "applyEnd": "2026-11-09T20:00", "url": "https://eplus.jp/example",
        }
        pia = {
            "id": "pia", "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 -AUTUMN- CANDY CIRCUS",
            "eventDate": "2026-11-10", "venue": "鳥取県 米子コンベンションセンター",
            "openTime": "17:30", "startTime": "18:30", "eventScope": "kawaii-lab",
            "ticketType": "一般発売", "sourceType": "pia",
            "applyEnd": "2026-11-09T23:59", "url": "https://t.pia.jp/example",
        }

        public, _ = build_public_events([eplus, pia])

        self.assertEqual(1, len(public))
        self.assertEqual({"eplus", "pia"}, {offer["provider"] for offer in public[0]["offers"]})

    def test_punctuation_only_birthday_venue_is_repaired_and_merged(self):
        official = {
            "id": "birthday-official",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE 村川緋杏 生誕祭 2026",
            "eventDate": "2026-12-03",
            "venue": "SGCホール有明",
            "openTime": "17:30",
            "startTime": "19:00",
            "eventScope": "kawaii-lab",
            "ticketType": "一般発売",
            "ticketProvider": "pia",
            "url": "https://t.pia.jp/pia/event/event.do?eventCd=2637478",
        }
        malformed = {
            "id": "birthday-news",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE 村川緋杏 生誕祭 2026",
            "eventDate": "2026-12-03",
            "venue": "：",
            "openTime": "17:30",
            "startTime": "19:00",
            "eventScope": "kawaii-lab",
            "ticketType": "FC先行",
            "url": "https://candytune.asobisystem.com/news/detail/92278",
        }

        public, _ = build_public_events([official, malformed])

        self.assertEqual(1, len(public))
        event = public[0]
        self.assertEqual("SGCホール有明", event["venue"])
        self.assertEqual({"birthday-official", "birthday-news"}, set(event["sourceRowIds"]))
        self.assertEqual({"一般発売", "FC先行"}, {offer["ticketType"] for offer in event["offers"]})

    def test_verified_chikappa_external_rows_become_one_public_performance(self):
        central = {
            "id": "central", "group": "KAWAII LAB.合同",
            "participants": ["MORE STAR", "KAWAII LAB. SOUTH"],
            "title": "ちかっぱ祭2026 @ マリンメッセ福岡B館",
            "eventDate": "2026-11-23", "venue": "福岡・マリンメッセ福岡B館",
            "openTime": "10:00", "startTime": "11:00", "eventScope": "external",
            "url": "https://kawaiilab.asobisystem.com/live_information/detail/43936",
            "sourceType": "official-schedule", "primarySource": "official",
        }
        sale = {
            "id": "sale", "group": "MORE STAR", "title": "ちかっぱ祭 2026",
            "eventDate": "2026-11-23", "venue": "マリンメッセ福岡B館",
            "openTime": "10:00", "startTime": "11:00", "eventScope": "external",
            "ticketType": "先着 ★一般発売", "ticketProvider": "eplus",
            "applyStart": "2026-10-24T10:00", "applyEnd": "2026-11-22T23:59",
            "url": "https://eplus.jp/sf/detail/3966130001-P0030004P021001",
            "officialScheduleUrl": "https://morestar.asobisystem.com/live_information/detail/45676",
        }

        normalized, report = normalize_public_events([central, sale])

        self.assertEqual(1, len(normalized))
        self.assertEqual(1, report["publicRowsCollapsed"])
        event = normalized[0]
        self.assertEqual("ちかっぱ祭2026", event["title"])
        self.assertEqual("KAWAII LAB.合同", event["group"])
        self.assertEqual(["MORE STAR", "KAWAII LAB. SOUTH"], event["participants"])
        self.assertEqual(1, len(event["offers"]))
        self.assertEqual("2026-11-22T23:59", event["offers"][0]["applyEnd"])
        self.assertIn(central["url"], event["urls"])
        self.assertIn(sale["url"], event["urls"])

    def test_ticketdive_offer_keeps_provider_and_application_url(self):
        schedule = "https://sweetsteady.asobisystem.com/live_information/detail/46633"
        ticket = "https://ticketdive.com/event/IHJ2026"
        row = {
            "id": "ticket", "group": "SWEET STEADY",
            "title": "IDOL HALLOWEEN JAPAN 2026", "eventDate": "2026-10-30",
            "venue": "埼玉スタジアム2002", "url": ticket,
            "urls": [ticket, schedule], "ticketProvider": "ticketdive",
            "ticketType": "一般発売", "applyStart": "2026-09-25T17:00",
            "applyEnd": "2026-10-29T23:59", "eventScope": "external",
        }
        self.assertEqual("ticketdive", _provider_id(row))
        self.assertEqual("ticketdive", _provider_id({"url": ticket}))

    def test_guard_rejected_ticket_row_is_schedule_only(self):
        row = {
            "id": "rejected-annual",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET 古澤里紗 生誕祭 2026",
            "eventDate": "2026-11-09",
            "startTime": "19:00",
            "venue": "SGCホール有明",
            "url": "https://cutiestreet.asobisystem.com/news/detail/92297",
            "ticketType": "年会費コース会員先行",
            "applyStart": "2026-10-09T12:00",
            "applyEnd": "2026-10-14T23:59",
            "ticketGuardRejected": True,
            "ticketGuardReason": "upgrade notice cannot support an annual-fee ticket sale",
        }
        public, _ = build_public_events([row])
        self.assertEqual(1, len(public))
        self.assertEqual([], public[0]["offers"])
        self.assertEqual("現在受付なし", public[0]["ticketType"])
        self.assertEqual("schedule-only", public[0]["applicationDisplayMode"])

    def test_verified_oita_offer_does_not_reuse_fukuoka_application_link(self):
        fukuoka = "https://eplus.jp/sf/detail/3923750001-P0030012P021001"
        oita = "https://eplus.jp/sf/detail/3923750001-P0030013P021001"
        offer = {"sourceRowId": "legacy-sale", "provider": "eplus", "url": fukuoka,
                 "urls": [fukuoka, fukuoka + "?P1=0175", oita], "ticketType": "先着 ★一般発売",
                 "applyStart": "2026-09-26T10:00", "applyEnd": "2026-11-29T20:00"}
        bundled = {"id": "legacy-bundle", "group": "CANDY TUNE", "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
                   "eventScope": "kawaii-lab", "eventDate": "2026-11-30", "eventEndDate": "2026-12-01",
                   "eventDates": ["2026-11-30", "2026-12-01"], "startTime": "18:30", "offers": [offer],
                   "schedule": [{"date": "2026-11-30", "venue": "福岡サンパレス", "startTime": "18:30"},
                                {"date": "2026-12-01", "venue": "大分iichikoグランシアタ", "startTime": "18:30"}]}
        direct = dict(bundled, id="oita-direct", eventDate="2026-12-01", eventDates=["2026-12-01"],
                      schedule=[bundled["schedule"][1]], offers=[dict(offer, sourceRowId="oita-sale", url=oita, urls=[oita])])
        original = deepcopy([bundled, direct])
        public, _ = build_public_events(original)
        self.assertEqual([bundled, direct], original)
        self.assertEqual(2, len(public))
        by_day = {e["eventDate"]: e for e in public}
        for day, url in (("2026-11-30", fukuoka), ("2026-12-01", oita)):
            self.assertEqual(1, len(by_day[day]["offers"]))
            self.assertEqual(url, by_day[day]["offers"][0]["url"])
            self.assertEqual("2026-11-29T20:00", by_day[day]["offers"][0]["applyEnd"])
        self.assertEqual({"legacy-bundle", "oita-direct"}, set(by_day["2026-12-01"]["sourceRowIds"]))
        again, _ = build_public_events(public)
        self.assertEqual([(e["eventDate"], e["offers"][0]["url"]) for e in public],
                         [(e["eventDate"], e["offers"][0]["url"]) for e in again])

    def christmas_fixture(self):
        rows = []
        for day, opened, start in (("2026-12-12", "15:00", "17:00"), ("2026-12-13", "14:00", "16:00")):
            for group in ("FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR", "KAWAII LAB. MATES", "KAWAII LAB. SOUTH"):
                rows.append({
                    "id": group + day, "group": group,
                    "title": "2026.08.22 KAWAII LAB. Christmas SESSION 2026 アップグレード抽選受付",
                    "eventDate": day, "venue": "有明アリーナ",
                    "openTime": opened, "startTime": start,
                    "url": "https://kawaiilab.asobisystem.com/news/detail/87775",
                    "ticketType": "アップグレード", "applyStart": "2026-08-22T12:00",
                    "applyEnd": "2026-08-30T23:59", "sourceType": "auto",
                    "primarySource": "official", "eventScope": "kawaii-lab",
                })
            rows.append({
                "id": "joint" + day, "group": "KAWAII LAB.合同",
                "title": "KAWAII LAB. Christmas SESSION 2026 Day" + ("1" if day.endswith("12") else "2"),
                "eventDate": day, "venue": "有明アリーナ",
                "schedule": [{"date": day, "venue": "有明アリーナ", "openTime": "15:00", "startTime": "17:00"}],
                "url": "https://kawaiilab.asobisystem.com/live_information/detail/" + ("44571" if day.endswith("12") else "44572"),
                "sourceType": "official-schedule", "primarySource": "official",
                "eventScope": "kawaii-lab",
            })
        return rows

    def test_christmas_joint_performances_keep_days_history_and_raw_rows(self):
        rows = self.christmas_fixture()
        original = deepcopy(rows)
        public, _ = build_public_events(rows)
        self.assertEqual(rows, original)
        self.assertEqual(len(public), 2)
        self.assertEqual({(row["eventDate"], row["openTime"], row["startTime"]) for row in public}, {
            ("2026-12-12", "15:00", "17:00"), ("2026-12-13", "14:00", "16:00"),
        })
        for event in public:
            self.assertEqual(event["group"], "KAWAII LAB.合同")
            self.assertEqual(len(event["participants"]), 7)
            self.assertEqual(len(event["sourceRowIds"]), 8)
            self.assertEqual(len(event["offers"]), 1)
            self.assertEqual(event["offers"][0]["applyEnd"], "2026-08-30T23:59")
            self.assertIn("https://kawaiilab.asobisystem.com/news/detail/87775", event["urls"])
            self.assertEqual(len(event["performanceFactSources"]), 2)

    def test_christmas_group_membership_survives_thin_preferred_base(self):
        thin = {
            "id": "z-preferred-catalogue-mirror", "group": "KAWAII LAB.合同",
            "title": "KAWAII LAB. Christmas SESSION 2026", "eventDate": "2026-12-12",
            "venue": "有明アリーナ", "openTime": "15:00", "startTime": "17:00",
            "url": "https://w.pia.jp/v/kls-xmas26-2upg6/?_normalbrowse_=1",
            "sourceType": "auto", "primarySource": "official", "eventScope": "kawaii-lab",
            "participants": [],
        }
        verified = {**thin, "id": "a-official-notice",
                    "url": "https://kawaiilab.asobisystem.com/news/detail/99432",
                    "ticketType": "当日券", "applicationDisplayMode": "notice-only"}
        [public], _ = build_public_events([thin, verified])
        self.assertEqual("2026-12-12", public["eventDate"])
        self.assertEqual("17:00", public["startTime"])
        self.assertIn("CUTIE STREET", public["participants"])
        self.assertIn("FRUITS ZIPPER", public["participants"])
        self.assertIn("MORE STAR", public["participants"])
        self.assertEqual([], thin["participants"])
        [unverified], _ = build_public_events([thin])
        self.assertEqual([], unverified["participants"])

    def test_out_of_scope_solo_groups_are_not_published_but_joint_sources_remain(self):
        joint_rows = self.christmas_fixture()[:8]
        solo_rows = [
            {
                "id": "mates-solo",
                "group": "KAWAII LAB. MATES",
                "title": "KAWAII LAB. MATES 定期公演",
                "eventDate": "2026-11-12",
                "venue": "ヒューリックホール東京",
                "startTime": "19:00",
                "eventScope": "external",
            },
            {
                "id": "south-solo",
                "group": "KAWAII LAB. SOUTH",
                "title": "KAWAII LAB. SOUTH 単独公演",
                "eventDate": "2026-11-13",
                "venue": "Zepp Fukuoka",
                "startTime": "19:00",
                "eventScope": "external",
            },
        ]

        public, report = build_public_events(joint_rows + solo_rows)

        self.assertEqual(["KAWAII LAB.合同"], [event.get("group") for event in public])
        self.assertIn("KAWAII LAB. MATES", public[0]["participants"])
        self.assertIn("KAWAII LAB. SOUTH", public[0]["participants"])
        self.assertEqual(2, report["outOfScopeSoloEventCount"])

    def test_christmas_group_mirror_without_venue_joins_verified_joint_show(self):
        rows = self.christmas_fixture()[:8]
        rows[0]["venue"] = ""
        rows[0].pop("schedule", None)

        public, _ = build_public_events(rows)

        self.assertEqual(1, len(public))
        event = public[0]
        self.assertEqual("KAWAII LAB.合同", event["group"])
        self.assertEqual("有明アリーナ", event["venue"])
        self.assertEqual(8, len(event["sourceRowIds"]))
        self.assertEqual(1, len(event["offers"]))

    def test_christmas_second_upgrade_group_articles_are_one_show_and_one_offer(self):
        central = "https://kawaiilab.asobisystem.com/news/detail/95985"
        article_urls = {
            "FRUITS ZIPPER": "https://fruitszipper.asobisystem.com/news/detail/95999",
            "CANDY TUNE": "https://candytune.asobisystem.com/news/detail/96000",
            "SWEET STEADY": "https://sweetsteady.asobisystem.com/news/detail/96001",
            "CUTIE STREET": "https://cutiestreet.asobisystem.com/news/detail/96002",
            "MORE STAR": "https://morestar.asobisystem.com/news/detail/96004",
        }
        rows = []
        for index, (group, article) in enumerate(article_urls.items(), start=1):
            application = f"https://w.pia.jp/v/kls-xmas26-2upg{index}/?_normalbrowse_=1"
            rows.append({
                "id": f"second-{index}", "group": group,
                "title": "2026.11.12 KAWAII LAB. Christmas SESSION 2026 アップグレード2次抽選受付",
                "eventDate": "2026-12-12", "venue": "有明アリーナ",
                "openTime": "15:00", "startTime": "17:00",
                "ticketType": "アップグレード抽選",
                "applyStart": "2026-11-12T18:00", "applyEnd": "2026-11-19T23:59",
                "url": application, "urls": [application, article, central],
                "primarySource": "official", "eventScope": "kawaii-lab",
            })

        public, _ = build_public_events(rows)

        self.assertEqual(1, len(public))
        event = public[0]
        self.assertEqual("KAWAII LAB.合同", event["group"])
        self.assertEqual(set(article_urls), set(event["participants"]) & set(article_urls))
        self.assertEqual(set(article_urls.values()) | {central},
                         (set(event["urls"]) & (set(article_urls.values()) | {central})))
        self.assertEqual(1, len(event["offers"]))
        for index in range(1, 6):
            self.assertTrue(any(f"kls-xmas26-2upg{index}" in url
                                for url in event["offers"][0]["urls"]))

    def test_christmas_unknown_source_date_and_distinct_start_are_not_forced(self):
        original = self.christmas_fixture()[0]
        unknown = dict(original, id="unknown", group="CUTIE STREET", url="https://cutiestreet.asobisystem.com/news/detail/99999")
        other_day = dict(original, id="other-day", eventDate="2026-12-14")
        other_start = dict(original, id="other-start", startTime="20:00")
        public, _ = build_public_events([original, unknown, other_day, other_start])
        self.assertEqual(len(public), 4)
        self.assertEqual(len([e for e in public if e["group"] == "KAWAII LAB.合同"]), 2)
        self.assertTrue(any(e.get("startTime") == "20:00" for e in public))

    def test_christmas_resale_rebuild_restores_group_filters_and_day2_time(self):
        day1, day2 = "2026-12-12", "2026-12-13"
        article = "https://kawaiilab.asobisystem.com/news/detail/84218"
        sale = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2631397&rlsCd=001"
        counter = "https://kawaiilab.asobisystem.com/news/detail/99432"
        fixture = {"group": "KAWAII LAB.合同", "title": "KAWAII LAB. Christmas SESSION 2026 @有明アリーナ",
                   "venue": "有明アリーナ", "eventScope": "kawaii-lab", "eventDate": day1,
                   "openTime": "15:00", "startTime": "17:00"}
        schedule = {**fixture, "id": "artist-bundle", "sourceType": "derived",
                    "url": "https://fruitszipper.asobisystem.com/live_information/detail/42961",
                    "schedule": [{"date": d, "venue": fixture["venue"]} for d in (day1, day2)]}
        pia = {**fixture, "id": "seller-bundle", "url": sale, "urls": [sale, article],
               "schedule": [{"date": d, "venue": fixture["venue"]} for d in (day1, day2)],
               "ticketType": "一般発売", "ticketProvider": "pia", "applicationStatus": "sold_out",
               "applyStart": "2026-12-09T20:00", "applyEnd": "2026-12-12T23:59"}
        venue = {**fixture, "id": "counter", "url": counter, "ticketType": "当日券",
                 "applicationDisplayMode": "notice-only", "applicationStatus": "observed",
                 "applyStart": "2026-12-12T15:00"}
        rows = [schedule, pia, venue]
        original = deepcopy(rows)
        public, _ = build_public_events(rows)
        self.assertEqual(original, rows)
        self.assertEqual([(day1, "17:00"), (day2, "16:00")],
                         [(row["eventDate"], row["startTime"]) for row in public])
        for row in public:
            self.assertIn("CUTIE STREET", row["participants"])
            self.assertIn("FRUITS ZIPPER", row["participants"])
            self.assertEqual(row["eventDate"] == day1, any(o.get("url") == counter for o in row["offers"]))
            self.assertEqual("sold_out", next(o["applicationStatus"] for o in row["offers"] if o["url"] == sale))

    def test_christmas_day2_new_time_is_not_overwritten_by_old_correction(self):
        row = self.christmas_fixture()[-1]
        row["schedule"][0].update(openTime="18:00", startTime="20:00")
        public, _ = build_public_events([row])
        self.assertEqual(public[0]["startTime"], "20:00")

    def fixture(self):
        return [
            {
                "id": "tour-master",
                "group": "CANDY TUNE",
                "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
                "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
                "ticketType": "現在受付なし",
                "applicationStatus": "none",
                "eventDate": "2026-10-08",
                "eventEndDate": "2026-10-09",
                "eventDates": ["2026-10-08", "2026-10-09"],
                "eventCount": 2,
                "venue": "複数会場（全2公演）",
                "url": "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026",
                "urls": ["https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026"],
                "officialTourUrl": "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026",
                "sourceType": "derived",
                "primarySource": "official",
                "eventScope": "kawaii-lab",
                "schedule": [
                    {
                        "date": "2026-10-08",
                        "venue": "宮城県 仙台サンプラザホール",
                        "openTime": "17:30",
                        "startTime": "18:30",
                    },
                    {
                        "date": "2026-10-09",
                        "venue": "栃木県 宇都宮市文化会館 大ホール",
                        "openTime": "17:30",
                        "startTime": "18:30",
                    },
                ],
            },
            {
                "id": "fc-sendai",
                "group": "CANDY TUNE",
                "title": "2026.07.05 CANDY TUNE JAPAN TOUR 2026 - AUTUMN - 開催決定！FC先行開始！",
                "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
                "ticketType": "FC先行",
                "applyStart": "2026-07-05T18:00",
                "applyEnd": "2026-07-13T23:59",
                "eventDate": "2026-10-08",
                "venue": "宮城県 仙台サンプラザホール",
                "openTime": "17:30",
                "startTime": "18:30",
                "url": "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026",
                "sourceType": "auto",
                "primarySource": "official",
                "eventScope": "kawaii-lab",
            },
            {
                "id": "eplus-sendai",
                "group": "CANDY TUNE",
                "title": "CANDY TUNE",
                "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
                "ticketType": "先着 ★一般発売",
                "ticketProvider": "eplus",
                "applyStart": "2026-09-05T10:00",
                "applyEnd": "2026-10-05T18:00",
                "eventDate": "2026-10-08",
                "venue": "仙台サンプラザホール",
                "openTime": "17:30",
                "startTime": "18:30",
                "url": "https://eplus.jp/sendai",
                "sourceType": "eplus",
                "primarySource": "eplus",
                "eventScope": "kawaii-lab",
            },
            {
                "id": "lawson-multi",
                "group": "CANDY TUNE",
                "title": "CANDY TUNE",
                "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
                "ticketType": "現在受付なし",
                "ticketProvider": "lawson",
                "eventDate": "2026-10-08",
                "eventDates": ["2026-10-08", "2026-10-09"],
                "schedule": [
                    {"date": "2026-10-08", "venue": "仙台サンプラザホール"},
                    {"date": "2026-10-09", "venue": "宇都宮市文化会館 大ホール"},
                ],
                "url": "https://l-tike.com/order/example",
                "sourceType": "derived",
                "primarySource": "lawson",
                "eventScope": "kawaii-lab",
            },
            {
                "id": "other-show",
                "group": "CANDY TUNE",
                "title": "別の単独公演",
                "eventTitle": "別の単独公演",
                "ticketType": "現在受付なし",
                "eventDate": "2026-10-08",
                "venue": "別会場",
                "startTime": "20:00",
                "url": "https://candytune.asobisystem.com/live_information/detail/example",
                "sourceType": "official-schedule",
                "primarySource": "official",
                "eventScope": "kawaii-lab",
            },
            {
                "id": "external",
                "group": "CANDY TUNE",
                "title": "外部フェス",
                "eventDate": "2026-10-08",
                "venue": "外部会場",
                "startTime": "18:30",
                "ticketType": "現在受付なし",
                "eventScope": "external",
            },
        ]

    def test_one_physical_performance_contains_multiple_ticket_offers(self):
        public, report = build_public_events(self.fixture())
        sendai = [
            event for event in public
            if event.get("entityType") == "performance"
            and event.get("group") == "CANDY TUNE"
            and event.get("eventDate") == "2026-10-08"
            and event.get("startTime") == "18:30"
        ]
        self.assertEqual(len(sendai), 1)
        event = sendai[0]
        self.assertEqual(event["venue"], "宮城県 仙台サンプラザホール")
        self.assertEqual(event["openTime"], "17:30")
        self.assertEqual(event["ticketType"], "複数受付")
        self.assertEqual({offer["ticketType"] for offer in event["offers"]}, {"FC先行", "先着 ★一般発売"})
        self.assertEqual({offer["provider"] for offer in event["offers"]}, {"official", "eplus"})
        self.assertTrue({"tour-master", "fc-sendai", "eplus-sendai", "lawson-multi"}.issubset(set(event["sourceRowIds"])))
        self.assertGreaterEqual(report["mergedSourceOccurrences"], 3)

    def test_bundle_and_day_specific_pia_rows_are_one_reception(self):
        bundle_url = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd=006"
        day_url = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd=007"
        bundle = {
            "id": "pia-bundle", "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "eventDate": "2026-12-08", "eventEndDate": "2026-12-09",
            "schedule": [
                {"date": "2026-12-08", "venue": "東京都 東京ガーデンシアター", "openTime": "17:30", "startTime": "19:00"},
                {"date": "2026-12-09", "venue": "東京都 東京ガーデンシアター", "openTime": "17:00", "startTime": "18:30"},
            ],
            "ticketType": "一般発売", "applyStart": "2026-10-24T10:00",
            "applyEnd": "2026-12-03T23:59", "url": bundle_url,
            "urls": [bundle_url, day_url], "sourceType": "pia", "eventScope": "kawaii-lab",
        }
        day = {
            "id": "pia-day", "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "eventDate": "2026-12-09", "venue": "東京都 東京ガーデンシアター",
            "openTime": "17:00", "startTime": "18:30", "ticketType": "一般発売",
            "applyStart": "2026-10-24T10:00", "applyEnd": "2026-12-03T23:59",
            "url": day_url, "urls": [day_url], "sourceType": "pia", "eventScope": "kawaii-lab",
        }

        public, _ = build_public_events([bundle, day])
        dec9 = [event for event in public if event.get("eventDate") == "2026-12-09"]

        self.assertEqual(1, len(dec9))
        self.assertEqual(1, len(dec9[0]["offers"]))
        self.assertEqual(day_url, dec9[0]["offers"][0]["url"])
        self.assertEqual({bundle_url, day_url}, set(dec9[0]["offers"][0]["urls"]))

    def test_same_central_fc_window_with_generic_alias_is_one_offer(self):
        base = {
            "group": "CUTIE STREET",
            "title": "CUTIE STREET 佐野愛花 生誕祭 2026",
            "eventDate": "2026-11-26",
            "venue": "SGCホール有明",
            "startTime": "19:00",
            "ticketType": "FC先行",
            "applyStart": "2026-10-20T12:00",
            "applyEnd": "2026-10-25T23:59",
            "url": "https://kawaiilab.asobisystem.com/news/detail/92827",
            "sourceType": "auto",
            "primarySource": "official",
            "eventScope": "kawaii-lab",
        }
        group_fc = dict(
            base,
            id="group-fc",
            url="https://cutiestreet.asobisystem.com/news/detail/90590",
            applyStart="2026-09-28T12:00",
            applyEnd="2026-10-07T23:59",
        )
        generic_central = dict(base, id="generic-central")
        specific_central = dict(base, id="specific-central", ticketType="KAWAII LAB. FC先行")

        public, _ = build_public_events([group_fc, generic_central, specific_central])

        self.assertEqual(len(public), 1)
        self.assertEqual(
            [offer["ticketType"] for offer in public[0]["offers"]],
            ["FC先行", "KAWAII LAB. FC先行"],
        )
        self.assertEqual(
            {"group-fc", "generic-central", "specific-central"},
            set(public[0]["sourceRowIds"]),
        )

    def test_same_group_article_fc_window_with_central_label_is_one_offer(self):
        base = {
            "group": "MORE STAR",
            "title": "MORE STAR 単独ライブ 7th STAR",
            "eventDate": "2026-11-25",
            "venue": "ヒューリックホール東京",
            "startTime": "18:00",
            "applyStart": "2026-10-17T18:00",
            "applyEnd": "2026-10-25T23:59",
            "url": "https://morestar.asobisystem.com/news/detail/92107",
            "sourceType": "auto",
            "primarySource": "official",
            "eventScope": "kawaii-lab",
        }
        generic = dict(base, id="generic", ticketType="FC先行")
        specific = dict(base, id="specific", ticketType="KAWAII LAB. FC先行")

        public, _ = build_public_events([generic, specific])

        self.assertEqual(len(public), 1)
        self.assertEqual(
            ["KAWAII LAB. FC先行"],
            [offer["ticketType"] for offer in public[0]["offers"]],
        )
        self.assertEqual({"generic", "specific"}, set(public[0]["sourceRowIds"]))

    def test_fifth_tour_group_mirrors_are_one_joint_show_with_official_time(self):
        base = {
            "eventDate": "2027-01-30", "eventScope": "kawaii-lab",
            "ticketType": "現在受付なし",
        }
        joint = dict(base, id="joint", group="KAWAII LAB.合同",
                     title="KAWAII LAB. 5th ANNIVERSARY TOUR@宮城セキスイハイムスーパーアリーナ",
                     venue="宮城県 宮城セキスイハイムスーパーアリーナ",
                     url="https://fruitszipper.asobisystem.com/live_information/detail/46295",
                     sourceType="official-schedule", primarySource="official")
        more = dict(base, id="more", group="MORE STAR",
                    title="KAWAII LAB. 5th ANNIVERSARY TOUR 宮城公演 DAY1",
                    venue="宮城セキスイハイムスーパーアリーナ",
                    url="https://morestar.asobisystem.com/live_information/detail/46449",
                    sourceType="official-schedule", primarySource="official")
        public, _ = build_public_events([joint, more])
        self.assertEqual(1, len(public))
        event = public[0]
        self.assertEqual("KAWAII LAB.合同", event["group"])
        self.assertEqual("15:00", event["openTime"])
        self.assertEqual("17:00", event["startTime"])
        self.assertEqual({"joint", "more"}, set(event["sourceRowIds"]))
        self.assertIn("MORE STAR", event["participants"])
        self.assertIn("https://kawaiilab.asobisystem.com/news/detail/92410", event["urls"])

    def test_fifth_tour_playguide_offer_recovers_from_external_scope_and_joins_show(self):
        official = {
            "id": "official",
            "group": "KAWAII LAB.合同",
            "title": "KAWAII LAB. 5th ANNIVERSARY TOUR",
            "eventDate": "2027-01-30",
            "venue": "宮城セキスイハイムスーパーアリーナ",
            "eventScope": "kawaii-lab",
            "ticketType": "現在受付なし",
            "url": "https://kawaiilab.asobisystem.com/live_information/detail/46237",
            "sourceType": "official-schedule",
            "primarySource": "official",
        }
        pia = {
            "id": "pia",
            "group": "KAWAII LAB.合同",
            "title": "KAWAII LAB. 5th ANNIVERSARY TOUR",
            "eventDate": "2027-01-30",
            "venue": "宮城・セキスイハイムスーパーアリーナ（グランディ・21）",
            "eventScope": "external",
            "ticketType": "プレイガイド最速",
            "ticketProvider": "pia",
            "applyStart": "2026-11-19T12:00",
            "applyEnd": "2026-11-29T23:59",
            "applicationStatus": "open",
            "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=PER_SHOW_TEST",
            "sourceType": "pia",
            "primarySource": "pia",
        }

        public, _ = build_public_events([official, pia])

        self.assertEqual(1, len(public))
        event = public[0]
        self.assertEqual("KAWAII LAB.合同", event["group"])
        self.assertEqual("17:00", event["startTime"])
        self.assertEqual({"official", "pia"}, set(event["sourceRowIds"]))
        playguide = [offer for offer in event["offers"] if offer.get("ticketType") == "プレイガイド最速"]
        self.assertEqual(1, len(playguide))
        self.assertEqual("pia", playguide[0]["provider"])
        self.assertEqual("2026-11-29T23:59", playguide[0]["applyEnd"])

    def test_fifth_tour_verified_pia_bundle_expands_to_all_ten_official_performances(self):
        bundle = {
            "id": "pia-bundle",
            "group": "FRUITS ZIPPER",
            "title": "PIA LIVE STREAM",
            "eventDate": "2027-01-30",
            "eventEndDate": "2027-04-04",
            "eventScope": "external",
            "ticketType": "プレイガイド最速先行",
            "ticketProvider": "pia",
            "applyStart": "2026-11-19T12:00",
            "applyEnd": "2026-11-29T23:59",
            "applicationStatus": "open",
            "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=TEST",
            "urls": [
                "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=TEST",
                "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2672028",
            ],
            "sourceType": "pia",
            "primarySource": "pia",
        }

        public, _ = build_public_events([bundle])

        fifth = [
            event for event in public
            if event.get("group") == "KAWAII LAB.合同"
            and event.get("title") == "KAWAII LAB. 5th ANNIVERSARY TOUR"
        ]
        self.assertEqual(10, len(fifth))
        self.assertEqual(
            {
                "2027-01-30", "2027-01-31", "2027-02-13", "2027-02-14",
                "2027-02-20", "2027-02-21", "2027-03-20", "2027-03-21",
                "2027-04-03", "2027-04-04",
            },
            {event["eventDate"] for event in fifth},
        )
        for event in fifth:
            # KAWAII LAB. NEWS 92410 and Pia 58655: no SWEET STEADY
            # in Fukuoka on Saturday only, even for all-tour receptions.
            self.assertEqual(event["eventDate"] != "2027-04-03",
                             "SWEET STEADY" in event["participants"], event["eventDate"])
            offers = [
                offer for offer in event["offers"]
                if offer.get("provider") == "pia"
                and offer.get("ticketType") == "プレイガイド最速先行"
            ]
            self.assertEqual(1, len(offers))
            self.assertEqual("2026-11-29T23:59", offers[0]["applyEnd"])

    def test_fifth_tour_fukuoka_does_not_inherit_tour_wide_cast_or_miyagi_link(self):
        source = "https://kawaiilab.asobisystem.com/news/detail/92410"
        root = "https://kawaiilab.asobisystem.com/live_information/detail/"
        miyagi = "https://candytune.asobisystem.com/live_information/detail/48733"
        days = ["2027-04-03", "2027-04-04"]
        row = dict(id="tour", group="KAWAII LAB.合同", eventScope="kawaii-lab",
                   title="KAWAII LAB. 5th ANNIVERSARY TOUR", eventDate=days[0],
                   schedule=[dict(date=d, venue="マリンメッセ福岡A館") for d in days],
                   primarySource="official", url=source, officialScheduleUrl=miyagi,
                   urls=[source, miyagi, root + "46245", root + "46246"],
                   ticketType="現在受付なし")
        events, _ = build_public_events([row])
        self.assertEqual(days, [e["eventDate"] for e in events])
        self.assertEqual([root + "46245", root + "46246"],
                         [e["officialScheduleUrl"] for e in events])
        self.assertEqual(["FRUITS ZIPPER", "CANDY TUNE", "CUTIE STREET", "MORE STAR"],
                         events[0]["participants"])
        self.assertIn("SWEET STEADY", events[1]["participants"])
        for e in events:
            self.assertIn(miyagi, e["urls"])
            self.assertEqual(source, e["url"])
        self.assertEqual(miyagi, row["officialScheduleUrl"])

    def test_miyagi_second_day_does_not_link_to_first_day_schedule(self):
        day1 = "https://fruitszipper.asobisystem.com/live_information/detail/46295"
        day2 = "https://fruitszipper.asobisystem.com/live_information/detail/46296"
        venue = "宮城セキスイハイムスーパーアリーナ"
        row = dict(id="miyagi", group="KAWAII LAB.合同", eventScope="kawaii-lab",
                   title="KAWAII LAB. 5th ANNIVERSARY TOUR", eventDate="2027-01-30",
                   eventDates=["2027-01-30", "2027-01-31"], venue=venue,
                   schedule=[dict(date=d, venue=venue) for d in ("2027-01-30", "2027-01-31")],
                   primarySource="official", url=day1, urls=[day1, day2], ticketType="現在受付なし")
        events, _ = build_public_events([row])
        by_day = {e["eventDate"]: e for e in events}
        self.assertEqual(day1, by_day["2027-01-30"]["url"])
        self.assertEqual(day2, by_day["2027-01-31"]["url"])
        self.assertIn(day1, by_day["2027-01-31"]["urls"])
        self.assertEqual("16:00", by_day["2027-01-31"]["startTime"])
        # A refresh can retain only artist mirrors, without the two
        # KAWAII LAB. schedule rows. Keep each verified date link too.
        joint = "https://kawaiilab.asobisystem.com/live_information/detail/"
        for day, detail in (("2027-01-30", "46237"), ("2027-01-31", "46238")):
            event = by_day[day]
            self.assertEqual(joint + detail, event.get("officialScheduleUrl"))
            self.assertEqual([joint + detail], [u for u in event["urls"] if u.startswith(joint)])
        self.assertEqual([day1, day2], row["urls"])

    def test_fifth_tour_other_performance_and_second_date_stay_distinct(self):
        base = {
            "group": "MORE STAR",
            "title": "KAWAII LAB. 5th ANNIVERSARY TOUR",
            "eventScope": "kawaii-lab", "ticketType": "現在受付なし",
            "venue": "宮城セキスイハイムスーパーアリーナ",
        }
        day1 = dict(base, id="day1", eventDate="2027-01-30")
        day2 = dict(base, id="day2", eventDate="2027-01-31")
        unrelated = dict(base, id="other", eventDate="2027-01-30", venue="Zepp Haneda",
                         title="MORE STAR OTHER LIVE")
        public, _ = build_public_events([day1, day2, unrelated])
        self.assertEqual(3, len(public))
        by_day = {e["eventDate"]: e for e in public if e["group"]=="KAWAII LAB.合同"}
        self.assertEqual({"2027-01-30", "2027-01-31"}, set(by_day))
        self.assertEqual("17:00", by_day["2027-01-30"]["startTime"])
        self.assertEqual("16:00", by_day["2027-01-31"]["startTime"])
        self.assertTrue(any(e["group"]=="MORE STAR" and e["venue"]=="Zepp Haneda" for e in public))

    def test_sgc_hall_ariake_japanese_and_english_are_same_venue(self):
        base = {
            "group": "SWEET STEADY", "eventDate": "2026-10-26",
            "eventScope": "kawaii-lab", "startTime": "19:00",
            "ticketType": "現在受付なし",
        }
        english = dict(base, id="english", venue="SGC HALL ARIAKE",
                       title="庄司なぎさ BIRTHDAY LIVE 2026 ～ DOKI DOKI ～")
        japanese = dict(base, id="japanese", venue="SGCホール有明",
                        title="庄司なぎさ BIRTHDAY LIVE 2026")
        public, _ = build_public_events([english, japanese])
        self.assertEqual(1, len(public))
        self.assertEqual({"english", "japanese"}, set(public[0]["sourceRowIds"]))

    def test_tokyo_region_prefix_does_not_split_resale_from_performance(self):
        base = {
            "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
            "eventDate": "2026-12-08",
            "openTime": "17:30",
            "startTime": "19:00",
            "eventScope": "kawaii-lab",
            "primarySource": "official",
        }
        performance = dict(
            base,
            id="official-performance",
            venue="東京都 東京ガーデンシアター",
            ticketType="現在受付なし",
            url="https://candytune.asobisystem.com/live_information/detail/40742",
            sourceType="official-schedule",
        )
        resale = dict(
            base,
            id="official-resale",
            venue="東京・東京ガーデンシアター",
            ticketType="公式 / FCリセール",
            applyStart="2026-12-06T10:00",
            applyEnd="2026-12-07T23:59",
            url="https://candytune.asobisystem.com/news/detail/90000",
            sourceType="resale-official",
        )

        public, _ = build_public_events([performance, resale])

        self.assertEqual(1, len(public))
        self.assertEqual({"official-performance", "official-resale"}, set(public[0]["sourceRowIds"]))
        self.assertEqual(["公式 / FCリセール"], [offer["ticketType"] for offer in public[0]["offers"]])

    def test_group_news_fc_offers_join_known_nov6_free_live_without_duplicate_events(self):
        base = {
            "title": "KAWAII LAB. ファンクラブ限定フリーライブ",
            "eventDate": "2026-11-06", "venue": "東京ガーデンシアター",
            "openTime": "16:30", "startTime": "18:00",
            "eventScope": "kawaii-lab",
        }
        central = dict(base, id="joint", group="KAWAII LAB.合同",
                       url="https://kawaiilab.asobisystem.com/news/detail/93695",
                       ticketType="現在受付なし")
        candy = dict(base, id="candy", group="CANDY TUNE", ticketType="CANDY TUNE FC先行",
                     applyStart="2026-10-24T12:00",applyEnd=None,
                     url="https://candytune.asobisystem.com/news/detail/93706")
        cutie = dict(base, id="cutie", group="CUTIE STREET", ticketType="CUTIE STREET FC先行",
                     applyStart="2026-10-24T12:00",applyEnd=None,
                     url="https://cutiestreet.asobisystem.com/news/detail/93709")
        public,_=build_public_events([central,candy,cutie])
        self.assertEqual(1,len(public))
        row=public[0]
        self.assertEqual("KAWAII LAB.合同",row["group"])
        self.assertEqual({"joint","candy","cutie"},set(row["sourceRowIds"]))
        self.assertEqual({"CANDY TUNE FC先行","CUTIE STREET FC先行"},
                         {offer["ticketType"] for offer in row["offers"]})

    def test_tbd_and_known_start_are_one_performance(self):
        base = {
            "group": "FRUITS ZIPPER", "eventDate": "2026-11-15",
            "venue": "横浜アリーナ", "eventScope": "kawaii-lab",
            "ticketType": "現在受付なし",
        }
        unknown = dict(base, id="announce", title="FRUITS ZIPPER 横浜ライブ", startTime="未定",
                       url="https://fruitszipper.asobisystem.com/live_information/detail/100")
        known = dict(base, id="detail", title="FRUITS ZIPPER 横浜ライブ 詳細発表", startTime="18:00",
                     url="https://fruitszipper.asobisystem.com/news/detail/101")
        public, _ = build_public_events([unknown, known])
        self.assertEqual(1, len(public))
        self.assertEqual("18:00", public[0]["startTime"])
        self.assertEqual({"announce", "detail"}, set(public[0]["sourceRowIds"]))

    def test_missing_venue_can_join_unique_known_venue(self):
        base = {
            "group": "SWEET STEADY", "eventDate": "2026-11-17",
            "eventScope": "kawaii-lab", "ticketType": "現在受付なし",
        }
        unknown = dict(base, id="short-news", title="SWEET STEADY ライブ", startTime="未発表",
                       venue="",
                       url="https://sweetsteady.asobisystem.com/news/detail/102")
        known = dict(base, id="schedule", title="SWEET STEADY ライブ", startTime="19:00",
                     venue="Zepp Haneda",
                     url="https://sweetsteady.asobisystem.com/live_information/detail/103")
        public, _ = build_public_events([unknown, known])
        self.assertEqual(1, len(public))
        self.assertEqual("Zepp Haneda", public[0]["venue"])
        self.assertEqual("19:00", public[0]["startTime"])

    def test_same_day_same_start_different_venues_are_not_merged(self):
        base = {
            "group": "MORE STAR", "eventDate": "2026-11-18", "startTime": "19:00",
            "eventScope": "kawaii-lab", "ticketType": "現在受付なし",
        }
        one = dict(base, id="one", venue="Zepp Haneda", title="ライブA")
        two = dict(base, id="two", venue="有明アリーナ", title="ライブB")
        public, _ = build_public_events([one, two])
        self.assertEqual(2, len(public))
        self.assertEqual({"Zepp Haneda", "有明アリーナ"}, {row["venue"] for row in public})

    def test_fc_generic_and_named_alias_same_signup_are_one_offer(self):
        base = {
            "group": "FRUITS ZIPPER", "eventDate": "2026-11-19",
            "venue": "横浜アリーナ", "startTime": "18:00",
            "eventScope": "kawaii-lab", "sourceType": "auto", "primarySource": "official",
            "applyStart": "2026-10-20T12:00", "applyEnd": "2026-10-27T23:59",
            "url": "https://fruitszipper.asobisystem.com/news/detail/201",
        }
        generic = dict(base, id="generic", ticketType="FC先行")
        named = dict(base, id="named", ticketType="FRUITS ZIPPER FC先行")
        public, _ = build_public_events([generic, named])
        self.assertEqual(1, len(public))
        self.assertEqual(["FRUITS ZIPPER FC先行"], [o["ticketType"] for o in public[0]["offers"]])
        self.assertEqual({"generic", "named"}, set(public[0]["sourceRowIds"]))

    def test_fc_named_fanclubs_and_different_signup_rounds_stay_distinct(self):
        base = {
            "group": "FRUITS ZIPPER", "eventDate": "2026-11-19",
            "venue": "横浜アリーナ", "startTime": "18:00",
            "eventScope": "kawaii-lab", "sourceType": "auto", "primarySource": "official",
            "applyStart": "2026-10-20T12:00", "applyEnd": "2026-10-27T23:59",
            "url": "https://fruitszipper.asobisystem.com/news/detail/201",
        }
        group_fc = dict(base, id="group", ticketType="FRUITS ZIPPER FC先行")
        lab_fc = dict(base, id="lab", ticketType="KAWAII LAB. FC先行")
        later = dict(base, id="later", ticketType="FC先行",
                     applyStart="2026-10-28T12:00", applyEnd="2026-11-01T23:59")
        different_link = dict(base, id="link", ticketType="FC先行",
                              url="https://fruitszipper.asobisystem.com/news/detail/202")
        public, _ = build_public_events([group_fc, lab_fc, later, different_link])
        self.assertEqual(1, len(public))
        self.assertEqual(4, len(public[0]["offers"]))

    def test_multiday_schedule_source_is_split_into_physical_performances(self):
        public, _ = build_public_events(self.fixture())
        tour = [
            event for event in public
            if event.get("entityType") == "performance"
            and event.get("group") == "CANDY TUNE"
            and "JAPAN TOUR 2026" in str(event.get("eventTitle") or event.get("title") or "")
        ]
        self.assertEqual({event["eventDate"] for event in tour}, {"2026-10-08", "2026-10-09"})
        self.assertTrue(all(event.get("eventCount") == 1 for event in tour))
        self.assertTrue(all(len(event.get("schedule") or []) == 1 for event in tour))

    def test_different_start_time_remains_a_different_performance(self):
        public, _ = build_public_events(self.fixture())
        hosted = [
            event for event in public
            if event.get("entityType") == "performance"
            and event.get("group") == "CANDY TUNE"
            and event.get("eventDate") == "2026-10-08"
        ]
        self.assertEqual({event.get("startTime") for event in hosted}, {"18:30", "20:00"})

    def test_external_rows_are_not_rewritten(self):
        public, _ = build_public_events(self.fixture())
        external = [event for event in public if event.get("id") == "external"]
        self.assertEqual(len(external), 1)
        self.assertNotEqual(external[0].get("entityType"), "performance")

    def test_schedule_only_announcement_is_not_rendered_as_open_offer(self):
        event = {
            "id": "schedule-only-announcement",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET 1st ASIA TOUR 2027",
            "eventTitle": "CUTIE STREET 1st ASIA TOUR 2027",
            "eventDate": "2027-04-24",
            "venue": "神奈川県 ぴあアリーナMM",
            "eventScope": "kawaii-lab",
            "ticketType": "受付情報未発表",
            "applicationStatus": "none",
            "applicationDisplayMode": "schedule-only",
            "url": "https://cutiestreet.asobisystem.com/news/detail/98036",
            # Re-publication can feed the previous canonical entity back into
            # this builder. Its stale placeholder must be filtered too.
            "offers": [{
                "provider": "official",
                "ticketType": "受付情報未発表",
                "applicationStatus": "none",
                "applicationDisplayMode": "schedule-only",
                "url": "https://cutiestreet.asobisystem.com/news/detail/98036",
                "urls": ["https://cutiestreet.asobisystem.com/news/detail/98036"],
            }],
        }

        public, _ = build_public_events([event])

        self.assertEqual(1, len(public))
        self.assertEqual([], public[0]["offers"])
        self.assertEqual("受付情報未発表", public[0]["ticketType"])
        self.assertEqual("none", public[0]["applicationStatus"])

    def test_current_repository_sendai_tour_is_one_public_performance(self):
        path = Path(__file__).resolve().parents[1] / "data" / "live-events.json"
        if not path.exists():
            self.skipTest("repository data file is unavailable")
        payload = json.loads(path.read_text(encoding="utf-8"))
        public, _ = build_public_events(payload.get("events") or [])
        sendai = [
            event for event in public
            if event.get("entityType") == "performance"
            and event.get("group") == "CANDY TUNE"
            and event.get("eventDate") == "2026-10-08"
            and event.get("startTime") == "18:30"
        ]
        today_jst = datetime.now(ZoneInfo("Asia/Tokyo")).date()
        if today_jst > date.fromisoformat("2026-10-08") and not sendai:
            return
        self.assertEqual(len(sendai), 1)
        event = sendai[0]
        self.assertIn("仙台サンプラザホール", str(event.get("venue") or ""))
        ticket_types = {str(offer.get("ticketType") or "") for offer in event.get("offers") or []}
        if today_jst <= date.fromisoformat("2026-10-08"):
            self.assertTrue(any("一般発売" in ticket_type for ticket_type in ticket_types))
        else:
            self.assertFalse(any("一般発売" in ticket_type for ticket_type in ticket_types))
        self.assertEqual(len([row for row in public if row.get("id") == "1d39bd5dbf1e137a"]), 0)


if __name__ == "__main__":
    unittest.main()
