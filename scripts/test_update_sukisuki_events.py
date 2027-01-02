import unittest
from datetime import date

import update_sukisuki_events as s


class FakeResponse:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        return None


class FakeSession:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def get(self, url, timeout=25):
        self.calls.append(url)
        return FakeResponse(self.pages.get(url, ""))


class SukisukiParserTests(unittest.TestCase):
    def test_clean_event_title(self):
        self.assertEqual(
            s.clean_event_title("〖抽選販売〗2026年8月24日 CANDY TUNE オンライン特典会"),
            "CANDY TUNE オンライン特典会",
        )

    def test_sale_type抽選(self):
        self.assertEqual(
            s.sale_type("CANDY TUNE オンライン特典会", "抽選販売"),
            "オンライン特典会・抽選販売",
        )

    def test_sale_type先着(self):
        self.assertEqual(
            s.sale_type("〖二次ビンゴ先着販売〗CANDY TUNE オンライン特典会", "先着販売"),
            "オンライン特典会・先着販売",
        )

    def test_sale_typeオンラインリリイベ(self):
        self.assertEqual(
            s.sale_type("CANDY TUNE オンラインリリイベ", "抽選販売"),
            "オンラインリリースイベント・抽選販売",
        )

    def test_application_window(self):
        text = "抽選申込期間：2026年8月20日 18:00～2026年8月22日 23:59"
        self.assertEqual(
            s.date_window_after(text, ("抽選申込期間",), 2026),
            ("2026-08-20T18:00", "2026-08-22T23:59"),
        )

    def test_serial_video_talk_application_window_uses_the_explicit_heading(self):
        url = "https://sukisuki-shop.com/goods/6500000005012"
        html = """<html><nav>オンライン特典会</nav>
        <h1>CUTIE STREET 1st アルバム『CUTIE LAND』発売記念 スペシャル抽選イベント</h1>
        <p>シリアルコードでビデオトーク会の抽選に応募できます。</p>
        <p>■開催日</p><p>2026年12月17日(木)</p>
        <p>■応募期間</p><p>2026年12月1日(火)12:00 ～ 12月13日(日)23:59</p>
        <p>■当選発表</p><p>2026年12月15日(火)中</p></html>"""
        event = s.parse_goods(FakeSession({url: html}), url, date(2026, 12, 4))
        self.assertEqual("2026-12-01T12:00", event["applyStart"])
        self.assertEqual("2026-12-13T23:59", event["applyEnd"])
        self.assertEqual("2026-12-15", event["resultDate"])
        self.assertEqual("02b9980443559372", event["id"])
        self.assertTrue(event["deadlineVerified"])
        self.assertEqual(url, event["deadlineSource"])
        missing_end = html.replace(" ～ 12月13日(日)23:59", "")
        event = s.parse_goods(FakeSession({url: missing_end}), url, date(2026, 12, 4))
        self.assertIsNone(event["applyEnd"])
        self.assertNotIn("deadlineVerified", event)

    def test_stream_time_is_kept(self):
        url = "https://sukisuki-shop.com/goods/6500000004999"
        html = """<html><h1>2026年8月24日 CANDY TUNE オンライン特典会</h1>
        <p>配信予定日：2026年8月24日 18:00</p>
        <p>抽選申込期間：2026年8月19日 21:00～2026年8月20日 23:59</p></html>"""
        event = s.parse_goods(FakeSession({url: html}), url, date(2026, 8, 19))
        self.assertEqual("18:00", event["startTime"])

    def test_two_explicit_stream_days_share_one_application_and_keep_id(self):
        url = "https://sukisuki-shop.com/goods/6500000005940"
        html = """<html>
        <h1>【抽選販売】2026年12月17日/18日 FRUITS ZIPPER クリスマス オンライン特典会</h1>
        <p>抽選申込期間</p><p>2026年12月5日 16:00〜2026年12月6日 23:59</p>
        <p>入金期限</p><p>当落発表〜2026年12月9日 23:59</p>
        <p>配信予定日</p><p>2026年12月17日 12:00
2026年12月18日 12:00</p>
        <p>対象商品</p><p>2026年12月21日 18:00</p></html>"""
        session = FakeSession({url: html})
        event = s.parse_goods(session, url, date(2026, 12, 5))
        self.assertEqual("8edf3194f81148de", event["id"])
        self.assertEqual("FRUITS ZIPPER クリスマス オンライン特典会", event["title"])
        self.assertEqual("2026-12-17", event["eventDate"])
        self.assertEqual("2026-12-18", event["eventEndDate"])
        self.assertEqual(2, event["eventCount"])
        self.assertEqual([
            {"date": "2026-12-17", "startTime": "12:00"},
            {"date": "2026-12-18", "startTime": "12:00"},
        ], event["schedule"])
        self.assertEqual("2026-12-05T16:00", event["applyStart"])
        self.assertEqual("2026-12-06T23:59", event["applyEnd"])
        self.assertEqual(event, s.parse_goods(session, url, date(2026, 12, 18)))
        self.assertIsNone(s.parse_goods(session, url, date(2026, 12, 19)))

    def test_stream_date_parser_does_not_borrow_another_fields_date(self):
        text = "配信予定日：2026年12月17日 12:00\n入金期限\n2026年12月18日 12:00"
        self.assertEqual([], s.explicit_stream_schedule(text, "2026-12-17"))

    def test_online_release_event_is_parsed(self):
        url = "https://sukisuki-shop.com/goods/6500000005001"
        html = """<html><h1>〖抽選販売〗2026年9月8日 CANDY TUNE オンラインリリイベ</h1>
        <p>CANDY TUNEのオンラインリリイベを開催します。</p>
        <p>配信予定日：2026年9月8日 17:00</p>
        <p>抽選申込期間：2026年9月2日 21:00～2026年9月4日 23:59</p></html>"""
        event = s.parse_goods(FakeSession({url: html}), url, date(2026, 9, 2))
        self.assertIsNotNone(event)
        self.assertEqual("CANDY TUNE", event["group"])
        self.assertEqual("2026-09-08", event["eventDate"])
        self.assertEqual("17:00", event["startTime"])
        self.assertEqual("オンラインリリースイベント・抽選販売", event["ticketType"])

    def test_discovery_reads_api_even_when_normal_list_has_results(self):
        pages = {
            "https://api.sukisuki-shop.com/goods": (
                '<a href="/goods/6500000004999">新商品A</a>'
            ),
            "https://sukisuki-shop.com/goods": (
                '<a href="/goods/6500000004000">新商品B</a>'
            ),
            "https://sukisuki-shop.com/": "",
        }
        session = FakeSession(pages)
        urls, failures = s.discover(session)
        self.assertEqual(failures, [])
        self.assertIn("https://sukisuki-shop.com/goods/6500000004999", urls)
        self.assertIn("https://sukisuki-shop.com/goods/6500000004000", urls)
        self.assertEqual(session.calls, list(s.LIST_URLS))
        self.assertGreater(s.goods_rank(urls[0]), s.goods_rank(urls[1]))

    def test_discovery_requires_no_group_or_online_hint_on_list_card(self):
        pages = {
            "https://api.sukisuki-shop.com/goods": (
                '<a href="/goods/6500000005002"><img alt="商品画像"></a>'
            ),
            "https://sukisuki-shop.com/goods": "",
            "https://sukisuki-shop.com/": "",
        }
        session = FakeSession(pages)
        urls, failures = s.discover(session)
        self.assertEqual([], failures)
        self.assertEqual(
            ["https://sukisuki-shop.com/goods/6500000005002"],
            urls,
        )

    def test_announced_goods_are_exact_deduplicated_and_expire(self):
        announced = "https://sukisuki-shop.com/goods/6500000005935"
        christmas = "https://sukisuki-shop.com/goods/6500000005944"
        fruits_christmas = "https://sukisuki-shop.com/goods/6500000005940"
        cutie_christmas = "https://sukisuki-shop.com/goods/6500000005951"
        furusawa_birthday = "https://sukisuki-shop.com/goods/6500000005987"
        arai_second = "https://sukisuki-shop.com/goods/6500000006011"
        sano_birthday = "https://sukisuki-shop.com/goods/6500000006322"
        okuda_birthday = "https://sukisuki-shop.com/goods/6500000006745"
        listed = "https://sukisuki-shop.com/goods/6500000005934"
        self.assertEqual([announced, christmas, fruits_christmas, cutie_christmas, furusawa_birthday, arai_second, sano_birthday, okuda_birthday, listed],
                         s.announced_goods_urls([listed], date(2026, 12, 5)))
        self.assertEqual([announced, christmas, fruits_christmas, cutie_christmas, furusawa_birthday, arai_second, sano_birthday, okuda_birthday, listed],
                         s.announced_goods_urls([christmas, announced, listed], date(2026, 12, 10)))
        self.assertEqual([christmas, fruits_christmas, cutie_christmas, furusawa_birthday, arai_second, sano_birthday, okuda_birthday, listed],
                         s.announced_goods_urls([listed], date(2026, 12, 15)))
        self.assertEqual([fruits_christmas, arai_second, sano_birthday, okuda_birthday, listed], s.announced_goods_urls([listed], date(2026, 12, 18)))
        self.assertEqual([sano_birthday, okuda_birthday, listed], s.announced_goods_urls([listed], date(2026, 12, 19)))
        self.assertEqual([okuda_birthday, listed], s.announced_goods_urls([listed], date(2026, 12, 23)))
        self.assertEqual([listed], s.announced_goods_urls([listed], date(2027, 1, 12)))

    def test_okuda_birthday_uses_announced_detail_during_index_lag(self):
        url = "https://sukisuki-shop.com/goods/6500000006745"
        day = date(2027, 1, 2)
        self.assertEqual([url], s.announced_goods_urls([], day))
        self.assertEqual([url], s.announced_goods_urls([url], day))
        self.assertIn(url, s.announced_goods_urls([], date(2027, 1, 11)))
        self.assertNotIn(url, s.announced_goods_urls([], date(2027, 1, 12)))
        self.assertIsNone(s.parse_goods(FakeSession({}), url, day))
        html = """<h1>【抽選販売】2027年1月11日 奥田彩友 生誕 オンライン特典会</h1>
        <p>SWEET STEADY 有料FC会員限定</p>
        <p>抽選申込期間 2027年1月2日 17:00〜2027年1月3日 23:59</p>
        <p>当落発表日 2027年1月4日中</p><p>入金期限 当落発表〜2027年1月5日 23:59</p>
        <p>配信予定日 2027年1月11日 15:00</p>"""
        row = s.parse_goods(FakeSession({url: html}), url, day)
        self.assertEqual((row["group"], row["eventDate"], row["startTime"]),
                         ("SWEET STEADY", "2027-01-11", "15:00"))
        self.assertEqual([row[k] for k in ("applyStart", "applyEnd", "resultDate", "paymentEnd")],
                         ["2027-01-02T17:00", "2027-01-03T23:59", "2027-01-04", "2027-01-05T23:59"])

    def test_unindexed_sano_birthday_uses_exact_product_and_labeled_times(self):
        url = "https://sukisuki-shop.com/goods/6500000006322"
        today = date(2026, 12, 15)
        self.assertEqual(1, s.announced_goods_urls([url], today).count(url))
        self.assertNotIn(url, s.announced_goods_urls([], date(2026, 12, 23)))
        html = """<h1>【抽選販売】2026年12月22日 佐野愛花 生誕 オンライン特典会</h1>
        <p>CUTIE STREET</p><p>抽選申込期間 2026年12月15日 16:00〜2026年12月16日 23:59</p>
        <p>当落発表日 2026年12月17日 中</p><p>入金期限 当落発表〜2026年12月19日 23:59</p>
        <p>配信予定日 2026年12月22日 15:30</p>"""
        row = s.parse_goods(FakeSession({url: html}), url, today)
        self.assertEqual((row["group"], row["eventDate"], row["startTime"]), ("CUTIE STREET", "2026-12-22", "15:30"))
        self.assertEqual([row[k] for k in ("applyStart", "applyEnd", "resultDate", "paymentEnd")],
                         ["2026-12-15T16:00", "2026-12-16T23:59", "2026-12-17", "2026-12-19T23:59"])

    def test_unindexed_arai_second_round_keeps_separate_result_and_payment(self):
        url = "https://sukisuki-shop.com/goods/6500000006011"
        today = date(2026, 12, 15)
        self.assertEqual(1, s.announced_goods_urls([url], today).count(url))
        self.assertNotIn(url, s.announced_goods_urls([], date(2026, 12, 19)))
        html = """<h1>【二次抽選販売】2026年12月18日 新井心菜 生誕 オンライン特典会</h1>
        <p>MORE STAR</p><p>抽選申込期間 2026年12月15日 15:00〜2026年12月16日 23:59</p>
        <p>当落発表日 2026年12月17日 中</p><p>入金期限 当落発表〜2026年12月18日 18:00</p>
        <p>配信予定日 2026年12月18日 18:00</p>"""
        row = s.parse_goods(FakeSession({url: html}), url, today)
        self.assertEqual((row["group"], row["eventDate"], row["startTime"]), ("MORE STAR", "2026-12-18", "18:00"))
        self.assertIn("2次抽選販売", row["ticketType"])
        self.assertEqual([row[k] for k in ("applyStart", "applyEnd", "resultDate", "paymentEnd")],
                         ["2026-12-15T15:00", "2026-12-16T23:59", "2026-12-17", "2026-12-18T18:00"])

    def test_unindexed_furusawa_birthday_has_distinct_application_and_payment_dates(self):
        url = "https://sukisuki-shop.com/goods/6500000005987"
        day = date(2026, 12, 8)
        self.assertIn(url, s.announced_goods_urls([], day))
        self.assertNotIn(url, s.announced_goods_urls([], date(2026, 12, 16)))
        html = """<h1>〖抽選販売〗2026年12月15日 古澤里紗 生誕 オンライン特典会</h1>
        <p>CUTIE STREET</p>
        <p>抽選申込期間 2026年12月8日 16:00〜2026年12月9日 23:59</p>
        <p>当落発表日 2026年12月10日 中</p>
        <p>入金期限 当落発表〜 2026年12月12日 23:59</p>
        <p>配信予定日 2026年12月15日 15:00</p>"""
        event = s.parse_goods(FakeSession({url: html}), url, day)
        self.assertEqual("CUTIE STREET", event["group"])
        self.assertEqual("2026-12-15", event["eventDate"])
        self.assertEqual("15:00", event["startTime"])
        self.assertEqual("2026-12-08T16:00", event["applyStart"])
        self.assertEqual("2026-12-09T23:59", event["applyEnd"])
        self.assertEqual("2026-12-12T23:59", event["paymentEnd"])

    def test_cutiestreet_christmas_keeps_verified_sale_during_stream_time_conflict(self):
        url = "https://sukisuki-shop.com/goods/6500000005951"
        html = """<h1>【抽選販売】2026年12月17日 CUTIE STREET クリスマス オンライン特典会</h1>
        <p>配信予定日 2026年12月17日 11:30</p>
        <p>抽選申込期間 2026年12月6日 19:00〜2026年12月7日 23:59</p>"""
        parsed = s.parse_goods(FakeSession({url: html}), url, date(2026, 12, 6))
        self.assertIsNone(parsed["startTime"])
        self.assertIn("配信時刻は公式案内を確認", parsed["title"])
        self.assertEqual("2026-12-07T23:59", parsed["applyEnd"])
        fixed = s.parse_goods(FakeSession({url: html.replace("11:30", "12:30")}), url, date(2026, 12, 6))
        self.assertEqual("12:30", fixed["startTime"])
        self.assertEqual(parsed["id"], fixed["id"])

    def test_explicit_second_round_lottery_is_not_first_round(self):
        self.assertEqual("オンライン特典会・2次抽選販売",
                         s.sale_type("【二次抽選販売】白石まゆみ 生誕 オンライン特典会", "抽選販売"))

    def test_detail_page_does_the_actual_online_event_classification(self):
        url = "https://sukisuki-shop.com/goods/6500000005002"
        html = """<html><h1>2026年9月8日 CANDY TUNE オンライン特典会</h1>
        <p>SOUI Knit衣装でオンライン特典会を開催します。</p>
        <p>配信予定日：2026年9月8日 17:00</p>
        <p>販売期間：2026年9月2日 20:00～2026年9月7日 23:59</p></html>"""
        event = s.parse_goods(FakeSession({url: html}), url, date(2026, 9, 2))
        self.assertIsNotNone(event)
        self.assertEqual("CANDY TUNE", event["group"])
        self.assertEqual("2026-09-08", event["eventDate"])
        self.assertEqual("17:00", event["startTime"])
        self.assertEqual("オンライン特典会", event["ticketType"])

    def test_physical_large_benefit_is_not_misclassified_by_shop_navigation(self):
        url = "https://sukisuki-shop.com/goods/6500000005616"
        html = """<html><h1>CUTIE STREET 大特典会＠インテックス大阪【事前抽選会】</h1>
        <nav>オンライン特典会</nav>
        <p>配信予定日：配信はございません。</p>
        <p>対象イベント：2026年12月6日(日)＠インテックス大阪 3号館</p>
        <p>2026年12月2日(水)発売 CUTIE STREET 1stアルバム『CUTIE LAND』</p>
        </html>"""

        event = s.parse_goods(FakeSession({url: html}), url, date(2026, 11, 16))

        self.assertIsNone(event)

    def test_api_goods_detail_url_is_normalized_to_shop_host(self):
        self.assertEqual(
            s.canonical_goods_url("https://api.sukisuki-shop.com/goods/6500000004999?sku=1"),
            "https://sukisuki-shop.com/goods/6500000004999",
        )

    def test_stale_derived_sukisuki_row_is_still_recognized(self):
        event = {
            "sourceType": "derived",
            "primarySource": "sukisuki",
            "url": "https://sukisuki-shop.com/goods/6500000003995",
        }
        self.assertTrue(s.is_sukisuki_event(event))

    def test_sukisuki_url_is_enough_to_identify_source(self):
        event = {
            "sourceType": "derived",
            "url": "https://sukisuki-shop.com/goods/6500000003995",
        }
        self.assertTrue(s.is_sukisuki_event(event))

    def test_yearless_near_event_uses_upcoming_year(self):
        match = s.DATE_RE.search("9月10日オンライン特典会")
        self.assertEqual(
            s.resolve_yearless_date(match, date(2026, 8, 23)),
            "2026-09-10",
        )

    def test_yearless_far_future_event_is_rejected(self):
        match = s.DATE_RE.search("12月21日FRUITS ZIPPERオンライン特典会")
        self.assertIsNone(
            s.resolve_yearless_date(match, date(2026, 8, 23))
        )

    def test_yearless_january_can_roll_to_next_year_when_near(self):
        match = s.DATE_RE.search("1月10日オンライン特典会")
        self.assertEqual(
            s.resolve_yearless_date(match, date(2026, 12, 20)),
            "2027-01-10",
        )

    def test_old_ticket_year_hint_keeps_old_christmas_event_old(self):
        text = "当落発表日：2025年12月18日 入金期限：12月19日"
        hint = s.explicit_year_hint(text)
        self.assertEqual(hint, 2025)
        match = s.DATE_RE.search("12月21日FRUITS ZIPPERオンライン特典会")
        self.assertEqual(
            s.resolve_event_date(match, date(2026, 8, 23), hint),
            "2025-12-21",
        )

    def test_year_end_ticket_hint_can_roll_event_into_next_january(self):
        text = "抽選申込期間：2026年12月20日～12月25日"
        hint = s.explicit_year_hint(text)
        self.assertEqual(hint, 2026)
        match = s.DATE_RE.search("1月10日オンライン特典会")
        self.assertEqual(
            s.resolve_event_date(match, date(2026, 12, 20), hint),
            "2027-01-10",
        )


if __name__ == "__main__":
    unittest.main()
