import copy
import unittest
from datetime import date

from audit_discovery_publication import _verified_replacement_represented, audit


class DiscoveryPublicationTest(unittest.TestCase):
    def test_fruits_stadium_verified_annual_offer_matches_only_exact_source_and_window(self):
        news = "https://fruitszipper.asobisystem.com/news/detail/100377"
        direct = "https://fruitszipper.asobisystem.com/feature/299a402094c20d8fc70a07150cc2b08e?_normalbrowse_=1"
        expected = dict(group="FRUITS ZIPPER", eventDate="2027-06-12", startTime="18:00",
                        url=news, ticketType="年会費コース会員先行",
                        applyStart="2026-12-25T12:00", applyEnd="2027-02-01T23:59")
        offer = dict(provider="official", url=direct, urls=[news, direct],
                     ticketType="年会費コース会員先行（同行者も年会費コース）",
                     applyStart=expected["applyStart"], applyEnd=expected["applyEnd"],
                     applicationWindowSource=news, deadlineSource=news,
                     applicationWindowVerified=True, deadlineVerified=True)
        state = dict(observations=[dict(expectedOffers=[expected])])
        entity = dict(group="FRUITS ZIPPER", eventDate=expected["eventDate"], startTime="18:00",
                      offers=[offer])
        today = date(2026, 12, 26)
        self.assertEqual([], audit(state, dict(publicEvents=[entity]), today=today)["missingOffers"])
        for mismatch in (dict(url="https://example.com"), dict(applyEnd="2027-02-02T23:59"),
                         dict(applicationWindowVerified=False), dict(deadlineSource="https://example.com")):
            changed = dict(entity, offers=[dict(offer, **mismatch)])
            self.assertEqual([expected], audit(state, dict(publicEvents=[changed]), today=today)["missingOffers"])
        self.assertEqual([expected], audit(state, dict(publicEvents=[dict(entity, startTime="17:30")]),
                                           today=today)["missingOffers"])

    def test_paid_new_year_notice_uses_labelled_period_not_publication_date(self):
        from datetime import datetime
        from types import SimpleNamespace
        from unittest.mock import patch
        import continuous_official_discovery as discovery

        url = "https://fruitszipper.asobisystem.com/news/detail/99831"
        response = SimpleNamespace(url=url, raise_for_status=lambda: None, text="""<div class="section--detail">
        <h1>「お正月ZIPPER！2027」Day1/Day2＠LaLa arena TOKYO-BAY開催決定！FRUITS ZIPPER OFFICIAL FANCLUB会員先行開始！</h1>
        <p>2026.12.21</p><p>Day1/Day2＠LaLa arena TOKYO-BAY開催決定！</p>
        <p>FRUITS ZIPPER OFFICIAL FANCLUB年会費コース会員・月会費コース会員を対象としたチケット先行受付は12月21日(月)12:00から開始。</p>
        <p>日程：2027年1月16日(土)<br>時間：OPEN 15:30 / START 17:30</p>
        <p>日程：2027年1月17日(日)<br>時間：OPEN 14:00 / START 16:00</p>
        <p>会場：LaLa arena TOKYO-BAY</p>
        <p>＜FRUITS ZIPPER OFFICIAL FANCLUB有料会員先行受付＞<br>
        受付期間：2026年12月21日(月)12:00～2026年12月23日(水)23:59</p></div>""")
        with patch.object(discovery, "datetime") as clock, patch.object(
            discovery.requests.Session, "get", return_value=response,
        ):
            clock.now.return_value = datetime(2026, 12, 21, 13)
            candidate = discovery.parser.Candidate("FRUITS ZIPPER", "", url)
            rows, review, status = discovery.read_candidate(candidate, {"events": []}, {})
        self.assertEqual(("parsed", None), (status, review))
        self.assertEqual(
            [(day, time, "2026-12-21T12:00", "2026-12-23T23:59")
             for day, time in [("2027-01-16", "17:30"), ("2027-01-17", "16:00")]],
            [(r["eventDate"], r["startTime"], r["applyStart"], r["applyEnd"]) for r in rows],
        )
        public = [{"group": r["group"], "eventDate": r["eventDate"], "startTime": r["startTime"],
                   "offers": [{**r, "ticketType": "FC有料会員先行（年会費・月会費）"}]} for r in rows]
        state = {"observations": [{"expectedOffers": rows}]}
        def missing(events):
            return audit(state, {"publicEvents": events}, today=date(2026, 12, 21))["missingOffers"]
        self.assertEqual([], missing(public))
        self.assertEqual(1, len(missing(public[:1])))
        for changes in ({"deadlineSource": "https://example.com"}, {"deadlineVerified": False},
                        {"applyEnd": "2026-12-23T21:00"}):
            bad = {**public[1], "offers": [{**public[1]["offers"][0], **changes}]}
            self.assertEqual(1, len(missing([public[0], bad])))

    def test_fruits_new_year_generic_matches_only_the_verified_same_day_window(self):
        day = "2027-01-17"
        url = "https://fruitszipper.asobisystem.com/live_information/detail/48901"
        observed = dict(group="FRUITS ZIPPER", eventDate=day, startTime="16:00",
                        url=url, ticketType="チケット受付",
                        applyStart="2026-12-21T12:00", applyEnd="2026-12-23T23:59")
        offer = {**observed, "ticketType": "FC有料会員先行（年会費・月会費）",
                 "applicationWindowSource": url, "deadlineSource": url,
                 "applicationWindowVerified": True, "deadlineVerified": True}
        state = {"observations": [{"expectedOffers": [observed]}]}
        event = dict(group="FRUITS ZIPPER", eventDate=day, startTime="16:00", offers=[offer])
        def missing(e):
            return audit(state, {"publicEvents": [e]}, today=date(2026, 12, 19))["missingOffers"]
        self.assertFalse(missing(event))
        self.assertTrue(missing({**event, "eventDate": "2027-01-16"}))
        self.assertTrue(missing({**event, "offers": [{**offer, "deadlineVerified": False}]}))
        self.assertTrue(missing({**event, "offers": [{**offer, "applyEnd": "2026-12-23T22:59"}]}))

    def test_yui_annual_refinement_requires_exact_application_and_article(self):
        from audit_discovery_publication import _same_ticket_kind
        news = "https://fruitszipper.asobisystem.com/news/detail/98611"
        observation = dict(url=news, group="FRUITS ZIPPER", eventDate="2027-02-04", ticketType="FC先行")
        public = dict(ticketType="FRUITS ZIPPER 年会費コース会員先行（同行者も年会費コース）",
                      url="https://fruitszipper.asobisystem.com/feature/ea34d6e27308eecd081c73e9e195b698?_normalbrowse_=1",
                      applicationWindowSource=news, deadlineSource=news,
                      applicationWindowVerified=True, deadlineVerified=True)
        self.assertTrue(_same_ticket_kind(observation, public, {}))
        for edits in (dict(url=news), dict(deadlineVerified=False), dict(deadlineSource="https://example.com")):
            self.assertFalse(_same_ticket_kind(observation, {**public, **edits}, {}))

    def test_piafest_inferred_year_requires_verified_seller_and_same_artist_provenance(self):
        from audit_discovery_publication import _verified_replacement_represented as represented
        artist = "https://fruitszipper.asobisystem.com/live_information/detail/48551"
        pia = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=56544"
        e = dict(url=artist, group="FRUITS ZIPPER", eventDate="2027-04-17", ticketType="チケット受付",
                 applyStart="2027-12-10T18:00", applyEnd="2027-12-21T23:59")
        offer = dict(url=pia, deadlineSource=pia, deadlineVerified=True, applicationWindowVerified=True,
                     applyStart="2026-12-10T18:00", applyEnd="2026-12-21T23:59")
        event = dict(eventDate=e["eventDate"], startTime="14:00", participants=["FRUITS ZIPPER", "CUTIE STREET"],
                     urls=[artist], offers=[offer])
        self.assertTrue(represented(e, [event]))
        self.assertFalse(represented(e, [{**event, "urls": []}]))
        self.assertFalse(represented(e, [{**event, "offers": [{**offer, "applyEnd": "2026-12-22T23:59"}]}]))

    def test_music_station_audience_alias_requires_the_same_verified_article_and_deadline(self):
        article = "https://kawaiilab.asobisystem.com/news/detail/98556"
        expected = dict(group="KAWAII LAB.合同", eventDate="2026-12-25", startTime="16:30",
                        ticketType="KAWAII LAB. FC先行", applyStart=None, applyEnd=None, url=article)
        offer = dict(ticketType="カワラボFC 番組観覧抽選（有料会員本人・18歳以上）",
                     url=article, deadlineSource=article, deadlineVerified=True,
                     applyEnd="2026-12-13T23:59")
        entity = dict(group=expected["group"], eventDate=expected["eventDate"],
                      startTime=expected["startTime"], eventScope="external", offers=[offer])
        state = {"observations": [{"expectedOffers": [expected]}]}
        today = date(2026, 12, 9)
        self.assertEqual([], audit(state, {"publicEvents": [entity]}, today=today)["missingOffers"])
        for changes in ({"applyEnd": "2026-12-13T20:00"}, {"deadlineVerified": False},
                        {"url": "https://fruitszipper.asobisystem.com/news/detail/98738"},
                        {"applyStart": "2026-12-09T00:00"}):
            with self.subTest(changes=changes):
                wrong = dict(entity, offers=[dict(offer, **changes)])
                self.assertEqual([expected], audit(state, {"publicEvents": [wrong]}, today=today)["missingOffers"])
        self.assertEqual([expected], audit(state, {"publicEvents": []}, today=today)["missingOffers"])

    def test_snow_sparkle_queue_notice_requires_exact_article_without_online_sale(self):
        url = "https://sweetsteady.asobisystem.com/news/detail/99907"
        expected = dict(group="SWEET STEADY", eventDate="2026-12-18", startTime="18:30",
                        ticketType="当日券", url=url, applyStart=None, applyEnd=None)
        offer = dict(url=url, ticketType="会場当日券（注釈付き指定席）", applicationStatus="observed",
                     applicationDisplayMode="notice-only", ticketNotice="17:00整列開始。")
        entity = {k: expected[k] for k in ("group", "eventDate", "startTime")}
        state = {"observations": [{"expectedOffers": [expected]}]}
        def missing(candidate, **edits):
            event = dict(entity, offers=[candidate], **edits)
            return audit(state, {"publicEvents": [event]}, today=date(2026, 12, 18))["missingOffers"]
        self.assertEqual([], missing(offer))
        for edits in ({"applicationDisplayMode": "application"}, {"url": url + "0"},
                      {"ticketNotice": ""}, {"applyStart": "2026-12-18T17:00"}):
            self.assertEqual([expected], missing(dict(offer, **edits)))
        for edits in ({"eventDate": "2026-12-19"}, {"startTime": "19:00"}, {"group": "CANDY TUNE"}):
            self.assertEqual([expected], missing(offer, **edits))

    def test_kawacolle_second_upgrade_requires_both_fc_and_organizer_provenance(self):
        fc = "https://kawaiilab.asobisystem.com/news/detail/99565"
        organizer = "https://tgc.girlswalker.com/kawacolle/#sec_ticket"
        expected = dict(group="KAWAII LAB.合同", eventDate="2027-01-10", startTime="14:00",
                        url=fc, ticketType="アップグレード抽選",
                        applyStart="2026-12-18T18:00", applyEnd="2026-12-20T23:59")
        offer = dict(url=organizer, applicationWindowSource=organizer, deadlineSource=organizer,
                     applicationWindowVerified=True, deadlineVerified=True,
                     ticketType="アップグレード抽選 第2弾（KAWAII LAB. FC先行購入者・未取得者限定）",
                     applyStart=expected["applyStart"], applyEnd=expected["applyEnd"])
        entity = dict(group=expected["group"], eventDate=expected["eventDate"], startTime="14:00", urls=[fc])
        state = {"observations": [{"expectedOffers": [expected]}]}
        def missing(candidate, **edits):
            row = dict(entity, offers=[candidate], **edits)
            return audit(state, {"publicEvents": [row]}, today=date(2026, 12, 18))["missingOffers"]
        self.assertEqual([], missing(offer))
        self.assertEqual([expected], missing(offer, urls=[]))
        self.assertEqual([expected], missing(offer, startTime="15:00"))
        for edits in ({"deadlineVerified": False}, {"applyEnd": "2026-12-21T23:59"},
                      {"applicationWindowSource": fc}, {"url": fc}, {"ticketType": "一般発売"}):
            self.assertEqual([expected], missing(dict(offer, **edits)))

        direct = dict(offer,
                      sourceRowId="known-kawacolle-shizuoka-20270110-upgrade-round-2",
                      url="https://kawaiilab.asobisystem.com/feature/a97f221cbd9315c5922ebd72334186da?_normalbrowse_=1",
                      applicationWindowSource=fc, deadlineSource=fc, urls=[fc, organizer])
        self.assertEqual([], missing(direct))
        self.assertEqual([expected], missing(direct, eventDate="2027-01-09"))
        for edits in ({"urls": [fc]}, {"url": direct["url"] + "0"},
                      {"sourceRowId": "other-reception"}, {"deadlineSource": organizer},
                      {"applyEnd": "2026-12-21T23:59"}):
            self.assertEqual([expected], missing(dict(direct, **edits)))

    def test_tokyo_counter_time_is_verified_after_the_official_correction(self):
        article = "https://candytune.asobisystem.com/news/detail/98831"
        expected = {"group": "CANDY TUNE", "eventDate": "2026-12-08",
                    "startTime": "19:00", "ticketType": "当日券",
                    "applyStart": "2026-12-08T13:30", "url": article}
        offer = {"ticketType": "当日券（会場先着）", "url": article,
                 "applicationDisplayMode": "notice-only", "applicationWindowVerified": True,
                 "applyStart": "2026-12-08T13:30"}
        entity = {"group": "CANDY TUNE", "eventDate": "2026-12-08",
                  "startTime": "19:00", "offers": [offer]}
        state = {"observations": [{"expectedOffers": [expected]}]}
        today = date(2026, 12, 8)
        self.assertEqual([], audit(state, {"publicEvents": [entity]}, today=today)["missingOffers"])
        self.assertEqual([expected], audit(state, {"publicEvents": [dict(entity, eventDate="2026-12-09")]},
                                          today=today)["missingOffers"])
        offer["applyStart"] = "2026-12-08T17:30"
        self.assertEqual([expected], audit(state, {"publicEvents": [entity]}, today=today)["missingOffers"])

    def fixture(self):
        expected = {"group": "FRUITS ZIPPER", "eventDate": "2099-11-14",
                    "ticketType": "リセール", "applyStart": "2099-11-12T10:00",
                    "applyEnd": "2099-11-13T23:59", "url": "https://fruitszipper.asobisystem.com/news/detail/88139"}
        entity = {"group": expected["group"], "eventDate": expected["eventDate"],
                  "urls": [expected["url"]], "offers": [{"provider": "resale", "ticketType": "公式リセール",
                  "applyStart": expected["applyStart"], "applyEnd": expected["applyEnd"]}]}
        return {"observations": [{"expectedOffers": [expected]}]}, {"publicEvents": [entity]}

    def test_schedule_only_official_announcement_is_not_missing_ticket(self):
        state = {"observations": [{"expectedOffers": [
            {"group": "FRUITS ZIPPER", "eventDate": "2099-01-19",
             "ticketType": "現在受付なし", "url": "https://fruitszipper.asobisystem.com/news/detail/new"}
        ]}]}
        report = audit(state, {"publicEvents": []})
        self.assertEqual([], report["missingOffers"])
        self.assertEqual("ok", report["status"])

    def test_verified_resale_label_alias_is_represented(self):
        state, payload = self.fixture()
        report = audit(state, payload)
        self.assertEqual("ok", report["status"])
        self.assertEqual(1, report["representedOffers"])

    def test_joint_external_entity_represents_participant_offer(self):
        state, payload = self.fixture()
        payload["publicEvents"][0]["group"] = "KAWAII LAB.合同"
        payload["publicEvents"][0]["participants"] = ["FRUITS ZIPPER", "CANDY TUNE"]
        report = audit(state, payload)
        self.assertEqual("ok", report["status"])
        self.assertEqual(1, report["representedOffers"])

    def test_source_backed_date_only_deadline_matches_explicit_end_of_day(self):
        source = "https://morestar.asobisystem.com/news/detail/96004"
        expected = {
            "group": "MORE STAR", "eventDate": "2099-12-13", "startTime": "16:00",
            "ticketType": "アップグレード抽選", "applyStart": "2099-11-12T18:00",
            "applyEnd": "2099-11-19", "url": source,
        }
        entity = {
            "group": "KAWAII LAB.合同", "participants": ["MORE STAR"],
            "eventDate": "2099-12-13", "startTime": "16:00", "urls": [source],
            "offers": [{
                "ticketType": "アップグレード抽選", "applyStart": "2099-11-12T18:00",
                "applyEnd": "2099-11-19T23:59", "url": source,
            }],
        }
        state = {"observations": [{"expectedOffers": [expected]}]}
        self.assertEqual([], audit(state, {"publicEvents": [entity]})["missingOffers"])

        wrong_time = copy.deepcopy(entity)
        wrong_time["offers"][0]["applyEnd"] = "2099-11-19T20:00"
        self.assertEqual(1, len(audit(state, {"publicEvents": [wrong_time]})["missingOffers"]))

        wrong_source = copy.deepcopy(entity)
        wrong_source["urls"] = []
        wrong_source["offers"][0]["url"] = "https://example.com/other"
        self.assertEqual(1, len(audit(state, {"publicEvents": [wrong_source]})["missingOffers"]))

    def test_joint_nonparticipant_date_still_represents_group_fc_sales_route(self):
        source = "https://sweetsteady.asobisystem.com/news/detail/93737"
        expected = {
            "group": "SWEET STEADY", "eventDate": "2099-04-03",
            "startTime": "17:00", "ticketType": "SWEET STEADY FC先行",
            "applyStart": "2098-10-26T12:00", "applyEnd": "2098-11-09T23:59",
            "url": source,
        }
        entity = {
            "group": "KAWAII LAB.合同", "eventDate": expected["eventDate"],
            "startTime": expected["startTime"],
            "participants": ["FRUITS ZIPPER", "CANDY TUNE", "CUTIE STREET", "MORE STAR"],
            "offers": [{
                "ticketType": expected["ticketType"],
                "applyStart": expected["applyStart"], "applyEnd": expected["applyEnd"],
                "url": source, "applicationWindowSource": source,
            }],
        }
        state = {"observations": [{"expectedOffers": [expected]}]}
        report = audit(state, {"publicEvents": [entity]})
        self.assertEqual([], report["missingOffers"])
        self.assertEqual(1, report["representedOffers"])

        unrelated = copy.deepcopy(entity)
        unrelated["offers"][0]["url"] = "https://example.com/not-the-official-article"
        unrelated["offers"][0]["applicationWindowSource"] = unrelated["offers"][0]["url"]
        self.assertEqual(1, len(audit(state, {"publicEvents": [unrelated]})["missingOffers"]))

    def test_verified_central_fc_label_alias_is_represented(self):
        expected = {
            "group": "SWEET STEADY", "eventDate": "2099-03-04",
            "startTime": "18:30", "ticketType": "KAWAII LAB. FC先行",
            "applyStart": "2098-10-16T12:00", "applyEnd": "2098-10-26T23:59",
            "url": "https://kawaiilab.asobisystem.com/news/detail/92955",
        }
        state = {"observations": [{"expectedOffers": [expected]}]}
        entity = {
            "group": expected["group"], "eventDate": expected["eventDate"],
            "startTime": expected["startTime"], "urls": [expected["url"]],
            "offers": [{"ticketType": "FC先行", "applyStart": expected["applyStart"],
                        "applyEnd": expected["applyEnd"]}],
        }
        report = audit(state, {"publicEvents": [entity]})
        self.assertEqual("ok", report["status"])
        self.assertEqual(1, report["representedOffers"])

        wrong_source = copy.deepcopy(entity)
        wrong_source["urls"] = ["https://sweetsteady.asobisystem.com/news/detail/other"]
        self.assertEqual(1, len(audit(state, {"publicEvents": [wrong_source]})["missingOffers"]))

        distinct_window = copy.deepcopy(entity)
        distinct_window["offers"][0]["applyStart"] = "2098-10-17T12:00"
        self.assertEqual(1, len(audit(state, {"publicEvents": [distinct_window]})["missingOffers"]))

    def test_verified_group_prefixed_fc_label_alias_is_represented(self):
        source = "https://sweetsteady.asobisystem.com/news/detail/96996"
        expected = {
            "group": "SWEET STEADY", "eventDate": "2099-02-28",
            "startTime": "19:00", "ticketType": "SWEET STEADY FC先行",
            "applyStart": "2098-11-24T20:00", "applyEnd": "2098-11-30T23:59",
            "url": source,
        }
        state = {"observations": [{"expectedOffers": [expected]}]}
        entity = {
            "group": expected["group"], "eventDate": expected["eventDate"],
            "startTime": expected["startTime"], "urls": [source],
            "offers": [{
                "ticketType": "FC先行", "applyStart": expected["applyStart"],
                "applyEnd": expected["applyEnd"], "url": source,
            }],
        }
        self.assertEqual([], audit(state, {"publicEvents": [entity]})["missingOffers"])

        wrong_source = copy.deepcopy(entity)
        wrong_source["urls"] = []
        wrong_source["offers"][0]["url"] = "https://example.com/other"
        self.assertEqual(1, len(audit(state, {"publicEvents": [wrong_source]})["missingOffers"]))

        distinct_window = copy.deepcopy(entity)
        distinct_window["offers"][0]["applyEnd"] = "2098-11-29T23:59"
        self.assertEqual(1, len(audit(state, {"publicEvents": [distinct_window]})["missingOffers"]))

    def test_verified_same_day_ticket_detail_is_represented(self):
        source = "https://candytune.asobisystem.com/news/detail/94161"
        expected = {
            "group": "CANDY TUNE", "eventDate": "2099-10-27",
            "startTime": "18:30", "ticketType": "当日券",
            "applyStart": "2099-10-27T17:30", "applyEnd": None,
            "url": source,
        }
        entity = {
            "group": expected["group"], "eventDate": expected["eventDate"],
            "startTime": expected["startTime"],
            "offers": [{
                "ticketType": "当日券（注釈付き指定席・会場販売）",
                "applyStart": expected["applyStart"], "applyEnd": None,
                "url": source, "applicationWindowVerified": True,
            }],
        }
        state = {"observations": [{"expectedOffers": [expected]}]}
        self.assertEqual([], audit(state, {"publicEvents": [entity]})["missingOffers"])

        wrong_source = copy.deepcopy(entity)
        wrong_source["offers"][0]["url"] = "https://example.com/other"
        self.assertEqual(1, len(audit(state, {"publicEvents": [wrong_source]})["missingOffers"]))

        unverified = copy.deepcopy(entity)
        unverified["offers"][0]["applicationWindowVerified"] = False
        self.assertEqual(1, len(audit(state, {"publicEvents": [unverified]})["missingOffers"]))

        changed_window = copy.deepcopy(entity)
        changed_window["offers"][0]["applyStart"] = "2099-10-27T18:00"
        self.assertEqual(1, len(audit(state, {"publicEvents": [changed_window]})["missingOffers"]))

    def test_verified_upgrade_with_eligibility_is_same_offer_only_for_exact_notice(self):
        url = "https://kawaiilab.asobisystem.com/news/detail/98314"
        expected = {
            "group": "KAWAII LAB.合同", "eventDate": "2099-01-10", "startTime": "14:00",
            "ticketType": "アップグレード抽選", "applyStart": "2098-12-05T18:00",
            "applyEnd": "2098-12-11T23:59", "url": url,
        }
        offer = {**expected, "ticketType": "アップグレード抽選（先行購入者限定）",
                 "applicationWindowVerified": True}
        entity = {**expected, "offers": [offer]}
        state = {"observations": [{"expectedOffers": [expected]}]}
        self.assertEqual([], audit(state, {"publicEvents": [entity]})["missingOffers"])
        for overrides in (
            {"url": "https://kawaiilab.asobisystem.com/news/detail/other"},
            {"applyEnd": "2098-12-12T23:59"},
            {"applicationWindowVerified": False},
            {"ticketType": "別のアップグレード抽選"},
        ):
            changed = {**entity, "offers": [{**offer, **overrides}]}
            self.assertEqual([expected], audit(state, {"publicEvents": [changed]})["missingOffers"])

    def test_verified_sweet_winter_fc_deadline_replaces_event_date_misparse(self):
        announcement = "https://sweetsteady.asobisystem.com/news/detail/87795"
        feature = "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026"
        expected = {
            "group": "SWEET STEADY", "eventDate": "2026-11-13", "startTime": "18:30",
            "ticketType": "SWEET STEADY FC先行", "applyStart": "2026-08-23T20:00",
            "applyEnd": "2026-11-13", "url": announcement,
        }
        entity = {
            "group": "SWEET STEADY", "eventDate": "2026-11-13", "startTime": "18:30",
            "urls": [feature, announcement],
            "offers": [{
                "ticketType": "SWEET STEADY FC先行",
                "applyStart": "2026-08-23T20:00", "applyEnd": "2026-09-13T23:59",
                "url": feature, "urls": [feature, announcement],
                "applicationWindowVerified": True, "deadlineVerified": True,
            }],
        }
        self.assertTrue(_verified_replacement_represented(expected, [entity]))

        wrong_deadline = copy.deepcopy(entity)
        wrong_deadline["offers"][0]["applyEnd"] = "2026-09-14T23:59"
        self.assertFalse(_verified_replacement_represented(expected, [wrong_deadline]))

    def test_alias_does_not_hide_real_missing_or_changed_offer(self):
        state, payload = self.fixture()
        for field, value in (("applyEnd", "2099-11-13T20:00"), ("provider", "pia"), ("ticketType", "FC先行")):
            changed = copy.deepcopy(payload)
            changed["publicEvents"][0]["offers"][0][field] = value
            self.assertEqual(1, len(audit(state, changed)["missingOffers"]), field)
        payload["publicEvents"][0]["urls"] = []
        self.assertEqual(1, len(audit(state, payload)["missingOffers"]))

    def test_generic_schedule_ticket_is_represented_by_verified_special_event_offer(self):
        expected = {
            "group": "MORE STAR", "eventDate": "2099-11-03", "startTime": "10:00",
            "ticketType": "チケット受付", "applyStart": "2099-10-23T21:00",
            "applyEnd": "2099-10-27T23:59",
            "url": "https://morestar.asobisystem.com/live_information/detail/46447",
        }
        entity = {
            "group": "MORE STAR", "eventDate": "2099-11-03", "startTime": "10:00",
            "entityType": "special-event", "urls": [expected["url"]],
            "offers": [{
                "ticketType": "対象商品予約（参加権付き・先着／予約受付）",
                "applyStart": expected["applyStart"], "applyEnd": expected["applyEnd"],
                "applicationWindowVerified": True,
            }],
        }
        state = {"observations": [{"expectedOffers": [expected]}]}
        self.assertEqual([], audit(state, {"publicEvents": [entity]})["missingOffers"])

        wrong_source = copy.deepcopy(entity)
        wrong_source["urls"] = ["https://morestar.asobisystem.com/live_information/detail/other"]
        self.assertEqual(1, len(audit(state, {"publicEvents": [wrong_source]})["missingOffers"]))

        unverified = copy.deepcopy(entity)
        unverified["offers"][0]["applicationWindowVerified"] = False
        self.assertEqual(1, len(audit(state, {"publicEvents": [unverified]})["missingOffers"]))

        changed_window = copy.deepcopy(entity)
        changed_window["offers"][0]["applyEnd"] = "2099-10-27T20:00"
        self.assertEqual(1, len(audit(state, {"publicEvents": [changed_window]})["missingOffers"]))

    def test_other_day_or_start_time_is_not_the_same_performance(self):
        state, payload = self.fixture()
        payload["publicEvents"][0]["eventDate"] = "2099-11-15"
        self.assertEqual(1, len(audit(state, payload)["missingOffers"]))
        payload["publicEvents"][0]["eventDate"] = "2099-11-14"
        state["observations"][0]["expectedOffers"][0]["startTime"] = "18:00"
        payload["publicEvents"][0]["startTime"] = "13:00"
        self.assertEqual(1, len(audit(state, payload)["missingOffers"]))

    def test_source_failure_still_degrades_even_if_every_offer_is_present(self):
        state, payload = self.fixture()
        state["failureCount"] = 1
        self.assertEqual("degraded", audit(state, payload)["status"])
