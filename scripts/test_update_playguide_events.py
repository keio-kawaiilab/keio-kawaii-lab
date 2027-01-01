import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

import update_playguide_events as playguides


class PlayguideEventTests(unittest.TestCase):
    def test_sold_out_offer_is_observed_instead_of_leaving_old_open_row(self):
        class Session:
            def get(self, *_args, **_kwargs):
                html = '<div class="block-ticket"><span class="block-ticket__title">一般発売</span><span class="ticket-status">予定枚数終了</span>受付期間:2099/8/21(金)12:00～2099/8/31(月)23:59</div>'
                return SimpleNamespace(text=html, raise_for_status=lambda: None)
        with patch.object(playguides, "eplus_performance_links", return_value=[{"day": "2099-09-01", "url": "https://eplus.jp/sf/detail/test"}]):
            rows = playguides.collect_eplus(Session(), "CANDY TUNE", date(2099, 8, 25))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["applicationStatus"], "sold_out")

    def test_jsonld_discovers_hidden_eplus_performance(self):
        html = '''<script type="application/ld+json">{
          "@type":"Event",
          "url":"https://eplus.jp/sf/detail/3923750001-P0030013P021001",
          "startDate":"2026-12-01T18:30",
          "location":{"@type":"Place","name":"大分・iichikoグランシアタ"}
        }</script>'''
        rows = playguides.jsonld_performances(html)
        self.assertEqual("2026-12-01", rows[0]["day"])
        self.assertEqual("18:30", rows[0]["startTime"])
        self.assertIn("iichiko", rows[0]["venue"])

    def test_central_root_recovers_from_one_503_without_adding_april_four(self):
        # On Jan 1 the independent archive received 503 on the shared CENTRAL
        # root. Only Apr 3 is listed for SWEET STEADY, not its Apr 4 sibling.
        root = "https://eplus.jp/sf/detail/4265910005"
        detail = root + "-P0030010P021001"
        artist = f'<a class="ticket-item--kouen" href="{detail}">2027/4/3(土)</a>'
        other = root + "-P0030010P021002"
        sibling = ('<script type="application/ld+json">[{"@type":"Event","url":"'
                   + other + '","startDate":"2027-04-04T12:30"}]</script>')
        responses = [self._http_error(503), SimpleNamespace(text=sibling, raise_for_status=lambda: None)]
        calls = []

        def get(url, timeout):
            calls.append((url, timeout))
            return responses.pop(0)

        with patch.object(playguides.time, "sleep") as pause:
            rows = playguides.eplus_performance_links(SimpleNamespace(get=get), artist)
        self.assertEqual([(root, 20), (root, 20)], calls)
        pause.assert_called_once()
        self.assertEqual([("2027-04-03", detail)], [(r["day"], r["url"]) for r in rows])

    @staticmethod
    def _http_error(status, headers=None):
        response = playguides.requests.Response()
        response.status_code = status
        response.headers.update(headers or {})
        return response

    def test_eplus_root_keeps_failures_visible_and_respects_backoff(self):
        artist = '<a class="ticket-item--kouen" href="/sf/detail/4265910005-P0030010P021001">2027/4/3(土)</a>'
        for status, headers, calls in [(503, {}, 2), (503, {"Retry-After": "120"}, 1),
                                       (429, {}, 1), (403, {}, 1), (404, {}, 1)]:
            with self.subTest(status=status, headers=headers), patch.object(playguides.time, "sleep") as pause:
                session = playguides.requests.Session()
                with patch.object(session, "get", return_value=self._http_error(status, headers)) as get:
                    with self.assertRaises(playguides.requests.HTTPError):
                        playguides.eplus_performance_links(session, artist)
                    self.assertEqual(calls, get.call_count)
                    self.assertEqual(calls - 1, pause.call_count)

    def test_eplus_root_does_not_add_a_sibling_day_missing_from_artist_page(self):
        artist_html = '''
        <a class="ticket-item--kouen" href="/sf/detail/4639060001-P0030001P021001">
          <span>2027/1/19(火)</span><span class="ticket-item__venue">日本武道館</span>
        </a>'''
        root_html = '''
        <script type="application/ld+json">[{"@type":"Event","url":"https://eplus.jp/sf/detail/4639060001-P0030001P021001","startDate":"2027-01-19T18:00"},{"@type":"Event","url":"https://eplus.jp/sf/detail/4639060001-P0030001P021002","startDate":"2027-01-20T18:00"}]</script>'''

        class Session:
            def get(self, *_args, **_kwargs):
                return SimpleNamespace(text=root_html, raise_for_status=lambda: None)

        rows = playguides.eplus_performance_links(Session(), artist_html)
        self.assertEqual(["2027-01-19"], sorted({row["day"] for row in rows}))
        self.assertTrue(all("P021002" not in row["url"] for row in rows))

    def test_iso_window_accepts_japanese_weekday(self):
        start, end = playguides.iso_window(
            "受付期間:2026/8/21(金)12:00～2026/8/31(月)23:59"
        )
        self.assertEqual(start, "2026-08-21T12:00")
        self.assertEqual(end, "2026-08-31T23:59")

    def test_event_record_keeps_provider_and_performance_time(self):
        event = playguides.event_record(
            provider="eplus",
            group="CANDY TUNE",
            title="CANDY TUNE",
            ticket_type="2次プレオーダー受付",
            apply_start="2026-08-21T12:00",
            apply_end="2026-08-31T23:59",
            event_date="2026-10-08",
            venue="仙台サンプラザホール",
            url="https://eplus.jp/sf/detail/example",
            open_time="17:30",
            start_time="18:30",
        )
        self.assertEqual(event["ticketProvider"], "eplus")
        self.assertEqual(event["openTime"], "17:30")
        self.assertEqual(event["startTime"], "18:30")
        self.assertTrue(event["applicationWindowVerified"])

    def test_lawson_uses_canonical_artist_page_and_direct_order_window(self):
        calls = []

        class Session:
            def get(self, url, **kwargs):
                calls.append((url, kwargs))
                if "/artist/" in url:
                    html = """
                    <h3>CANDY TUNE</h3>
                    <a href="/order/?gLcode=12345">
                      10.08 木曜日 宮城県 仙台サンプラザホール 一般発売 先着 発売中
                    </a>
                    """
                else:
                    html = "受付期間 2099/9/1(火) 10:00 ～ 2099/10/8(木) 23:59まで Lコード 12345"
                return SimpleNamespace(text=html, raise_for_status=lambda: None)

        rows = playguides.collect_lawson(Session(), "CANDY TUNE", date(2099, 9, 2))

        self.assertEqual(1, len(rows))
        self.assertEqual("lawson", rows[0]["ticketProvider"])
        self.assertEqual("一般発売", rows[0]["ticketType"])
        self.assertEqual("2099-10-08", rows[0]["eventDate"])
        self.assertEqual("仙台サンプラザホール", rows[0]["venue"])
        self.assertEqual("2099-09-01T10:00", rows[0]["applyStart"])
        self.assertEqual("2099-10-08T23:59", rows[0]["applyEnd"])
        self.assertEqual("open", rows[0]["applicationStatus"])
        self.assertEqual(
            playguides.LAWSON_ARTIST_URLS["CANDY TUNE"].replace(
                playguides.LAWSON_CANONICAL_ORIGIN,
                playguides.LAWSON_FETCH_ORIGIN,
                1,
            ),
            calls[0][0],
        )
        self.assertIn("/order/?gLcode=12345", calls[1][0])
        self.assertEqual(playguides.LAWSON_TIMEOUT, calls[0][1]["timeout"])
        self.assertIn("Mozilla/5.0", calls[0][1]["headers"]["User-Agent"])

    def test_uniharu_lawson_results_belong_to_their_own_lottery(self):
        # l-tike.com/order/ L50967 (CUTIE STREET, Feb 27) and L50968
        # (CANDY TUNE, Feb 28): schedule 2 and 3 are separate drawings.
        for group, code, day in (("CUTIE STREET", "50967", "27"), ("CANDY TUNE", "50968", "28")):
            weekday = "土曜日" if day == "27" else "日曜日"
            orders = {
                "2": "抽選 プレリク先行 プレリク１次抽選 受付期間 2027/1/20(水) 18:00 ～ 2027/1/26(火) 23:59まで "
                     "<small>抽選結果発表日時：2027/1/29(金) 15:00頃</small>",
                "3": "抽選 プレリク先行 プレリク２次抽選 受付期間 2027/1/27(水) 18:00 ～ 2027/2/2(火) 23:59まで "
                     "<small>抽選結果発表日時：2027/2/5(金) 15:00頃</small>",
                "1": "先着 一般販売 受付期間 2027/2/6(土) 12:00 ～ 2027/2/16(火) 23:59まで",
            }
            links = {n: f"/order/?gLcode={code}&gEntryMthd={method}&gScheduleNo={n}"
                     for n, method in (("2", "03"), ("3", "03"), ("1", "02"))}

            class Session:
                def get(self, url, **kwargs):
                    if "/artist/" in url:
                        html = f"<h3>ユニ春！ライブ 2027 {group}</h3>" + "".join(
                            f'<a href="{link}">02.{day} {weekday} 大阪府 ユニバーサル・スタジオ・ジャパン '
                            + ("一般発売 先着" if n == "1" else "プレリク 抽選") + "</a>"
                            for n, link in links.items())
                    else:
                        html = orders[url[-1]]
                    return SimpleNamespace(text=html, raise_for_status=lambda: None)

            rows = playguides.collect_lawson(Session(), group, date(2027, 1, 1))
            self.assertEqual(3, len(rows))
            for row in rows:
                n = row["url"][-1]
                self.assertEqual(f"2027-02-{day}", row["eventDate"])
                self.assertIsNone(row["paymentEnd"])
                if n == "1":
                    self.assertIsNone(row["resultDate"])
                    continue
                self.assertEqual({"2": "2027-01-29T15:00", "3": "2027-02-05T15:00"}[n], row["resultDate"])
                self.assertEqual({"2": "2027-01-26T23:59", "3": "2027-02-02T23:59"}[n], row["applyEnd"])
                self.assertEqual(row["url"], row["resultDateSource"])
                self.assertEqual("15:00頃", row["resultDeliveryNotice"])

    def test_lawson_result_requires_one_labeled_date_after_close_and_by_show_day(self):
        period = "2027/1/20(水) 18:00 ～ 2027/1/26(火) 23:59まで "
        result = "抽選結果発表日時：2027/1/29(金) 15:00頃"
        for bad in ("入金期限：2027/1/29(金) 15:00", result + " " + result,
                    result + " " + period, result.replace("1/29", "1/25"),
                    result.replace("1/29", "3/1"), result.replace("1/29", "2/30"),
                    result.replace("15:00", "25:00"), result.replace("15:00", "未定")):
            with self.subTest(value=bad):
                self.assertIsNone(playguides._lawson_result_at(
                    playguides.norm(period + bad), "2027-01-26T23:59", "2027-02-27"))

    def test_lawson_artist_date_rolls_into_next_year_after_december_deadline(self):
        self.assertEqual(
            "2100-01-10",
            playguides._lawson_artist_event_date(
                "01.10 日曜日 東京都 Test Hall 一般発売 先着 発売中",
                "2099-12-20T23:59",
            ),
        )

    def test_lawson_skips_museum_admission_inventory_bands(self):
        calls = []

        class Session:
            def get(self, url, **kwargs):
                calls.append(url)
                html = """
                <h3>~KAWAII LAB.衣装展~ KAWAII CLOSET 2026</h3>
                <a href="/order/?gLcode=38281">
                  01.02 土曜日～01.10 日曜日 東京都 ｈｍｖ　ｍｕｓｅｕｍ　渋谷 ★当日券：１２／３０～１／１０　入場分
                </a>
                <a href="/order/?gLcode=48281">
                  01.02 土曜日 ～ 01.10 日曜日 愛知県 hmv museum 栄 ★当日券:12/30~1/10 入場分
                </a>
                <a href="/order/?gLcode=38282">
                  12.19 ~ 12.29 火曜日 東京都 hmv museum 渋谷 ★一般発売:12/19~29 入場分
                </a>
                <a href="/order/?gLcode=38280">
                  12.28 ・ 12.29 火曜日 東京都 hmv museum 渋谷 ★当日券:12/19~29 入場分
                </a>
                """
                return SimpleNamespace(text=html, raise_for_status=lambda: None)

        rows = playguides.collect_lawson(Session(), "FRUITS ZIPPER", date(2026, 12, 2))

        self.assertEqual([], rows)
        self.assertEqual(1, len(calls), "a rejected band must not open its order page")

    def test_lawson_weekday_does_not_hide_actual_concert_rounds(self):
        self.assertFalse(playguides._lawson_admission_band_row(
            "01.02 土曜日～01.10 日曜日 東京都 ライブホール 一般発売 先着 発売中"))
        self.assertFalse(playguides._lawson_admission_band_row(
            "01.02 土曜日 東京都 ライブホール ★一般発売:1/2 入場分"))

    def test_old_lawson_admission_band_row_is_classified_for_pruning(self):
        self.assertTrue(playguides._malformed_lawson_admission_event({
            "ticketProvider": "lawson",
            "venue": "~ 01.21 木曜日 東京都 hmv museum 渋谷 ★当日券:1/11~21 入場分",
        }))
        self.assertTrue(playguides._malformed_lawson_admission_event({
            "ticketProvider": "lawson",
            "venue": "・ 12.29 火曜日 大阪府 hmv museum なんば ★当日券:12/19~29 入場分",
        }))
        self.assertFalse(playguides._malformed_lawson_admission_event({
            "ticketProvider": "lawson",
            "venue": "ツインメッセ静岡 北館大展示場",
        }))

    def test_lawson_retries_one_read_timeout(self):
        calls = []

        class Session:
            def get(self, url, **kwargs):
                calls.append((url, kwargs))
                if len(calls) == 1:
                    raise playguides.requests.exceptions.ReadTimeout("slow edge")
                return SimpleNamespace(text="<html>ok</html>", raise_for_status=lambda: None)

        with patch.object(playguides.time, "sleep") as sleep:
            response = playguides._lawson_get(Session(), "https://l-tike.com/artist/test/")

        self.assertEqual("<html>ok</html>", response.text)
        self.assertEqual(2, len(calls))
        self.assertEqual("https://cdn.l-tike.com/artist/test/", calls[1][0])
        self.assertEqual(playguides.LAWSON_TIMEOUT, calls[1][1]["timeout"])
        sleep.assert_called_once_with(0.75)


    def test_dedupe_never_collapses_different_providers(self):
        common = dict(
            group="CANDY TUNE",
            title="CANDY TUNE",
            ticket_type="先行",
            apply_start="2026-08-20T12:00",
            apply_end="2026-08-31T23:59",
            event_date="2026-10-08",
            venue="仙台サンプラザホール",
        )
        events = [
            playguides.event_record(provider="lawson", url="https://l-tike.com/order/?gLcode=1", **common),
            playguides.event_record(provider="eplus", url="https://eplus.jp/sf/detail/1", **common),
        ]
        self.assertEqual(len(playguides.dedupe(events)), 2)


if __name__ == "__main__":
    unittest.main()
