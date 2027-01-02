import unittest
from pathlib import Path

import archive_ticket_history as mod


class ArchiveTicketHistoryTests(unittest.TestCase):
    def test_japan_jam_first_draw_links_to_ticket_terms_not_the_lineup(self):
        from apply_known_schedule_corrections import _attach_japan_jam_first_round as attach
        registry = mod.load_json(Path(mod.__file__).resolve().parents[1] / mod.REGISTRY_PATH)
        artist = "https://cutiestreet.asobisystem.com/live_information/detail/48842"
        ticket = "https://japanjam.jp/2027/ticket/"
        now = "2027-01-02T07:00:00+09:00"
        performance = dict(group="CUTIE STREET", eventDate="2027-05-01", title="『JAPAN JAM 2027』",
                           venue="千葉県 千葉市蘇我スポーツ公園", eventScope="external", url=artist)
        attach([performance])
        offer, = performance["offers"]
        observation = mod.snapshot_window(offer)
        old = dict(id="original", group=performance["group"], eventDate=performance["eventDate"],
                   eventTitle=performance["title"], ticketType="第1次抽選先行", ticketProvider="official",
                   sourceKey="group-official", sourceUrl=artist, observedWindows=[observation],
                   applyStart="2026-12-18T15:00", applyEnd="2026-12-21T16:00", firstSeenAt="2026-12-18T15:08:59+09:00")
        history = {"entries": [old]}
        # The direct organizer source must be usable even if the current
        # performance no longer carries the expired ticket window.
        live = {"publicEvents": [performance]}
        for payload in ({}, live, live):
            history = mod.archive_payload(payload, history, registry, now)
            entry, = history["entries"]
            self.assertEqual((ticket, "japan-jam-2027"), (entry["sourceUrl"], entry["sourceKey"]))
            self.assertEqual(("original", old["firstSeenAt"]), (entry["id"], entry["firstSeenAt"]))
            self.assertIn(observation, entry["observedWindows"])
        self.assertEqual(artist, performance["url"])
        self.assertEqual(("2026-12-24T16:00", "2026-12-28T16:00"), (entry["resultDate"], entry["paymentEnd"]))
        fresh, = mod.archive_payload(live, {}, registry, now)["entries"]
        self.assertEqual(ticket, fresh["sourceUrl"])
        self.assertTrue(fresh["publishable"] and fresh["flowEligible"])
        self.assertIsNone(mod.source_key_for_url("https://japanjam.jp/2027/", registry))
        for different in (dict(eventDate="2027-05-02"), dict(group="MORE STAR"),
                          dict(ticketType="別受付"), dict(applyEnd="2026-12-21T18:00")):
            row, = mod.archive_payload({}, {"entries": [{**old, **different}]}, registry, now)["entries"]
            self.assertEqual(artist, row["sourceUrl"])

    def test_japan_jam_reapplying_first_draw_keeps_other_round_on_same_page(self):
        from apply_known_schedule_corrections import _attach_japan_jam_first_round as attach
        ticket = "https://japanjam.jp/2027/ticket/"
        # The organizer mentions the next round but has not specified its
        # dates. This stand-in checks identity, not an invented sale period.
        other = dict(sourceRowId="other-round", ticketType="第2次抽選先行", url=ticket)
        event = dict(group="CUTIE STREET", eventDate="2027-05-01", title="『JAPAN JAM 2027』",
                     venue="千葉県 千葉市蘇我スポーツ公園", offers=[other],
                     url="https://cutiestreet.asobisystem.com/live_information/detail/48842")
        self.assertEqual(1, attach([event]))
        self.assertEqual(0, attach([event]))
        self.assertIn(other, event["offers"])
        self.assertEqual(2, len(event["offers"]))
        self.assertNotIn("startTime", event)

    def test_hawaii_ticket_packages_are_separate_completed_draws(self):
        import backfill_ticket_history_oneoffs as backfill
        root = Path(mod.__file__).resolve().parents[1]
        registry = backfill.load(root / backfill.REGISTRY_PATH)
        fixtures = backfill.load(root / backfill.SOURCE_PATH)
        series, = [s for s in fixtures["series"] if s["key"] == "asobiexpo-hawaii-20270308"]
        payload = {"series": [series]}
        self.assertEqual([], backfill.validate(payload, registry))
        now = "2027-01-01T17:00:00+09:00"
        history, stats = backfill.merge(payload, {}, now)
        self.assertEqual(6, stats["added"])
        self.assertEqual(0, backfill.merge(payload, history, now)[1]["added"])
        kept = mod.archive_payload({}, history, registry, now)["entries"]
        self.assertEqual(6, len(kept))
        base = "https://www.jtb.co.jp/entertainment/tour/2027/asobiexpo27"
        for slug, start, end, result in [
            ("first", "08-31T12:00", "09-13T23:59", "09-18T15:00"),
            ("second", "10-05T18:00", "10-18T23:59", "10-23T15:00"),
            ("third", "11-20T15:00", "11-29T23:59", "12-04T12:00"),
        ]:
            for suffix, kind in [("", "FC"), ("_kr", "Weverse")]:
                url = f"{base}{suffix}/{slug}.php"
                row, = [r for r in kept if r["sourceUrl"] == url]
                self.assertIn(kind, row["ticketType"])
                self.assertTrue(row["publishable"] and row["flowEligible"])
                self.assertEqual("2027-03-08", row["eventDate"])
                self.assertEqual(["2026-" + t for t in (start, end, result)],
                                 [row[k] for k in ("applyStart", "applyEnd", "resultDate")])
                # The end of the results viewing period is not a payment deadline.
                self.assertIsNone(row.get("paymentEnd"))
        for invalid in (base + "/unverified.php", base + "/first.php?other=1", base + "_kr/"):
            self.assertIsNone(backfill.mapped_source(invalid, registry))
        self.assertTrue(backfill.validate({"series": [dict(series, phases=[
            dict(series["phases"][0], sourceUrl=base + "/other.php")])]}, registry))

    def test_oshogatsu_pia_premium_not_hidden_by_simultaneous_fc(self):
        import backfill_ticket_history_oneoffs as backfill
        root = Path(mod.__file__).resolve().parents[1]
        registry = backfill.load(root / backfill.REGISTRY_PATH)
        fixtures = backfill.load(root / backfill.SOURCE_PATH)
        series, = [s for s in fixtures["series"] if s["key"] == "fruits-zipper-oshogatsu-2027"]
        payload = {"series": [series]}
        self.assertEqual([], backfill.validate(payload, registry))
        dates = ["2027-01-16", "2027-01-17"]
        begin, end = "2026-12-21T12:00", "2026-12-23T23:59"
        history = {"entries": [
            dict(id=day, eventDate=day, group="FRUITS ZIPPER", ticketProvider="official",
                 ticketType="FC有料会員先行（年会費・月会費）", applyStart=begin, applyEnd=end)
            for day in dates
        ]}
        now = "2027-01-01T18:00:00+09:00"
        history, stats = backfill.merge(payload, history, now)
        self.assertEqual(2, stats["added"])
        self.assertEqual(0, backfill.merge(payload, history, now)[1]["added"])
        self.assertEqual(4, len(history["entries"]))
        for day in dates:
            row, = [x for x in history["entries"] if x["eventDate"] == day and x["ticketProvider"] == "pia"]
            self.assertEqual(("いち早プレリザーブ", begin, end),
                             (row["ticketType"], row["applyStart"], row["applyEnd"]))
            self.assertTrue(row["publishable"] and row["flowEligible"])
            self.assertEqual("https://fruitszipper.asobisystem.com/feature/6243358789a6e80cb74bd2f37e755a85",
                             row["sourceUrl"])
            self.assertIn("https://t.pia.jp/pia/event/event.do?eventBundleCd=b2672984", row["evidenceUrls"])
            self.assertIsNone(row.get("resultDate"))  # Do not reuse the next draw's Jan 8 result.

    def test_fifth_tour_preserve_valid_rounds_without_old_fastest_alias(self):
        # Pia 44981 calls Dec 2-17 プレリザーブ. The November draw is 38202.
        registry = mod.load_json(Path(mod.__file__).resolve().parents[1] / mod.REGISTRY_PATH)
        pia = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd="
        base = dict(group="KAWAII LAB.合同", eventTitle="KAWAII LAB. 5th ANNIVERSARY TOUR",
                    ticketProvider="pia", sourceKey="pia", sourceUrl=pia + "44981", flowEligible=True,
                    publishable=True, applyStart="2026-12-02T12:00", applyEnd="2026-12-17T23:59",
                    resultDate="2026-12-24T18:00", ticketType="プレイガイド最速先行")
        dates = ("01-30", "01-31", "02-13", "02-14", "02-20", "02-21", "03-20", "03-21", "04-03", "04-04")
        rows = []
        for day in dates:
            old = dict(base, eventDate="2027-" + day, id="old-" + day)
            rows.extend([old, dict(old, id="correct-" + day, ticketType="プレリザーブ"),
                         dict(old, id="first-" + day, sourceUrl=pia + "38202", applyStart="2026-11-19T12:00",
                              applyEnd="2026-11-29T23:59", resultDate="2026-12-04T18:00"),
                         dict(old, id="second-" + day, sourceUrl=pia + "58655", ticketType="2次プレリザーブ",
                              applyStart="2026-12-21T12:00", applyEnd="2027-01-05T23:59", resultDate="2027-01-13T18:00")])
        history = {"entries": rows}
        for _ in range(2):
            history = mod.archive_payload({}, history, registry, "2027-01-01T14:00:00+09:00")
            by_id = {r["id"]: r for r in history["entries"]}
            self.assertEqual(set(by_id), {r["id"] for r in rows})
            for row in rows:
                retained = by_id[row["id"]]
                expected = not row["id"].startswith("old-")
                self.assertEqual((retained["publishable"], retained["flowEligible"]), (expected, expected))
                self.assertEqual(retained["ticketType"], row["ticketType"])
                self.assertEqual(retained["resultDate"], row["resultDate"])
        for other in (dict(sourceUrl=pia + "449810"), dict(ticketProvider="lawson"),
                      dict(eventDate="2027-04-17"), dict(applyEnd="2026-12-19T23:59")):
            row = dict(rows[0], **other)
            self.assertEqual(mod.retract_known_upgrade_misclassification(row), row)

    def test_budokan_first_draw_deadline_only_alias_keeps_original_observation(self):
        # The feature and Pia 53546 both show 12/12 18:00 to 12/21 23:59.
        feature = "https://sweetsteady.asobisystem.com/feature/sweetsteady_3rdanniversarylive_NipponBudokan"
        seller = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=53546"
        cutoff = "2026-12-21T23:59"
        entry = dict(id="old", group="SWEET STEADY", eventDate="2027-03-04", startTime="18:30",
                     eventTitle="『SWEET STEADY 3rd ANNIVERSARY LIVE』", venue="日本武道館",
                     ticketType="プレリザーブ", ticketProvider="pia", applyStart=None, applyEnd=cutoff,
                     windowCompleteness="end-only", sourceKey="group-official", sourceUrl=feature,
                     observedWindows=[dict(applyStart=None, applyEnd=cutoff)], publishable=True, flowEligible=True)
        direct = dict(entry, id="pia", sourceKey="pia", sourceUrl=seller, applyStart="2026-12-12T18:00",
                      windowCompleteness="full")
        registry = mod.load_json(Path(mod.__file__).resolve().parents[1] / mod.REGISTRY_PATH)
        result = {"entries": [entry, direct]}
        for _ in range(2):
            result = mod.archive_payload({}, result, registry, "2027-01-01T13:00:00+09:00")
            rows = {r["id"]: r for r in result["entries"]}
            self.assertEqual(set(rows), {"old", "pia"})
            old = rows["old"]
            self.assertEqual(old["observedWindows"], entry["observedWindows"])
            self.assertEqual((old["sourceUrl"], old["windowEvidenceUrl"]), (feature, seller))
            self.assertEqual(old["windowCompleteness"], "full")
            self.assertEqual({(r["ticketProvider"], r["ticketType"], r["applyStart"], r["applyEnd"])
                              for r in rows.values()}, {("pia", "プレリザーブ", "2026-12-12T18:00", cutoff)})
        for change in (dict(ticketType="2次プレリザーブ"), dict(eventDate="2027-03-05"),
                       dict(ticketProvider="lawson"), dict(applyEnd="2027-01-12T23:59"),
                       dict(sourceUrl=feature + "-other"), dict(startTime="12:00")):
            other = dict(entry, **change)
            self.assertEqual(mod.retract_known_upgrade_misclassification(other), other)

    def test_irc_organizer_feed_archives_all_rounds_without_evening_agestock(self):
        from apply_known_schedule_corrections import _upsert_irc_2027_spring

        # https://idolrunwaycollection.jp/#tickets, official IRC 2027 SS JSON.
        source = "https://idolrunwaycollection.jp/assets/data/tickets.json"
        registry = mod.load_json(Path(mod.__file__).resolve().parents[1] / mod.REGISTRY_PATH)
        shows, _ = _upsert_irc_2027_spring([], include_missing=True)
        now = "2027-01-01T12:00:00+09:00"
        history = mod.archive_payload({"publicEvents": shows}, {}, registry, now)
        rows = history["entries"]
        self.assertEqual(len(rows), 8)
        self.assertTrue(all(r["eventDate"] == "2027-03-07" and r["startTime"] == "12:00"
                            and r["sourceUrl"] == source and r["publishable"] and r["flowEligible"]
                            for r in rows))
        self.assertEqual((rows[0]["ticketType"], rows[0]["applyStart"], rows[0]["applyEnd"]),
                         ("YOAKE SPACE会員先行（抽選）", "2026-12-14T17:00", "2026-12-31T23:59"))
        self.assertEqual(sum("アップグレード" in r["ticketType"] for r in rows), 4)
        self.assertEqual(sum(r["applyEnd"] is None for r in rows), 1)
        self.assertIsNone(mod.source_key_for_url(source.replace("tickets.json", "other.json"), registry))
        self.assertEqual(len(mod.archive_payload({"publicEvents": shows}, history, registry, now)["entries"]), 8)

    def test_shizuoka_jan9_parallel_channels_and_sold_out_extra_sale(self):
        # Organizer: https://tgc.girlswalker.com/shizuoka/2027/ticket/
        # ticket board 16467: 追加販売＜先着＞, Sold out, until 1/8 23:59.
        ticket = "https://tgc.girlswalker.com/shizuoka/2027/ticket/"
        registry = mod.load_json(Path(mod.__file__).resolve().parents[1] / mod.REGISTRY_PATH)
        self.assertIsNone(mod.source_key_for_url(ticket+"other", registry))
        show = dict(group="KAWAII LAB.合同", eventDate="2027-01-09", startTime="14:00",
                    title="SDGs推進 TGC しずおか 2027 by TOKYO GIRLS COLLECTION",
                    url="https://fruitszipper.asobisystem.com/live_information/detail/47463",
                    eventScope="external", offers=[])
        live = {"publicEvents": [show]}
        now = "2027-01-01T10:00:00+09:00"
        for other in (dict(show, eventDate="2027-01-10"), dict(show, group="CUTIE STREET"),
                      dict(show, url=ticket+"other"), dict(show, startTime="15:00")):
            self.assertEqual([], mod.archive_payload({"publicEvents": [other]}, {}, registry, now)["entries"])
        show["offers"] = [dict(url=ticket, ticketType="一般販売（先着・TGC CARD会員限定）",
                               ticketProvider="tgc-card", applicationStatus="ended",
                               applicationWindowVerified=True, applyStart="2026-10-24T10:00")]
        archive = {}
        for _ in range(2):
            archive = mod.archive_payload(live, archive, registry, now)
            rows = archive["entries"]
            self.assertEqual(len(rows), 11)
            self.assertTrue(all(r["sourceUrl"] == ticket and r["publishable"] and r["flowEligible"] for r in rows))
            self.assertTrue(all(r["eventTitle"] == "SDGs推進 TGC しずおか 2027" for r in rows))
            self.assertEqual(sum(r["applyStart"] == "2026-08-22T10:00" for r in rows), 2)
            self.assertEqual(sum(r["resultDate"] == "2026-11-10T15:00" for r in rows), 2)
            extra, = [r for r in rows if "追加販売" in r["ticketType"]]
            self.assertEqual((extra["applyStart"], extra["applyEnd"], extra["applicationStatus"]),
                             ("2026-12-26T10:00", "2027-01-08T23:59", "sold_out"))
            self.assertEqual(len(show["offers"]), 1)

    def test_more_star_deadline_is_not_a_second_opening(self):
        # 47281: "販売期間：〜12/13(日)23:59"; Pia 2643345/001 started on Dec 7.
        row = dict(id="legacy", group="MORE STAR", eventDate="2026-12-14", ticketType="一般発売",
                   sourceUrl="https://morestar.asobisystem.com/live_information/detail/47281",
                   applyStart="2026-12-13T23:59", applyEnd=None, flowEligible=True, publishable=True)
        archive = {"entries": [row]}
        for _ in range(2):
            archive = mod.archive_payload({}, archive, self.registry, "2027-01-01T10:00:00+09:00")
            saved, = archive["entries"]
            self.assertFalse(saved["flowEligible"] or saved["publishable"])
            self.assertEqual((saved["id"], saved["applyStart"]), ("legacy", row["applyStart"]))
        for valid in [dict(row, applyStart="2026-12-07T18:00", applyEnd=row["applyStart"]),
                      dict(row, sourceUrl=row["sourceUrl"]+"1"), dict(row, ticketType="配信券")]:
            self.assertEqual(valid, mod.retract_known_upgrade_misclassification(valid))

    def test_cutie_korea_package_has_artist_evidence_separate_from_melon(self):
        from apply_known_schedule_corrections import _attach_cutie_korea_ticket_offers
        self.registry["hostRules"]["cutiestreet.asobisystem.com"] = "group-official"
        show = dict(group="CUTIE STREET", eventDate="2027-01-23", title="CUTIE STREET Live in Korea",
                    url="https://cutiestreet.asobisystem.com/live_information/detail/42855")
        archive = {}
        for _ in range(2):
            _attach_cutie_korea_ticket_offers([show])
            archive = mod.archive_payload({"publicEvents": [show]}, archive, self.registry,
                                          "2027-01-01T10:00:00+09:00")
            self.assertEqual(len(archive["entries"]), 4)
            package, = [x for x in archive["entries"] if x["ticketProvider"] == "JTB"]
            self.assertTrue(package["publishable"] and package["flowEligible"])
            self.assertEqual(package["sourceUrl"], "https://cutiestreet.asobisystem.com/news/detail/88578")
            self.assertEqual((package["applyStart"],package["applyEnd"],package["resultDate"],package["paymentEnd"]),
                             ("2026-08-28T12:00","2026-09-06T23:59","2026-09-10T12:00","2026-09-15T23:59"))
            self.assertEqual(sum(x["ticketProvider"] == "Melon Ticket" for x in archive["entries"]), 2)

    def test_concert_index_cannot_create_presales_after_the_show(self):
        # Each MORE STAR schedule page repeats the first date in the tour,
        # after a deadline-only line. NEWS 98312 gives the full FC window.
        ms = "https://morestar.asobisystem.com/live_information/detail/"
        fz = "https://fruitszipper.asobisystem.com/live_information/detail/"
        rows = [("MORE STAR", ms + detail, "FC先行", "2027-06-22", "2027-12-22T23:59", "2028-06-22")
                for detail in ("48831", "48832", "48833")]
        rows += [
            ("FRUITS ZIPPER", fz+"48551", "チケット受付", "2027-04-17", "2027-12-10T18:00", "2027-12-21T23:59"),
            ("FRUITS ZIPPER", fz+"47619", "チケット受付", "2027-01-10", "2027-11-17T18:00", "2027-11-22T23:59"),
        ]
        for group, source, ticket, day, start, end in rows:
            row = dict(id="legacy", group=group, sourceKey="group-official", sourceUrl=source,
                       ticketType=ticket, eventDate=day, applyStart=start, applyEnd=end,
                       publishable=True, flowEligible=True)
            archive = {"entries": [row]}
            for _ in range(2):
                archive = mod.archive_payload({}, archive, self.registry, "2027-01-01T09:00:00+09:00")
                saved, = archive["entries"]
                self.assertFalse(saved["flowEligible"])
                self.assertFalse(saved["publishable"])
                self.assertEqual(("legacy", day, start, end),
                                 (saved["id"],saved["eventDate"],saved["applyStart"],saved["applyEnd"]))
            for other in (dict(row, sourceUrl=source+'9'), dict(row, applyStart=start.replace('2027','2026')),
                          dict(row, ticketType='PPV視聴券'), dict(row, eventDate='2027-08-10')):
                self.assertEqual(other, mod.retract_known_upgrade_misclassification(other))

    def test_tour_first_show_and_start_only_fragments_are_not_another_round(self):
        ss = "https://sweetsteady.asobisystem.com/news/detail/"
        kl = "https://kawaiilab.asobisystem.com/news/detail/"
        base = dict(group="SWEET STEADY", ticketType="公式リセール", sourceKey="group-official",
                    sourceUrl=ss+"92636", eventTitle="Snow Sparkle", publishable=True, flowEligible=True,
                    applyStart="2026-11-11T10:00", applyEnd="2026-11-12T23:59", eventDate="2026-12-18")
        for url in [ss+"92636", kl+"93156"]:
            for day in ["2026-12-03", "2026-12-06", "2026-12-18"]:
                self.assertFalse(mod.retract_known_upgrade_misclassification(
                    dict(base,eventDate=day,sourceUrl=url))["flowEligible"])
        for valid in [dict(base,eventDate="2026-11-13"),dict(base,sourceUrl=ss+"11111"),
                      dict(base,applyStart="2026-12-16T10:00",applyEnd="2026-12-17T23:59")]:
            self.assertEqual(valid,mod.retract_known_upgrade_misclassification(valid))
        stale = dict(base,id="first",sourceUrl=ss+"87795",ticketType="SWEET STEADY FC先行",
                     applyStart="2026-08-23T20:00",applyEnd="2026-11-13")
        real = dict(stale,id="full",ticketProvider="official",applyEnd="2026-09-13T23:59")
        archive={"entries":[stale,real]}
        for _ in range(2):
            archive=mod.archive_payload({},archive,self.registry,"2027-01-01T08:00:00+09:00")
            rows={x["id"]:x for x in archive["entries"]}
            self.assertEqual({"first","full"},set(rows))
            self.assertFalse(rows["first"]["publishable"])
            self.assertTrue(rows["full"]["flowEligible"])
            self.assertEqual("2026-11-13",rows["first"]["applyEnd"])
        for url,start,end in [(kl+"92173","2026-10-07","2026-10-07T12:00"),
                              ("https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026",
                               "2026-09-19T12:00","2026-09-28T23:59")]:
            row=dict(base,sourceUrl=url,applyStart=start,applyEnd=end,
                     ticketType="FC先行" if "feature/" in url else "KAWAII LAB. FC先行")
            self.assertFalse(mod.retract_known_upgrade_misclassification(row)["flowEligible"])

    def test_annx_fc_preserves_original_observation_and_parallel_pia_round(self):
        cutoff = "2026-09-15T01:00"
        original = {"applyStart": cutoff, "applyEnd": cutoff}
        bad = dict(id="fc", group="FRUITS ZIPPER", eventDate="2027-01-23",
                   eventTitle="FRUITS ZIPPERのオールナイトニッポンX in 横浜アリーナ",
                   ticketType="FC先行", applyStart=cutoff, applyEnd=cutoff,
                   sourceKey="group-official", publishable=True, flowEligible=True,
                   sourceUrl="https://fruitszipper.asobisystem.com/news/detail/88520",
                   observedWindows=[original])
        pia = dict(bad, id="pia", ticketType="最速先行", sourceKey="pia",
                   sourceUrl="https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=28163",
                   applyStart="2026-09-01T00:25")
        for other in (dict(bad, eventDate="2027-01-24"), dict(bad, ticketType="FC2次先行"),
                      dict(bad, sourceUrl=pia["sourceUrl"]), dict(bad, applyEnd="2026-09-17T01:00")):
            self.assertEqual(other, mod.retract_known_upgrade_misclassification(other))
        archive = {"entries": [bad, pia]}
        for _ in range(2):
            archive = mod.archive_payload({}, archive, self.registry, "2027-01-01T06:54:00+09:00")
            rows = {x["id"]: x for x in archive["entries"]}
            self.assertEqual({"fc", "pia"}, set(rows))
            self.assertEqual("2026-09-01T00:25", rows["fc"]["applyStart"])
            self.assertEqual(cutoff, rows["fc"]["applyEnd"])
            self.assertEqual([original], rows["fc"]["observedWindows"])
            self.assertEqual("https://event.1242.com/events/fzannx/", rows["fc"]["windowEvidenceUrl"])
            self.assertEqual("最速先行", rows["pia"]["ticketType"])

    def test_closet_lawson_admission_band_stays_in_archive_not_concert_flow(self):
        row = dict(id="misdated", group="FRUITS ZIPPER", ticketProvider="lawson",
                   sourceKey="lawson", sourceUrl="https://l-tike.com/order/?gLcode=38281",
                   eventTitle="~KAWAII LAB.衣装展~ KAWAII CLOSET 2026",
                   venue="~ 01.10 日曜日 東京都 hmv museum 渋谷 ★当日券:12/30~1/10 入場分",
                   eventDate="2028-01-02", applyEnd="2027-01-09T23:00",
                   ticketType="一般発売", publishable=True, flowEligible=True)
        for other in (dict(row, venue="ライブホール"), dict(row, sourceKey="pia"),
                      dict(row, eventTitle="FRUITS ZIPPER 単独ライブ")):
            self.assertEqual(other, mod.retract_known_upgrade_misclassification(other))
        archive = {"entries": [row]}
        for _ in range(2):
            archive = mod.archive_payload({}, archive, self.registry, "2027-01-01T04:05:00+09:00")
            saved, = archive["entries"]
            self.assertEqual(("misdated", row["eventDate"], row["applyEnd"]),
                             (saved["id"], saved["eventDate"], saved["applyEnd"]))
            self.assertFalse(saved["publishable"])
            self.assertFalse(saved["flowEligible"])
            self.assertIn("96032", saved["classificationCorrection"]["sourceUrl"])

    def test_stadium_history_uses_each_show_before_computing_identity(self):
        news = "https://fruitszipper.asobisystem.com/news/detail/100377"
        self.registry["hostRules"]["fruitszipper.asobisystem.com"] = "group-official"
        dates = ["2027-06-12", "2027-06-13", "2027-07-10", "2027-07-11"]
        bundle = dict(group="FRUITS ZIPPER", url=news, eventDate=dates[0], eventDates=dates,
                      eventTitle="5周年スタジアムツアー@ノエビアスタジアム神戸",
                      venue="複数会場（全4公演）", startTime="18:00", primarySource="official",
                      ticketType="年会費コース会員先行", applyStart="2026-12-25T12:00",
                      applyEnd="2027-02-01T23:59")
        legacy = dict(bundle, id="legacy", eventDate=dates[1], sourceUrl=news, sourceKey="group-official",
                      ticketProvider="official", observedWindows=[mod.snapshot_window(bundle)],
                      firstSeenAt="2026-12-25T12:05:00+09:00", publishable=True, flowEligible=True)
        history = {"entries": [legacy, dict(legacy, id="tokyo", eventDate=dates[2])]}
        for _ in range(2):
            history = mod.archive_payload({"events": [bundle]}, history, self.registry, "2027-01-02T11:00:00+09:00")
            rows = {r["id"]: r for r in history["entries"]}
            for key in ("legacy", "tokyo"):
                self.assertFalse(rows[key]["publishable"])
                self.assertFalse(rows[key]["flowEligible"])
                self.assertEqual(legacy["observedWindows"], rows[key]["observedWindows"])
                self.assertEqual(legacy["firstSeenAt"], rows[key]["firstSeenAt"])
            live = [r for r in rows.values() if r["flowEligible"]]
            self.assertEqual(4, len(live))
            for row in live:
                day = row["eventDate"]
                self.assertEqual("17:30" if day == dates[1] else "18:00", row["startTime"])
                self.assertIn("神戸" if day in dates[:2] else "MUFG", row["venue"])
                self.assertEqual(day in dates[:2], "神戸" in row["eventTitle"])
                self.assertEqual(bundle["applyEnd"], row["applyEnd"])
        self.assertEqual("18:00", bundle["startTime"])
        for other in (dict(legacy, applyStart="2027-02-02T12:00"), dict(legacy, sourceUrl=news+"0"),
                      dict(legacy, ticketProvider="pia"), dict(legacy, ticketType="一般発売")):
            self.assertEqual(other, mod.retract_known_upgrade_misclassification(other))

    def test_rolling_summary_first_tour_date_is_not_an_fc_deadline(self):
        summary = "https://fruitszipper.asobisystem.com/news/detail/43696"
        row = dict(id="false", group="FRUITS ZIPPER", eventDate="2027-06-12",
                   ticketType="FC先行", eventTitle="5周年スタジアムツアー", startTime="18:00",
                   sourceKey="group-official", ticketProvider="official", sourceUrl=summary,
                   applyStart="2026-09-15T01:00", applyEnd="2027-01-30",
                   publishable=True, flowEligible=True)
        real = dict(row, id="real", applyStart="2026-12-25T12:00", applyEnd="2027-02-01T23:59",
                    sourceUrl="https://fruitszipper.asobisystem.com/news/detail/100377")
        for valid in (dict(row, sourceUrl=real["sourceUrl"]),
                      dict(row, applyStart=real["applyStart"], applyEnd=real["applyEnd"])):
            self.assertEqual(valid, mod.retract_known_upgrade_misclassification(valid))
        history = {"entries": [row, real]}
        for _ in range(2):
            history = mod.archive_payload({"events": []}, history, self.registry, "2026-12-31T16:00:00+09:00")
            rows = {r["id"]: r for r in history["entries"]}
            self.assertEqual(2, len(rows))
            self.assertFalse(rows["false"]["flowEligible"])
            self.assertFalse(rows["false"]["publishable"])
            self.assertEqual("2027-01-30", rows["false"]["applyEnd"])
            self.assertTrue(rows["real"]["flowEligible"])
            self.assertTrue(rows["real"]["publishable"])

    def test_new_year_merchandise_deadline_is_retracted_only_from_public_flow(self):
        false = dict(id="false", group="FRUITS ZIPPER", eventDate="2027-01-16",
                     ticketType="チケット受付", eventTitle="お正月ZIPPER！2027", startTime="17:30",
                     sourceKey="group-official", ticketProvider="official",
                     sourceUrl="https://fruitszipper.asobisystem.com/news/detail/99831",
                     applyStart="2026-12-18", applyEnd="2027-01-03", publishable=True, flowEligible=True)
        real = dict(false, id="real", sourceUrl="https://fruitszipper.asobisystem.com/news/detail/99774",
                    ticketType="年会費コース会員先行", applyEnd="2026-12-20T23:59")
        result = mod.archive_payload({"events": []}, {"entries": [false, real]}, self.registry,
                                     "2026-12-20T20:55:00+09:00")
        rows = {r["id"]: r for r in result["entries"]}
        self.assertFalse(rows["false"]["publishable"])
        self.assertFalse(rows["false"]["flowEligible"])
        self.assertEqual("2027-01-03", rows["false"]["applyEnd"])
        self.assertTrue(rows["real"]["publishable"])
        self.assertTrue(rows["real"]["flowEligible"])

    def test_pia_result_notice_enriches_retained_fifth_tour_history(self):
        row = {
            "id": "tour-history", "group": "KAWAII LAB.合同",
            "eventTitle": "KAWAII LAB. 5th ANNIVERSARY TOUR", "eventDate": "2027-01-30",
            "ticketType": "KAWAII LAB. OFFICIAL FANCLUB 有料会員先行",
            "applyStart": "2026-10-12T18:30", "applyEnd": "2026-10-18T23:59",
            "sourceKey": "central-official", "sourceUrl": "https://kawaiilab.asobisystem.com/news/detail/92410",
            "firstSeenAt": "2026-10-12T18:30:00+09:00", "observedWindows": [],
        }
        result = mod.archive_payload({"events": []}, {"entries": [row]}, self.registry,
                                     "2026-10-23T18:30:00+09:00")
        retained = result["entries"][0]
        self.assertEqual("2026-10-23T18:00", retained["resultDate"])
        self.assertEqual("https://kawaiilab.asobisystem.com/news/detail/93888", retained["resultDateSource"])
        self.assertIn("マイページ", retained["resultDeliveryNotice"])

    def test_rejected_live_row_is_not_archived(self):
        live = {"events": [{
            "id": "rejected-annual",
            "group": "CUTIE STREET",
            "eventTitle": "CUTIE STREET 古澤里紗 生誕祭 2026",
            "eventDate": "2026-11-09",
            "startTime": "19:00",
            "ticketType": "年会費コース会員先行",
            "applyStart": "2026-10-09T12:00",
            "applyEnd": "2026-10-14T23:59",
            "url": "https://cutiestreet.asobisystem.com/news/detail/92297",
            "ticketGuardRejected": True,
        }]}
        result = mod.archive_payload(live, {"entries": []}, self.registry, "2026-10-23T18:00:00+09:00")
        self.assertEqual([], result["entries"])

    def test_summary_observation_is_hidden_only_when_christmas_window_has_wrong_date(self):
        false = {
            "id": "false-summary", "group": "MORE STAR", "eventDate": "2026-12-14",
            "eventTitle": "MORE STAR チケット先行情報", "startTime": "18:00",
            "ticketType": "MORE STAR FC先行", "sourceKey": "group-official",
            "sourceUrl": "https://morestar.asobisystem.com/news/detail/67975",
            "applyStart": "2026-07-26T12:00", "applyEnd": "2026-08-02T23:59",
            "publishable": True, "flowEligible": True, "observedWindows": [],
        }
        valid = dict(false, id="correct-date", eventDate="2026-12-12")
        separate = dict(false, id="separate-source", sourceUrl="https://morestar.asobisystem.com/news/detail/85449")
        result = mod.archive_payload({}, {"entries": [false, valid, separate]}, self.registry,
                                     "2026-12-07T20:00:00+09:00")
        self.assertEqual(3, len(result["entries"]))
        notes = {row["id"]: row for row in result["entries"]}
        self.assertFalse(notes["false-summary"]["publishable"])
        self.assertFalse(notes["false-summary"]["flowEligible"])
        self.assertIn("misattached", notes["false-summary"]["classificationCorrection"]["reason"])
        self.assertTrue(notes["correct-date"]["flowEligible"])
        self.assertTrue(notes["separate-source"]["publishable"])

    def test_furusawa_upgrade_misclassification_is_retained_but_disabled(self):
        row = {
            "id": "false-annual-observation",
            "group": "CUTIE STREET",
            "eventTitle": "CUTIE STREET 古澤里紗 生誕祭 2026",
            "eventDate": "2026-11-09",
            "startTime": "19:00",
            "ticketType": "年会費コース会員先行",
            "sourceKey": "group-official",
            "sourceUrl": "https://cutiestreet.asobisystem.com/news/detail/92297",
            "applyStart": "2026-10-09T12:00",
            "applyEnd": "2026-10-14T23:59",
            "firstSeenAt": "2026-10-23T12:38:01+09:00",
            "publishable": True,
            "flowEligible": True,
        }
        result = mod.archive_payload({"events": []}, {"entries": [row]}, self.registry, "2026-10-23T18:00:00+09:00")
        retained = result["entries"][0]
        self.assertEqual("false-annual-observation", retained["id"])
        self.assertFalse(retained["publishable"])
        self.assertFalse(retained["flowEligible"])
        self.assertEqual("アップグレード抽選", retained["classificationCorrection"]["correctTicketType"])

    def test_wrong_oita_link_observation_is_retained_but_not_a_live_link(self):
        row = {"id": "keep-oita-observation", "group": "CANDY TUNE", "eventDate": "2026-12-01", "startTime": "18:30",
               "sourceUrl": "https://eplus.jp/sf/detail/3923750001-P0030012P021001", "sourceKey": "eplus",
               "ticketType": "先着 ★一般発売", "applyStart": "2026-09-26T10:00", "applyEnd": "2026-11-29T20:00",
               "firstSeenAt": "2026-09-27T06:13:06+09:00", "observedWindows": [{"applyEnd": "2026-11-29T20:00"}]}
        fixed = mod.retract_known_upgrade_misclassification(row)
        self.assertFalse(fixed["publishable"])
        self.assertFalse(fixed["flowEligible"])
        for key, value in row.items():
            self.assertEqual(value, fixed[key])
        self.assertTrue(fixed["classificationCorrection"]["correctSourceUrl"].endswith("P0030013P021001"))
        fukuoka = dict(row, eventDate="2026-11-30")
        self.assertEqual(fukuoka, mod.retract_known_upgrade_misclassification(fukuoka))

    def test_mislabeled_central_fc_history_is_retained_not_republished(self):
        row = {"id": "central-original", "group": "SWEET STEADY",
               "eventTitle": "SWEET STEADY 白石まゆみ BIRTHDAY LIVE 2026",
               "eventDate": "2026-12-08", "startTime": "19:00", "ticketType": "FC先行",
               "sourceUrl": "https://kawaiilab.asobisystem.com/news/detail/92282",
               "applyStart": "2026-10-14T12:00", "applyEnd": "2026-10-20T23:59",
               "firstSeenAt": "2026-10-20T20:00:00+09:00", "publishable": True,
               "flowEligible": True, "observedWindows": [{"applyEnd": "2026-10-20T23:59"}]}
        result = mod.archive_payload({"events": []}, {"entries": [row]}, self.registry, "2026-10-20T21:30:00+09:00")
        self.assertEqual(1, len(result["entries"]))
        retained = result["entries"][0]
        self.assertFalse(retained["publishable"])
        self.assertFalse(retained["flowEligible"])
        for key in ("id", "firstSeenAt", "observedWindows", "ticketType", "applyStart", "applyEnd"):
            self.assertEqual(row[key], retained[key])
        self.assertEqual("KAWAII LAB. FC先行", retained["classificationCorrection"]["correctTicketType"])
        for changes in ({"ticketType": "KAWAII LAB. FC先行"},
                        {"sourceUrl": "https://sweetsteady.asobisystem.com/news/detail/90613"},
                        {"applyEnd": "2026-10-21T23:59"}, {"startTime": "15:00"}):
            other = dict(row, **changes)
            self.assertEqual(other, mod.retract_known_upgrade_misclassification(other))

    def test_false_annual_fc_observation_is_retained_but_not_republished(self):
        row = {"id": "keep-original-observation", "group": "CUTIE STREET",
               "eventTitle": "CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN",
               "eventDate": "2026-11-14", "startTime": "18:00",
               "ticketType": "年会費コース会員先行", "sourceKey": "group-official",
               "sourceUrl": "https://cutiestreet.asobisystem.com/feature/autumntour",
               "applyStart": "2026-10-15T12:00", "applyEnd": "2026-10-20T23:59",
               "firstSeenAt": "2026-10-20T06:00:00+09:00", "publishable": True,
               "flowEligible": True, "observedWindows": [{"applyEnd": "2026-10-20T23:59"}]}
        result = mod.archive_payload({"events": []}, {"entries": [row]}, self.registry, "2026-10-20T20:00:00+09:00")
        retained = result["entries"][0]
        self.assertEqual(1, len(result["entries"]))
        for key, value in row.items():
            if key not in {"publishable", "flowEligible"}:
                self.assertEqual(value, retained[key])
        self.assertFalse(retained["publishable"])
        self.assertFalse(retained["flowEligible"])
        self.assertEqual("アップグレード抽選", retained["classificationCorrection"]["correctTicketType"])
        for changes in ({"applyEnd": "2026-10-21T23:59"}, {"eventDate": "2026-11-30"},
                        {"sourceUrl": "https://example.asobisystem.com/news/other"},
                        {"ticketType": "アップグレード抽選"}):
            other = dict(row, **changes)
            self.assertEqual(other, mod.retract_known_upgrade_misclassification(other))

    def test_repeated_archive_preserves_two_show_times_without_duplicate_ids(self):
        base = {"group": "CANDY TUNE", "eventTitle": "Two shows", "eventDate": "2099-10-01", "ticketType": "一般発売", "applyStart": "2099-09-01T10:00", "url": "https://example.asobisystem.com/news/detail/two"}
        live = {"events": [dict(base, startTime="14:00"), dict(base, startTime="18:00")]}
        history = {"entries": []}
        for _ in range(3):
            history = mod.archive_payload(live, history, self.registry, "2099-09-02T10:00:00+09:00")
            self.assertEqual(len(history["entries"]), 2)
            self.assertEqual(len({row["id"] for row in history["entries"]}), 2)
        self.assertEqual({row["startTime"] for row in history["entries"]}, {"14:00", "18:00"})

    def test_duplicate_legacy_ids_are_repaired_without_dropping_history_rows(self):
        history = {"entries": [
            {
                "id": "legacy-duplicate",
                "group": "CANDY TUNE",
                "eventTitle": "First show",
                "eventDate": "2099-10-01",
                "ticketType": "一般発売",
                "applyStart": "2099-09-01T10:00",
                "sourceKey": "group-official",
                "sourceUrl": "https://example.asobisystem.com/news/detail/first",
            },
            {
                "id": "legacy-duplicate",
                "group": "CANDY TUNE",
                "eventTitle": "Second show",
                "eventDate": "2099-10-02",
                "ticketType": "一般発売",
                "applyStart": "2099-09-02T10:00",
                "sourceKey": "group-official",
                "sourceUrl": "https://example.asobisystem.com/news/detail/second",
            },
        ]}
        result = mod.archive_payload({"events": []}, history, self.registry, "2099-09-03T10:00:00+09:00")
        self.assertEqual(len(result["entries"]), 2)
        self.assertEqual(len({row["id"] for row in result["entries"]}), 2)
        self.assertEqual({row["eventTitle"] for row in result["entries"]}, {"First show", "Second show"})

    def setUp(self):
        self.registry = {
            "version": 1,
            "sources": {
                "group-official": {"label": "official", "kind": "official", "publishPolicy": "direct"},
                "pia": {"label": "pia", "kind": "playguide", "publishPolicy": "direct"},
                "official-x": {"label": "x", "kind": "social", "publishPolicy": "discovery-only"},
            },
            "hostRules": {
                "example.asobisystem.com": "group-official",
                "t.pia.jp": "pia",
                "x.com": "official-x",
            },
        }

    def test_ended_entry_is_never_removed_when_live_data_no_longer_contains_it(self):
        existing = {
            "version": 1,
            "entries": [{
                "id": "keep-me",
                "group": "CANDY TUNE",
                "eventTitle": "Example",
                "eventDate": "2026-10-01",
                "ticketType": "FC先行",
                "applyStart": "2026-08-01T12:00",
                "applyEnd": "2026-08-05T23:59",
                "sourceKey": "group-official",
                "sourceUrl": "https://example.asobisystem.com/news/detail/1",
                "firstSeenAt": "2026-08-01T00:00:00+09:00",
                "lastSeenAt": "2026-08-01T00:00:00+09:00",
            }],
        }
        result = mod.archive_payload({"events": []}, existing, self.registry, "2026-08-27T12:00:00+09:00")
        self.assertEqual([x["id"] for x in result["entries"]], ["keep-me"])

    def test_public_only_sold_out_offer_is_archived_and_retained(self):
        live={"events": [], "publicEvents": [{
            "group":"CUTIE STREET", "title":"Arena Tour", "eventDate":"2026-09-23",
            "offers":[{"sourceRowId":"verified-yokohama", "provider":"pia",
                "ticketType":"一般発売（当日引換券）", "applyStart":"2026-09-12T10:00",
                "applyEnd":"2026-09-22T23:59", "applicationStatus":"sold_out",
                "applicationWindowVerified":True,
                "url":"https://t.pia.jp/pia/ticketInformation.do?eventCd=2635331&rlsCd=001"}]}]}
        result=mod.archive_payload(live,{"entries":[]},self.registry,"2026-09-14T10:00:00+09:00")
        self.assertEqual(len(result["entries"]),1)
        row=result["entries"][0]
        self.assertTrue(row["publishable"])
        self.assertTrue(row["flowEligible"])
        self.assertEqual(row["applicationStatus"],"sold_out")
        self.assertEqual(row["ticketProvider"],"pia")
        again=mod.archive_payload(live,result,self.registry,"2026-09-14T11:00:00+09:00")
        self.assertEqual(len(again["entries"]),1)
        retained=mod.archive_payload({"events":[]},again,self.registry,"2026-09-15T11:00:00+09:00")
        self.assertEqual(retained["entries"][0]["id"],row["id"])

    def test_official_verified_start_only_is_published_without_invented_deadline(self):
        self.registry["hostRules"]["candytune.asobisystem.com"] = "group-official"
        row = {
            "group": "CANDY TUNE", "eventTitle": "KAWAII LAB. ファンクラブ限定フリーライブ",
            "eventDate": "2026-11-06", "startTime": "18:00",
            "ticketType": "CANDY TUNE FC先行",
            "applyStart": "2026-10-24T12:00", "applyEnd": None,
            "applicationStartVerified": True,
            "url": "https://candytune.asobisystem.com/news/detail/93706",
        }
        result = mod.archive_payload({"events":[row]}, {"entries":[]}, self.registry, "2026-10-25T23:00:00+09:00")
        self.assertEqual(1,len(result["entries"]))
        got=result["entries"][0]
        self.assertTrue(got["publishable"])
        self.assertTrue(got["flowEligible"])
        self.assertEqual("start-only",got["windowCompleteness"])
        self.assertIsNone(got["applyEnd"])
        unsafe=dict(row,applicationStartVerified=False)
        unverified=mod.archive_payload({"events":[unsafe]}, {"entries":[]}, self.registry, "2026-10-25T23:00:00+09:00")
        self.assertFalse(unverified["entries"][0]["publishable"])

    def test_direct_official_full_window_is_archived_and_publishable(self):
        live = {"events": [{
            "group": "CANDY TUNE",
            "eventTitle": "Example Live",
            "eventDate": "2026-10-01",
            "ticketType": "FC先行",
            "applyStart": "2026-08-01T12:00",
            "applyEnd": "2026-08-05T23:59",
            "url": "https://example.asobisystem.com/news/detail/2",
        }]}
        result = mod.archive_payload(live, {"entries": []}, self.registry, "2026-08-27T12:00:00+09:00")
        self.assertEqual(len(result["entries"]), 1)
        self.assertTrue(result["entries"][0]["publishable"])
        self.assertEqual(result["entries"][0]["sourceKey"], "group-official")

    def test_discovery_only_source_is_not_archived(self):
        live = {"events": [{
            "group": "CANDY TUNE",
            "eventTitle": "Example Live",
            "eventDate": "2026-10-01",
            "ticketType": "FC先行",
            "applyStart": "2026-08-01T12:00",
            "applyEnd": "2026-08-05T23:59",
            "url": "https://x.com/example/status/1",
        }]}
        result = mod.archive_payload(live, {"entries": []}, self.registry, "2026-08-27T12:00:00+09:00")
        self.assertEqual(result["entries"], [])

    def test_partial_playguide_window_is_archived_but_not_publishable_without_verified_flag(self):
        live = {"events": [{
            "group": "FRUITS ZIPPER",
            "eventTitle": "Example Tour",
            "eventDate": "2026-10-26",
            "ticketType": "2次プレリザーブ",
            "applyStart": None,
            "applyEnd": "2026-08-30T23:59",
            "url": "https://t.pia.jp/pia/event/event.do?eventBundleCd=test",
        }]}
        result = mod.archive_payload(live, {"entries": []}, self.registry, "2026-08-27T12:00:00+09:00")
        self.assertEqual(len(result["entries"]), 1)
        self.assertEqual(result["entries"][0]["windowCompleteness"], "end-only")
        self.assertFalse(result["entries"][0]["publishable"])


if __name__ == "__main__":
    unittest.main()
