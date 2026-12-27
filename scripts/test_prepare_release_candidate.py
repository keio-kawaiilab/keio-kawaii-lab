import unittest
from datetime import datetime

import prepare_release_candidate as prep


class PrepareReleaseCandidateTests(unittest.TestCase):
    NOW = datetime.fromisoformat("2026-08-27T19:00:00+09:00")

    def test_final_external_publication_merges_restored_piafest_schedule_shadow(self):
        from apply_known_schedule_corrections import _upsert_piafes_okinawa_day_one
        from normalize_external_event_public_view import normalize_public_events
        known, _ = _upsert_piafes_okinawa_day_one([], include_missing=True)
        shadow = dict(id="restored-index", group="FRUITS ZIPPER", eventDate="2027-04-17",
                      title="ぴあふぇす in OKINAWA 2027~琉球海遊祭~", ticketType="現在受付なし",
                      url="https://fruitszipper.asobisystem.com/live_information/detail/48551")
        day_two = dict(shadow, id="different-day", eventDate="2027-04-18")
        shadow.update(ticketType="チケット受付", applyStart="2027-12-10T18:00", applyEnd="2027-12-21T23:59")
        rows, _ = normalize_public_events([shadow, *known, day_two])
        self.assertEqual(2, len(rows))
        event, = [r for r in rows if r["eventDate"] == "2027-04-17"]
        self.assertEqual(["FRUITS ZIPPER", "CUTIE STREET"], event["participants"])
        self.assertIn(shadow["url"], event["urls"])
        self.assertEqual(2, len(event["offers"]))
        offers = {o["url"].rsplit("=", 1)[-1]: o for o in event["offers"]}
        self.assertEqual({"56544", "18620"}, set(offers))
        self.assertEqual("2026-12-21T23:59", offers["56544"]["applyEnd"])
        self.assertEqual(("2026-12-25T18:00", "2027-01-18T23:59", "2027-01-20T18:00"),
                         (offers["18620"]["applyStart"], offers["18620"]["applyEnd"],
                          offers["18620"]["resultDate"]))
        self.assertIn(day_two, rows)

    def test_yui_publication_upgrades_collector_generic_fc_round(self):
        now = datetime.fromisoformat("2026-12-10T19:00:00+09:00")
        show = dict(group="FRUITS ZIPPER", title="櫻井優衣 2nd ソロコンサート",
                    eventDate="2027-02-04", venue="東京国際フォーラム", eventScope="external")
        news = "https://fruitszipper.asobisystem.com/news/detail/98611"
        rows = [dict(show, id="official-schedule", sourceType="official-schedule",
                     url="https://fruitszipper.asobisystem.com/live_information/detail/48487"),
                dict(show, id="official-fc", sourceType="official", ticketType="FC先行", url=news,
                     applyStart="2026-12-10T18:00", applyEnd="2026-12-14T23:59")]
        candidate = {"events": rows}
        for _ in range(2):
            candidate, _ = prep.prepare(candidate, candidate, now)
            offers = [o for e in candidate["events"] for o in [e, *(e.get("offers") or [])]
                      if o.get("applyStart") == "2026-12-10T18:00"]
            offer, = offers
            self.assertEqual(news, offer["deadlineSource"])
            self.assertIn("同行者も年会費コース", offer["ticketType"])
            self.assertIn("/feature/ea34", offer["url"])

    def test_online_viewing_link_survives_two_publish_preparations(self):
        now = datetime.fromisoformat("2026-12-10T15:10:00+09:00")
        day = "2026-12-10"
        first = "https://sukisuki-shop.com/goods/6500000005934"
        second = "https://sukisuki-shop.com/goods/6500000005936"
        viewer = "https://www.youtube.com/watch?v=5AsLFJdaSeI"
        prototype = dict(group="SWEET STEADY", title="白石まゆみ 生誕 オンライン特典会",
                         eventDate=day, startTime="15:00", venue="オンライン（SUKISUKI）",
                         eventCategory="online-benefit", sourceType="sukisuki",
                         primarySource="sukisuki", ticketProvider="sukisuki")
        candidate = {"events": [
            dict(prototype, id="lottery", url=first, ticketType="オンライン特典会・抽選販売",
                 applyStart="2026-11-30T15:00", applyEnd="2026-12-01T23:59"),
            dict(prototype, id="bingo", url=second, ticketType="オンライン特典会・先着販売",
                 applyStart="2026-12-09T15:00", applyEnd=day + "T15:00"),
        ]}
        for _ in range(2):
            candidate, _ = prep.prepare(candidate, candidate, now)
            entity, = [e for e in candidate["events"] if e.get("title") == prototype["title"]]
            self.assertEqual(viewer, entity["url"])
            self.assertEqual("オンライン（SWEET STEADY YouTube）", entity["venue"])
            self.assertEqual({first, second}, {o["url"] for o in entity["offers"]})
            self.assertEqual(day + "T15:00", next(o["applyEnd"] for o in entity["offers"] if o["url"] == second))

    def test_dual_official_sources_keep_the_reissued_christmas_lottery(self):
        from prepare_release_candidate import withdrawn_sukisuki_snapshot
        official = "https://fruitszipper.asobisystem.com/live_information/detail/"
        event = dict(group="FRUITS ZIPPER", sourceType="sukisuki", eventCategory="online-benefit",
                     url="https://sukisuki-shop.com/goods/6500000005940", urls=[official+"48370", official+"48371"],
                     applyStart="2026-12-05T21:00", applyEnd="2026-12-06T23:59",
                     schedule=[dict(date=d, startTime="15:00") for d in ("2026-12-17", "2026-12-18")])
        self.assertFalse(withdrawn_sukisuki_snapshot(event))
        self.assertTrue(withdrawn_sukisuki_snapshot(dict(event, urls=[official+"48370"])))
        self.assertTrue(withdrawn_sukisuki_snapshot(dict(event, applyStart="2026-12-05T12:00")))

    def test_withdrawn_sukisuki_snapshot_is_not_restored_but_reissue_can_publish(self):
        now = datetime.fromisoformat("2026-12-05T16:55:00+09:00")
        event = {
            "id": "withdrawn", "sourceType": "sukisuki", "eventCategory": "online-benefit",
            "group": "FRUITS ZIPPER", "title": "FRUITS ZIPPER クリスマス オンライン特典会",
            "url": "https://sukisuki-shop.com/goods/6500000005940", "eventDate": "2026-12-17",
            "applyStart": "2026-12-05T16:00", "applyEnd": "2026-12-06T23:59",
            "startTime": "12:00", "venue": "オンライン（SUKISUKI）",
        }
        carried = dict(event, sourceStale=True)
        out, report = prep.prepare({"events": [event]}, {"events": [carried], "publicEvents": [carried]}, now)
        self.assertEqual([], out["events"])
        self.assertEqual([], out["publicEvents"])
        self.assertEqual(["withdrawn"], report["withdrawnSukisukiPreviousRowIdsExcluded"])
        out, _ = prep.prepare({"events": [event]}, {"events": [event]}, now)
        self.assertEqual(["withdrawn"], [r["id"] for r in out["events"]])

    def test_guard_rejection_survives_later_field_reintroduction(self):
        row = {
            "id": "rejected",
            "ticketType": "年会費コース会員先行",
            "applicationStatus": "open",
            "applyStart": "2026-10-09T12:00",
            "applyEnd": "2026-10-14T23:59",
            "applicationWindowVerified": True,
            "applicationWindowSource": "https://cutiestreet.asobisystem.com/news/detail/92297",
            "ticketGuardRejected": True,
            "ticketGuardReason": "upgrade notice cannot support an annual-fee ticket sale",
        }
        rows, changed = prep.quarantine_guard_rejected_rows([row])
        self.assertEqual(1, changed)
        self.assertEqual("現在受付なし", rows[0]["ticketType"])
        self.assertEqual("none", rows[0]["applicationStatus"])
        self.assertIsNone(rows[0]["applyStart"])
        self.assertIsNone(rows[0]["applyEnd"])
        self.assertEqual("schedule-only", rows[0]["applicationDisplayMode"])
        self.assertNotIn("applicationWindowVerified", rows[0])
        self.assertNotIn("applicationWindowSource", rows[0])

    def test_dedupes_same_id_and_keeps_richer_row(self):
        thin = {"id": "same", "group": "X", "title": "A", "eventDate": "2026-09-01", "sourceType": "derived"}
        rich = {
            "id": "same", "group": "X", "title": "A", "eventDate": "2026-09-01",
            "sourceType": "official-special", "venue": "Hall", "url": "https://example.com/a",
        }
        rows, removed = prep.dedupe_ids([thin, rich])
        self.assertEqual(removed, 1)
        self.assertEqual(rows[0]["sourceType"], "official-special")

    def test_duplicate_official_fc_rows_same_article_and_window_are_one(self):
        url = "https://kawaiilab.asobisystem.com/news/detail/92964"
        base = {
            "group": "CANDY TUNE", "eventDate": "2026-12-16",
            "startTime": "19:00", "primarySource": "official",
            "url": url, "applyStart": "2026-10-17T18:00",
            "applyEnd": "2026-10-22T23:59",
        }
        canonical = {**base, "id": "original", "ticketType": "FC先行",
                     "urls": [url, "https://candytune.asobisystem.com/live_information/detail/45891"]}
        duplicate = {**base, "id": "recollected", "ticketType": "KAWAII LAB. FC先行"}
        distinct_round = {**base, "id": "round2", "ticketType": "FC2次先行"}
        distinct_window = {**base, "id": "later", "ticketType": "FC先行",
                           "applyStart": "2026-10-23T18:00"}
        distinct_show = {**base, "id": "evening", "ticketType": "FC先行",
                         "startTime": "20:00"}
        rows, removed = prep.dedupe_official_fc_offers(
            [duplicate, canonical, distinct_round, distinct_window, distinct_show]
        )
        self.assertEqual(len(rows), 4)
        self.assertEqual(removed, ["recollected"])
        self.assertEqual(rows[0]["id"], "original")
        self.assertIn("https://candytune.asobisystem.com/live_information/detail/45891", rows[0]["urls"])

    def test_different_source_and_group_are_not_deduplicated(self):
        common = {"ticketType": "FC先行", "group": "MORE STAR",
                  "eventDate": "2026-11-25", "startTime": "18:00",
                  "applyStart": "2026-10-17T18:00", "applyEnd": "2026-10-25T23:59",
                  "url": "https://morestar.asobisystem.com/news/detail/92107"}
        rows, removed = prep.dedupe_official_fc_offers([
            {**common, "id": "official", "primarySource": "official"},
            {**common, "id": "not-official", "primarySource": "eplus"},
            {**common, "id": "other-group", "group": "CUTIE STREET", "primarySource": "official"},
        ])
        self.assertEqual(len(rows), 3)
        self.assertFalse(removed)

    def test_schedule_only_special_is_normalized_from_official_news(self):
        event = {
            "id": "x", "group": "CANDY TUNE", "title": "大特典会", "eventCategory": "large-benefit",
            "ticketType": "現在受付なし", "applicationStatus": "none", "eventDate": "2026-09-05",
            "url": "https://candytune.asobisystem.com/news/detail/99999",
            "sourceType": "derived",
        }
        normalized, changed = prep.normalize_special(event)
        self.assertTrue(changed)
        self.assertEqual(normalized["sourceType"], "official-special")
        self.assertEqual(normalized["specialDetailsStatus"], "awaiting-details")
        self.assertEqual(normalized["applicationDisplayMode"], "schedule-only")

    def test_physical_benefit_title_repairs_online_retailer_venue(self):
        event = {
            "id": "osaka-benefit",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET大特典会＠インテックス大阪【1部・3部・6部】",
            "eventCategory": "large-benefit",
            "eventDate": "2026-12-06",
            "venue": "オンライン（SUKISUKI）",
            "schedule": [{"date": "2026-12-06", "venue": "オンライン（SUKISUKI）"}],
            "venues": ["オンライン（SUKISUKI）"],
        }

        normalized, changed = prep.normalize_special(event)

        self.assertTrue(changed)
        self.assertEqual("インテックス大阪", normalized["venue"])
        self.assertEqual("インテックス大阪", normalized["schedule"][0]["venue"])
        self.assertEqual(["インテックス大阪"], normalized["venues"])

    def test_joint_entity_drops_same_window_official_schedule_shadow(self):
        source = "https://morestar.asobisystem.com/live_information/detail/46447"
        offer = {
            "provider": "hmv", "applyStart": "2026-10-23T21:00",
            "applyEnd": "2026-10-27T23:59", "url": "https://img.hmv.co.jp/more/",
            "urls": [source, "https://img.hmv.co.jp/more/"],
        }
        entity = {
            "id": "joint", "entityType": "special-event", "eventCategory": "large-benefit",
            "group": "KAWAII LAB.合同", "participants": ["CUTIE STREET", "MORE STAR"],
            "eventDate": "2026-11-03", "url": "https://cutiestreet.asobisystem.com/news/detail/1",
            "urls": [source], "offers": [offer],
        }
        shadow = {
            "id": "shadow", "group": "MORE STAR",
            "title": "MORE STAR 大特典@パシフィコ横浜展示ホールD",
            "eventDate": "2026-11-03", "applyStart": "2026-10-23T21:00",
            "applyEnd": "2026-10-27T23:59", "url": source,
        }
        rows, removed = prep.drop_redundant_official_schedule_shadows([entity, shadow])
        self.assertEqual(["joint"], [row["id"] for row in rows])
        self.assertEqual(["shadow"], removed)

    def test_distinct_reception_window_is_not_dropped_as_shadow(self):
        source = "https://morestar.asobisystem.com/live_information/detail/46447"
        entity = {
            "id": "joint", "entityType": "special-event", "eventCategory": "large-benefit",
            "group": "KAWAII LAB.合同", "participants": ["MORE STAR"],
            "eventDate": "2026-11-03", "urls": [source],
            "offers": [{"applyStart": "2026-10-23T21:00", "applyEnd": "2026-10-27T23:59", "urls": [source]}],
        }
        second_round = {
            "id": "round-2", "group": "MORE STAR", "title": "MORE STAR 大特典@横浜",
            "eventDate": "2026-11-03", "applyStart": "2026-10-28T21:00",
            "applyEnd": "2026-10-29T23:59", "url": source,
        }
        rows, removed = prep.drop_redundant_official_schedule_shadows([entity, second_round])
        self.assertEqual(2, len(rows))
        self.assertFalse(removed)

    def test_release_news_replaces_abbreviated_official_schedule_shadow(self):
        entity = {
            "id": "release", "entityType": "special-event",
            "eventCategory": "release-event", "group": "CUTIE STREET",
            "eventDate": "2026-11-08",
            "venue": "石川県 イオンモール白山 平面B駐車場 特設ステージ",
            "title": "1stアルバム発売記念リリースイベント",
            "url": "https://cutiestreet.asobisystem.com/news/detail/95087",
            "offers": [],
        }
        shadow = {
            "id": "schedule", "group": "CUTIE STREET",
            "title": "ミニライブ&お渡し会 @イオンモール白山 平面駐車場",
            "eventDate": "2026-11-08",
            "venue": "石川県 イオンモール白山 平面駐車場",
            "url": "https://cutiestreet.asobisystem.com/live_information/detail/45466",
            "sourceType": "official-schedule",
        }

        rows, removed = prep.drop_redundant_official_schedule_shadows([entity, shadow])

        self.assertEqual(["release"], [row["id"] for row in rows])
        self.assertEqual(["schedule"], removed)

    def test_release_detail_merges_stale_parking_lot_placeholder(self):
        common = {
            "group": "CUTIE STREET", "eventCategory": "release-event",
            "eventDate": "2026-11-08", "ticketType": "現在受付なし",
            "applicationStatus": "none", "sourceType": "official-special",
            "primarySource": "official",
        }
        stale = {
            **common, "id": "stale", "title": "CUTIE STREET リリースイベント",
            "venue": "【リリースイベント】石川県 イオンモール白山 平面駐車場",
            "url": "https://cutiestreet.asobisystem.com/", "sourceStale": True,
        }
        detail = {
            **common, "id": "detail", "title": "1stアルバム発売記念リリースイベント",
            "venue": "石川県 イオンモール白山 平面B駐車場 特設ステージ",
            "startTime": "14:30",
            "url": "https://cutiestreet.asobisystem.com/news/detail/95087",
        }

        prepared, report = prep.prepare(
            {"events": [stale]}, {"events": [detail]}, self.NOW,
        )

        releases = [row for row in prepared["events"] if row.get("eventCategory") == "release-event"]
        self.assertEqual(1, len(releases))
        self.assertEqual("14:30", releases[0].get("startTime"))
        self.assertEqual(0, report["physicalEventInvariant"]["remainingDuplicateCount"])

    def test_generic_official_offer_is_removed_when_sales_offer_has_same_window_and_source(self):
        source = "https://morestar.asobisystem.com/live_information/detail/46447"
        event = {
            "id": "joint", "entityType": "special-event", "eventCategory": "large-benefit",
            "offers": [
                {"sourceRowId": "hmv", "provider": "hmv", "applyStart": "2026-10-23T21:00", "applyEnd": "2026-10-27T23:59", "urls": [source, "https://img.hmv.co.jp/more/"]},
                {"sourceRowId": "raw", "provider": "official", "ticketType": "チケット受付", "applyStart": "2026-10-23T21:00", "applyEnd": "2026-10-27T23:59", "url": source},
            ],
        }
        rows, removed = prep.drop_redundant_special_offers([event])
        self.assertEqual(["hmv"], [offer["sourceRowId"] for offer in rows[0]["offers"]])
        self.assertEqual(["raw"], removed)

    def test_expired_playguide_row_is_not_retained(self):
        event = {
            "group": "CANDY TUNE", "title": "Tour", "ticketType": "抽選 プレリク",
            "ticketProvider": "eplus", "applicationStatus": "open",
            "applyEnd": "2026-08-25T23:59", "eventDate": "2026-10-01",
            "url": "https://eplus.jp/sf/detail/1",
        }
        self.assertFalse(prep.should_retain_previous(event, self.NOW.date()))

    def test_future_no_reception_row_is_retained_even_with_playguide_url(self):
        event = {
            "group": "SWEET STEADY", "title": "Festival", "ticketType": "現在受付なし",
            "applicationStatus": "none", "eventDate": "2026-10-04",
            "url": "https://eplus.jp/sf/detail/1",
        }
        self.assertTrue(prep.should_retain_previous(event, self.NOW.date()))

    def test_missing_future_official_row_is_retained_stale(self):
        old = {
            "id": "old1", "group": "SWEET STEADY", "title": "Festival",
            "ticketType": "現在受付なし", "applicationStatus": "none",
            "eventDate": "2026-10-04", "sourceType": "official-schedule",
            "url": "https://sweetsteady.asobisystem.com/live_information/detail/123",
        }
        prepared, report = prep.prepare({"events": [old]}, {"events": []}, self.NOW)
        self.assertEqual(report["retainedPreviousRows"], 1)
        self.assertTrue(prepared["events"][0]["sourceStale"])

    def test_malformed_lawson_admission_band_is_not_restored(self):
        old = {
            "id": "lawson-admission-band", "group": "FRUITS ZIPPER",
            "title": "KAWAII CLOSET 2026", "eventDate": "2027-01-11",
            "venue": "~ 01.21 木曜日 東京都 hmv museum 渋谷 ★当日券:1/11~21 入場分",
            "ticketProvider": "lawson", "applicationStatus": "none",
            "url": "https://l-tike.com/event/mevent/?mid=778536",
        }

        prepared, report = prep.prepare(
            {"events": [old]}, {"events": [old], "publicEvents": [old]}, self.NOW
        )

        self.assertEqual([], prepared["events"])
        self.assertEqual([], prepared["publicEvents"])
        self.assertEqual(1, report["invalidLawsonAdmissionBandCandidateRowsRemoved"])
        self.assertEqual(1, report["invalidLawsonAdmissionBandPreviousRowsRemoved"])
        self.assertEqual(1, report["invalidLawsonAdmissionBandPublicRowsRemoved"])
        old_dot = {**old, "id": "lawson-dot-admission-band", "eventDate": "2026-12-28",
                   "venue": "・ 12.29 火曜日 愛知県 hmv museum 栄 ★当日券:12/19~29 入場分"}
        prepared, report = prep.prepare(
            {"events": [old_dot]}, {"events": [old_dot], "publicEvents": [old_dot]}, self.NOW
        )
        self.assertEqual([], prepared["events"])
        self.assertEqual([], prepared["publicEvents"])
        self.assertEqual(1, report["invalidLawsonAdmissionBandCandidateRowsRemoved"])
        self.assertEqual(1, report["invalidLawsonAdmissionBandPreviousRowsRemoved"])
        self.assertEqual(1, report["invalidLawsonAdmissionBandPublicRowsRemoved"])


    def test_first_tour_retention_drops_only_the_fabricated_mirror_window(self):
        url = "https://morestar.asobisystem.com/live_information/detail/48831"
        fake = {
            "id": "mirror", "group": "MORE STAR", "title": "MORE STAR 1st TOUR 2027〈愛知公演〉",
            "sourceType": "auto", "sourceChannel": "official-continuous", "url": url,
            "eventDate": "2027-06-22", "venue": "DIAMOND HALL", "ticketType": "FC先行",
            "applyStart": "2027-12-22T23:59", "applyEnd": "2028-06-22",
        }
        verified = {**fake, "id": "official", "applyStart": "2026-12-14T19:00",
                    "applyEnd": "2026-12-22T23:59"}
        self.assertFalse(prep.is_false_more_star_first_tour_window(verified))
        out, report = prep.prepare({"events": [fake]},
                                   {"events": [fake, verified], "publicEvents": [fake, verified]},
                                   self.NOW)
        self.assertEqual(["official"], [row["id"] for row in out["events"]])
        self.assertNotIn("mirror", [row["id"] for row in out["publicEvents"]])
        self.assertEqual(["mirror"], report["falseMoreStarFirstTourWindowIdsExcluded"])

    def test_verified_out_of_scope_source_is_not_restored_by_retention(self):
        url = "https://kawaiilab.asobisystem.com/live_information/detail/47302"
        old = {
            "id": "mates-only-neutral",
            "group": "KAWAII LAB.",
            "title": "らぶちゃんと!vol.4@浅草花劇場",
            "eventDate": "2026-12-06",
            "url": url,
            "urls": [url],
        }
        candidate = {"events": [], "outOfScopeScheduleUrls": [url]}

        prepared, report = prep.prepare({"events": [old]}, candidate, self.NOW)

        self.assertEqual(prepared["events"], [])
        self.assertEqual(report["outOfScopePreviousRowsExcluded"], 1)
        self.assertEqual(report["outOfScopePreviousRowIds"], ["mates-only-neutral"])

    def test_old_retailer_special_card_is_not_retained_when_offer_is_rediscovered(self):
        goods = "https://sukisuki-shop.com/goods/6500000005609"
        old = {
            "id": "old-retailer-card", "group": "CUTIE STREET",
            "title": "CUTIE STREET 大特典会＠インテックス大阪【事前抽選会】",
            "eventCategory": "large-benefit", "eventDate": "2026-12-06",
            "venue": "インテックス大阪", "ticketType": "現在受付なし",
            "applicationStatus": "none", "urls": [goods],
        }
        current = {
            "id": "official-offer", "group": "CUTIE STREET",
            "title": "12/6 CUTIE STREET大特典会 事前抽選会",
            "eventCategory": "large-benefit", "eventDate": "2026-12-06",
            "venue": "インテックス大阪 3号館", "mergeAsOfferOnly": True,
            "url": "https://cutiestreet.asobisystem.com/news/detail/96212",
            "urls": ["https://cutiestreet.asobisystem.com/news/detail/96212", goods],
        }

        prepared, report = prep.prepare({"events": [old]}, {"events": [current]}, self.NOW)

        self.assertEqual(0, report["retainedPreviousRows"])
        self.assertNotIn("old-retailer-card", {row.get("id") for row in prepared["events"]})

    def test_dec20_confirmed_broadcast_facts_survive_the_release_boundary(self):
        day = "2026-12-20"
        def entity(ident, group, title, start, goods):
            url = f"https://sukisuki-shop.com/goods/650000000{goods}"
            venue = "オンライン（SUKISUKI）"
            return dict(id=ident, group=group, title=title, eventDate=day, eventDates=[day],
                        eventCategory="online-benefit", eventScope="kawaii-lab", venue=venue,
                        startTime=start, schedule=[dict(date=day, startTime=start, venue=venue)],
                        entityType="special-event", specialEventEntityVersion=1, url=url,
                        sourceType="sukisuki", primarySource="sukisuki",
                        ticketType="現在受付なし", offers=[dict(sourceRowId=str(goods),
                        sourceGroup=group, provider="sukisuki", ticketProvider="sukisuki", url=url, urls=[url],
                        ticketType="オンライン特典会・先着販売", applyStart="2026-12-18T17:00",
                        applicationStatus="open", applyEnd=day+"T18:00")])
        more = entity("special-e77874535cd54629", "MORE STAR",
                      "MORE STAR クリスマス オンライン特典会", "10:30", 5949)
        candy = entity("special-bbba30600c15f3e2", "CANDY TUNE",
                       "福山梨乃 生誕 オンライン特典会", "17:00", 6015)
        output, report = prep.prepare({}, {"events": [more, candy]},
                                      datetime.fromisoformat(day+"T17:45:00+09:00"))
        rows = {r["id"]: r for r in output["events"]}
        self.assertEqual(rows[more["id"]]["schedule"][0]["endTime"], "16:45:07")
        updated = rows[candy["id"]]
        self.assertEqual(updated["schedule"][0]["startTime"], "17:30")
        self.assertEqual(updated["schedule"][0]["endTime"], "20:30:29")
        self.assertEqual(updated["offers"][0]["applyEnd"], day+"T18:00")
        self.assertTrue(updated["publicViewingArchive"]["url"].endswith("TSMfT-jHQwE"))
        self.assertEqual(report["knownScheduleCorrections"]["dec20OnlineBenefitTimesReconciled"], 2)

    def test_different_ticket_providers_are_never_semantically_collapsed(self):
        base = {
            "group": "CANDY TUNE", "title": "CANDY TUNE", "ticketType": "抽選 プレリク",
            "applicationStatus": "open", "applyStart": "2026-08-21T12:00",
            "applyEnd": "2026-08-31T23:59", "eventDate": "2026-10-08",
        }
        lawson = dict(base, ticketProvider="lawson", url="https://l-tike.com/order/?gLcode=1")
        eplus = dict(base, ticketProvider="eplus", url="https://eplus.jp/sf/detail/1")
        self.assertNotEqual(prep.semantic_key(lawson), prep.semantic_key(eplus))

    def test_active_lawson_rows_survive_eplus_only_candidate(self):
        old = {
            "id": "lawson-old", "group": "CANDY TUNE", "title": "CANDY TUNE",
            "ticketType": "抽選 プレリク", "ticketProvider": "lawson", "applicationStatus": "open",
            "applyStart": "2026-08-21T12:00", "applyEnd": "2026-08-31T23:59",
            "eventDate": "2026-10-08", "url": "https://l-tike.com/order/?gLcode=1",
        }
        current = {
            "id": "eplus-current", "group": "CANDY TUNE", "title": "CANDY TUNE",
            "ticketType": "抽選 プレリク", "ticketProvider": "eplus", "applicationStatus": "open",
            "applyStart": "2026-08-21T12:00", "applyEnd": "2026-08-31T23:59",
            "eventDate": "2026-10-08", "url": "https://eplus.jp/sf/detail/1",
        }
        prepared, report = prep.prepare({"events": [old]}, {"events": [current]}, self.NOW)
        self.assertEqual(report["retainedPreviousRows"], 1)
        self.assertEqual({row.get("ticketProvider") for row in prepared["events"]}, {"lawson", "eplus"})

    def test_explicit_joint_special_remains_one_joint_event_when_group_rows_arrive(self):
        title = "CANDY TUNE／SWEET STEADY 発売記念大特典会"
        shared = {
            "eventCategory": "large-benefit",
            "title": title,
            "eventTitle": title,
            "ticketType": "現在受付なし",
            "applicationStatus": "none",
            "eventDate": "2026-09-22",
            "venue": "東京流通センター 第二展示場Fホール",
            "startTime": "10:00",
            "sourceType": "official-special",
            "primarySource": "official",
            "specialDetailsStatus": "awaiting-details",
            "applicationDisplayMode": "schedule-only",
            "eventScope": "kawaii-lab",
        }
        stale_joint = {
            **shared,
            "id": "joint-old",
            "group": "KAWAII LAB.合同",
            "participants": ["CANDY TUNE", "SWEET STEADY"],
            "sourceStale": True,
            "url": "https://candytune.asobisystem.com/news/detail/1",
        }
        candy = {
            **shared,
            "id": "candy-current",
            "group": "CANDY TUNE",
            "url": "https://candytune.asobisystem.com/news/detail/1",
        }
        sweet = {
            **shared,
            "id": "sweet-current",
            "group": "SWEET STEADY",
            "url": "https://sweetsteady.asobisystem.com/news/detail/2",
        }

        prepared, report = prep.prepare(
            {"events": [stale_joint, candy, sweet]},
            {"events": [stale_joint, candy, sweet]},
            self.NOW,
        )

        matching = [
            event
            for event in prepared["events"]
            if event.get("eventDate") == "2026-09-22"
            and "発売記念大特典会" in str(event.get("title") or "")
        ]
        self.assertEqual(1, len(matching))
        event = matching[0]
        self.assertEqual("KAWAII LAB.合同", event.get("group"))
        self.assertEqual(
            {"CANDY TUNE", "SWEET STEADY"},
            set(event.get("participants") or []),
        )
        self.assertGreaterEqual(report["supersededStaleJointRowsRemoved"], 1)

    def test_joint_special_stays_until_all_participant_rows_are_present(self):
        base = {
            "eventCategory": "large-benefit",
            "title": "合同大特典会",
            "eventDate": "2026-09-22",
            "venue": "東京流通センター",
            "ticketType": "現在受付なし",
            "applicationStatus": "none",
            "sourceType": "official-special",
            "specialDetailsStatus": "awaiting-details",
            "applicationDisplayMode": "schedule-only",
            "eventScope": "kawaii-lab",
        }
        joint = {
            **base,
            "id": "joint",
            "group": "KAWAII LAB.合同",
            "participants": ["CANDY TUNE", "SWEET STEADY"],
            "sourceStale": True,
            "url": "https://candytune.asobisystem.com/news/detail/1",
        }
        candy = {
            **base,
            "id": "candy",
            "group": "CANDY TUNE",
            "url": "https://candytune.asobisystem.com/news/detail/1",
        }

        kept, dropped = prep.drop_superseded_stale_joint_specials([joint, candy])

        self.assertEqual([], dropped)
        self.assertIn("KAWAII LAB.合同", {row.get("group") for row in kept})

    def test_retained_singleton_official_x_row_is_folded_into_series(self):
        shared = "https://x.com/MORE_STAR_/status/2093324279639392675"
        title = "『サマーゴー！！/WITH KAWAII論』発売記念リリースイベント"
        aggregate = {
            "id": "aggregate",
            "group": "MORE STAR",
            "title": title,
            "eventTitle": title,
            "displayTitle": title,
            "eventCategory": "release-event",
            "ticketType": "現在受付なし",
            "applicationStatus": "none",
            "eventDate": "2027-01-03",
            "eventEndDate": "2027-02-04",
            "eventDates": ["2027-01-03", "2027-02-04"],
            "eventCount": 2,
            "schedule": [
                {"date": "2027-01-03", "venue": "テラスモール松戸"},
                {"date": "2027-02-04", "venue": "animate hall BLACK"},
            ],
            "venue": "複数会場（全2公演）",
            "url": shared,
            "urls": [shared],
            "sourceType": "derived",
            "sourceChannel": "official-x",
            "primarySource": "official",
        }
        previous_singleton = {
            "id": "singleton",
            "group": "MORE STAR",
            "title": title,
            "eventTitle": title,
            "displayTitle": title,
            "eventCategory": "release-event",
            "ticketType": "現在受付なし",
            "applicationStatus": "none",
            "eventDate": "2027-02-05",
            "venue": "テラスモール松戸",
            "url": shared,
            "urls": [shared],
            "sourceType": "official-social",
            "sourceChannel": "official-x",
            "primarySource": "official",
        }

        prepared, report = prep.prepare(
            {"events": [aggregate, previous_singleton]},
            {"events": [aggregate]},
            self.NOW,
        )

        self.assertEqual(1, len(prepared["events"]))
        merged = prepared["events"][0]
        # Canonical public entities intentionally get a deterministic `special-*`
        # ID. Identity is the real event, not whichever source row happened to be
        # selected as the representative during this refresh.
        self.assertEqual("special-event", merged["entityType"])
        self.assertTrue(str(merged["id"]).startswith("special-"))
        self.assertEqual("2027-02-05", merged["eventEndDate"])
        self.assertIn("2027-02-05", merged["eventDates"])
        self.assertEqual("official-social", merged["sourceType"])
        self.assertEqual("official-x", merged["sourceChannel"])
        self.assertEqual("official", merged["primarySource"])
        self.assertEqual("awaiting-details", merged["specialDetailsStatus"])
        self.assertEqual("schedule-only", merged["applicationDisplayMode"])
        self.assertEqual(1, report["officialXRowsCollapsed"])
        self.assertEqual(0, report["physicalEventInvariant"]["remainingDuplicateCount"])

    def test_legacy_multidate_release_bundle_is_replaced_by_separate_current_dates(self):
        title = "CANDY TUNE 4thシングル発売記念リリースイベント"
        previous = {
            "events": [{
                "id": "special-legacy",
                "group": "CANDY TUNE",
                "title": title,
                "eventTitle": title,
                "displayTitle": title,
                "eventCategory": "release-event",
                "entityType": "special-event",
                "specialEventEntityVersion": 1,
                "ticketType": "現在受付なし",
                "applicationStatus": "none",
                "eventDate": "2026-09-27",
                "eventEndDate": "2026-09-30",
                "eventDates": ["2026-09-27", "2026-09-30"],
                "schedule": [
                    {"date": "2026-09-27", "venue": "セブンパークアリオ柏 屋外スマイルパーク", "startTime": "17:00"},
                    {"date": "2026-09-30", "venue": "イオンモール幕張新都心", "startTime": "18:00"},
                ],
                "venue": "複数会場（全2公演）",
                "sourceType": "official-special",
                "primarySource": "official",
                "urls": [
                    "https://candytune.asobisystem.com/news/detail/90320",
                    "https://candytune.asobisystem.com/news/detail/90321",
                ],
                "offers": [],
            }]
        }
        candidate = {
            "events": [
                {
                    "id": "fresh-927",
                    "group": "CANDY TUNE",
                    "title": title,
                    "eventTitle": title,
                    "displayTitle": title,
                    "eventCategory": "release-event",
                    "ticketType": "商品購入電子整理券（先着）",
                    "ticketProvider": "kawaii-store",
                    "applicationStatus": "open",
                    "applyStart": "2026-09-26T21:00",
                    "applyEnd": "2026-09-27T10:00",
                    "eventDate": "2026-09-27",
                    "venue": "セブンパークアリオ柏 屋外スマイルパーク",
                    "startTime": "17:00",
                    "url": "https://candytune.asobisystem.com/news/detail/90320",
                    "sourceType": "official-special",
                },
                {
                    "id": "fresh-930",
                    "group": "CANDY TUNE",
                    "title": title,
                    "eventTitle": title,
                    "displayTitle": title,
                    "eventCategory": "release-event",
                    "ticketType": "商品購入電子整理券（先着）",
                    "ticketProvider": "kawaii-store",
                    "applicationStatus": "open",
                    "applyStart": "2026-09-29T21:00",
                    "applyEnd": "2026-09-30T10:00",
                    "eventDate": "2026-09-30",
                    "venue": "イオンモール幕張新都心",
                    "startTime": "18:00",
                    "url": "https://candytune.asobisystem.com/news/detail/90321",
                    "sourceType": "official-special",
                },
            ]
        }

        prepared, report = prep.prepare(previous, candidate, self.NOW)
        releases = [row for row in prepared["events"] if row.get("eventCategory") == "release-event"]

        self.assertEqual(len(releases), 2)
        self.assertEqual(len({row["id"] for row in releases}), 2)
        self.assertEqual({tuple(row.get("eventDates") or [row.get("eventDate")]) for row in releases}, {
            ("2026-09-27",),
            ("2026-09-30",),
        })
        self.assertGreaterEqual(report["supersededLegacyReleaseSeriesRemoved"], 1)

    def test_retained_duplicate_official_resale_is_merged_before_release(self):
        feature_url = "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026"
        previous = {"events": [{
            "id": "old-auto-resale",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -「CANDY CIRCUS」公演 リセールサービスのお知らせ",
            "ticketType": "リセール",
            "eventDate": "2026-12-08",
            "venue": "東京・東京ガーデンシアター",
            "startTime": "19:00",
            "applyStart": "2026-12-06T10:00",
            "applyEnd": "2026-12-07T23:59",
            "url": feature_url,
            "urls": [feature_url, "https://candytune.asobisystem.com/news/detail/88212"],
            "sourceType": "auto",
            "primarySource": "official",
        }]}
        candidate = {"events": [{
            "id": "official-resale",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 -AUTUMN- CANDY CIRCUS",
            "ticketType": "公式リセール",
            "eventDate": "2026-12-08",
            "venue": "東京都 東京ガーデンシアター",
            "applyStart": "2026-12-06T10:00",
            "applyEnd": "2026-12-07T23:59",
            "url": feature_url,
            "urls": [feature_url, "https://kawaiilab.asobisystem.com/news/detail/88214"],
            "sourceType": "resale-official",
            "primarySource": "official",
        }]}

        prepared, report = prep.prepare(previous, candidate, self.NOW)
        resales = [
            row for row in prepared["events"]
            if row.get("eventDate") == "2026-12-08"
            and prep.sanitizer.is_resale_event(row)
        ]
        self.assertEqual(1, len(resales))
        self.assertEqual("公式リセール", resales[0]["ticketType"])
        self.assertEqual(1, report["duplicateOfficialResaleWindowsRemoved"])

    def test_observation_clock_only_does_not_advance_public_updated_at(self):
        previous = {
            "updatedAt": "2026-08-27T18:00:00+09:00",
            "events": [{
                "id": "same",
                "group": "CANDY TUNE",
                "title": "Tour",
                "eventDate": "2026-10-01",
                "sourceObservedAt": "2026-08-27T18:00:00+09:00",
            }],
        }
        candidate = {
            "events": [{
                "id": "same",
                "group": "CANDY TUNE",
                "title": "Tour",
                "eventDate": "2026-10-01",
                "sourceObservedAt": "2026-08-27T19:00:00+09:00",
            }],
        }
        prepared, report = prep.prepare(previous, candidate, self.NOW)
        self.assertFalse(report["eventPayloadChanged"])
        self.assertEqual("2026-08-27T18:00:00+09:00", prepared["updatedAt"])
        self.assertEqual("2026-08-27T19:00:00+09:00", prepared["checkedAt"])

    def test_real_event_change_advances_public_updated_at(self):
        previous = {
            "updatedAt": "2026-08-27T18:00:00+09:00",
            "events": [{
                "id": "same",
                "group": "CANDY TUNE",
                "title": "Tour",
                "eventDate": "2026-10-01",
                "venue": "Old Hall",
            }],
        }
        candidate = {
            "events": [{
                "id": "same",
                "group": "CANDY TUNE",
                "title": "Tour",
                "eventDate": "2026-10-01",
                "venue": "New Hall",
            }],
        }
        prepared, report = prep.prepare(previous, candidate, self.NOW)
        self.assertTrue(report["eventPayloadChanged"])
        self.assertEqual("2026-08-27T19:00:00+09:00", prepared["updatedAt"])
        self.assertEqual("2026-08-27T19:00:00+09:00", prepared["checkedAt"])


if __name__ == "__main__":
    unittest.main()
