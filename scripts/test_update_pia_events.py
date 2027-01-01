from datetime import date
import unittest

import update_pia_events as p


class PiaParserTests(unittest.TestCase):
    def test_annx_verified_lots_repair_history_and_recollection_without_merging_fc(self):
        from pathlib import Path
        from types import SimpleNamespace
        import archive_ticket_history as archive

        day = "2027-01-23"
        now = "2027-01-02T06:00:00+09:00"
        registry = archive.load_json(Path(archive.__file__).resolve().parents[1] / archive.REGISTRY_PATH)
        # https://event.1242.com/events/fzannx/ uses 24:25 / 25:00; Pia
        # prints the next calendar date and each separate draw's result.
        for lot, old, label, start, end, result in [
            ("28163", "ぴあ先行", "最速先行", "2026-09-01T00:25", "2026-09-15T01:00", "2026-09-19T18:00"),
            ("55349", "プレリザーブ", "プレミアム会員限定プレリザーブ",
             "2026-09-22T00:00", "2026-09-27T23:59", "2026-09-30T18:00"),
            ("74809", "ぴあ先行", "2次先行", "2026-10-06T00:00", "2026-10-20T01:00", "2026-10-23T18:00"),
        ]:
            with self.subTest(lot=lot):
                url = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=" + lot
                legacy = dict(id=lot, group="FRUITS ZIPPER", eventDate=day, eventTitle=p.ANNX_YOKOHAMA_TITLE,
                              ticketType=old, sourceKey="pia", ticketProvider="pia", applicationStatus="ended",
                              sourceUrl=url, applyStart=start, applyEnd=end, resultDate=None,
                              observedWindows=[{"applyStart": start, "applyEnd": end, "resultDate": None}])
                other = [dict(legacy, id="fc", ticketType="FC先行", sourceKey="group-official",
                              sourceUrl="https://fruitszipper.asobisystem.com/news/detail/88520"),
                         dict(legacy, id="day", eventDate="2027-01-24"),
                         dict(legacy, id="lot", sourceUrl=url+"0")]
                hist = archive.archive_payload({}, {"entries": [legacy, *other]}, registry, now)
                before = {r["id"]: r for r in hist["entries"]}
                self.assertEqual((label, result, url), (before[lot]["ticketType"], before[lot]["resultDate"],
                                                       before[lot]["resultDateSource"]))
                self.assertEqual(legacy["observedWindows"], before[lot]["observedWindows"])
                for r in other:
                    self.assertIsNone(before[r["id"]]["resultDate"])
                card = (f'<ul><li><p>先行 2027/1/23 抽選受付終了</p>'
                        f'<a href="{url}">詳細はこちら</a></li></ul>')
                session = SimpleNamespace(get=lambda *a, **kw: SimpleNamespace(text=card, raise_for_status=lambda: None))
                row, = p.parse_event_page(session, "FRUITS ZIPPER", p.ANNX_YOKOHAMA_PIA, "", [], date(2027, 1, 2))
                self.assertEqual((label, start, end, result, url, "ended"),
                                 (row["ticketType"], row["applyStart"], row["applyEnd"],
                                  row["resultDate"], row["resultDateSource"], row["applicationStatus"]))
                self.assertIsNone(row["paymentEnd"])
                for _ in range(2):
                    hist = archive.archive_payload({"events": [row]}, hist, registry, now)
                    self.assertEqual(4, len(hist["entries"]))
                    sale, = [r for r in hist["entries"] if r["sourceUrl"] == url and r["eventDate"] == day]
                    self.assertEqual((lot, label, result), (sale["id"], sale["ticketType"], sale["resultDate"]))
                    self.assertIn(legacy["observedWindows"][0], sale["observedWindows"])

    def test_closed_pia_lots_survive_independent_history_collection(self):
        from types import SimpleNamespace
        from pathlib import Path
        import archive_ticket_history as archive

        # The archival job calls the collector without the calendar hardener.
        # These closed lots lost verified-fields on every such refresh.
        registry = archive.load_json(Path(__file__).resolve().parents[1] / archive.REGISTRY_PATH)
        for group, page, day, lot, start, end, result in [
            ("FRUITS ZIPPER", p.ANNX_YOKOHAMA_PIA, "2027-01-23", "36115",
             "2026-11-10T00:00", "2026-11-24T01:00", "2026-11-27T18:00"),
            ("SWEET STEADY", p.SAKINA_BIRTHDAY_PIA, "2027-02-28", "49183",
             "2026-12-13T12:00", "2026-12-17T23:59", "2026-12-23T20:00"),
            ("SWEET STEADY", p.SWEET_BUDOKAN_PIA, "2027-03-04", "53546",
             "2026-12-12T18:00", "2026-12-21T23:59", "2026-12-24T20:00"),
            ("SWEET STEADY", p.SWEET_BUDOKAN_PIA, "2027-03-04", "25190",
             "2026-12-28T18:00", "2027-01-12T23:59", "2027-01-15T20:00"),
        ]:
            detail = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=" + lot
            with self.subTest(lot=lot):
                def collect(date_text, url):
                    card = (f'<ul><li><p>先行 {date_text.replace("-", "/")} 抽選受付終了</p>'
                            f'<a href="{url}">詳細はこちら</a></li></ul>')
                    response = SimpleNamespace(text=card, raise_for_status=lambda: None)
                    session = SimpleNamespace(get=lambda *_a, **_kw: response)
                    row, = p.parse_event_page(session, group, page, "", [], date(2027, 1, 16))
                    return row

                row = collect(day, detail)
                self.assertEqual((day, start, end, result, "ended"), (row["eventDate"], row["applyStart"],
                                 row["applyEnd"], row["resultDate"], row["applicationStatus"]))
                self.assertEqual((detail, detail), (row.get("applicationWindowSource"), row.get("deadlineSource")))
                live = {"events": [row]}
                now = "2027-01-16T12:04:11+09:00"
                prior = archive.archive_payload(live, {}, registry, now)
                entry, = archive.archive_payload(live, prior, registry, now)["entries"]
                self.assertTrue(entry["publishable"] and entry["flowEligible"])
                self.assertEqual(entry["verificationLevel"], "verified-fields")
                self.assertFalse(collect("2027-03-10", detail).get("applicationWindowVerified"))
                self.assertFalse(collect(day, detail + "&rlsCd=999").get("deadlineVerified"))

    def test_sakurai_solo_pia_draw_is_seeded_and_separate_from_fc(self):
        from types import SimpleNamespace
        page = "https://t.pia.jp/pia/event/event.do?eventCd=2691027"
        detail = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=13793"
        title = "櫻井優衣 2nd ソロコンサート"
        self.assertIn((page, title), p.SEEDED_EVENT_PAGES["FRUITS ZIPPER"])
        class Session:
            def get(self, url, **kwargs):
                assert url == page
                cards = "".join(
                    f'<li><p>先行 プレイガイド最速先行 2027/2/{day}(木) 東京国際フォーラム ホールＡ '
                    f'{self.status} ～2027/1/6(水) 23:59</p><a href="{detail}">詳細はこちら</a></li>'
                    for day in (4, 4, 5))
                return SimpleNamespace(text="<ul>" + cards + "</ul>", raise_for_status=lambda: None)
        session = Session()
        for state, expected in [("抽選受付中", "open"), ("抽選受付終了", "ended")]:
            session.status = state
            row, = p.parse_event_page(session, "FRUITS ZIPPER", page, "dummy", [], date(2026, 12, 31))
            self.assertEqual((title, "2027-02-04", detail, expected),
                             (row["title"], row["eventDate"], row["url"], row["applicationStatus"]))
            self.assertEqual(("2026-12-25T12:00", "2027-01-06T23:59", "2027-01-14T20:00"),
                             (row["applyStart"], row["applyEnd"], row["resultDate"]))
            self.assertIsNone(row.get("paymentEnd"))
            self.assertIsNotNone(p.verified_bundle_window(row))
            self.assertIsNone(p.verified_bundle_window(dict(row, url=detail+"0")))
            self.assertIsNone(p.verified_bundle_window(dict(row, urls=[page+"0"])))
            # The archive-only publisher consumes the parser result directly.
            self.assertTrue(row["applicationWindowVerified"] and row["deadlineVerified"])
            self.assertEqual((detail, detail), (row["applicationWindowSource"], row["deadlineSource"]))

    def test_hearts_as_one_bundle_uses_only_jan19_and_the_actual_sale_code(self):
        from types import SimpleNamespace
        page = "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2671791"
        detail = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2640190&rlsCd=005"
        self.assertIn((page, "災害支援基金コンサート"), p.SEEDED_EVENT_PAGES["FRUITS ZIPPER"])

        class Session:
            def get(self, url, **kwargs):
                assert url == page
                cards = "".join(
                    f'<li><p>先行 3次特別受付＜１／{day}公演＞ 災害支援基金コンサート '
                    f'「Hearts As One - MUSIC FOR HOPE」 2027/1/{day}({"火" if day == 19 else "水"}) 日本武道館 '
                    f'{status}</p><a href="{detail[:-3]}{code}">詳細はこちら</a></li>'
                    for day, code, status in [(19, "005", self.status), (20, "006", "販売期間中 ～2027/1/4(月) 23:59")])
                return SimpleNamespace(text="<ul>" + cards + "</ul>", raise_for_status=lambda: None)

        session = Session()
        for status, expected in [("販売期間中 ～2027/1/4(月) 23:59", "open"), ("予定枚数終了", "ended")]:
            session.status = status
            row, = p.parse_event_page(session, "FRUITS ZIPPER", page, "dummy", [], date(2026, 12, 31))
            self.assertEqual(("災害支援基金コンサート", "2027-01-19", "3次特別受付（1/19公演・先着）",
                              "2026-12-23T18:00", "2027-01-04T23:59", expected, detail),
                             tuple(row[k] for k in ("title", "eventDate", "ticketType", "applyStart",
                                                    "applyEnd", "applicationStatus", "url")))
            self.assertEqual("2026-12-23T18:00", p.verified_bundle_window(row)["applyStart"])
        for other in [detail[:-3] + "006", detail[:-3] + "001", detail.replace("2640190", "2690954")]:
            self.assertIsNone(p.verified_bundle_window(dict(row, url=other)))

    def test_candy_fourth_pia_premium_lottery_seeded_and_keeps_both_dates(self):
        from types import SimpleNamespace
        page = "https://t.pia.jp/pia/event/event.do?eventCd=2691045"
        lot = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=24656"
        title = "CANDY TUNE 4th ANNIVERSARY LIVE 2027"
        self.assertIn((page, title), p.SEEDED_EVENT_PAGES["CANDY TUNE"])
        existing = [dict(group="CANDY TUNE", title=title, eventDate=day, venue="GMOアリーナさいたま",
                         openTime=doors, startTime=start)
                    for day, doors, start in (("2027-06-26", "15:00", "17:00"), ("2027-06-27", "14:00", "16:00"))]
        class Session:
            def get(self, url, **kwargs):
                assert url == page
                return SimpleNamespace(text=f'<ul><li><p>先行 プレミアム ■CANDY TUNE（埼玉） '
                    f'2027/6/26(土) ～ 2027/6/27(日) GMOアリーナさいたま 抽選受付中 ～2027/1/24(日) 23:59</p>'
                    f'<a href="{lot}">詳細はこちら</a></li></ul>', raise_for_status=lambda: None)
        row, = p.parse_event_page(Session(), "CANDY TUNE", page, title, existing, date(2026, 12, 26))
        self.assertEqual(["2027-06-26", "2027-06-27"], row["eventDates"])
        self.assertEqual(["17:00", "16:00"], [x["startTime"] for x in row["schedule"]])
        self.assertEqual(("いち早プレリザーブ", "2026-12-26T12:00", "2027-01-24T23:59",
                          "2027-01-29T20:00", "open", lot),
                         tuple(row[k] for k in ("ticketType", "applyStart", "applyEnd", "resultDate", "applicationStatus", "url")))
        self.assertIsNone(p.verified_offer_override(p.verified_event_page_override(page), lot.replace("24656", "24657")))

    def test_agestock_seed_and_explicit_sale_deadline_ignore_shipping_dates(self):
        page = "https://t.pia.jp/pia/event/event.do?eventCd=2643878"
        title = "AGESTOCK2027 in 国立代々木競技場 第一体育館 supported by TGC CAMPUS"
        self.assertIn((page, title), p.SEEDED_EVENT_PAGES["CANDY TUNE"])
        self.assertEqual(("2026-12-25T20:00", "2027-01-31T23:59"),
                         p.detail_sale_window_from_text(
                             "販売期間中 ～2027/1/31(日) 23:59 発売開始 2026/12/25(金) 20:00～ "
                             "予定枚数終了しだい発売終了となります。年末年始サービス休止 "
                             "2026/12/16(水)～2027/1/5(火)：配送でのお引き取りはできません。"))

    def test_ticket_type(self):
        self.assertEqual(p.ticket_type("先行 プレリザーブ 抽選受付中"), "プレリザーブ")
        self.assertEqual(p.ticket_type("CUTIE STREET 3次プレリザーブ"), "3次プレリザーブ")
        self.assertEqual(p.ticket_type("一般発売／CUTIE STREET"), "一般発売")
        self.assertEqual(p.ticket_type("先行 プレミアム ぴあNICOSカード限定"), "ぴあNICOSカード限定先行")

    def test_exchange_sale_first_day_uses_explicit_opening_not_performance_date(self):
        self.assertEqual("当日引換券", p.ticket_type("当日引換券発売＜１２／８公演＞ 一般発売"))
        self.assertEqual("一般発売", p.ticket_type("一般発売 当日引換券受付で引換"))
        value = ("当日引換券発売 本日発売初日 ～2026/12/7(月) 23:59 発売開始 "
                 "2026/12/7(月) 0:00～ ※発売開始日時です。 公演 2026/12/8(火) 19:00")
        self.assertEqual(("2026-12-07T00:00", "2026-12-07T23:59"),
                         p.detail_sale_window_from_text(value))

    def test_linked_sweet_steady_bundle_ignores_streaming_navigation(self):
        title = "SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle"
        bundle = "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2671721"
        exact = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2640590&rlsCd=002"
        page = f"""
            <nav>配信サービス「PIA LIVE STREAM」</nav>
            <ul><li><p>一般発売〈12/18(金)公演〉 2026/12/18(金)
                        SGC HALL ARIAKE 販売期間中 ～2026/12/13(日) 23:59</p>
                    <a href="{exact}">詳細はこちら</a></li></ul>
        """
        sources = {bundle: page, exact: "発売開始 2026/11/21(土) 10:00～"}
        class Session:
            def get(self, url, **kwargs):
                from types import SimpleNamespace
                return SimpleNamespace(text=sources[url], raise_for_status=lambda: None)
        existing = [{"group": "SWEET STEADY", "title": title, "eventDate": "2026-12-18",
                     "venue": "東京都 SGC HALL ARIAKE", "openTime": "17:00", "startTime": "18:30"}]
        rows = p.parse_event_page(Session(), "SWEET STEADY", bundle, title, existing, date(2026, 12, 4))
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["title"], rows[0]["startTime"], rows[0]["applyEnd"]),
                         (title, "18:30", "2026-12-13T23:59"))
        self.assertEqual(rows[0]["url"], exact)

    def test_single_event_and_deadline(self):
        context = "一般発売 CUTIE STREET 2026/9/14(月) SGC HALL ARIAKE (東京都) 販売期間中 ～2026/9/13(日) 23:59 詳細へ"
        self.assertEqual(p.event_window(context), ("2026-09-14", None))
        self.assertEqual(p.sale_window(context), (None, "2026-09-13T23:59"))
        self.assertEqual(p.availability_status(context), "open")

    def test_event_range_before_sale_status(self):
        context = "プレリザーブ 2026/9/9(水) ～ 2026/9/10(木) 大阪国際会議場 抽選受付中 ～ 2026/8/23(日) 23:59"
        self.assertEqual(p.event_window(context), ("2026-09-09", "2026-09-10"))
        self.assertEqual(p.sale_window(context), (None, "2026-08-23T23:59"))
        self.assertEqual(p.availability_status(context), "open")

    def test_upcoming_general_sale_start(self):
        context = "一般発売 2026/9/14(月) SGC HALL ARIAKE 発売前 2026/8/22(土) 10:00より発売"
        self.assertEqual(p.sale_window(context), ("2026-08-22T10:00", None))
        self.assertEqual(p.availability_status(context), "upcoming")

    def test_upcoming_lottery_full_window(self):
        context = "プレリザーブ 2026/10/2(金) ～ 2026/10/4(日) 北海道 まもなく抽選受付2026/8/15(土) 11:00 ～ 2026/8/23(日) 23:59 詳細はこちら"
        self.assertEqual(p.event_window(context), ("2026-10-02", "2026-10-04"))
        self.assertEqual(p.sale_window(context), ("2026-08-15T11:00", "2026-08-23T23:59"))
        self.assertEqual(p.availability_status(context), "upcoming")

    def test_annx_bundle_and_upcoming_lottery_text(self):
        self.assertIn((p.ANNX_YOKOHAMA_PIA, p.ANNX_YOKOHAMA_TITLE),
                      p.SEEDED_EVENT_PAGES["FRUITS ZIPPER"])
        text = "最終先行 2027/1/23(土) 横浜アリーナ 近日抽選受付 2026/12/8(火) 0:00 ～ 2026/12/22(火) 1:00"
        self.assertEqual("upcoming", p.availability_status(text))
        self.assertEqual(("2026-12-08T00:00", "2026-12-22T01:00"), p.sale_window(text))
        self.assertEqual(("2027-01-23", None), p.event_window(text))
        bundle = p.verified_event_page_override(p.ANNX_YOKOHAMA_PIA)
        final = p.verified_offer_override(bundle, "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=46654")
        self.assertEqual("2026-12-25T18:00", final["resultDate"])
        self.assertEqual("18:00頃から順次", final["resultDeliveryNotice"])

    def test_lottery_result_timestamp_never_extends_pia_application(self):
        page = ("先行抽選 抽選受付中 受付期間 2026/12/21(月) 昼12:00～"
                "2027/1/5(火) 23:59 結果発表開始日時 2027/1/13(水) 18:00頃から順次")
        self.assertEqual(("2026-12-21T12:00", "2027-01-05T23:59"),
                         p.detail_sale_window_from_text(page))
        listing = "抽選受付中 ～2027/1/5(火) 23:59 結果発表開始日時 2027/1/13(水) 18:00"
        self.assertEqual((None, "2027-01-05T23:59"), p.sale_window(listing))
        no_window = "抽選受付中 結果発表開始日時 2027/1/13(水) 18:00"
        self.assertEqual((None, None), p.detail_sale_window_from_text(no_window))
        self.assertEqual((None, None), p.sale_window(no_window))
        bundle = "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2672028"
        lot = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=58655"
        verified = p.verified_bundle_window({"url": lot, "urls": [bundle]})
        self.assertEqual(("2027-01-05T23:59", "2027-01-13T18:00"),
                         (verified["applyEnd"], verified["resultDate"]))
        self.assertIsNone(p.verified_bundle_window({"url": lot.replace("58655", "58656"),
                                                    "urls": [bundle]}))

    def test_result_phase_is_not_active(self):
        context = "プレリザーブ 2026/8/29(土) ～ 2026/12/9(水) 抽選結果発表前2026/8/11(火) 20:00 詳細はこちら"
        self.assertIsNone(p.availability_status(context))

    def test_candy_tour_bundle_is_seeded(self):
        seeded = dict(p.SEEDED_EVENT_PAGES)["CANDY TUNE"] if False else p.SEEDED_EVENT_PAGES["CANDY TUNE"]
        self.assertTrue(any("b2669827" in url for url, _ in seeded))

    def test_fifth_anniversary_bundle_is_seeded(self):
        seeded = p.SEEDED_EVENT_PAGES["FRUITS ZIPPER"]
        self.assertTrue(any("b2672028" in url for url, _ in seeded))

    def test_more_star_anniversary_event_is_seeded(self):
        seeded = p.SEEDED_EVENT_PAGES["MORE STAR"]
        self.assertTrue(any("eventCd=2643345" in url for url, _ in seeded))

    def test_playguide_fastest_label_without_trailing_senkou_is_recognized(self):
        self.assertEqual(
            "プレイガイド最速先行",
            p.ticket_type("先行 プレイガイド最速 2027/1/30(土) ～ 2027/4/4(日) 抽選受付中"),
        )

    def test_fifth_anniversary_verified_bundle_override(self):
        override = p.verified_event_page_override(
            "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2672028"
        )
        self.assertEqual("KAWAII LAB. 5th ANNIVERSARY TOUR", override["title"])
        base = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd="
        earliest = p.verified_offer_override(override, base + "38202")
        current = p.verified_offer_override(override, base + "44981")
        self.assertEqual(("プレイガイド最速先行", "2026-11-29T23:59"),
                         (earliest["ticketType"], earliest["applyEnd"]))
        self.assertEqual(("プレリザーブ", "2026-12-17T23:59", "2026-12-24T18:00"),
                         (current["ticketType"], current["applyEnd"], current["resultDate"]))
        self.assertIsNone(p.verified_offer_override(override, base + "36564"))

    def test_more_star_anniversary_verified_event_override(self):
        override = p.verified_event_page_override(
            "https://t.pia.jp/pia/event/event.do?eventCd=2643345"
        )
        self.assertEqual("MORE STAR 1st ANNIVERSARY LIVE", override["title"])
        title = override["title"]
        self.assertEqual("MORE STAR 1st ANNIVERSARY LIVE", title)
        self.assertIsNone(p.verified_offer_override(override, "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=55555"))
        override = p.verified_offer_override(override, "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=46878")
        self.assertEqual("プレイガイド最速先行", override["ticketType"])
        self.assertEqual("2026-11-28T18:00", override["applyStart"])
        self.assertEqual("2026-12-01T23:59", override["applyEnd"])
        self.assertEqual("2026-12-03T18:00", override["resultDate"])

    def test_otoi_lotteries_are_seeded_and_reconciled_without_touching_upgrade(self):
        from apply_known_schedule_corrections import _reconcile_december_solo_lotteries
        self.assertIn((p.OTOI_BIRTHDAY_PIA, p.OTOI_BIRTHDAY_TITLE),
                      p.SEEDED_EVENT_PAGES["SWEET STEADY"])
        anchor = "https://sweetsteady.asobisystem.com/live_information/detail/47117"
        patch = p.verified_event_page_override(p.OTOI_BIRTHDAY_PIA)
        second = patch["detailOffers"]["46076"]
        self.assertEqual(("2026-12-06T12:00", "2026-12-14T23:59", "2026-12-18T20:00"),
                         tuple(second[k] for k in ("applyStart", "applyEnd", "resultDate")))
        upgrade = dict(id="upgrade", group="SWEET STEADY", eventDate="2027-01-18",
                       url="https://sweetsteady.asobisystem.com/news/detail/98308",
                       urls=[anchor], applyStart="2026-12-03T18:00", ticketType="アップグレード抽選")
        rows, changes = _reconcile_december_solo_lotteries([upgrade])
        self.assertEqual(1, changes)
        self.assertEqual((rows, 0), _reconcile_december_solo_lotteries(rows))
        self.assertEqual(["アップグレード抽選", "プレリザーブ", "プレリザーブ2次"],
                         [r["ticketType"] for r in rows])
        self.assertEqual(upgrade["url"], rows[0]["url"])
        self.assertEqual(second["applyEnd"], rows[2]["applyEnd"])
        self.assertNotIn("applicationStatus", rows[2])

    def test_okuda_pia_seed_and_distinct_rounds(self):
        self.assertIn((p.OKUDA_BIRTHDAY_PIA, p.OKUDA_BIRTHDAY_TITLE),
                      p.SEEDED_EVENT_PAGES["SWEET STEADY"])
        override = p.verified_event_page_override(p.OKUDA_BIRTHDAY_PIA)
        self.assertEqual("2026-11-30T23:59", override["detailOffers"]["42817"]["applyEnd"])
        current = override["detailOffers"]["46031"]
        self.assertEqual(("プレリザーブ2次", "2026-12-05T12:00", "2026-12-09T23:59", "2026-12-12T20:00"),
                         tuple(current[k] for k in ("ticketType", "applyStart", "applyEnd", "resultDate")))

    def test_okuda_pia_reconciliation_keeps_fc_and_upgrade_distinct(self):
        from apply_known_schedule_corrections import _reconcile_december_solo_lotteries
        anchor = "https://sweetsteady.asobisystem.com/live_information/detail/47116"
        base = dict(group="SWEET STEADY", eventDate="2027-01-07", venue="SGCホール有明",
                    title="「SWEET STEADY 奥田彩友 BIRTHDAY LIVE 2027」 アップグレード抽選受付のお知らせ")
        upgrade = dict(base, id="upgrade", url="https://sweetsteady.asobisystem.com/news/detail/98310",
                       urls=[anchor], applyStart="2026-12-03T18:00", ticketType="アップグレード抽選")
        fc = dict(base, id="fc", url="https://sweetsteady.asobisystem.com/news/detail/94087",
                  urls=[anchor], applyStart="2026-10-27T20:00", ticketType="FC先行")
        duplicate = dict(base, id="bad-window", url="https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=46031",
                         applyEnd="2026-12-12T20:00")
        unrelated = dict(base, id="other", eventDate="2027-01-08", url=anchor)
        rows, changes = _reconcile_december_solo_lotteries([upgrade, fc, duplicate, unrelated])
        self.assertEqual(1, changes)
        self.assertEqual((rows, 0), _reconcile_december_solo_lotteries(rows))
        self.assertIn(unrelated, rows)
        self.assertEqual(["アップグレード抽選", "FC先行", "プレリザーブ", "プレリザーブ2次", "一般発売"],
                         [r["ticketType"] for r in rows if r != unrelated])
        self.assertTrue(all(r["title"] == p.OKUDA_BIRTHDAY_TITLE for r in rows if r != unrelated))
        self.assertNotIn("applicationStatus", next(r for r in rows if r.get("id") == "okuda-birthday-pia2"))
        general, = [r for r in rows if r.get("ticketType") == "一般発売"]
        self.assertEqual("2026-12-19T10:00", general["applyStart"])
        self.assertEqual("2026-12-24T23:59", general["applyEnd"])
        self.assertTrue(general["applicationStartVerified"])

    def test_december_lotteries_preserve_independent_membership_rounds(self):
        from apply_known_schedule_corrections import _reconcile_december_solo_lotteries
        origin = "https://fruitszipper.asobisystem.com/news/detail/93430"
        wrong = dict(id="old", group="FRUITS ZIPPER", eventDate="2026-12-17", url=origin,
                     applyStart="2026-11-11T12:00", applyEnd="2026-11-15T23:59",
                     urls=[origin, "https://fruitszipper.asobisystem.com/live_information/detail/46190"])
        other = dict(wrong, id="another", eventDate="2026-12-18")
        more = dict(id="show", group="MORE STAR", eventDate="2026-12-14",
                    url="https://morestar.asobisystem.com/live_information/detail/47281")
        rows, changes = _reconcile_december_solo_lotteries([wrong, other, more])
        self.assertEqual(changes, 2)
        self.assertEqual(rows, _reconcile_december_solo_lotteries(rows)[0])
        self.assertIn(other, rows)
        noel = [row for row in rows if row.get("eventDate") == "2026-12-17"]
        self.assertEqual(len(noel), 5)
        self.assertEqual(next(row["url"] for row in noel if row["applyStart"] == "2026-10-26T12:00"), origin)
        pia, = [row for row in noel if row["ticketProvider"] == "pia"]
        self.assertEqual(("2026-11-29T23:59", "2026-12-04T20:00"),
                         (pia["applyEnd"], pia["resultDate"]))
        self.assertEqual(len([row for row in rows if row.get("group") == "MORE STAR" and row.get("applyStart")]), 3)

    def test_detail_window_with_deadline_before_sale_start(self):
        text = "販売期間中 ～2026/11/9(月) 23:59 発売開始 2026/10/3(土) 10:00～"
        self.assertEqual(
            p.detail_sale_window_from_text(text),
            ("2026-10-03T10:00", "2026-11-09T23:59"),
        )

    def test_detail_window_with_hiroshima_deadline(self):
        text = "販売期間中 ～2026/11/11(水) 23:59 発売開始 2026/10/3(土) 10:00～"
        self.assertEqual(
            p.detail_sale_window_from_text(text),
            ("2026-10-03T10:00", "2026-11-11T23:59"),
        )

    def test_detail_window_with_sale_start_before_deadline(self):
        text = "販売期間中 発売開始 2026/10/3(土) 10:00～ ～2026/11/9(月) 23:59"
        self.assertEqual(
            p.detail_sale_window_from_text(text),
            ("2026-10-03T10:00", "2026-11-09T23:59"),
        )

    def test_detail_lone_deadline_is_not_sale_start(self):
        text = "販売期間中 ～2026/11/9(月) 23:59"
        self.assertEqual(p.detail_sale_window_from_text(text), (None, "2026-11-09T23:59"))

    def test_generic_lone_period_date_is_left_ambiguous(self):
        text = "販売期間 2026/10/3(土) 10:00"
        self.assertEqual(p.detail_sale_window_from_text(text), (None, None))

    def test_official_schedule_keeps_richest_time_for_same_date(self):
        existing = [
            {
                "group": "CANDY TUNE",
                "title": "CANDY TUNE JAPAN TOUR 2026 -AUTUMN- CANDY CIRCUS",
                "sourceType": "derived",
                "schedule": [{"date": "2026-11-12", "venue": "広島文化学園HBGホール"}],
            },
            {
                "group": "CANDY TUNE",
                "title": "CANDY TUNE JAPAN TOUR 2026 -AUTUMN-",
                "sourceType": "official-schedule",
                "eventDate": "2026-11-12",
                "venue": "広島文化学園HBGホール",
                "openTime": "17:30",
                "startTime": "18:30",
            },
        ]
        self.assertEqual(
            p.official_schedule(
                existing,
                "CANDY TUNE",
                "CANDY TUNE JAPAN TOUR 2026 -AUTUMN- CANDY CIRCUS",
                "2026-11-12",
                None,
            ),
            [{
                "date": "2026-11-12",
                "venue": "広島文化学園HBGホール",
                "openTime": "17:30",
                "startTime": "18:30",
            }],
        )

    def test_follows_incomplete_promoter_general_sale_exact_pia_link(self):
        anchor = {"group": "CANDY TUNE", "title": "福山梨乃 生誕祭 2026", "eventDate": "2026-12-16",
                  "sourceChannel": "promoter-general-sale", "ticketType": "一般発売",
                  "ticketProvider": "pia", "applyStart": "2026-11-15T10:00",
                  "urls": ["https://t.pia.jp/", "https://t.pia.jp/pia/event/event.do?eventCd=2637488&tid=abc"]}
        suspect = dict(anchor, urls=["https://t.pia.jp.example.com/pia/event/event.do?eventCd=9999999"])
        complete = dict(anchor, applyEnd="2026-12-10T23:59",
                        urls=["https://t.pia.jp/pia/event/event.do?eventCd=9999997"])
        expired = dict(anchor, eventDate="2026-12-03", urls=["https://t.pia.jp/pia/event/event.do?eventCd=9999998"])
        self.assertEqual({"CANDY TUNE": [("https://t.pia.jp/pia/event/event.do?eventCd=2637488",
                                         "福山梨乃 生誕祭 2026")]},
                         p.linked_pia_event_pages([anchor, suspect, complete, expired, anchor], date(2026, 12, 4)))



if __name__ == "__main__":
    unittest.main()
