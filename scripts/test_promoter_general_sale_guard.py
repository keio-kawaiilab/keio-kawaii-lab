import unittest
from bs4 import BeautifulSoup

import promoter_general_sale_guard as g


class PromoterGeneralSaleGuardTests(unittest.TestCase):
    def test_candy_tokyo_verified_closure_beats_endless_promoter_window(self):
        def promoter(day, start, pid):
            return dict(group="CANDY TUNE", eventDate=day, startTime=start,
                        ticketType="一般発売", sourceChannel="promoter-general-sale",
                        url=f"https://red-hot.ne.jp/play/detail.php?pid={pid}",
                        applyStart="2026-10-24T10:00", applicationStatus="observed")

        dec8 = promoter("2026-12-08", "19:00", "py28329")
        dec9 = promoter("2026-12-09", "18:30", "py28330")
        wrong_url = promoter("2026-12-08", "19:00", "unrelated")
        wrong_time = promoter("2026-12-09", "19:00", "py28330")
        exchange = dict(dec8, ticketType="当日引換券（先着）", applyEnd="2026-12-07T23:59")
        resale = dict(dec9, ticketType="リセール", applyEnd="2026-12-08T23:59")
        for untouched in (wrong_url, wrong_time, exchange, resale):
            self.assertEqual(g.reconcile_verified_promoter_closure(untouched), untouched)

        payload = {"events": [dec8, exchange, resale]}
        g.merge(payload, [dec8, dec9])
        for item, edition in ((payload["events"][0], "008"), (payload["events"][3], "009")):
            self.assertEqual(item["applicationStatus"], "ended")
            self.assertEqual(item["applyEnd"], "2026-12-06T23:59")
            self.assertTrue(item["deadlineSource"].endswith("rlsCd=" + edition))
            self.assertIn(item["deadlineSource"], item["urls"])
        self.assertEqual(payload["events"][1:3], [exchange, resale])

    def test_known_performances_are_built_from_raw_events_without_public_events(self):
        payload = {"events": [{
            "id": "tour-show",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026",
            "eventTitle": "CANDY TUNE JAPAN TOUR 2026",
            "eventDate": "2026-10-08",
            "venue": "仙台サンプラザホール",
            "openTime": "17:30",
            "startTime": "18:30",
            "ticketType": "現在受付なし",
            "eventScope": "kawaii-lab",
            "url": "https://candytune.asobisystem.com/live_information/detail/1",
        }]}

        rows = g.known_performances(payload)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["entityType"], "performance")
        self.assertEqual(rows[0]["group"], "CANDY TUNE")
        self.assertEqual(rows[0]["startTime"], "18:30")

    def test_month_discovery_keeps_only_supported_birthday_cards(self):
        html = """
        <div class="event-card">
          <h3>CUTIE STREET 梅田みゆ 生誕祭 2026</h3>
          <a href="detail.php?pid=py28451">詳細</a>
        </div>
        <div class="event-card">
          <h3>OTHER ARTIST BIRTHDAY LIVE</h3>
          <a href="detail.php?pid=py99999">詳細</a>
        </div>
        <div class="event-card">
          <h3>CUTIE STREET 通常ライブ</h3>
          <a href="detail.php?pid=py30000">詳細</a>
        </div>
        """
        rows = g.discover_birthday_candidates(html)
        self.assertEqual(
            [row.url for row in rows],
            ["https://red-hot.ne.jp/play/detail.php?pid=py28451"],
        )

    def test_sold_out_general_sale_start_is_extracted(self):
        html = """
        <html><body>
          <p>公演日 2026年9月14日</p>
          <section>
            <h3>一般発売 SOLD OUT!</h3>
            <p>8/22(土)10:00〜</p>
            <a href="https://t.pia.jp/pia/event/event.do?eventBundleCd=b2669934">チケットぴあ</a>
          </section>
        </body></html>
        """
        sale = g.extract_general_sale(
            BeautifulSoup(html, "html.parser"),
            "2026-09-14",
            "https://red-hot.ne.jp/play/detail.php?pid=py28451",
        )
        self.assertIsNotNone(sale)
        self.assertEqual(sale["applyStart"], "2026-08-22T10:00")
        self.assertEqual(sale["applicationStatus"], "sold_out")
        self.assertEqual(sale["ticketProvider"], "pia")
        self.assertTrue(sale["soldOutObserved"])

    def test_ticket_help_and_resale_guide_links_are_not_sale_urls(self):
        html = """
        <section>
          <h3>一般発売</h3><p>10/24(土)10:00〜</p>
          <a href="https://t.pia.jp/pia/ticketInformation.do?eventCd=1">申込</a>
          <a href="https://t.pia.jp/guide/resale-guide.jsp">リセール案内</a>
          <a href="https://t.pia.jp/help/index.jsp">ヘルプ</a>
        </section>
        """
        sale = g.extract_general_sale(
            BeautifulSoup(html, "html.parser"),
            "2026-12-08",
            "https://red-hot.ne.jp/play/detail.php?pid=py28329",
        )
        self.assertEqual(
            sale["providerLinks"],
            ["https://t.pia.jp/pia/ticketInformation.do?eventCd=1"],
        )

    def test_cross_source_merge_combines_promoter_start_with_pia_deadline(self):
        payload = {"events": [{
            "id": "pia-ended",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET 梅田みゆ 生誕祭 2026",
            "eventDate": "2026-09-14",
            "ticketType": "一般発売",
            "ticketProvider": "pia",
            "applyStart": None,
            "applyEnd": "2026-09-09T23:59",
            "applicationStatus": "sold_out",
            "urls": ["https://t.pia.jp/pia/event/event.do?eventBundleCd=b2669934"],
        }]}
        row = {
            "id": "promoter",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET 梅田みゆ 生誕祭 2026",
            "eventDate": "2026-09-14",
            "ticketType": "一般発売",
            "ticketProvider": "pia",
            "applyStart": "2026-08-22T10:00",
            "applyEnd": None,
            "applicationStatus": "sold_out",
            "applicationWindowSource": "https://red-hot.ne.jp/play/detail.php?pid=py28451",
            "soldOutObserved": True,
            "urls": ["https://red-hot.ne.jp/play/detail.php?pid=py28451"],
        }
        added, enriched = g.merge(payload, [row])
        self.assertEqual(added, 0)
        self.assertEqual(enriched, 1)
        self.assertEqual(len(payload["events"]), 1)
        self.assertEqual(payload["events"][0]["applyStart"], "2026-08-22T10:00")
        self.assertEqual(payload["events"][0]["applyEnd"], "2026-09-09T23:59")
        self.assertTrue(payload["events"][0]["soldOutObserved"])

    def test_existing_promoter_guard_is_folded_into_direct_pia_sale(self):
        payload = [{
            "id": "pia",
            "group": "CANDY TUNE",
            "eventDate": "2026-12-08",
            "startTime": "19:00",
            "ticketType": "一般発売",
            "ticketProvider": "pia",
            "applyStart": None,
            "applyEnd": "2026-12-03T23:59",
            "url": "https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd=006",
            "urls": ["https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd=006"],
            "sourceType": "pia",
            "primarySource": "pia",
        }, {
            "id": "guard",
            "group": "CANDY TUNE",
            "eventDate": "2026-12-08",
            "eventEndDate": "2026-12-09",
            "eventDates": ["2026-12-08", "2026-12-09"],
            "startTime": "19:00",
            "ticketType": "一般発売",
            "ticketProvider": "pia",
            "applyStart": "2026-10-24T10:00",
            "applyEnd": None,
            "url": "https://red-hot.ne.jp/play/detail.php?pid=py28329",
            "urls": [
                "https://red-hot.ne.jp/play/detail.php?pid=py28329",
                "https://t.pia.jp/guide/resale-guide.jsp",
                "https://t.pia.jp/help/index.jsp",
            ],
            "sourceType": "ticket-history-guard",
            "sourceChannel": "promoter-general-sale",
        }]

        events, removed = g.deduplicate_promoter_general_sales(payload)

        self.assertEqual(removed, 1)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["id"], "pia")
        self.assertEqual(events[0]["applyStart"], "2026-10-24T10:00")
        self.assertEqual(events[0]["applyEnd"], "2026-12-03T23:59")
        self.assertNotIn("https://t.pia.jp/guide/resale-guide.jsp", events[0]["urls"])

    def test_existing_direct_sale_drops_old_help_urls_without_a_guard(self):
        events, removed = g.deduplicate_promoter_general_sales([{
            "id": "pia",
            "group": "CANDY TUNE",
            "eventDate": "2026-12-09",
            "startTime": "18:30",
            "ticketType": "一般発売",
            "ticketProvider": "pia",
            "urls": [
                "https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd=007",
                "https://t.pia.jp/guide/resale-guide.jsp",
                "https://t.pia.jp/help/index.jsp",
            ],
            "sourceType": "pia",
        }])
        self.assertEqual(removed, 0)
        self.assertEqual(events[0]["urls"], [
            "https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd=007",
        ])

    def test_fresh_detail_identity_removes_legacy_related_show_row(self):
        source = "https://red-hot.ne.jp/play/detail.php?pid=py28689"
        payload = {"events": [{
            "id": "legacy-wrong-date",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET 板倉可奈 生誕祭 2026",
            "eventDate": "2026-11-09",
            "startTime": "19:00",
            "ticketType": "一般発売",
            "url": source,
            "urls": [source, "https://t.pia.jp/pia/event/event.do?eventCd=2635650"],
            "sourceChannel": "promoter-general-sale",
        }]}
        fresh = {
            "id": "fresh-correct-date",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET 板倉可奈 生誕祭 2026",
            "eventDate": "2026-11-11",
            "startTime": "19:00",
            "ticketType": "一般発売",
            "applyStart": "2026-10-25T10:00",
            "url": source,
            "urls": [source, "https://t.pia.jp/pia/event/event.do?eventCd=2635650"],
            "sourceChannel": "promoter-general-sale",
        }

        payload["events"], removed = g.purge_mismatched_promoter_rows(
            payload["events"], [fresh]
        )
        added, enriched = g.merge(payload, [fresh])

        self.assertEqual((added, enriched, removed), (1, 0, 1))
        self.assertEqual(len(payload["events"]), 1)
        self.assertEqual(payload["events"][0]["eventDate"], "2026-11-11")
        self.assertNotIn("2026-11-09", [event["eventDate"] for event in payload["events"]])

    def test_known_performance_ignores_resale_notice_date(self):
        html = '''
        <div class="detail_r478">
          <div>CUTIE STREET 板倉可奈 生誕祭 2026</div>
          <div class="qamenu">受付期間：2026年11月9日(月)10:00〜</div>
          <div class="conbox_t20 bdr_b">
            <div>2026年11月11日(水)</div>
            <a href="venue/detail.php?id=pl1297">SGC HALL ARIAKE</a>
            <span>OPEN 17:30</span><span>START 19:00</span>
          </div>
        </div>
        '''
        known = [{
            "entityType": "performance",
            "group": "CUTIE STREET",
            "eventDate": "2026-11-11",
            "venue": "SGC HALL ARIAKE",
            "startTime": "19:00",
        }]
        event = g.parse_known_performance(html, known, __import__("datetime").date(2026, 11, 9))
        self.assertIsNotNone(event)
        self.assertEqual(event["eventDate"], "2026-11-11")

    def test_sale_year_rolls_back_across_new_year(self):
        self.assertEqual(
            g.parse_sale_start("一般発売 12/20(日)10:00〜", "2027-01-15"),
            "2026-12-20T10:00",
        )


if __name__ == "__main__":
    unittest.main()
