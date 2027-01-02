import unittest
from datetime import date

import update_resale_events as resale


class ResalePublisherTests(unittest.TestCase):
    def test_snapshot_and_standalone_fallback_ship_together_on_retry_too(self):
        # The Jan 2 resale release updated the 12/18 Snow Sparkle offer's
        # source link in publicEvents, leaving the previous link in the JS.
        from pathlib import Path
        workflow = Path(__file__).resolve().parents[1] / ".github/workflows/update-resale-fast.yml"
        text = workflow.read_text(encoding="utf-8")
        rebuild, publish = text.split("<<'BASH'", 1)[1].split("\n          BASH\n", 1)
        self.assertIn("python scripts/build_schedule_snapshot.py", rebuild)
        self.assertGreater(rebuild.find("python scripts/build_live_runtime_fallback.py"),
                           rebuild.index("python scripts/build_schedule_snapshot.py"))
        attempts = publish.replace("\\\n", " ").split("bash /tmp/rebuild-resale-release.sh")[1:]
        self.assertEqual(2, len(attempts))
        for attempt in attempts:
            staged = attempt.split("git add ", 1)[1].splitlines()[0].split()
            for asset in ("data/live-events.json", "schedule.html", "live-runtime-fallback.js"):
                self.assertIn(asset, staged)


class ResaleParserTests(unittest.TestCase):
    def setUp(self):
        self.existing = [{
            "id": "show",
            "group": "CANDY TUNE",
            "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
            "ticketType": "現在受付なし",
            "eventDate": "2026-08-29",
            "venue": "戸田市文化会館",
            "openTime": "16:00",
            "startTime": "17:30",
            "sourceType": "schedule",
        }, {
            "id": "show2",
            "group": "CANDY TUNE",
            "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
            "ticketType": "現在受付なし",
            "eventDate": "2026-08-30",
            "venue": "戸田市文化会館",
            "sourceType": "schedule",
        }]

    def test_multiple_resale_windows_map_to_each_show(self):
        html = """
        <html><body>
        <p>2026.08.26</p>
        <h1>「CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS 」公演 リセールサービスのお知らせ</h1>
        <p>8月29日(土) 埼玉・戸田市文化会館</p>
        <p>【リセール受付・購入期間】8月27日(木)10:00〜8月28日(金)23:59まで</p>
        <p>8月30日(日) 埼玉・戸田市文化会館</p>
        <p>【リセール受付・購入期間】8月28日(金)10:00〜8月29日(土)23:59まで</p>
        </body></html>
        """
        rows, review = resale.parse_resale_article(
            html,
            "https://kawaiilab.asobisystem.com/news/detail/88214",
            "「CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS 」公演 リセールサービスのお知らせ",
            self.existing,
        )
        self.assertIsNone(review)
        self.assertEqual([row["eventDate"] for row in rows], ["2026-08-29", "2026-08-30"])
        self.assertEqual(rows[0]["applyStart"], "2026-08-27T10:00")
        self.assertEqual(rows[1]["applyEnd"], "2026-08-29T23:59")
        self.assertTrue(all(row["ticketType"] == "公式リセール" for row in rows))
        self.assertTrue(all(row["saleFamily"] == "resale" for row in rows))

    def test_split_range_uses_nearest_explicit_date_not_repeated_tour_heading(self):
        html = """<section class="section--detail">
        <p>2026.08.26</p>
        <p>8月30日より開催する公演のご案内</p>
        <p>8月29日(土) 会場：戸田市文化会館</p>
        <p>8月30日(日) 会場：戸田市文化会館</p>
        <p>日程：8月29日(土) 会場：戸田市文化会館<br>
        【リセール受付・購入期間】<br>8月27日(木)10:00〜8月28日(金)23:59まで<br>
        日程：8月30日(日) 会場：戸田市文化会館<br>
        【リセール受付・購入期間】<br>8月28日(金)10:00〜8月29日(土)23:59</p>
        </section><footer>12月29日 公演のご案内</footer>"""
        rows, review = resale.parse_resale_article(
            html, "https://kawaiilab.asobisystem.com/news/detail/88214",
            "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS 公演 リセールサービスのお知らせ",
            self.existing,
        )
        self.assertIsNone(review)
        self.assertEqual(
            [(row["eventDate"], row["applyStart"], row["applyEnd"]) for row in rows],
            [("2026-08-29", "2026-08-27T10:00", "2026-08-28T23:59"),
             ("2026-08-30", "2026-08-28T10:00", "2026-08-29T23:59")],
        )

    def test_split_window_never_consumes_a_performance_line_or_two_unrelated_dates(self):
        label = "【リセール受付・購入期間】"
        for lines in [
            [label, "日程：8月29日(土)17:30", "8月30日(日)17:30"],
            [label, "8月29日(土)17:30 開演、8月30日(日)17:30 開演"],
            [label, "8月29日(土)〜8月30日(日)"],
            [label, "8月29日(土)17:30", "8月30日(日)17:30"],
        ]:
            self.assertEqual(resale.extract_resale_windows(lines, 2026), [])

    def test_one_common_window_can_cover_multiple_dates(self):
        event_days = [(10, "2026-05-02"), (11, "2026-05-03")]
        windows = [(20, "2026-04-21T12:00", "2026-04-23T23:59")]
        self.assertEqual(
            resale.map_windows_to_days(event_days, windows),
            [
                ("2026-05-02", "2026-04-21T12:00", "2026-04-23T23:59"),
                ("2026-05-03", "2026-04-21T12:00", "2026-04-23T23:59"),
            ],
        )

    def test_ambiguous_multiple_windows_are_not_guessed(self):
        event_days = [(10, "2026-09-04")]
        windows = [
            (20, "2026-09-01T10:00", "2026-09-02T23:59"),
            (30, "2026-09-03T10:00", "2026-09-04T23:59"),
        ]
        self.assertIsNone(resale.map_windows_to_days(event_days, windows))

    def test_merge_replaces_only_resale_source_rows(self):
        payload = {"events": [
            {"id": "normal", "sourceType": "auto", "eventDate": "2026-12-01"},
            {"id": "old-resale", "sourceType": "resale-official", "eventDate": "2026-12-01", "applyEnd": "2026-11-30T23:59"},
        ]}
        fresh = [{
            "id": "new-resale", "sourceType": "resale-official", "eventDate": "2026-12-01",
            "applyEnd": "2099-11-30T23:59", "group": "CANDY TUNE",
        }]
        merged = resale.merge_resale(payload, fresh, date(2026, 8, 30))
        self.assertEqual({x["id"] for x in merged["events"]}, {"normal", "new-resale"})


if __name__ == "__main__":
    unittest.main()
