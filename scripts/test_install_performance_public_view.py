import unittest
from datetime import date

import install_performance_public_view as public_view


class CurrentTicketOfferGuardTests(unittest.TestCase):
    def test_harden_publisher_rebuilds_runtime_on_initial_pass_and_retry(self):
        # The 1/24 NHK audience notice reached publicEvents and the HTML
        # snapshot after hardening, but not the standalone runtime fallback.
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        path = root / ".github/workflows/harden-live-calendar-after-refresh.yml"
        workflow = path.read_text(encoding="utf-8")
        first, replay = workflow.split("rebuild_latest_main() {")
        replay, publish = replay.split("for attempt in", 1)
        for step in (first, replay):
            self.assertIn("python scripts/install_performance_public_view.py", step)
            self.assertGreater(step.rfind("python scripts/build_live_runtime_fallback.py"),
                               step.rfind("python scripts/guard_candy_tune_tour_integrity.py"))
        for command in ("git diff --quiet -- ", "git add "):
            line, = [s.strip() for s in publish.splitlines() if command in s]
            self.assertIn("live-runtime-fallback.js", line.split(command)[1].split(";")[0].split())

    def test_otoi_pia_sale_does_not_regress_to_prelaunch_review(self):
        from copy import deepcopy
        from verified_general_sales import apply_verified_general_sales

        url = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2643527&rlsCd=001"
        # The 12/21 promoter review predates Pia's 12/26 launch. A direct
        # collection carries the exact deadline but no sourceObservedAt.
        raw = dict(id="otoi-general", group="SWEET STEADY", eventDate="2027-01-18",
                   title="SWEET STEADY 音井結衣 BIRTHDAY LIVE 2027", venue="SGCホール有明",
                   startTime="19:00", eventScope="kawaii-lab", ticketType="一般発売",
                   sourceType="pia", url=url, applyStart="2026-12-26T10:00",
                   applyEnd="2027-01-13T23:59", deadlineVerified=True, deadlineSource=url)
        for status in ("open", "sold_out", "ended", "closed", "upcoming"):
            with self.subTest(status=status):
                public, _ = public_view.build_public_events([dict(raw, applicationStatus=status)])
                apply_verified_general_sales(public)
                offer, = public[0]["offers"]
                self.assertEqual(status, offer["applicationStatus"])
                self.assertEqual(raw["applyEnd"], offer["applyEnd"])
                self.assertEqual(url, offer["url"])
                if status != "upcoming":
                    self.assertFalse(offer.get("sourceObservedAt"))
                once = deepcopy(public)
                apply_verified_general_sales(public)
                self.assertEqual(once, public)

    def test_verified_viewing_link_install_is_idempotent_on_merged_cards(self):
        from pathlib import Path
        from fix_schedule_shell import install_archive_purchase_visibility

        page = (Path(__file__).resolve().parents[1] / "schedule.html").read_text(encoding="utf-8")
        patched = install_archive_purchase_visibility(page)
        self.assertEqual(patched, install_archive_purchase_visibility(patched))
        self.assertEqual(1, patched.count("if(viewing&&!m.publicViewingUrl)m.publicViewingUrl=viewing;"))
        self.assertEqual(1, patched.count("archiveView=m.publicViewingUrl||publicViewingArchiveUrl(e)"))
        self.assertIn("公式配信を視聴（配信から1週間）", patched)

    def test_confirmed_counter_sale_is_detail_only(self):
        from apply_known_schedule_corrections import _reconcile_candy_tokyo_counter_notice
        from performance_entities import build_public_events

        schedule = "https://candytune.asobisystem.com/live_information/detail/40742"
        day = "2026-12-08"
        raw = {"id": "base", "group": "CANDY TUNE", "eventDate": day,
               "title": "「CANDY TUNE JAPAN TOUR 2026 - AUTUMN -」東京公演",
               "venue": "東京都 東京ガーデンシアター", "openTime": "17:30",
               "startTime": "19:00", "url": schedule, "sourceType": "official-schedule",
               "ticketType": "現在受付なし", "applicationStatus": "none"}
        auto = dict(raw, id="auto", url="https://candytune.asobisystem.com/news/detail/98831",
                    ticketType="当日券", applyStart=day+"T13:30")
        next_day = dict(raw, id="next-day", eventDate="2026-12-09")
        corrected, added = _reconcile_candy_tokyo_counter_notice([raw, auto, next_day], day="2026-12-08")
        self.assertEqual(1, added)
        self.assertEqual((corrected, 0), _reconcile_candy_tokyo_counter_notice(corrected, day="2026-12-08"))
        public, _ = build_public_events(corrected)
        day1, = [row for row in public if row["eventDate"] == day]
        offer, = day1["offers"]
        self.assertEqual("notice-only", offer["applicationDisplayMode"])
        self.assertEqual(day + "T13:30", offer["applyStart"])
        self.assertNotIn("applyEnd", offer)
        html = public_view._ticket_options_html(day1)
        self.assertIn("13:30販売開始", html)
        self.assertIn("公式Xを確認", html)
        self.assertNotIn("申込先", html)

    def test_kobe_lineup_secondary_link_is_promoter_not_x(self):
        from apply_known_schedule_corrections import _attach_fifth_tour_kobe_lineup_notice

        rows = [{"eventDate": "2027-03-20", "venue": "GLION ARENA KOBE",
                 "title": "KAWAII LAB. 5th ANNIVERSARY TOUR",
                 "url": "https://kawaiilab.asobisystem.com/live_information/detail/46243"}]
        self.assertEqual(1, _attach_fifth_tour_kobe_lineup_notice(rows))
        notice, = [r for r in rows if r.get("applicationDisplayMode") == "notice-only"]
        html = public_view._ticket_options_html({"offers": [notice]})
        self.assertIn("真鍋凪咲", html)
        self.assertIn('href="https://kyodo-osaka.co.jp/search/detail/14087"', html)
        self.assertIn("公演情報を確認 →", html)
        self.assertNotIn("公式Xを確認", html)
        self.assertNotIn("申込先", html)

    def test_shiraishi_counter_queue_does_not_create_a_sale_start_or_ppv(self):
        from apply_known_schedule_corrections import _reconcile_shiraishi_birthday_counter_sale
        from performance_entities import build_public_events

        day = "2026-12-08"
        url = "https://sweetsteady.asobisystem.com/live_information/detail/46635"
        raw = {"id": "base", "group": "SWEET STEADY", "eventDate": day, "url": url,
               "title": "SWEET STEADY 白石まゆみ BIRTHDAY LIVE 2026 〜 The Girl I Dreamed Of 〜",
               "venue": "東京都 SGC HALL ARIAKE", "openTime": "17:30", "startTime": "19:00",
               "ticketType": "現在受付なし", "applicationStatus": "none"}
        corrected, count = _reconcile_shiraishi_birthday_counter_sale([raw])
        self.assertEqual(1, count)
        self.assertEqual((corrected, 0), _reconcile_shiraishi_birthday_counter_sale(corrected))
        public, _ = build_public_events(corrected)
        event, = public
        notice, = event["offers"]
        self.assertNotIn("applyStart", notice)
        self.assertIn("17:30整列開始", notice["ticketNotice"])
        self.assertIn("2130130497569501639", public_view._ticket_options_html(event))

    def test_missing_snapshot_block_is_recreated_once(self):
        page = '<main>\n<div class="cards" id="cards"></div>\n</main>\n<script>runtime</script>'
        repaired = public_view._replace_snapshot(page, {"updatedAt": "now"}, [])
        self.assertEqual(1, repaired.count('<script id="snapshot-data" type="application/json">'))
        self.assertIn('"updatedAt":"now"', repaired)

    def test_missing_cards_close_is_recreated_with_snapshot(self):
        page = '<main>\n<div class="cards" id="cards"><article></article>\n</main>\n<script>runtime</script>'
        repaired = public_view._replace_snapshot(page, {"updatedAt": "now"}, [])
        replaced = public_view._replace_cards(repaired, [])
        self.assertIn('<div class="cards" id="cards">\n\n</div>', replaced)

    def test_performance_offer_is_rendered_exactly_once(self):
        event = {
            "id": "performance", "entityType": "performance", "group": "FRUITS ZIPPER",
            "eventTitle": "Test Live", "eventDate": "2099-11-08", "venue": "Test Hall",
            "offers": [{
                "ticketType": "FC先行", "ticketProvider": "official",
                "applyStart": "2099-10-01T12:00", "applyEnd": "2099-11-07T23:59",
                "url": "https://example.com/ticket",
            }],
        }
        card = public_view._build_public_card(event)
        self.assertEqual(1, card.count('class="ticket-options"'))
        self.assertEqual(1, card.count("FC先行"))

    def test_performance_without_offer_gets_one_empty_state(self):
        event = {
            "id": "performance", "entityType": "performance", "group": "FRUITS ZIPPER",
            "eventTitle": "Test Live", "eventDate": "2099-11-08", "venue": "Test Hall",
            "offers": [],
        }
        card = public_view._build_public_card(event)
        self.assertEqual(1, card.count('class="no-ticket"'))

    def test_requires_offer_through_event_day(self):
        event = {"eventDate": "2026-10-08"}
        self.assertTrue(public_view._requires_current_ticket_offer(event, date(2026, 10, 8)))

    def test_does_not_require_offer_after_event_day(self):
        event = {"eventDate": "2026-10-08"}
        self.assertFalse(public_view._requires_current_ticket_offer(event, date(2026, 10, 9)))

    def test_tour_checks_ignore_ended_fixtures_but_keep_active_assertions(self):
        def fixture(day, venue, open_time, start_time, *, sale=False):
            row = dict(entityType="performance", group="CANDY TUNE", title="JAPAN TOUR 2026",
                       eventDate=day, venue=venue, openTime=open_time, startTime=start_time)
            row["offers"] = [{"ticketType": "一般発売"}] if sale else []
            shown = public_view.build_schedule_snapshot.fmt(day)
            card = (f'<article class="card" data-group="CANDY TUNE">JAPAN TOUR 2026 {venue}'
                    f'<b>開催日時</b>{shown} ／ 開場 {open_time} ／ 開演 {start_time}'
                    + ("一般発売" if sale else "") + "</article>")
            return row, card

        hakodate, hakodate_card = fixture("2026-10-04", "函館市民会館", "16:30", "17:30")
        sendai, sendai_card = fixture("2026-10-08", "仙台サンプラザホール", "17:30", "18:30", sale=True)
        verify = public_view._verify_tour_times
        verify({"publicEvents": [hakodate, sendai]}, hakodate_card + sendai_card, today=date(2026, 10, 4))
        verify({"publicEvents": [sendai]}, sendai_card, today=date(2026, 10, 8))
        verify({"publicEvents": []}, "", today=date(2026, 10, 9))
        verify({"publicEvents": []}, "", today=date(2026, 12, 6))

        with self.assertRaisesRegex(RuntimeError, "for 2026-10-04"):
            verify({"publicEvents": [sendai]}, sendai_card, today=date(2026, 10, 4))
        with self.assertRaisesRegex(RuntimeError, "for 2026-10-08"):
            verify({"publicEvents": [dict(sendai, startTime="17:30")]}, sendai_card, today=date(2026, 10, 8))
        with self.assertRaisesRegex(RuntimeError, "per-day OPEN/START"):
            verify({"publicEvents": [sendai]}, sendai_card.replace("18:30", "17:30"), today=date(2026, 10, 8))
        with self.assertRaisesRegex(RuntimeError, "current general sale"):
            verify({"publicEvents": [dict(sendai, offers=[])]}, sendai_card, today=date(2026, 10, 8))
        with self.assertRaisesRegex(RuntimeError, "current general sale"):
            verify({"publicEvents": [sendai]}, sendai_card.replace("一般発売", ""), today=date(2026, 10, 8))

    def test_warning_scope_is_stable_for_replacement(self):
        self.assertEqual(
            "CANDY TUNE tour render verification",
            public_view.TOUR_RENDER_WARNING_SCOPE,
        )


if __name__ == "__main__":
    unittest.main()
