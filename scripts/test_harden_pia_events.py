import unittest

import harden_pia_events as h


class DummyResponse:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        return None


class DummySession:
    def __init__(self, text):
        self.text = text

    def get(self, *_args, **_kwargs):
        return DummyResponse(self.text)


class HardenPiaEventsTests(unittest.TestCase):
    def test_verified_annx_bundle_preserves_exact_midnight_window(self):
        from audit_schedule_release import source_evidence_for_deadline
        from update_pia_events import ANNX_YOKOHAMA_PIA, ANNX_YOKOHAMA_TITLE

        lot = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=46654"
        sale = {
            "id": "annx", "group": "FRUITS ZIPPER", "title": ANNX_YOKOHAMA_TITLE,
            "eventDate": "2027-01-23", "sourceType": "pia", "ticketType": "最終先行",
            "applicationStatus": "upcoming", "url": lot, "urls": [lot, ANNX_YOKOHAMA_PIA],
        }
        normalized, rejected = h.harden([sale], DummySession("アクセスが集中しております"))
        self.assertFalse(rejected)
        final, = normalized
        self.assertEqual(("2026-12-08T00:00", "2026-12-22T01:00"),
                         (final["applyStart"], final["applyEnd"]))
        qualified_lot = lot + "&bundleCd=b2670825"
        self.assertEqual("annx", final["id"])
        self.assertEqual(qualified_lot, final["url"])
        self.assertEqual([qualified_lot, ANNX_YOKOHAMA_PIA], final["urls"])
        self.assertEqual([qualified_lot], h.pia_detail_urls(final))
        self.assertTrue(source_evidence_for_deadline(final))
        self.assertFalse(source_evidence_for_deadline({**final, "applyStart": "2026-12-08T01:00"}))
        unrelated = {**sale, "url": lot.replace("46654", "99999")}
        other, _ = h.harden([unrelated], DummySession("アクセスが集中しております"))
        self.assertFalse(other[0]["applicationWindowVerified"])
        self.assertEqual(unrelated["url"], other[0]["url"])
        [unscoped], _ = h.harden([{**sale, "urls": [lot]}], DummySession("アクセスが集中しております"))
        self.assertEqual(lot, unscoped["url"])

    def test_budokan_exact_lot_survives_unavailable_detail(self):
        from update_pia_events import SWEET_BUDOKAN_PIA, SWEET_BUDOKAN_TITLE
        from audit_schedule_release import source_evidence_for_deadline
        lot = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=53546"
        only_deadline = "2026-12-21T23:59"
        sale = {"id": "budokan-round", "group": "SWEET STEADY", "title": SWEET_BUDOKAN_TITLE,
                "eventDate": "2027-03-04", "ticketType": "プレリザーブ", "sourceType": "pia",
                "applicationStatus": "open", "url": lot, "urls": [lot, SWEET_BUDOKAN_PIA],
                "applyEnd": only_deadline}
        [kept], rejected = h.harden([sale], DummySession("アクセスが集中しております"))
        self.assertFalse(rejected)
        self.assertEqual(("2026-12-12T18:00", only_deadline), (kept["applyStart"], kept["applyEnd"]))
        self.assertTrue(source_evidence_for_deadline(kept))
        [different], _ = h.harden([{**sale, "url": lot.replace("53546", "38200"),
                                   "urls": [SWEET_BUDOKAN_PIA]}], DummySession("アクセスが集中しております"))
        self.assertIsNone(different["applyStart"])

    def test_exact_period_requires_both_bounds(self):
        text = "抽選受付期間 2026/8/15(土) 11:00 ～ 2026/8/25(火) 23:59"
        self.assertEqual(
            h.exact_period_from_text(text),
            ("2026-08-15T11:00", "2026-08-25T23:59"),
        )

    def test_deadline_only_is_not_treated_as_source_period(self):
        text = "抽選受付中 ～2026/8/25(火) 23:59"
        self.assertEqual(h.exact_period_from_text(text), (None, None))
        self.assertEqual(h.deadline_from_text(text), "2026-08-25T23:59")

    def test_result_announcement_is_not_a_deadline(self):
        text = "抽選受付終了 ～2026/9/6(日) 23:59 抽選結果発表 2026/9/9(水) 18:00"
        self.assertEqual(h.deadline_from_text(text), "2026-09-06T23:59")
        self.assertEqual(h.result_date_from_text(text), "2026-09-09T18:00")

    def test_verified_period_also_keeps_result_announcement(self):
        pia = {
            "id": "pia-third",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-",
            "ticketType": "3次プレリザーブ",
            "eventDate": "2026-11-14",
            "sourceType": "pia",
            "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=18893",
            "applicationStatus": "open",
        }
        text = (
            "抽選受付期間 2026/10/17(土) 11:00 ～ 2026/10/26(月) 11:00 "
            "抽選結果発表 2026/10/28(水) 18:00"
        )
        kept, rejected = h.harden([pia], DummySession(text))
        self.assertFalse(rejected)
        self.assertEqual(kept[0]["resultDate"], "2026-10-28T18:00")

    def test_exact_sale_history_recovers_slow_detail_page(self):
        pia = {
            "id": "pia-third",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-",
            "ticketType": "3次プレリザーブ",
            "applyEnd": "2026-10-26T11:00",
            "eventDate": "2026-11-14",
            "sourceType": "pia",
            "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=18893",
            "applicationStatus": "open",
        }
        history = [{
            "sourceUrl": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=18893",
            "ticketType": "3次プレリザーブ",
            "applyStart": "2026-10-17T11:00",
            "applyEnd": "2026-10-26T11:00",
            "resultDate": "2026-10-28T18:00",
            "applicationStatus": "open",
        }]
        kept, rejected = h.harden([pia], DummySession("販売情報"), history)
        self.assertFalse(rejected)
        fixed = kept[0]
        self.assertEqual(fixed["applyStart"], "2026-10-17T11:00")
        self.assertEqual(fixed["applyEnd"], "2026-10-26T11:00")
        self.assertEqual(fixed["resultDate"], "2026-10-28T18:00")
        self.assertTrue(fixed["applicationWindowVerified"])

    def test_pia_ui_label_is_never_valid_event_title(self):
        self.assertTrue(h.is_bad_title("行きたい!公演アラート"))
        self.assertTrue(h.is_bad_title("メールで通知"))
        self.assertFalse(h.is_bad_title("CANDY TUNE JAPAN TOUR 2026 - AUTUMN -"))

    def test_official_schedule_repairs_generic_title_and_venue(self):
        official = {
            "id": "official",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "ticketType": "現在受付なし",
            "eventDates": ["2026-11-10", "2026-11-12"],
            "schedule": [
                {"date": "2026-11-10", "venue": "米子コンベンションセンター"},
                {"date": "2026-11-12", "venue": "広島文化学園HBGホール"},
            ],
            "primarySource": "official",
        }
        pia = {
            "id": "pia",
            "group": "CANDY TUNE",
            "title": "行きたい!公演アラート",
            "ticketType": "プレリザーブ",
            "eventDates": ["2026-11-10", "2026-11-12"],
            "sourceType": "pia",
            "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=20981",
        }
        fixed = h.repair_title_and_schedule(pia, [official, pia])
        self.assertEqual(fixed["title"], "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -")
        self.assertEqual(fixed["venue"], "複数会場（全2公演）")

    def test_deadline_only_pia_is_kept_for_today_to_deadline_band(self):
        official = {
            "id": "official",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "ticketType": "現在受付なし",
            "eventDates": ["2026-11-10", "2026-11-12"],
            "schedule": [
                {"date": "2026-11-10", "venue": "米子コンベンションセンター"},
                {"date": "2026-11-12", "venue": "広島文化学園HBGホール"},
            ],
            "primarySource": "official",
        }
        pia = {
            "id": "pia",
            "group": "CANDY TUNE",
            "title": "行きたい!公演アラート",
            "ticketType": "プレリザーブ",
            "applyStart": None,
            "applyEnd": "2026-08-24T11:00",
            "eventDates": ["2026-11-10", "2026-11-12"],
            "sourceType": "pia",
            "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=20981",
            "applicationStatus": "open",
        }
        kept, rejected = h.harden(
            [official, pia],
            DummySession("抽選受付中 ～2026/8/24(月) 11:00"),
        )
        self.assertFalse(rejected)
        fixed = next(x for x in kept if x.get("id") == "pia")
        self.assertEqual(fixed["title"], "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -")
        self.assertIsNone(fixed["applyStart"])
        self.assertEqual(fixed["applyEnd"], "2026-08-24T11:00")
        self.assertTrue(fixed["deadlineVerified"])
        self.assertEqual(fixed["applicationDisplayMode"], "band-from-today")
        self.assertEqual(h.validate_public_pia(kept), [])

    def test_ended_pia_never_gets_active_band(self):
        pia = {
            "id": "ended",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "ticketType": "2次プレリザーブ",
            "applyStart": None,
            "applyEnd": "2026-09-09T18:00",
            "eventDate": "2026-10-02",
            "sourceType": "ticket-history-guard",
            "primarySource": "pia",
            "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=35165",
            "applicationStatus": "ended",
            "applicationDisplayMode": "band-from-today",
            "retainedFromPreviousPiaRun": True,
        }
        kept, rejected = h.harden(
            [pia],
            DummySession("抽選受付終了 ～2026/9/6(日) 23:59 抽選結果発表 2026/9/9(水) 18:00"),
        )
        self.assertFalse(rejected)
        fixed = kept[0]
        self.assertEqual(fixed["applyEnd"], "2026-09-06T23:59")
        self.assertEqual(fixed["applicationDisplayMode"], "offers")
        self.assertNotIn("retainedFromPreviousPiaRun", fixed)
        self.assertEqual(h.validate_public_pia(kept), [])

    def test_pia_without_timing_is_still_kept(self):
        pia = {
            "id": "pia",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "ticketType": "プレリザーブ",
            "eventDate": "2026-11-24",
            "sourceType": "pia",
            "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=21416",
        }
        kept, rejected = h.harden([pia], DummySession("販売情報"))
        self.assertFalse(rejected)
        self.assertEqual(kept[0]["applicationDisplayMode"], "pia-listing")
        self.assertEqual(h.validate_public_pia(kept), [])

    def test_pia_fc_and_upgrade_are_excluded(self):
        for label in ("FC先行", "アップグレード抽選"):
            pia = {
                "id": label,
                "group": "CANDY TUNE",
                "title": "CANDY TUNE LIVE",
                "ticketType": label,
                "eventDate": "2026-11-24",
                "sourceType": "pia",
                "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=x",
            }
            kept, rejected = h.harden([pia], DummySession("販売情報"))
            self.assertFalse(kept)
            self.assertTrue(rejected)

    def test_official_upgrade_account_portal_is_not_rejected_as_pia(self):
        official = {
            "id": "official-upgrade",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET 佐野愛花 生誕祭 2026 アップグレード抽選",
            "ticketType": "アップグレード抽選",
            "eventDate": "2026-11-26",
            "sourceType": "auto",
            "url": "https://ticket-account.pia.jp/pia/digipoke/list.do",
        }
        kept, rejected = h.harden([official], DummySession("販売情報"))
        self.assertEqual([row["id"] for row in kept], ["official-upgrade"])
        self.assertEqual(rejected, [])

    def test_full_verified_period_keeps_actual_band(self):
        pia = {
            "id": "pia",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "ticketType": "2次プレリザーブ",
            "eventDate": "2026-11-24",
            "sourceType": "pia",
            "url": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=21416",
            "applicationStatus": "open",
        }
        kept, rejected = h.harden(
            [pia],
            DummySession("抽選受付期間 2026/8/17(月) 11:00 ～ 2026/8/25(火) 23:59"),
        )
        self.assertFalse(rejected)
        fixed = kept[0]
        self.assertEqual(fixed["applyStart"], "2026-08-17T11:00")
        self.assertEqual(fixed["applyEnd"], "2026-08-25T23:59")
        self.assertTrue(fixed["applicationWindowVerified"])
        self.assertEqual(fixed["applicationDisplayMode"], "band")


if __name__ == "__main__":
    unittest.main()
