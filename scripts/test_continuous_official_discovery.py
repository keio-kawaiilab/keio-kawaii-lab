import unittest
from datetime import date, datetime
from unittest.mock import patch

import audit_discovery_publication as publication
import continuous_official_discovery as discovery
import update_live_events_v2 as retention
from performance_entities import build_public_events
from sanitize_live_events import sanitize_payload
from resolve_source_priority import resolve


class ContinuousDiscoveryTests(unittest.TestCase):
    def test_first_tour_detail_mirrors_do_not_infer_new_offer_windows(self):
        for detail, date, city in [(48831, "06.22", "愛知"), (48832, "06.29", "大阪"), (48833, "07.07", "東京")]:
            with self.subTest(detail=detail):
                url = f"https://morestar.asobisystem.com/live_information/detail/{detail}"
                title = f"MORE STAR 1st TOUR 2027〈{city}公演〉"
                response = unittest.mock.Mock(url=url)
                response.text = (
                    f'<div class="section--detail"><h1>{title}</h1>公演日<br>2027.{date}'
                    '<p>MORE STAR FC先行受付スタート</p>'
                    '<a>https://morestar.asobisystem.com/news/detail/98312</a>'
                    '<p>受付期間：〜12/22(火)23:59まで</p>'
                    '<p>6/22 DIAMOND HALL<br>6/29 なんばHatch<br>7/7 豊洲PIT</p></div>'
                )
                with patch.object(discovery.requests.Session, "get", return_value=response):
                    candidate = discovery.parser.Candidate("MORE STAR", title, url)
                    self.assertEqual(([], None, "index-only"), discovery.read_candidate(candidate, {}, {}))

    def test_verified_if_mates_only_detail_does_not_supply_offers(self):
        url = "https://kawaiilab.asobisystem.com/live_information/detail/48949"
        title = "iF Vol.1@duo music exchange"
        response = unittest.mock.Mock(url=url)
        response.text = (f'<h1>{title}</h1><p>2027.01.16</p>'
                         '<p>一般発売 1月10日20:00〜1月15日23:59</p><p>#カワラボメイツ</p>')
        with patch.object(discovery.requests.Session, "get", return_value=response):
            candidate = discovery.parser.Candidate("KAWAII LAB. FC", title, url)
            self.assertEqual(([], None, "irrelevant"), discovery.read_candidate(candidate, {}, {}))

    def test_removed_detail_home_redirect_does_not_mix_adjacent_windows(self):
        home = "https://fruitszipper.asobisystem.com/"
        candidate = discovery.parser.Candidate("FRUITS ZIPPER", "お正月ZIPPER！2027", home + "news/detail/99831")
        response = unittest.mock.Mock(url=home)
        response.text = ("<h1>お正月ZIPPER！2027 公演開催決定</h1>"
                         "<p>早瀬ノエル生誕祭グッズ 販売期間：12/18〜1/3</p>")
        with patch.object(discovery.requests.Session, "get", return_value=response):
            self.assertEqual(([], None, "irrelevant"), discovery.read_candidate(candidate, {}, {}))

    def test_merry_kawaii_shop_notice_cannot_become_fukuyama_admission(self):
        from apply_known_schedule_corrections import apply_payload
        url = "https://candytune.asobisystem.com/news/detail/99683"
        title = "【12/16(水)〜】『Merry KAWAII X'mas』KAWAII GOODS STORE 先行販売＆当日販売整理券のご案内"
        candidate = discovery.parser.Candidate("CANDY TUNE", title, url)
        response = unittest.mock.Mock()
        response.text = (
            f'<div class="section--detail"><h1>{title}</h1>'
            '<p>2026.12.15</p><p>会場：MIYASHITA PARK</p>'
            '<p>受付期間：12月18日〜12月21日</p></div>'
        )
        show = {
            "id": "birth", "group": "CANDY TUNE", "title": "CANDY TUNE 福山梨乃 生誕祭 2026",
            "eventDate": "2026-12-16", "startTime": "19:00", "venue": "SGCホール有明",
            "url": "https://candytune.asobisystem.com/live_information/detail/45890",
        }
        wrong = {**show, "id": "false-retail", "title": title, "url": url,
                 "applyStart": "2026-12-18", "applyEnd": "2026-12-21", "ticketType": "チケット受付"}
        with patch.object(discovery.requests.Session, "get", return_value=response):
            self.assertEqual(([], None, "irrelevant"), discovery.read_candidate(
                candidate, {"events": [show]}, {},
            ))
        corrected, report = apply_payload({"events": [show, wrong], "pendingReview": [wrong]})
        self.assertEqual(1, report["misclassifiedMerryKawaiiRetailRowsRemoved"])
        self.assertEqual([], corrected["pendingReview"])
        rows, _ = build_public_events(corrected["events"])
        birthday = [r for r in rows if "福山梨乃 生誕祭" in r["title"] and r["eventDate"] == "2026-12-16"]
        self.assertEqual(1, len(birthday))
        urls = {o["url"] for o in birthday[0]["offers"]}
        self.assertNotIn(url, urls)
        self.assertIn("https://t.pia.jp/pia/ticketInformation.do?eventCd=2637488&rlsCd=002", urls)
        self.assertIn("https://www.mellow-fan.com/ppv/fukuyamarino2026", urls)

    def test_central_release_itinerary_uses_exclusive_per_date_lineups_without_sales(self):
        candidate = discovery.parser.Candidate("KAWAII LAB. FC", "5EVER KAWAII", discovery.FIVEVER_RELEASE_ARTICLE)
        response = unittest.mock.Mock()
        response.text = """<div class="section--detail"><h1>TEAM KAWAII LAB. 1stシングル『5EVER KAWAII♡』発売決定</h1>
        <p>2026.12.11</p><p>発売日：2027年4月7日（水）<br>CD予約はこちら：<a href="https://lnk.to/KWL_5EVERKAWAII_CD">CD予約</a></p>
        <p>＜リリースイベント＞<br>
        ・1月16日(土)【神奈川県】アリオ橋本 1F 屋外イベント広場<br>SWEET STEADY／MORE STAR リリースイベント<br>
        ・1月17日(日)【埼玉県】イオンレイクタウンkaze 1F光の広場<br>SWEET STEADY リリースイベント<br>
        ・1月24日(日)【東京都】ベルサール渋谷ガーデン<br>SWEET STEADY／MORE STAR 大特典会<br>
        ・2月7日(日)【千葉県】幕張メッセ11ホール<br>FRUITS ZIPPER／CANDY TUNE 大特典会<br>
        ・2月23日(火・祝)【東京都】ベルサール渋谷ガーデンB1F<br>SWEET STEADY／CUTIE STREET 大特典会<br>
        ※詳細は後日発表します。</p>
        <p>【予約者優先 先着オリジナル特典】<br>
        ・2月10日(水)【北海道】対象外<br>MORE STAR リリースイベント</p></div>"""
        with patch.object(discovery.requests.Session, "get", return_value=response):
            rows, review, status = discovery.read_candidate(candidate, {"events": []}, {})
        self.assertEqual(("schedule-only", None), (status, review))
        self.assertEqual(
            [("2027-01-16", ["SWEET STEADY", "MORE STAR"], "release-event"),
             ("2027-01-17", ["SWEET STEADY"], "release-event"),
             ("2027-01-24", ["SWEET STEADY", "MORE STAR"], "large-benefit"),
             ("2027-02-07", ["FRUITS ZIPPER", "CANDY TUNE"], "large-benefit"),
             ("2027-02-23", ["SWEET STEADY", "CUTIE STREET"], "large-benefit")],
            [(r["eventDate"], r["participants"], r["eventCategory"]) for r in rows],
        )
        for row in rows:
            self.assertEqual([candidate.url], row["urls"])
            self.assertNotIn("applyStart", row)
            self.assertNotIn("applyEnd", row)
            self.assertNotIn("startTime", row)
        from normalize_special_event_entities import normalize_events
        entities, _ = normalize_events(rows)
        self.assertEqual(5, len(entities))
        joint_release = next(event for event in entities if event["eventDate"] == "2027-01-16")
        self.assertIn("リリースイベント", joint_release["displayTitle"])
        self.assertEqual([], joint_release["offers"])
        from merge_distributed_schedule_snapshots import merge_payloads
        from update_official_schedule import merge as refresh_schedule
        # Replacing the separate official schedule feed must not delete these
        # news itinerary rows before the distributed merger sees them.
        core, _ = refresh_schedule({"events": entities}, [], unittest.mock.Mock())
        merged = merge_payloads(core, {"events": []}, {"events": []}, {"events": []})
        self.assertEqual(
            sorted(row["eventDate"] for row in rows),
            sorted(event["eventDate"] for event in merged["events"] if event.get("url") == candidate.url),
        )

    def test_fanplus_quoted_two_day_annual_fc_reception(self):
        candidate = discovery.parser.Candidate(
            "CANDY TUNE", "CANDY TUNE 4th ANNIVERSARY LIVE 2027",
            "https://candytune.asobisystem.com/news/detail/98744",
        )
        response = unittest.mock.Mock()
        response.text = """<div class="section--detail">
        <h1>「CANDY TUNE 4th ANNIVERSARY LIVE 2027」＠GMOアリーナさいたま 開催決定！年会費コース会員限定先行受付開始！</h1>
        <p>2026.12.09</p>
        <p>本先行終了後、年会費コース・月会費コース会員が対象となる先行を予定。</p>
        <p>〈Day 1〉<br>日程：2027年6月26日(土)<br>時間：OPEN 15:00 / START 17:00</p>
        <p>〈Day 2〉<br>日程：2027年6月27日(日)<br>時間：OPEN 14:00 / START 16:00</p>
        <p>会場：GMOアリーナさいたま</p>
        <p>ファンクラブ先行でご購入の方は公演日まで会員継続が必須です。</p>
        <p>＜CANDY TUNE OFFICIAL FANCLUB 年会費コース会員先行受付＞<br>
        受付期間：2026年12月9日(水)20:00～2026年12月21日(月)23:59<br>
        <a href="/feature/annual-only">お申込みはこちら</a></p></div>"""
        with patch.object(discovery, "datetime") as clock, patch.object(
            discovery.requests.Session, "get", return_value=response,
        ):
            clock.now.return_value = datetime(2026, 12, 9, 21)
            rows, review, status = discovery.read_candidate(candidate, {"events": []}, {})
        self.assertEqual(("parsed", None), (status, review))
        self.assertEqual(
            [("2027-06-26", "15:00", "17:00"), ("2027-06-27", "14:00", "16:00")],
            [(r["eventDate"], r["openTime"], r["startTime"]) for r in rows],
        )
        for row in rows:
            self.assertEqual("CANDY TUNE 4th ANNIVERSARY LIVE 2027", row["eventTitle"])
            self.assertEqual("GMOアリーナさいたま", row["venue"])
            self.assertEqual("年会費コース会員先行", row["ticketType"])
            self.assertEqual("2026-12-09T20:00", row["applyStart"])
            self.assertEqual("2026-12-21T23:59", row["applyEnd"])
            self.assertEqual(candidate.url, row["url"])

    def test_three_city_more_star_tour_uses_quoted_title_and_separate_occurrences(self):
        url = "https://morestar.asobisystem.com/news/detail/98312"
        header = "「MORE STAR 1st TOUR 2027」 開催決定！FC先行開始！"
        candidate = discovery.parser.Candidate("MORE STAR", header, url)
        response = unittest.mock.Mock()
        response.text = f"""<div class="section--detail"><h1>{header}</h1>
        <p>2026.12.14</p><p>日程：2027年6月22日(火)<br>時間：OPEN 17:30 / START 18:30<br>会場：愛知県 DIAMOND HALL</p>
        <p>日程：2027年6月29日(火)<br>時間：OPEN 17:30 / START 18:30<br>会場：大阪府 なんばHatch</p>
        <p>日程：2027年7月7日(水)<br>時間：OPEN 16:30 / START 18:00<br>会場：東京都 豊洲PIT</p>
        <p>＜MORE STAR OFFICIAL FANCLUB有料会員限定最速先行受付＞<br>
        受付期間：2026年12月14日(月)19:00～2026年12月22日(火)23:59</p></div>"""
        with patch.object(discovery, "datetime") as clock, patch.object(
            discovery.requests.Session, "get", return_value=response,
        ):
            clock.now.return_value = datetime(2026, 12, 14, 19)
            rows, review, status = discovery.read_candidate(candidate, {"events": []}, {})
        self.assertEqual(("parsed", None), (status, review))
        self.assertEqual([
            ("2027-06-22", "愛知県 DIAMOND HALL", "17:30", "18:30"),
            ("2027-06-29", "大阪府 なんばHatch", "17:30", "18:30"),
            ("2027-07-07", "東京都 豊洲PIT", "16:30", "18:00"),
        ], [(r["eventDate"], r["venue"], r["openTime"], r["startTime"]) for r in rows])
        for r in rows:
            self.assertEqual("MORE STAR 1st TOUR 2027", r["title"])
            self.assertEqual(("MORE STAR 1st TOUR 2027", "2026-12-14T19:00", "2026-12-22T23:59", url),
                (r["eventTitle"], r["applyStart"], r["applyEnd"], r["url"]))

    def test_quoted_title_without_venue_announcement_keeps_subtitle(self):
        self.assertIn(
            "〜新章〜",
            discovery._stable_performance_title("「FESTIVAL」〜新章〜 公式FC先行", "CANDY TUNE"),
        )

    def test_rolling_ticket_summary_is_inventory_only(self):
        candidate = discovery.parser.Candidate(
            "FRUITS ZIPPER", "★FRUITS ZIPPER チケット先行情報★",
            discovery.FRUITS_ROLLING_TICKET_SUMMARY,
        )
        html = """<div class='section--detail'><h1>★FRUITS ZIPPER チケット先行情報★</h1>
        <p>2027年6月12日 ノエビアスタジアム神戸</p>
        <p>FC先行 2026年9月14日25:00まで</p></div>"""
        response = unittest.mock.Mock()
        response.text = html
        response.raise_for_status.return_value = None
        with patch.object(discovery.requests.Session, "get", return_value=response):
            rows, review, status = discovery.read_candidate(candidate, {"events": []}, {})
        self.assertEqual([], rows)
        self.assertIsNone(review)
        self.assertEqual("index-only", status)

    def test_more_star_summary_cannot_lend_christmas_reception_to_other_shows(self):
        candidate = discovery.parser.Candidate(
            "MORE STAR", "★MORE STAR チケット先行情報★",
            discovery.MORE_STAR_ROLLING_TICKET_SUMMARY,
        )
        response = unittest.mock.Mock()
        response.text = """<div class='section--detail'><h1>★MORE STAR チケット先行情報★</h1>
        <p>Christmas SESSION 2026　2026年12月12日〜12月13日</p>
        <p>受付期間：2026年7月26日12:00～2026年8月2日23:59</p>
        <p><a href='https://morestar.asobisystem.com/news/detail/85449'>詳細はこちら</a></p>
        <hr><p>MORE STAR 1st ANNIVERSARY LIVE 2026年12月14日</p>
        <hr><p>KAWAII LAB. 5th ANNIVERSARY TOUR 2027年1月30日</p></div>"""
        with patch.object(discovery.requests.Session, "get", return_value=response):
            self.assertEqual(([], None, "index-only"), discovery.read_candidate(candidate, {"events": []}, {}))

    def test_article_retries_a_gateway_error_only_once(self):
        candidate = discovery.parser.Candidate(
            "SWEET STEADY", "会員証のお知らせ",
            "https://sweetsteady.asobisystem.com/news/detail/94087",
        )

        def response(status, text=""):
            value = discovery.requests.Response()
            value.status_code = status
            value.url = candidate.url
            value._content = text.encode("utf-8")
            value.encoding = "utf-8"
            return value

        ok = response(200, "<h1>会員証のお知らせ</h1>")
        with patch.object(discovery.time, "sleep") as sleep, patch.object(
            discovery.requests.Session, "get", side_effect=[response(502), ok],
        ) as get:
            self.assertEqual(([], None, "irrelevant"), discovery.read_candidate(candidate, {}, {}))
        self.assertEqual(2, get.call_count)
        sleep.assert_called_once_with(0.5)

        for statuses, attempts in (([502, 503], 2), ([404], 1), ([429], 1)):
            with self.subTest(statuses=statuses), patch.object(discovery.time, "sleep"), patch.object(
                discovery.requests.Session, "get", side_effect=[response(code) for code in statuses],
            ) as get:
                with self.assertRaises(discovery.requests.HTTPError) as failed:
                    discovery.read_candidate(candidate, {}, {})
                self.assertEqual(statuses[-1], failed.exception.response.status_code)
                self.assertEqual(attempts, get.call_count)

    def test_schedule_day_is_not_the_year_of_its_prior_year_ticket_window(self):
        candidate = discovery.parser.Candidate(
            "FRUITS ZIPPER", "カワコレTGC静岡",
            "https://fruitszipper.asobisystem.com/live_information/detail/47619",
        )
        html = """<div class="section--detail"><h1>カワコレTGC静岡</h1>
        <dl><dt>公演日</dt><dd>2027.01.10<span>[SUN]</span></dd></dl>
        <p>KAWAII LAB. OFFICIAL FANCLUB先行受付期間</p>
        <p>11/17(火)18:00～11/22(日)23:59</p></div>"""
        rows, review = discovery.parser.parse_candidate(discovery.CachedArticle(html), candidate)
        self.assertEqual([], rows)
        self.assertEqual("2026-11-17T18:00", review["applyStart"])
        self.assertEqual("2026-11-22T23:59", review["applyEnd"])
        self.assertTrue(discovery.review_is_expired(review, date(2026, 12, 5)))

        # Do not move an explicitly written year or an unmatched weekday.
        for modified, expected in (
            (html.replace("11/17(火)", "2027年11月17日(水)"), "2027-11-17T18:00"),
            (html.replace("11/22(日)", "11/22(月)"), "2027-11-17T18:00"),
        ):
            _, review = discovery.parser.parse_candidate(discovery.CachedArticle(modified), candidate)
            self.assertEqual(expected, review["applyStart"])

        news = discovery.parser.Candidate(candidate.group, candidate.title, candidate.url.replace(
            "/live_information/detail/", "/news/detail/",
        ))
        _, review = discovery.parser.parse_candidate(discovery.CachedArticle(html), news)
        self.assertEqual("2027-11-17T18:00", review["applyStart"])

    def test_publication_audit_accepts_verified_halloween_window_correction(self):
        expected = {
            "group": "SWEET STEADY", "eventDate": "2026-10-30", "ticketType": "チケット受付",
            "applyStart": "2026-10-30", "applyEnd": "2026-11-01",
            "url": publication.SWEET_IDOL_HALLOWEEN_SCHEDULE,
        }
        public = [{
            "group": "SWEET STEADY", "eventDate": "2026-10-30",
            "urls": [publication.SWEET_IDOL_HALLOWEEN_SCHEDULE],
            "offers": [{
                "ticketType": "一般発売", "applyStart": "2026-09-25T17:00",
                "applyEnd": "2026-10-29T23:59", "applicationWindowVerified": True,
                "url": publication.SWEET_IDOL_HALLOWEEN_TICKET,
            }],
        }]
        report = publication.audit(
            {"observations": [{"expectedOffers": [expected]}]},
            {"publicEvents": public},
            today=date(2026, 10, 30),
        )
        self.assertEqual(1, report["representedOffers"])
        self.assertEqual([], report["missingOffers"])

    def test_same_day_counter_sale_uses_labelled_start_and_no_invented_end(self):
        candidate = discovery.parser.Candidate(
            "CANDY TUNE", "愛知公演 当日券販売のお知らせ",
            "https://candytune.asobisystem.com/news/detail/94161",
        )
        text = """2026.10.27
公演日時
2026年10月27日(火) 開場17:30 開演18:30
会場
愛知県芸術劇場 大ホール
当日券を販売いたします。
受付開始時間
17:30より、先着順にて販売いたします。
"""
        rows = discovery.same_day_counter_sale_rows(candidate, candidate.title, text)
        self.assertEqual(1, len(rows))
        self.assertEqual("2026-10-27T17:30", rows[0]["applyStart"])
        self.assertIsNone(rows[0]["applyEnd"])
        self.assertEqual("18:30", rows[0]["startTime"])
        self.assertEqual("当日券", rows[0]["ticketType"])

    def test_explicit_venue_counter_is_notice_only_not_web_purchase(self):
        candidate = discovery.parser.Candidate(
            "CANDY TUNE", "12月9日 東京公演 Day2 当日券販売のお知らせ",
            "https://candytune.asobisystem.com/news/detail/98960",
        )
        text = """2026.12.09
公演日時：
2026年12月9日(水) 開場：17:00／開演：18:30
会場：東京ガーデンシアター
＜受付開始時間＞
13:00より、先着順で販売いたします。
＜販売場所＞
会場の正面入り口付近に当日券販売窓口を設置いたします。
"""
        row, = discovery.same_day_counter_sale_rows(candidate, candidate.title, text)
        self.assertEqual("notice-only", row["applicationDisplayMode"])
        self.assertIn("13:00会場販売開始", row["ticketNotice"])
        self.assertIsNone(row["applyEnd"])
        online = text.replace("会場の正面入り口付近に当日券販売窓口を設置いたします。", "チケットぴあで販売します。")
        row, = discovery.same_day_counter_sale_rows(candidate, candidate.title, online)
        self.assertNotIn("applicationDisplayMode", row)
        line_only = text.replace("先着順で販売", "整列を開始")
        row, = discovery.same_day_counter_sale_rows(candidate, candidate.title, line_only)
        self.assertEqual("notice-only", row["applicationDisplayMode"])
        self.assertIn("13:00整列開始", row["ticketNotice"])
        self.assertIsNone(row["applyStart"])
        self.assertFalse(row["applicationStartVerified"])

    def test_read_candidate_accepts_counter_lineup_without_confirmed_sale_time(self):
        title = "12/18(金) Snow Sparkle 東京公演 当日券販売のお知らせ"
        url = "https://sweetsteady.asobisystem.com/news/detail/99907"
        response = unittest.mock.Mock()
        response.text = (
            f'<div class="section--detail"><h1>{title}</h1><p>2026.12.18</p>'
            '<p>2026年12月18日(金) 開場：17:00／開演：18:30<br>会場：SGC HALL ARIAKE<br>'
            '＜受付開始時間＞<br>17:00よりご購入希望の方の整列を開始し、先着順で販売いたします。<br>'
            '＜販売場所＞<br>会場の正面入り口付近に当日券販売窓口を設置いたします。</p></div>'
        )
        candidate = discovery.parser.Candidate("SWEET STEADY", title, url)
        with patch.object(discovery.requests.Session, "get", return_value=response), patch.object(
            discovery, "title_is_past_event", return_value=False,
        ):
            rows, review, status = discovery.read_candidate(candidate, {"events": []}, {})
        self.assertEqual("parsed", status)
        self.assertIsNone(review)
        row, = [r for r in rows if r.get("applicationDisplayMode") == "notice-only"]
        self.assertIn("17:00整列開始", row["ticketNotice"])
        self.assertIsNone(row["applyStart"])
        self.assertIsNone(row["applyEnd"])

    def test_same_day_counter_sale_rejects_multiple_performances(self):
        candidate = discovery.parser.Candidate("CANDY TUNE", "当日券", "https://example.com")
        text = "2026年10月27日 開演18:30\n2026年10月28日 開演18:30\n受付開始時間\n17:30より"
        self.assertEqual([], discovery.same_day_counter_sale_rows(candidate, candidate.title, text))

    def test_same_day_counter_sale_accepts_matching_compact_title_date(self):
        candidate = discovery.parser.Candidate(
            "CUTIE STREET",
            "10/28(水) CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN- 『CUTIE LAND』福岡公演 Day1 当日券販売のお知らせ",
            "https://cutiestreet.asobisystem.com/news/detail/94316",
        )
        text = """2026.10.28
本日10/28(水) CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN- 『CUTIE LAND』公演で当日券を販売いたします。
開場：16:00／開演：18:00
会場：マリンメッセ福岡A館
＜受付開始時間＞
16:00よりご購入希望の方の整列を開始し、先着順で販売いたします。
"""
        rows = discovery.same_day_counter_sale_rows(candidate, candidate.title, text)
        self.assertEqual(1, len(rows))
        self.assertEqual("2026-10-28", rows[0]["eventDate"])
        self.assertEqual("マリンメッセ福岡A館", rows[0]["venue"])
        self.assertEqual("16:00", rows[0]["openTime"])
        self.assertEqual("18:00", rows[0]["startTime"])
        self.assertEqual("2026-10-28T16:00", rows[0]["applyStart"])
        self.assertIsNone(rows[0]["applyEnd"])

    def test_homepage_article_survives_one_broken_news_page(self):
        retention.FEED_FAILURES.clear()
        def fetch(url, headers):
            if "page=3" in url:
                raise RuntimeError("temporary failure")
            if url.endswith("/"):
                return '<a href="/news/detail/new">New tour announced</a>'
            return "<html></html>"
        with patch.object(retention, "_fetch_news_page", side_effect=fetch):
            session = discovery.requests.Session()
            found = retention.deep_candidate_links(session, "CANDY TUNE", "https://candytune.asobisystem.com")
        self.assertEqual([item.url for item in found], ["https://candytune.asobisystem.com/news/detail/new"])
        self.assertEqual(len(retention.FEED_FAILURES["CANDY TUNE"]), 1)

    def test_future_article_and_publication_missing_url_are_revisited(self):
        base = "https://candytune.asobisystem.com/news/detail/"
        existing = {
            "events": [{"group": "CANDY TUNE", "eventDate": "2099-10-01", "url": base + "old"}],
            "pendingReview": [{"group": "CANDY TUNE", "url": base + "stale-pending"}],
            "failures": [{"group": "CANDY TUNE", "url": base + "stale-failure"}],
            "officialDiscoveryState": {
                "observations": [
                    {"group": "CANDY TUNE", "url": base + "retry", "status": "publication-missing"},
                    {"group": "CANDY TUNE", "url": base + "stale-observation", "status": "pending"},
                ]
            },
        }
        found = discovery.revisit_candidates(existing, date(2099, 9, 1))
        self.assertEqual(set(found), {base + "old", base + "retry"})

    def test_more_star_schedule_does_not_read_separate_deadlines_as_a_new_sale(self):
        class AnniversaryDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 13, 21, 0, tzinfo=tz)

        candidate = discovery.parser.Candidate(
            "MORE STAR", "MORE STAR 1st ANNIVERSARY LIVE「MORE and MORE」",
            "https://morestar.asobisystem.com/live_information/detail/47281",
        )
        response = unittest.mock.Mock()
        response.text = """<div class="section--detail">
        <h1>MORE STAR 1st ANNIVERSARY LIVE「MORE and MORE」</h1>
        <p>公演日<br>2026.12.14<br>[MON]<br>開催場所・会場<br>東京都<br>Zepp Shinjuku (TOKYO)</p>
        <p>12/14(月)<br>📍Zepp Shinjuku(TOKYO)<br>OPEN 17:00 / START 18:00<br>
        🎫チケット《一般発売中》<br>https://t.pia.jp/pia/event/event.do?eventCd=2643345<br>
        販売期間:〜12/13(日)23:59<br>入場時に本人確認を実施いたします<br>
        SHOWROOM独占生配信<br>https://www.showroom-live.com/premium_live/morestar_1stanniversary/E71612<br>
        販売期間:〜2027/1/3(日)19:59<br>物販情報はこちら<br>先行販売:12/14(月)14:30〜予定<br>
        CD抽選会はこちら<br>販売時間:12/14(月)14:30〜予定</p></div>"""
        existing = {"events": [{"group": "MORE STAR", "eventDate": "2026-12-14",
                                 "startTime": "18:00", "venue": "Zepp Shinjuku (TOKYO)", "url": candidate.url}]}
        with (patch.object(discovery.requests.Session, "get", return_value=response),
              patch.object(discovery, "datetime", AnniversaryDateTime)):
            self.assertEqual(([], None, "schedule-only"), discovery.read_candidate(candidate, existing, {}))
        # Never suppress a different, explicitly announced round on this page.
        response.text = response.text.replace("</p></div>", "<br>一般発売:2026/12/11(金)10:00〜</p></div>")
        with (patch.object(discovery.requests.Session, "get", return_value=response),
              patch.object(discovery, "datetime", AnniversaryDateTime)):
            rows, _, _ = discovery.read_candidate(candidate, existing, {})
        self.assertIn("2026-12-11T10:00", {r.get("applyStart") for r in rows})

    def test_new_general_sale_flows_from_article_into_public_offer(self):
        candidate = discovery.parser.Candidate("CANDY TUNE", "CANDY TUNE 新ツアー", "https://candytune.asobisystem.com/news/detail/new")
        text = "2099.09.01\n日程：2099年10月1日\n会場：Test Hall\nOPEN 17:00 START 18:00\n一般発売：2099年9月10日10:00〜"
        rows = discovery.general_sale_rows(candidate, text, {"events": []})
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["applyEnd"])
        payload = retention.build_payload({"events": [], "anotherCollectorDiagnostics": {"ok": True}},
                                          {row["id"]: row for row in rows}, [], [], date(2099, 9, 1))
        self.assertTrue(payload["anotherCollectorDiagnostics"]["ok"])
        payload = sanitize_payload(payload, today=date(2099, 9, 15))
        payload["events"] = resolve(payload["events"])
        public, _ = build_public_events(payload["events"])
        report = publication.audit({"observations": [{"expectedOffers": rows}]}, {"publicEvents": public})
        self.assertEqual(report["representedOffers"], 1)
        self.assertEqual(report["missingOffers"], [])
        self.assertEqual(publication.audit({"observations": [{"expectedOffers": rows}]}, {"publicEvents": []})["missingOffers"], rows)

    def test_existing_show_gets_later_sale_from_same_old_article(self):
        candidate = discovery.parser.Candidate("MORE STAR", "MORE STAR Live", "https://morestar.asobisystem.com/news/detail/old")
        existing = {"events": [{"group": "MORE STAR", "eventDate": "2099-11-01", "startTime": "18:00", "url": candidate.url}]}
        rows = discovery.general_sale_rows(candidate, "2099.09.01\n一般販売\n2099年10月1日10:00〜\nSOLD OUT", existing)
        self.assertEqual(rows[0]["eventDate"], "2099-11-01")
        self.assertEqual(rows[0]["applicationStatus"], "sold_out")
        self.assertIsNone(rows[0]["applyEnd"])

    def test_offline_feeds_still_revisit_old_article_and_keep_new_sale(self):
        url = "https://morestar.asobisystem.com/news/detail/old"
        existing = {"events": [{"id": "show", "group": "MORE STAR", "eventDate": "2099-11-01", "url": url}]}
        seen = []
        def read(candidate, payload, headers):
            seen.append(candidate.url)
            rows = discovery.general_sale_rows(candidate, "2099.09.01\n一般発売：2099年10月1日10:00〜", payload)
            return rows, None, "parsed"
        with patch.object(retention, "deep_candidate_links", side_effect=RuntimeError("offline")), patch.object(discovery, "read_candidate", side_effect=read):
            fresh, pending, failures, counts, observations = discovery.collect(discovery.requests.Session(), existing)
        self.assertEqual(seen, [url])
        self.assertEqual(len(fresh), 1)
        self.assertEqual(len(failures), 6)
        out = retention.build_payload(existing, fresh, pending, failures, date(2099, 9, 1))
        public, _ = build_public_events(out["events"])
        self.assertEqual(publication.audit({"observations": observations}, {"publicEvents": public})["representedOffers"], 1)

    def test_ticket_article_without_performance_date_links_to_one_known_future_show(self):
        candidate = discovery.parser.Candidate(
            "CUTIE STREET",
            "『CUTIE STREET テストメンバー 生誕祭 2099』公演 リセールサービスのお知らせ",
            "https://cutiestreet.asobisystem.com/news/detail/resale",
        )
        existing = {"events": [{
            "id": "show",
            "group": "CUTIE STREET",
            "eventTitle": "CUTIE STREET テストメンバー 生誕祭 2099",
            "eventDate": "2099-11-09",
            "venue": "SGCホール有明",
            "startTime": "19:00",
            "ticketType": "現在受付なし",
        }]}
        review = {"applyStart": "2099-11-01T10:00", "applyEnd": "2099-11-05T23:59"}
        row = discovery.fallback_row_from_review(candidate, candidate.title, "リセール", review, existing)
        self.assertIsNotNone(row)
        self.assertEqual(row["eventDate"], "2099-11-09")
        self.assertEqual(row["ticketType"], "リセール")
        self.assertEqual(row["applyStart"], "2099-11-01T10:00")
        self.assertEqual(row["applyEnd"], "2099-11-05T23:59")

    def test_ticket_article_without_date_stays_pending_when_show_match_is_ambiguous(self):
        candidate = discovery.parser.Candidate(
            "CUTIE STREET",
            "CUTIE STREET 同名公演 リセールサービスのお知らせ",
            "https://cutiestreet.asobisystem.com/news/detail/resale",
        )
        existing = {"events": [
            {"group": "CUTIE STREET", "eventTitle": "CUTIE STREET 同名公演", "eventDate": "2099-11-09"},
            {"group": "CUTIE STREET", "eventTitle": "CUTIE STREET 同名公演", "eventDate": "2099-11-10"},
        ]}
        review = {"applyStart": "2099-11-01T10:00", "applyEnd": "2099-11-05T23:59"}
        self.assertIsNone(discovery.fallback_row_from_review(candidate, candidate.title, "リセール", review, existing))

    def test_exact_window_on_enriched_matching_event_is_already_represented(self):
        url = "https://morestar.asobisystem.com/live_information/detail/46447"
        candidate = discovery.parser.Candidate("MORE STAR", "MORE STAR 大特典", url)
        existing = {"events": [
            {
                "group": "MORE STAR", "eventDate": "2099-11-03",
                "ticketType": "現在受付なし", "url": url,
            },
            {
                "group": "MORE STAR", "eventDate": "2099-11-03",
                "urls": [url],
                "offers": [{
                    "ticketType": "対象商品予約",
                    "applyStart": "2099-10-23T21:00",
                    "applyEnd": "2099-10-27T23:59",
                }],
            },
        ]}
        review = {"applyStart": "2099-10-23T21:00", "applyEnd": "2099-10-27T23:59"}
        self.assertTrue(discovery.review_is_already_represented(candidate, review, existing))

    def test_yearless_oki_presale_requires_exact_verified_joint_offer(self):
        url = "https://fruitszipper.asobisystem.com/live_information/detail/48551"
        candidate = discovery.parser.Candidate(
            "FRUITS ZIPPER", "ぴあふぇす in OKINAWA 2027", url,
        )
        text = ("公演日\n2027.04.17\n2027年4月17日(土)・18日(日)\n"
                "FRUITS ZIPPERは1日目に出演します。\n"
                "【オフィシャル先行期間:12月10日(木)18:00~12月21日(月)23:59】")
        review = {"applyStart": "2027-12-10T18:00", "applyEnd": "2027-12-21T23:59"}
        seller = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=56544"
        offer = {"url": seller, "applicationWindowSource": seller, "applicationWindowVerified": True,
                 "ticketType": "最速先行（抽選）",
                 "applyStart": "2026-12-10T18:00", "applyEnd": "2026-12-21T23:59"}
        row = {"group": "KAWAII LAB.合同", "participants": ["FRUITS ZIPPER", "CUTIE STREET"],
               "eventDate": "2027-04-17", "urls": [url], "offers": [offer]}
        def represented(article=text, event=row):
            return discovery.yearless_joint_presale_is_represented(candidate, article, review, {"events": [event]})
        from datetime import timezone
        with patch.object(discovery, "datetime") as clock:
            clock.now.return_value = datetime(2026, 12, 15, tzinfo=timezone.utc)
            self.assertTrue(represented())
            self.assertFalse(represented(event={**row, "eventDate": "2027-04-18"}))
            self.assertFalse(represented(event={**row, "participants": ["CUTIE STREET"]}))
            self.assertFalse(represented(event={**row, "urls": []}))
            self.assertFalse(represented(event={**row, "offers": [{**offer, "applyEnd": "2026-12-22T23:59"}]}))
            self.assertFalse(represented(event={**row, "offers": [{**offer, "applicationWindowVerified": False}]}))
            self.assertFalse(represented(article=text.replace("10日(木)", "10日(金)")))
            self.assertFalse(represented(article=text.replace("12月10日", "2027年12月10日")))
            self.assertFalse(represented(article=text + "\n第2次先行期間:12月22日〜12月25日"))

    def test_exact_multi_performance_upgrade_notice_is_already_represented(self):
        url = "https://sweetsteady.asobisystem.com/news/detail/93491"
        candidate = discovery.parser.Candidate(
            "SWEET STEADY",
            "SWEET STEADY JAPAN TOUR アップグレード抽選受付のお知らせ",
            url,
        )
        existing = {"events": [{
            "group": "SWEET STEADY",
            "eventDate": "2099-11-13",
            "ticketType": "アップグレード抽選",
            "applyStart": "2099-10-23T18:00",
            "applyEnd": "2099-10-26T23:59",
            "url": "https://sweetsteady.asobisystem.com/feature/tour",
            "urls": ["https://sweetsteady.asobisystem.com/feature/tour", url],
        }]}
        self.assertTrue(discovery.source_notice_is_already_represented(
            candidate, candidate.title, existing,
        ))

    def test_exact_notice_url_does_not_hide_a_different_ticket_family(self):
        url = "https://sweetsteady.asobisystem.com/news/detail/upgrade"
        candidate = discovery.parser.Candidate(
            "SWEET STEADY", "アップグレード抽選受付のお知らせ", url,
        )
        existing = {"events": [{
            "group": "SWEET STEADY",
            "eventDate": "2099-11-13",
            "ticketType": "FC先行",
            "applyStart": "2099-10-01T12:00",
            "applyEnd": "2099-10-05T23:59",
            "urls": [url],
        }]}
        self.assertFalse(discovery.source_notice_is_already_represented(
            candidate, candidate.title, existing,
        ))

    def test_represented_notice_clears_review_when_parser_also_returns_rows(self):
        url = "https://sweetsteady.asobisystem.com/news/detail/93491"
        candidate = discovery.parser.Candidate(
            "SWEET STEADY",
            "SWEET STEADY JAPAN TOUR アップグレード抽選受付のお知らせ",
            url,
        )
        existing = {"events": [{
            "group": "SWEET STEADY",
            "eventDate": "2099-11-13",
            "ticketType": "アップグレード抽選",
            "applyStart": "2099-10-23T18:00",
            "applyEnd": "2099-10-26T23:59",
            "urls": [url],
        }]}

        class DummyResponse:
            text = (
                "<div class='section--detail'><h1>SWEET STEADY JAPAN TOUR "
                "アップグレード抽選受付のお知らせ</h1><p>チケット受付</p></div>"
            )
            def raise_for_status(self):
                return None

        class DummySession:
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def get(self, *args, **kwargs): return DummyResponse()

        parsed = [{
            "eventDate": "2099-11-13",
            "ticketType": "FC先行",
            "applyStart": "2099-09-01T12:00",
            "applyEnd": "2099-09-05T23:59",
        }]
        review = {"reason": "additional dates unresolved"}
        with patch.object(discovery.requests, "Session", return_value=DummySession()), \
             patch.object(discovery.parser, "parse_candidate", return_value=(parsed, review)):
            rows, pending, status = discovery.read_candidate(candidate, existing, {})

        self.assertEqual(1, len(rows))
        self.assertIsNone(pending)
        self.assertEqual("parsed", status)

    def test_represented_notice_clears_review_synthesized_after_empty_parse(self):
        url = "https://sweetsteady.asobisystem.com/news/detail/93491"
        candidate = discovery.parser.Candidate(
            "SWEET STEADY",
            "SWEET STEADY JAPAN TOUR アップグレード抽選受付のお知らせ",
            url,
        )
        existing = {"events": [{
            "group": "SWEET STEADY",
            "eventDate": "2099-11-13",
            "ticketType": "アップグレード抽選",
            "applyStart": "2099-10-23T18:00",
            "applyEnd": "2099-10-26T23:59",
            "urls": [url],
        }]}

        class DummyResponse:
            text = (
                "<div class='section--detail'><h1>SWEET STEADY JAPAN TOUR "
                "アップグレード抽選受付のお知らせ</h1><p>チケット受付</p></div>"
            )
            def raise_for_status(self):
                return None

        class DummySession:
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def get(self, *args, **kwargs): return DummyResponse()

        window = ("2099-10-23T18:00", "2099-10-26T23:59")
        with patch.object(discovery.requests, "Session", return_value=DummySession()), \
             patch.object(discovery.parser, "parse_candidate", return_value=([], None)), \
             patch.object(discovery, "unlabeled_ticket_window", return_value=window):
            rows, pending, status = discovery.read_candidate(candidate, existing, {})

        self.assertEqual([], rows)
        self.assertIsNone(pending)
        self.assertEqual("represented", status)

    def test_represented_notice_skips_generic_final_fallback_review(self):
        url = "https://sweetsteady.asobisystem.com/news/detail/93491"
        candidate = discovery.parser.Candidate(
            "SWEET STEADY",
            "SWEET STEADY JAPAN TOUR アップグレード抽選受付のお知らせ",
            url,
        )
        existing = {"events": [{
            "group": "SWEET STEADY",
            "eventDate": "2099-11-13",
            "ticketType": "アップグレード抽選",
            "applyStart": "2099-10-23T18:00",
            "applyEnd": "2099-10-26T23:59",
            "urls": [url],
        }]}

        class DummyResponse:
            text = (
                "<div class='section--detail'><h1>SWEET STEADY JAPAN TOUR "
                "アップグレード抽選受付のお知らせ</h1><p>チケット受付</p></div>"
            )
            def raise_for_status(self):
                return None

        class DummySession:
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def get(self, *args, **kwargs): return DummyResponse()

        with patch.object(discovery.requests, "Session", return_value=DummySession()), \
             patch.object(discovery.parser, "parse_candidate", return_value=([], None)), \
             patch.object(discovery, "unlabeled_ticket_window", return_value=None), \
             patch.object(discovery, "standalone_ticket_window", return_value=None):
            rows, pending, status = discovery.read_candidate(candidate, existing, {})

        self.assertEqual([], rows)
        self.assertIsNone(pending)
        self.assertEqual("represented", status)

    def test_different_window_on_matching_event_is_not_already_represented(self):
        url = "https://morestar.asobisystem.com/live_information/detail/46447"
        candidate = discovery.parser.Candidate("MORE STAR", "MORE STAR 大特典", url)
        existing = {"events": [{
            "group": "MORE STAR", "eventDate": "2099-11-03", "urls": [url],
            "offers": [{
                "applyStart": "2099-10-23T21:00",
                "applyEnd": "2099-10-27T23:59",
            }],
        }]}
        review = {"applyStart": "2099-10-24T21:00", "applyEnd": "2099-10-27T23:59"}
        self.assertFalse(discovery.review_is_already_represented(candidate, review, existing))

    def test_central_fc_article_uses_existing_joint_event_url(self):
        url = "https://kawaiilab.asobisystem.com/news/detail/87217"
        existing = {"events": [
            {"group": "KAWAII LAB. SOUTH", "eventTitle": "Joint show", "eventDate": "2099-10-12", "url": url},
            {"group": "KAWAII LAB.合同", "participants": ["FRUITS ZIPPER", "CANDY TUNE"],
             "eventTitle": "Joint show", "eventDate": "2099-10-12", "url": url},
        ]}
        self.assertEqual(discovery.infer_central_group("Joint show FC先行", "受付開始", url, existing), "KAWAII LAB.合同")

    def test_standalone_resale_range_is_extracted(self):
        text = (
            "リセールサービスのお知らせ\n"
            "申込方法をご確認ください\n"
            "2026年5月22日(金)10:00〜2026年5月27日(水)23:59まで\n"
        )
        self.assertEqual(
            discovery.standalone_ticket_window(text, 2026),
            ("2026-05-22T10:00", "2026-05-27T23:59"),
        )

    def test_end_only_expired_ticket_window_leaves_current_pending_queue(self):
        text = "2026.02.17\n受付期間：～2026年3月2日(月)23:59まで"
        self.assertTrue(
            discovery.end_only_ticket_window_is_expired(text, date(2026, 9, 28))
        )
        future = "2026.09.27\n受付期間：～2026年10月2日(金)23:59まで"
        self.assertFalse(
            discovery.end_only_ticket_window_is_expired(future, date(2026, 9, 28))
        )

    def test_ambiguous_central_article_with_expired_window_is_past(self):
        candidate = discovery.parser.Candidate(
            "KAWAII LAB. FC",
            "KAWAII LAB. SESSION vol.17 / vol.18 チケットぴあ特別先行（抽選）実施決定！",
            "https://kawaiilab.asobisystem.com/news/detail/old",
        )

        class DummyResponse:
            text = (
                "<div class='section--detail'><h1>KAWAII LAB. SESSION vol.17 / vol.18 "
                "チケットぴあ特別先行（抽選）実施決定！</h1>"
                "<p>受付期間：2025年11月28日(金)12:00〜2025年12月3日(水)23:59</p></div>"
            )
            def raise_for_status(self):
                return None

        class DummySession:
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def get(self, *args, **kwargs): return DummyResponse()

        with patch.object(discovery.requests, "Session", return_value=DummySession()):
            rows, review, status = discovery.read_candidate(candidate, {"events": []}, {})
        self.assertEqual([], rows)
        self.assertIsNone(review)
        self.assertEqual("past", status)

    def test_system_maintenance_article_is_irrelevant_even_if_body_mentions_ticket(self):
        candidate = discovery.parser.Candidate(
            "CANDY TUNE",
            "［重要］システムメンテナンスのお知らせ",
            "https://candytune.asobisystem.com/news/detail/maintenance",
        )

        class DummyResponse:
            text = (
                "<div class='section--detail'><h1>［重要］システムメンテナンスのお知らせ</h1>"
                "<p>メンテナンス中はチケットページをご利用いただけません。</p></div>"
            )
            def raise_for_status(self):
                return None

        class DummySession:
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def get(self, *args, **kwargs): return DummyResponse()

        with patch.object(discovery.requests, "Session", return_value=DummySession()):
            rows, review, status = discovery.read_candidate(candidate, {"events": []}, {})
        self.assertEqual([], rows)
        self.assertIsNone(review)
        self.assertEqual("irrelevant", status)

    def test_expired_review_is_not_current_pending(self):
        self.assertTrue(discovery.review_is_expired(
            {"applyStart": "2026-01-01T10:00", "applyEnd": "2026-01-03T23:59"},
            date(2026, 9, 18),
        ))
        self.assertFalse(discovery.review_is_expired(
            {"applyStart": "2026-09-18T10:00", "applyEnd": "2026-09-20T23:59"},
            date(2026, 9, 18),
        ))

    def test_fallback_prefers_exact_existing_url_over_title_variation(self):
        url = "https://cutiestreet.asobisystem.com/live_information/detail/99999"
        candidate = discovery.parser.Candidate("CUTIE STREET", "Completely different ticket headline", url)
        existing = {"events": [{
            "group": "CUTIE STREET", "eventTitle": "Known Future Show", "eventDate": "2099-11-09",
            "venue": "Test Hall", "url": url,
        }]}
        review = {"applyStart": "2099-11-01T10:00", "applyEnd": "2099-11-05T23:59"}
        row = discovery.fallback_row_from_review(candidate, candidate.title, "FC先行", review, existing)
        self.assertIsNotNone(row)
        self.assertEqual(row["eventDate"], "2099-11-09")

    def test_non_sale_fc_notice_is_irrelevant(self):
        candidate = discovery.parser.Candidate(
            "KAWAII LAB. FC",
            "KAWAII LAB. STORE デジタル整理券導入のお知らせ",
            "https://kawaiilab.asobisystem.com/news/detail/notice",
        )
        class DummyResponse:
            text = "<div class='section--detail'><h1>KAWAII LAB. STORE デジタル整理券導入のお知らせ</h1><p>チケットに関する注意事項</p></div>"
            def raise_for_status(self):
                return None
        class DummySession:
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def get(self, *args, **kwargs): return DummyResponse()
        with patch.object(discovery.requests, "Session", return_value=DummySession()):
            rows, review, status = discovery.read_candidate(candidate, {"events": []}, {})
        self.assertEqual(rows, [])
        self.assertIsNone(review)
        self.assertEqual(status, "irrelevant")

    def test_unlabeled_official_fc_window_publishes_both_parts_and_common_venue(self):
        candidate = discovery.parser.Candidate(
            "SWEET STEADY", "2026年11月15日「SWEET STEADYのSWEETEST STORY」開催決定！FC先行受付！",
            "https://sweetsteady.asobisystem.com/news/detail/92529",
        )
        html = """
        <div class="section--detail"><h1>2026年11月15日「SWEET STEADYのSWEETEST STORY」開催決定！FC先行受付！</h1>
        <p>2026.10.13</p>
        <p>FC先行受付が10月15日(木)10:00からスタート！</p>
        <p>〖SWEET STEADYのSWEETEST STORY 第1部〗</p>
        <p>日程：2026年11月15日(日)</p>
        <p>時間：開場 14:00 開演 15:00</p>
        <p>〖SWEET STEADYのSWEETEST STORY 第2部〗</p>
        <p>日程：2026年11月15日(日)</p>
        <p>時間：開場 17:00 開演 18:00</p>
        <p>会場：お台場特設会場（フジテレビ湾岸スタジオ）</p>
        <p>＜SWEET STEADY OFFICIAL FANCLUB 有料会員先行受付＞</p>
        <p>2026年10月15日(木)10:00〜2026年10月18日(日)23:59</p>
        <a href="https://w.pia.jp/t/first/">第1部お申込みはこちら</a>
        <a href="https://w.pia.jp/t/second/">第2部お申込みはこちら</a></div>"""
        class Response:
            text = html
            def raise_for_status(self): pass
        class Session:
            headers = {}
            def __enter__(self): return self
            def __exit__(self,*args): return None
            def get(self,*args,**kwargs): return Response()
        class FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 10, 16, tzinfo=tz)

        # Keep this parser regression independent of the wall clock. The
        # fixture intentionally represents an upcoming Nov 15 performance;
        # after that real date it must not turn into a test for past-event
        # filtering instead.
        with (
            patch.object(discovery.requests, "Session", return_value=Session()),
            patch.object(discovery, "datetime", FixedDateTime),
        ):
            rows, pending, status=discovery.read_candidate(candidate, {"events":[]}, {})
        self.assertEqual("parsed",status,(pending,rows))
        self.assertIsNone(pending)
        self.assertEqual(2,len(rows))
        self.assertEqual({"15:00","18:00"}, {row["startTime"] for row in rows})
        self.assertEqual(1,len({row["venue"] for row in rows}))
        self.assertEqual({"2026-10-15T10:00"}, {row["applyStart"] for row in rows})
        self.assertEqual({"2026-10-18T23:59"}, {row["applyEnd"] for row in rows})
        self.assertEqual({candidate.url}, {row["url"] for row in rows})
        self.assertEqual(2,len({row["id"] for row in rows}))
        public, _ = build_public_events(rows)
        self.assertEqual(2, len(public))
        self.assertEqual({"15:00","18:00"}, {event["startTime"] for event in public})
        self.assertTrue(all(event["eventScope"] == "external" for event in public))
        self.assertTrue(all("FC先行" in event["ticketType"] for event in public))

    def test_new_official_show_announcement_without_any_ticket_words_is_imported(self):
        candidate = discovery.parser.Candidate(
            "SWEET STEADY", "2026.10.25 SWEET STEADY 新ライブ開催決定！",
            "https://sweetsteady.asobisystem.com/news/detail/newshow",
        )
        html = """
        <div class="section--detail"><h1>SWEET STEADY 新ライブ開催決定！</h1>
        <p>2026.10.25</p><p>日程：2026年12月21日(月)</p>
        <p>会場：Zepp Haneda</p><p>時間：開場 17:00 開演 18:00</p></div>"""
        class Response:
            text = html
            def raise_for_status(self): pass
        class Session:
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def get(self, *args, **kwargs): return Response()
        # Exercise advance and same-day announcement imports without using CI's clock.
        for day in (datetime(2026, 10, 25, 12), datetime(2026, 12, 21, 12)):
            with self.subTest(today=day.date()), patch.object(discovery, "datetime") as clock:
                clock.now.return_value = day.replace(tzinfo=discovery.parser.JST)
                with patch.object(discovery.requests, "Session", return_value=Session()):
                    rows, review, status = discovery.read_candidate(candidate, {"events": []}, {})
                self.assertEqual("schedule-only", status)
                self.assertIsNone(review)
                self.assertEqual(1, len(rows))
                self.assertEqual("2026-12-21", rows[0]["eventDate"])
                self.assertEqual("Zepp Haneda", rows[0]["venue"])
                self.assertEqual("18:00", rows[0]["startTime"])
                self.assertEqual("現在受付なし", rows[0]["ticketType"])

    def test_new_show_without_confirmed_venue_is_kept_as_review_not_ignored(self):
        candidate = discovery.parser.Candidate(
            "MORE STAR", "2026.10.25 MORE STAR 単独ライブ開催決定！",
            "https://morestar.asobisystem.com/news/detail/newshow",
        )
        html = "<div class='section--detail'><h1>MORE STAR 単独ライブ開催決定！</h1><p>2026.10.25</p><p>日程：2026年12月23日</p></div>"
        class Response:
            text=html
            def raise_for_status(self): pass
        class Session:
            headers={}
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def get(self,*args,**kwargs): return Response()
        with patch.object(discovery, "datetime") as clock, patch.object(
            discovery.requests, "Session", return_value=Session(),
        ):
            clock.now.return_value = datetime(2026, 10, 25, 12, tzinfo=discovery.parser.JST)
            rows, review, status = discovery.read_candidate(candidate, {"events":[]}, {})
        self.assertEqual("pending",status)
        self.assertEqual([],rows)
        self.assertEqual(candidate.url,review["url"])

    def test_real_format_official_fc_opening_without_deadline_is_published(self):
        class FrozenDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 10, 24, 12, 0, tzinfo=tz)

        candidate = discovery.parser.Candidate(
            "CANDY TUNE",
            "2026年11⽉6⽇(⾦)「KAWAII LAB. ファンクラブ限定フリーライブ」開催決定！FC先行受付開始！",
            "https://candytune.asobisystem.com/news/detail/93706",
        )
        article = """
        <div class="section--detail">
        <h1>2026年11⽉6⽇(⾦)「KAWAII LAB. ファンクラブ限定フリーライブ」開催決定！FC先行受付開始！</h1>
        <p>2026.10.24</p>
        <p>CANDY TUNE OFFICIAL FANCLUB有料会員様限定のチケット先行受付が10月24日(土)12:00よりスタート！</p>
        <p>日程：2026年11⽉6⽇(⾦)</p>
        <p>会場：東京ガーデンシアター</p>
        <p>時間：開場 16:30 開演 18:00</p>
        <p>出演者：CANDY TUNE / SWEET STEADY / CUTIE STREET / MORE STAR</p>
        </div>"""
        class Response:
            text = article
            def raise_for_status(self): pass
        class Session:
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *_args): pass
            def get(self, *_args, **_kwargs): return Response()
        with patch.object(discovery, "datetime", FrozenDateTime), \
                patch.object(discovery.requests, "Session", return_value=Session()):
            rows, pending, status = discovery.read_candidate(candidate, {"events": []}, {})
        self.assertEqual("parsed", status, (pending, rows))
        self.assertIsNone(pending)
        self.assertEqual(1, len(rows))
        self.assertEqual("2026-11-06", rows[0]["eventDate"])
        self.assertEqual("東京ガーデンシアター", rows[0]["venue"])
        self.assertEqual("18:00", rows[0]["startTime"])
        self.assertEqual("2026-10-24T12:00", rows[0]["applyStart"])
        self.assertIsNone(rows[0]["applyEnd"])
        self.assertEqual("CANDY TUNE FC先行", rows[0]["ticketType"])
        self.assertEqual(candidate.url, rows[0]["url"])

    def test_start_only_extractor_rejects_unsourced_opening_and_multiple_windows(self):
        candidate = discovery.parser.Candidate("MORE STAR", "FC先行受付", "https://morestar.asobisystem.com/news/detail/example")
        common = "2026.10.24\\n日程：2026年11月6日\\n会場：東京ガーデンシアター\\n開演 18:00\\n"
        self.assertEqual([], discovery.confirmed_start_only_rows(candidate, candidate.title, common+"受付期間未定", {"events":[]}))
        text = common+"チケット先行受付が10月24日(土)12:00からスタート！\\nチケット先行受付が10月25日(日)12:00からスタート！"
        self.assertEqual([], discovery.confirmed_start_only_rows(candidate, candidate.title, text, {"events":[]}))

    def test_actual_multi_day_joint_fc_article_parses_official_ticket_and_times(self):
        title = "2026.10.12 「KAWAII LAB. 5th ANNIVERSARY TOUR」開催決定！FC先行開始！"
        candidate = discovery.parser.Candidate(
            "KAWAII LAB. FC", title,
            "https://kawaiilab.asobisystem.com/news/detail/92410",
        )
        body = """
        <div class="section--detail">
        <h1>2026.10.12 「KAWAII LAB. 5th ANNIVERSARY TOUR」開催決定！FC先行開始！</h1>
        <p>2026.10.12</p>
        <p>日程：2027年1月30日(土)</p><p>時間：OPEN 15:00 / START 17:00</p>
        <p>会場：宮城県 宮城セキスイハイムスーパーアリーナ</p>
        <p>日程：2027年1月31日(日)</p><p>時間：OPEN 14:00 / START 16:00</p>
        <p>会場：宮城県 宮城セキスイハイムスーパーアリーナ</p>
        <p>出演：FRUITS ZIPPER / CANDY TUNE / SWEET STEADY / CUTIE STREET / MORE STAR</p>
        <p>＜KAWAII LAB. OFFICIAL FANCLUB 有料会員先行受付＞</p>
        <p>受付期間：2026年10月12日(月)18:30～2026年10月18日(日)23:59</p>
        <a href="https://w.pia.jp/t/kawaii-lab-fifth/">お申込みはこちら</a>
        </div>"""
        class DummyResponse:
            text = body
            def raise_for_status(self): pass
        class DummySession:
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): return None
            def get(self, *args, **kwargs): return DummyResponse()
        existing = {"events": [{
            "group": "KAWAII LAB.合同", "eventDate": "2027-01-30",
            "title": "KAWAII LAB. 5th ANNIVERSARY TOUR",
            "venue": "宮城セキスイハイムスーパーアリーナ",
            "ticketType": "現在受付なし",
        }]}
        with patch.object(discovery.requests, "Session", return_value=DummySession()):
            rows, review, status = discovery.read_candidate(candidate, existing, {})
        self.assertEqual("parsed", status, (rows, review, status))
        self.assertIsNone(review)
        self.assertEqual({"2027-01-30", "2027-01-31"}, {r["eventDate"] for r in rows})
        self.assertEqual({"KAWAII LAB.合同"}, {r["group"] for r in rows})
        self.assertEqual({("15:00", "17:00"), ("14:00", "16:00")},
                         {(r["openTime"], r["startTime"]) for r in rows})
        self.assertEqual({"2026-10-12T18:30"}, {r["applyStart"] for r in rows})
        self.assertEqual({"2026-10-18T23:59"}, {r["applyEnd"] for r in rows})

    def test_news_publication_date_does_not_hide_future_joint_tour(self):
        title = "2026.10.12 「KAWAII LAB. 5th ANNIVERSARY TOUR」開催決定！FC先行開始！"
        official_body = (
            "2026.10.12\n"
            "2027年1月30日(土) OPEN 15:00 START 17:00\n"
            "2027年1月31日(日) OPEN 14:00 START 16:00\n"
            "FRUITS ZIPPER / CANDY TUNE / SWEET STEADY / CUTIE STREET / MORE STAR\n"
            "受付期間：2026年10月12日18:30～2026年10月18日23:59"
        )
        self.assertFalse(discovery.title_is_past_event(title, official_body, date(2026, 10, 25)))
        existing = {"events": [{
            "id": "joint-tour",
            "group": "KAWAII LAB.合同",
            "eventDate": "2027-01-30",
            "eventTitle": "KAWAII LAB. 5th ANNIVERSARY TOUR",
            "venue": "宮城セキスイハイムスーパーアリーナ",
        }]}
        group = discovery.infer_central_group(
            title, official_body, "https://kawaiilab.asobisystem.com/news/detail/92410", existing
        )
        self.assertEqual("KAWAII LAB.合同", group)

    def test_explicitly_dated_past_ticket_title_is_historical(self):
        self.assertTrue(discovery.title_is_past_event(
            "7/11(土) KAWAII LAB. SESSION 当日券販売のお知らせ",
            "2026.07.11",
            date(2026, 9, 18),
        ))
        self.assertFalse(discovery.title_is_past_event(
            "2026年10月26日(月) SWEET STEADY BIRTHDAY LIVE FC先行受付開始！",
            "2026.09.18",
            date(2026, 9, 18),
        ))

    def test_dated_birthday_fc_article_links_to_existing_performance(self):
        candidate = discovery.parser.Candidate(
            "SWEET STEADY",
            "2026年10月26日(月)「SWEET STEADY 庄司なぎさ BIRTHDAY LIVE 2026」開催決定！FC先行受付開始！",
            "https://kawaiilab.asobisystem.com/news/detail/90038",
        )
        existing = {"events": [{
            "group": "SWEET STEADY",
            "eventTitle": "SWEET STEADY 庄司なぎさ BIRTHDAY LIVE 2026",
            "eventDate": "2026-10-26",
            "venue": "Test Hall",
            "url": "https://sweetsteady.asobisystem.com/news/detail/88494",
        }]}
        review = {"applyStart": "2026-09-18T12:00", "applyEnd": "2026-09-24T23:59"}
        row = discovery.fallback_row_from_review(
            candidate, candidate.title, "2026.09.18", review, existing, today=date(2026, 9, 18)
        )
        self.assertIsNotNone(row)
        self.assertEqual(row["eventDate"], "2026-10-26")
        self.assertEqual(row["applyStart"], "2026-09-18T12:00")
        self.assertEqual(row["applyEnd"], "2026-09-24T23:59")

    def test_unlabeled_fc_window_after_heading_is_extracted(self):
        text = "<KAWAII LAB. OFFICIAL FANCLUB 有料会員先行受付＞\n2026年9月18日(金)12:00〜2026年9月24日(木)23:59\nお申込みはこちら"
        self.assertEqual(
            discovery.unlabeled_ticket_window(text, 2026),
            ("2026-09-18T12:00", "2026-09-24T23:59"),
        )

    def test_performance_date_is_not_misread_as_general_sale_start(self):
        candidate = discovery.parser.Candidate("MORE STAR", "Live", "https://morestar.asobisystem.com/news/detail/new")
        self.assertEqual(discovery.general_sale_rows(candidate, "一般販売の詳細は後日\n公演日：2099年10月1日18:00", {}), [])

    def test_tour_resale_rows_are_paired_per_performance(self):
        candidate = discovery.parser.Candidate(
            "FRUITS ZIPPER",
            "FRUITS ZIPPER JAPAN TOUR 2099 リセールサービスのお知らせ",
            "https://fruitszipper.asobisystem.com/news/detail/resale",
        )
        text = (
            "2099.08.31\n"
            "2099/9/3(木) よこすか芸術劇場\n"
            "〖リセール受付・購入期間〗9/1(火)10:00〜9/2(水)23:59\n"
            "2099/9/21(月) 三重県文化会館\n"
            "〖リセール受付・購入期間〗9/19(土)10:00〜9/20(日)23:59\n"
        )
        rows = discovery.paired_resale_rows(candidate, text)
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            {(row["eventDate"], row["applyStart"], row["applyEnd"]) for row in rows},
            {
                ("2099-09-03", "2099-09-01T10:00", "2099-09-02T23:59"),
                ("2099-09-21", "2099-09-19T10:00", "2099-09-20T23:59"),
            },
        )

    def test_tour_resale_windows_are_not_cross_joined_to_all_dates(self):
        candidate = discovery.parser.Candidate("MORE STAR", "Live リセール", "https://morestar.asobisystem.com/news/detail/new")
        text = "2099.09.01\n公演日：2099年10月1日\nリセール：2099年9月28日10:00〜9月30日23:59\n公演日：2099年11月1日\nリセール：2099年10月28日10:00〜10月31日23:59"
        self.assertEqual(discovery.general_sale_rows(candidate, text, {}), [])

    def test_tour_resale_does_not_attach_old_windows_to_only_retained_show(self):
        # CANDY CIRCUS: each <br>-separated venue line pairs with its own
        # period (artist notice 88212, mirrored by the central FC).
        url = "https://candytune.asobisystem.com/news/detail/88212"
        title = "CANDY TUNE JAPAN TOUR 2099 公演 リセールサービスのお知らせ"
        candidate = discovery.parser.Candidate("CANDY TUNE", title, url)
        response = unittest.mock.Mock()
        response.text = f"""<div class="section--detail"><h1>{title}</h1>
          <p>2099.08.26</p>
          <p>8月29日(土) 埼玉・戸田市文化会館<br>
          【リセール受付・購入期間】8月27日(木)10:00〜8月28日(金)23:59まで<br>
          12月8日(火) 東京・東京ガーデンシアター<br>
          【リセール受付・購入期間】12月6日(日)10:00〜12月7日(月)23:59まで<br>
          12月9日(水) 東京・東京ガーデンシアター<br>
          【リセール受付・購入期間】12月7日(月)10:00〜12月8日(火)23:59まで</p></div>"""
        existing = {"events": [{"group": "CANDY TUNE", "eventDate": "2099-12-09",
                                "venue": "東京ガーデンシアター", "startTime": "18:30", "url": url}]}
        with patch.object(discovery.requests.Session, "get", return_value=response):
            rows, review, status = discovery.read_candidate(candidate, existing, {})
        self.assertEqual("parsed", status)
        self.assertIsNone(review)
        self.assertCountEqual(
            [(r["eventDate"], r["applyStart"], r["applyEnd"]) for r in rows],
            [
                ("2099-08-29", "2099-08-27T10:00", "2099-08-28T23:59"),
                ("2099-12-08", "2099-12-06T10:00", "2099-12-07T23:59"),
                ("2099-12-09", "2099-12-07T10:00", "2099-12-08T23:59"),
            ],
        )

    def test_new_sale_with_time_enriches_existing_schedule_without_duplicate_show(self):
        existing = {"events": [{"id": "schedule", "group": "MORE STAR", "eventTitle": "MORE STAR New Live", "title": "MORE STAR New Live", "eventDate": "2099-10-01", "venue": "Test Hall", "ticketType": "現在受付なし", "sourceType": "official-schedule", "url": "https://morestar.asobisystem.com/live_information/detail/1"}]}
        row = {"id": "new-sale", "group": "MORE STAR", "title": "MORE STAR New Live 一般発売", "eventDate": "2099-10-01", "startTime": "18:00", "venue": "Test Hall", "ticketType": "一般発売", "applyStart": "2099-09-01T10:00", "url": "https://morestar.asobisystem.com/news/detail/new", "sourceType": "auto"}
        result = retention.build_payload(existing, {row["id"]: row}, [], [], date(2099, 9, 1))
        public, _ = build_public_events(result["events"])
        self.assertEqual(len(public), 1)
        self.assertEqual(public[0]["startTime"], "18:00")
        self.assertEqual(len(public[0]["offers"]), 1)


if __name__ == "__main__":
    unittest.main()
