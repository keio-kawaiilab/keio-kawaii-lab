import unittest
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import patch

import audit_ticket_collection_continuity as audit


class TicketCollectionContinuityTests(unittest.TestCase):
    def test_playguide_excludes_early_closure_but_keeps_genuine_scrape_miss(self):
        ticket = {"group": "KAWAII LAB.合同", "ticketProvider": "pia",
                 "ticketType": "一般発売", "eventDate": "2026-12-13",
                 "applyEnd": "2026-12-12T23:59", "sourceStale": True}
        statuses = ("sold_out", "sold-out", "closed", "ended", "cancelled", "open", None)
        raw = [{**ticket, "applicationStatus": status, "url": f"https://t.pia.jp/{index}"}
               for index, status in enumerate(statuses)]
        rows = audit.active_playguide_rows({"events": raw}, date(2026, 12, 12))
        self.assertEqual(["https://t.pia.jp/5", "https://t.pia.jp/6"], [r["url"] for r in rows])
        self.assertTrue(all(r["sourceStale"] for r in rows))
        self.assertTrue(all(r["applyEnd"] == "2026-12-12T23:59" for r in raw))

    def test_same_day_timed_deadline_stops_counting_after_cutoff(self):
        url = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=46654&bundleCd=b2670825"
        late = {"group": "FRUITS ZIPPER", "ticketProvider": "pia",
                "ticketType": "最終先行", "eventDate": "2027-01-23",
                "applyEnd": "2026-12-22T01:00", "sourceStale": True, "url": url }
        for h, m, sec, count in [(0, 59, 59, 1), (1, 0, 0, 1), (1, 0, 1, 0), (12, 0, 0, 0)]:
            with self.subTest(hour=h, minute=m, second=sec):
                stamp = datetime(2026, 12, 22, h, m, sec, tzinfo=audit.JST)
                rows = audit.active_playguide_rows({"events": [late]}, stamp)
                self.assertEqual(count, len(rows))
        self.assertTrue(late["sourceStale"])
        self.assertEqual("2026-12-22T01:00", late["applyEnd"])

    def test_day_only_deadlines_and_offset_times_keep_their_meaning(self):
        stamp = datetime(2026, 12, 22, 1, 1, tzinfo=audit.JST)
        row = {"ticketType": "予約"}
        self.assertTrue(audit.is_active({**row, "applyEnd": "2026-12-22"}, stamp))
        self.assertFalse(audit.is_active({**row, "applyEnd": "2026-12-21T16:00:00+00:00"}, stamp))
        self.assertTrue(audit.is_active({**row, "applyEnd": "2026-12-21T16:10:00+00:00"}, stamp))

    def test_access_denial_is_not_retried_and_preserves_status(self):
        for status in (401, 403):
            with self.subTest(status=status), patch.object(
                audit.requests, "get", return_value=SimpleNamespace(status_code=status)
            ) as get, patch.object(audit.time, "sleep") as sleep:
                self.assertEqual((False, f"HTTP {status}: access unavailable", status),
                                 audit.fetch_check("https://t.pia.jp/pia/artist/artists.do?artistsCd=test"))
                self.assertEqual(1, get.call_count)
                sleep.assert_not_called()

    def test_http_429_is_not_retried_and_preserves_status(self):
        response = SimpleNamespace(status_code=429)
        with patch.object(audit.requests, "get", return_value=response) as get:
            self.assertEqual((False, "HTTP 429: rate limited", 429),
                             audit.fetch_check("https://t.pia.jp/pia/test"))
            self.assertEqual(1, get.call_count)

    def test_deep_audit_prioritizes_unexpired_pia_and_pauses_only_that_lane(self):
        def entry(url, ends, day="2026-12-08"):
            return {"sourceUrl": url, "eventDate": day, "applyEnd": ends}

        pia = "https://t.pia.jp/"
        other = "https://eplus.jp/missing"
        history = {"entries": [
            entry(pia + "expired", "2026-12-06"), entry(pia + "expired", "2026-12-05"),
            entry(pia + "next", "2026-12-10", "2026-12-10"),
            entry(pia + "near", "2026-12-07"), entry(other, "2026-12-07"),
            entry(pia + "past-event", "2026-12-06", "2026-12-06"),
        ]}

        def verify(url, _marker):
            return (False, "limited", 429) if url == pia + "near" else (False, "missing", 404)

        with patch.object(audit, "fetch_check", side_effect=verify) as get:
            failures, limited = audit.audit_history_links(history, date(2026, 12, 7))
        self.assertCountEqual([pia + "near", other], [call.args[0] for call in get.call_args_list])
        self.assertEqual([(other, 404)], [(r["url"], r["status"]) for r in failures])
        self.assertEqual([(pia + "near", 429, 2)],
                         [(r["url"], r["status"], r["notChecked"]) for r in limited])

    def test_unthrottled_pia_still_checks_expired_rounds_of_future_shows(self):
        pia = "https://t.pia.jp/"
        old = {"sourceUrl": pia + "old", "eventDate": "2026-12-10", "applyEnd": "2026-12-05"}
        current = {"sourceUrl": pia + "open", "eventDate": "2026-12-10", "applyEnd": "2026-12-08"}
        with patch.object(audit, "fetch_check", return_value=(True, "ok", 200)) as get:
            self.assertEqual(([], []), audit.audit_history_links(
                {"entries": [old, old, current]}, date(2026, 12, 7)))
        self.assertEqual([pia + "open", pia + "old"], [call.args[0] for call in get.call_args_list])

    def test_rate_limit_deferral_keeps_report_in_attention(self):
        now = datetime.now(audit.JST).isoformat()
        live = {"ticketCollectorDiagnostics": {"collectedAt": now}, "events": []}
        limited = [{"url": "https://t.pia.jp/test", "status": 429, "notChecked": 4}]
        with (patch.object(audit, "load", side_effect=[{}, {"entries": []}, live, {}]),
              patch.object(audit, "run_source_checks", return_value=({}, [])),
              patch.object(audit, "audit_history_links", return_value=([], limited))):
            report = audit.build_report(deep_links=True)
        self.assertEqual("attention", report["status"])
        self.assertFalse(report["safeForTicketFlowPublication"])
        self.assertEqual(0, report["deepLinkFailureCount"])
        self.assertEqual(1, report["deepLinkRateLimitCount"])
        self.assertEqual(4, report["deepLinkDeferredCount"])
        self.assertIn("HTTP 429", report["warnings"][0])

    def test_lawson_health_check_uses_browser_profile_and_slow_edge_budget(self):
        response = SimpleNamespace(
            status_code=200,
            text="x" * 400,
            raise_for_status=lambda: None,
        )
        with patch.object(audit.requests, "get", return_value=response) as get:
            ok, message, status = audit.fetch_check("https://l-tike.com/artist/test/")

        self.assertTrue(ok)
        self.assertEqual("ok", message)
        self.assertEqual(200, status)
        self.assertEqual("https://cdn.l-tike.com/artist/test/", get.call_args.args[0])
        self.assertEqual(audit.LAWSON_HTTP_TIMEOUT, get.call_args.kwargs["timeout"])
        self.assertIn("Mozilla/5.0", get.call_args.kwargs["headers"]["User-Agent"])

    def test_official_health_check_keeps_explicit_integrity_bot_identity(self):
        response = SimpleNamespace(
            status_code=200,
            text='<a href="/news/detail/123">news</a>' + "x" * 400,
            raise_for_status=lambda: None,
        )
        with patch.object(audit.requests, "get", return_value=response) as get:
            ok, _, _ = audit.fetch_check(
                "https://candytune.asobisystem.com/news/1/",
                "/news/detail/",
            )

        self.assertTrue(ok)
        self.assertEqual(audit.HTTP_TIMEOUT, get.call_args.kwargs["timeout"])
        self.assertEqual(audit.USER_AGENT, get.call_args.kwargs["headers"]["User-Agent"])


if __name__ == "__main__":
    unittest.main()
