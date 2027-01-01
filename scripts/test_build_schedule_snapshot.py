import unittest
from datetime import datetime
from pathlib import Path

import build_schedule_snapshot as b
import fix_schedule_shell as shell


class ScheduleSnapshotTests(unittest.TestCase):
    def test_application_destination_uses_sale_not_generic_metadata(self):
        import subprocess
        from fix_missing_application_start_ui import OFFER_HTML_JS

        original = (Path(__file__).resolve().parents[1] / "schedule.html").read_text(encoding="utf-8")
        patch = b.ensure_verified_offer_destinations
        page = patch(original)
        self.assertEqual(page, patch(page))
        for pid in ("py28909", "py29004"):
            promoter = "https://red-hot.ne.jp/play/detail.php?pid=" + pid
            offer = dict(provider="pia", ticketType="一般発売", applyStart="2027-01-21T20:00", url=promoter)
            markup = b.offer_options_html([(offer, "受付予定")])
            self.assertIn(promoter, markup)
            self.assertIn("発売情報を確認 →", markup)
            self.assertNotIn("申込先 →", markup)
        js = page[page.index("function urls(e){"):page.index("function officialUrl(e){")]
        subprocess.run(["node", "-e", js + OFFER_HTML_JS + r"""
const assert=require('assert');
const src='https://cutiestreet.asobisystem.com/news/detail/86456';
const melon='https://ticket.melon.com/performance/index.htm?prodId=213705';
const sale={canonicalRuntimeRole:'offer',ticketProvider:'official',id:'cutie-korea-20270123-melon-general',
  ticketType:'一般発売（先着）',url:melon,urls:[melon,src],applicationWindowVerified:true,deadlineVerified:true,
  applicationWindowSource:src,deadlineSource:melon};
assert.strictEqual(providerUrl(sale),melon);
for(const v of [{deadlineVerified:false},{id:'cutie-korea-20270123-melon-fc-sale'},
                {url:melon+'0'},{deadlineSource:src},{applicationWindowVerified:false}]){
  assert.strictEqual(providerUrl({...sale,...v}),src);
}
const now=new Date('2027-01-01'),fmt=x=>x,moment=x=>x?new Date(x):null,esc=s=>s;
for(const id of ['py28909','py29004']){
  const url='https://red-hot.ne.jp/play/detail.php?pid='+id;
  const root='https://t.pia.jp/', lot=root+'pia/ticketInformation.do?eventCd=1234567&rlsCd=001';
  const sale={canonicalRuntimeRole:'offer',ticketProvider:'pia',ticketType:'一般発売',
    applicationWindowVerified:true,applicationWindowSource:url,applyStart:'2027-01-21T20:00',url,urls:[url,root]};
  assert.strictEqual(providerUrl(sale),url);
  assert.strictEqual(providerUrl({...sale,url:lot,urls:[lot,url]}),lot);
  assert.strictEqual(providerUrl({...sale,urls:[url,root,lot]}),lot);
  assert.strictEqual(providerUrl({...sale,applicationWindowVerified:false}),root);
  const link=u=>offerHtml({...sale,provider:'pia',label:'チケットぴあ',url:u});
  assert(link(url).includes('発売情報を確認 →'));
  assert(link(lot).includes('申込ページ →'));
}
"""], check=True)


    def test_tgc_board_preopening_notice_does_not_replace_the_live_sale(self):
        import subprocess
        from fix_missing_application_start_ui import OFFER_HTML_JS
        notice = "https://tgc.girlswalker.com/27ss/ticket/"
        board = "https://ticket.tickebo.jp/sn/tgc27ss-ip"
        entry = dict(ticketType="ticket board 一般販売（先着）", url=board, provider="official",
                     applicationWindowVerified=True, applicationWindowSource=notice,
                     applyStart="2027-01-23T10:00")
        scheduled = b.offer_options_html([(entry, "受付予定")])
        self.assertIn(notice, scheduled)
        self.assertIn("発売情報を確認", scheduled)
        self.assertNotIn(board, scheduled)
        self.assertIn(board, b.offer_options_html([(entry, "受付中")]))
        self.assertIn(board, b.offer_options_html([(dict(entry, applicationWindowVerified=False), "受付予定")]))
        import json
        subprocess.run(["node", "-e", "const sale=" + json.dumps(entry) + ";" + OFFER_HTML_JS + r"""
const assert=require('assert'),fmt=x=>x,esc=s=>s,moment=x=>x?new Date(x+'+09:00'):null;
let now=new Date('2027-01-23T09:59:59+09:00');
const link=(o)=>offerHtml({...o,event:o,label:'公式／FC'});
assert(link(sale).includes(sale.applicationWindowSource)&&link(sale).includes('発売情報を確認'));
assert(link({...sale,applicationWindowVerified:false}).includes(sale.url));
assert(link({...sale,ticketType:'d ticket 一般販売（先着）'}).includes(sale.url));
now=new Date('2027-01-23T10:00:00+09:00');
assert(link(sale).includes(sale.url)&&link(sale).includes('申込ページ'));
"""], check=True)

    def test_official_lineup_notice_is_not_a_reception_in_static_snapshot(self):
        sale = "https://sukisuki-shop.com/goods/6500000005943"
        notice = "https://candytune.asobisystem.com/news/detail/99838"
        event = dict(group="CANDY TUNE", title="クリスマス オンライン特典会",
                     eventDate="2026-12-19", ticketType="現在受付なし", offers=[
            dict(url=sale, ticketType="先着販売", applyStart="2026-12-17T17:00",
                 applyEnd="2026-12-19T18:00", applicationStatus="open"),
            dict(url=notice, ticketType="出演についてのお知らせ", applicationStatus="observed",
                 applicationDisplayMode="notice-only", ticketNotice="出演は6名です。"),
        ])
        now = datetime.fromisoformat("2026-12-19T17:59:00+09:00")
        card = b.build_card(event, now=now)
        self.assertIn("受付中（1件）", card)
        self.assertEqual(1, card.count('data-action-mode="apply"'))
        self.assertIn(f'data-action-mode="apply" href="{sale}"', card)
        self.assertIn(f'data-action-mode="detail" href="{notice}"', card)
        self.assertIn("出演は6名です。", card)
        closed = b.build_card(event, now=datetime.fromisoformat("2026-12-19T18:01:00+09:00"))
        self.assertNotIn('data-action-mode="apply"', closed)
        self.assertNotIn("受付中", closed)
        self.assertIn("現在受付なし", closed)
        self.assertIn(f'data-action-mode="detail" href="{notice}"', closed)


    def test_production_design_is_idempotent_and_preserves_content(self):
        original = '<html><head><style>body{color:black}</style></head><body><main><small>慶應義塾大学登録学生団体｜LIVE & TICKET</small><div id="calendar"></div><script id="snapshot-data" type="application/json">{"events":[]}</script><script>var original = true;</script></main></body></html>'
        updated = b.ensure_renewal_design(original)
        self.assertEqual(updated, b.ensure_renewal_design(updated))
        self.assertEqual(updated.count('href="./schedule-renewal.css?v=20261207"'), 1)
        self.assertEqual(updated.count('class="schedule-renewal"'), 1)
        self.assertEqual(updated.count('class="page-heading"'), 1)
        self.assertIn('<div id="calendar"></div><script id="snapshot-data" type="application/json">{"events":[]}</script><script>var original = true;</script>', updated)
        root = Path(__file__).resolve().parents[1]
        production = (root / "schedule.html").read_text(encoding="utf-8")
        self.assertEqual(production, b.ensure_renewal_design(production))
        design = (root / "schedule-renewal.css").read_text(encoding="utf-8")
        self.assertIn('url("./schedule-bridge.svg")', design)
        self.assertTrue((root / "schedule-bridge.svg").is_file())
        self.assertIn(".card.online-card{background-image:repeating-linear-gradient", design)
        self.assertIn(".card.benefit-card{background-image:radial-gradient", design)


    def test_source_label_tracks_actual_link_not_historical_ticket_provider(self):
        url = "https://www.mellow-fan.com/ppv/example"
        now = datetime.fromisoformat("2026-12-10T19:00:00+09:00")
        row = dict(group="CUTIE STREET", title="配信", eventDate="2026-12-21",
                   primarySource="pia", url=url, urls=[url, "https://t.pia.jp/example"])
        markup = b.build_card(row, now=now)
        self.assertIn('href="' + url + '"', markup)
        self.assertNotIn("チケットぴあを確認", markup)

    def test_verified_stream_offer_link_override_is_idempotent(self):
        page = "<script>function providerUrl(e){return e.url}</script>"
        patched = b.ensure_verified_stream_offer_links(page)
        self.assertIn("function providerUrl(e){var verifiedStream=e.applicationWindowSource;", patched)
        self.assertIn("e.deadlineVerified===true", patched)
        self.assertIn("return verifiedStream;return e.url", patched)
        self.assertEqual(patched, b.ensure_verified_stream_offer_links(patched))
        self.assertEqual("<script></script>", b.ensure_verified_stream_offer_links("<script></script>"))

    def test_venue_member_route_preserves_stream_override_with_rebuilds(self):
        page = "<script>function providerUrl(e){return e.url}</script>"
        stream = b.ensure_verified_stream_offer_links(page)
        patched = b.ensure_verified_venue_member_link(stream)
        self.assertIn("return venueMember;return e.url", patched)
        self.assertIn("sitenews_det.php?id=22262'", patched)
        self.assertIn("sitenews_det.php?id=22263'", patched)
        self.assertEqual(patched, b.ensure_verified_venue_member_link(b.ensure_verified_stream_offer_links(patched)))

    def test_online_card_displays_verified_start_time(self):
        event = {
            "id": "online-reschedule",
            "group": "CANDY TUNE",
            "title": "オンライン特典会 振替実施",
            "eventDate": "2026-12-07",
            "startTime": "18:00",
            "venue": "オンライン",
            "eventCategory": "online-benefit",
            "ticketType": "振替実施（既存購入者対象）",
            "url": "https://candytune.asobisystem.com/news/detail/98402",
        }
        card = b.build_card(event, datetime(2026, 12, 2, 18, 0, tzinfo=b.JST))
        self.assertIn("<b>配信日時</b>2026/12/7 ／ 開始 18:00", card)

    def test_online_benefit_schedule_hides_ended_stream_not_upcoming_or_paid_ppv(self):
        now = datetime.fromisoformat("2026-12-18T21:16:00+09:00")
        row = dict(group="MORE STAR", eventCategory="online-benefit", eventDate="2026-12-18",
                   startTime="18:00", title="新井心菜 生誕 オンライン特典会",
                   publicViewingArchive={"until": "2026-12-25T23:59"})
        self.assertIsNone(b.upcoming_online_benefit(row, now))
        self.assertEqual(row, b.upcoming_online_benefit(
            row, datetime.fromisoformat("2026-12-18T21:02:57+09:00")))
        self.assertIsNone(b.upcoming_online_benefit(
            dict(row, eventDate="2026-12-17", title="オンラインサイン会"), now))
        upcoming = dict(row, eventDate="2026-12-19")
        self.assertEqual(upcoming, b.upcoming_online_benefit(upcoming, now))
        unverified = dict(row, title="別のオンライン特典会", startTime="20:00")
        self.assertEqual(unverified, b.upcoming_online_benefit(unverified, now))
        self.assertIsNone(b.upcoming_online_benefit(dict(unverified, endTime="21:00"), now))
        mixed = dict(unverified, schedule=[{"date": "2026-12-18", "startTime": "20:00", "endTime": "21:00"},
                                           {"date": "2026-12-19", "startTime": "18:00"}])
        self.assertEqual(["2026-12-19"], b.event_dates(b.upcoming_online_benefit(mixed, now)))
        ppv = dict(title="ツアーファイナル PPV", eventDate="2026-12-13")
        self.assertEqual(ppv, b.upcoming_online_benefit(ppv, now))

    def test_snapshot_keeps_only_paid_archive_purchase_after_performance(self):
        archive = {
            "ticketType": "PPV視聴券", "url": "https://example.com/ppv",
            "applyStart": "2026-12-07T17:00", "applyEnd": "2026-12-27T20:00",
            "archiveViewEnd": "2026-12-27T23:59", "applicationWindowVerified": True,
        }
        venue = {"ticketType": "会場チケット", "url": "https://example.com/venue"}
        event = {"eventDate": "2026-12-08", "entityType": "performance",
                 "group": "SWEET STEADY", "title": "生誕祭", "offers": [venue, archive]}
        during = datetime(2026, 12, 27, 19, 59, tzinfo=b.JST)
        after = datetime(2026, 12, 27, 20, 1, tzinfo=b.JST)
        self.assertTrue(b.visible_event(event, during.date(), during))
        self.assertEqual([(archive, "受付中")], b.current_offer_rows(event, during))
        card = b.build_card(event, during)
        self.assertIn("2026/12/8", card)
        self.assertIn(archive["url"], card)
        self.assertNotIn(venue["url"], card)
        self.assertFalse(b.visible_event(event, after.date(), after))
        self.assertEqual([], b.current_offer_rows(event, after))
        for changed in ({"applicationWindowVerified": False},
                        {"applicationStatus": "sold_out"}, {"archiveViewEnd": None}):
            unverified = dict(event, offers=[venue, {**archive, **changed}])
            self.assertFalse(b.visible_event(unverified, during.date(), during))

    def test_confirmed_public_viewing_does_not_reopen_a_sale(self):
        from prepare_release_candidate import prepare

        now = datetime.fromisoformat("2026-12-11T01:05:00+09:00")
        result, _ = prepare({"events": []}, {"events": []}, now)
        rows = [e for e in result["events"] if e.get("publicViewingArchive")]
        event, = rows
        self.assertEqual("2026-12-10", event["eventDate"])
        self.assertEqual(3, len(event["offers"]))
        self.assertTrue(all(o["applicationStatus"] == "ended" for o in event["offers"]))
        self.assertTrue(b.visible_event(event, now.date(), now))
        self.assertEqual([], b.current_offer_rows(event, now))
        card = b.build_card(event, now)
        self.assertIn("アーカイブを視聴", card)
        self.assertIn("5AsLFJdaSeI", card)
        self.assertNotIn('data-action-mode="apply"', card)
        again, _ = prepare(result, result, now)
        self.assertEqual(1, sum(bool(e.get("publicViewingArchive")) for e in again["events"]))
        expires = datetime.fromisoformat("2026-12-17T15:01:00+09:00")
        self.assertFalse(b.visible_event(event, expires.date(), expires))
        unverified = {**event, "publicViewingArchive": {**event["publicViewingArchive"], "source": ""}}
        self.assertFalse(b.visible_event(unverified, now.date(), now))

    def test_special_with_archived_windows_keeps_published_participation_details(self):
        event = {
            "group": "CUTIE STREET", "title": "大特典会", "eventDate": "2026-12-06",
            "venue": "インテックス大阪 3号館", "eventCategory": "large-benefit",
            "ticketType": "現在受付なし", "specialDetailsStatus": "awaiting-details",
            "url": "https://cutiestreet.asobisystem.com/news/detail/96353",
        }
        now = datetime(2026, 12, 4, 6, 0, tzinfo=b.JST)
        thin = b.build_card(event, now)
        self.assertIn("新規受付の詳細は公式発表をご確認ください。", thin)
        rich = b.build_card({
            **event, "deadlineVerified": True, "purchaseMethod": "対象商品を購入",
            "ticketIssueMethod": "購入者に電子参加券を付与",
        }, now)
        self.assertIn("現在、掲載中の新規受付はありません。", rich)
        self.assertIn("購入者に電子参加券を付与", rich)
        self.assertNotIn("開催日と会場のみ", rich)

    def test_external_co_performer_does_not_turn_single_group_into_joint(self):
        patched = shell.install_external_participant_merge(
            shell.EXTERNAL_PARTICIPANTS_LEGACY
        )
        self.assertIn("kawaiiParticipants.length>1", patched)
        self.assertIn("'CUTIE STREET','MORE STAR'", patched)
        self.assertNotIn("if(m.participants.length>1)", patched)
        self.assertEqual(patched, shell.install_external_participant_merge(patched))

    def test_fifth_tour_grouping_accepts_current_shell_without_removed_overflow_list(self):
        page = (Path(__file__).resolve().parents[1] / "schedule.html").read_text(encoding="utf-8")
        self.assertNotIn("providerName(x.event)", page)
        self.assertEqual(page, shell.install_fifth_tour_presale_grouping(page))

    def test_verified_last_second_does_not_extend_unrelated_minutes(self):
        offer = dict(applyStart="2026-12-14T17:00", applyEnd="2026-12-31T23:59",
                     applyEndExact="2026-12-31T23:59:59", deadlineVerified=True)
        show = dict(eventDate="2027-03-07", offers=[offer])
        last = datetime.fromisoformat("2026-12-31T23:59:59.500+09:00")
        self.assertEqual([(offer, "受付中")], b.current_offer_rows(show, last))
        self.assertFalse(b.current_offer_rows(show, datetime.fromisoformat("2027-01-01T00:00+09:00")))
        for change in (dict(deadlineVerified=False), dict(applyEndExact=None),
                       dict(applyEndExact="2027-01-01T23:59:59"), dict(applicationStatus="sold_out")):
            self.assertFalse(b.current_offer_rows(dict(show, offers=[dict(offer, **change)]), last))

    def test_runtime_parses_ticket_moments_as_jst(self):
        page = "<script>" + shell.MOMENT_LOCAL_JS + "</script>"
        patched = shell.install_jst_ticket_moments(page)
        self.assertIn("Date.UTC", patched)
        self.assertIn("h-9", patched)
        self.assertNotIn("return new Date(+m[1],+m[2]-1,+m[3]", patched)
        self.assertEqual(patched, shell.install_jst_ticket_moments(patched))

    def test_short_multi_date_schedule_lists_each_venue(self):
        event = {
            "schedule": [
                {"date": "2026-11-10", "venue": "米子コンベンションセンター"},
                {"date": "2026-11-12", "venue": "広島文化学園HBGホール"},
            ],
            "venue": "複数会場（全2公演）",
        }
        text = b.venue_text(event)
        self.assertIn("11/10 米子コンベンションセンター", text)
        self.assertIn("11/12 広島文化学園HBGホール", text)
        self.assertNotIn("複数会場（全2公演）", text)

    def test_long_tour_stays_summarized(self):
        event = {
            "schedule": [
                {"date": f"2026-11-{day:02d}", "venue": f"会場{day}"}
                for day in range(1, 8)
            ],
            "venue": "複数会場（全7公演）",
        }
        self.assertEqual(b.venue_text(event), "複数会場（全7公演）")

    def test_undisclosed_places_are_text_not_map_searches(self):
        # CUTIE STREET 49102 / 49103 / NEWS 98036, MORE STAR 48638,
        # CENTRAL 2027: a city or undisclosed stage isn't a destination.
        for name in ("東京都 某所", "東京都 都内某所", "香港（会場後日発表）",
                     "韓国（対面会場は当選者に個別案内）",
                     "神奈川県 横浜・みなとみらい（SWEET STEADYの出演ステージ未発表）"):
            with self.subTest(venue=name):
                self.assertEqual(b.venue_html({"venue": name}), name)
        self.assertEqual(b.venue_link("東京都 某所", "<未定>"), "&lt;未定&gt;")
        mixed = b.venue_html({"schedule": [
            {"date": "2027-02-06", "venue": "東京都 都内某所"},
            {"date": "2027-02-10", "venue": "北海道 サッポロファクトリー アトリウム"},
        ]})
        self.assertIn("東京都 都内某所", mixed)
        self.assertEqual(1, mixed.count("venue.html?name="))
        self.assertIn(">北海道 サッポロファクトリー アトリウム</a>", mixed)
        self.assertIn("venue.html?name=", b.venue_link("その他 킨텍스 Hall 9A(KINTEX Hall 9A)"))

    def test_inline_map_guard_tracks_snapshot_after_rebuild(self):
        old = "function venueLink(name,label){if(!name||/オンライン|会場未定|未定/.test(name))return esc(name)}"
        updated = b.ensure_venue_link_guard(old)
        self.assertIn("/" + b.UNMAPPABLE_VENUE + "/.test(name)", updated)
        self.assertEqual(updated, b.ensure_venue_link_guard(updated))
        self.assertEqual("unrelated", b.ensure_venue_link_guard("unrelated"))

    def test_single_date_uses_venue_name(self):
        event = {"schedule": [{"date": "2026-10-01", "venue": "SGCホール有明"}]}
        self.assertEqual(b.venue_text(event), "SGCホール有明")

    def test_quoted_announcement_uses_only_performance_name(self):
        event = {
            "group": "KAWAII LAB.合同",
            "title": "「KAWAII LAB. Christmas SESSION 2026」@有明アリーナ アップグレード抽選受付のお知らせ",
        }
        self.assertEqual(
            b.display_title(event),
            "KAWAII LAB. Christmas SESSION 2026",
        )

    def test_quoted_fc_announcement_drops_ticket_wording(self):
        event = {
            "group": "SWEET STEADY",
            "title": "2027年3月4日(木)「SWEET STEADY 3rd ANNIVERSARY LIVE 2027」@日本武道館 開催決定！FC先行スタート！",
        }
        self.assertEqual(
            b.display_title(event),
            "SWEET STEADY 3rd ANNIVERSARY LIVE 2027",
        )

    def test_joint_special_keeps_participant_names(self):
        event = {
            "group": "KAWAII LAB.合同",
            "displayTitle": "CUTIE STREET／MORE STAR 大特典会",
        }
        self.assertEqual(
            "CUTIE STREET／MORE STAR 大特典会",
            b.display_title(event),
        )

    def test_canonical_performance_with_pia_and_fc_provenance_stays_visible(self):
        now = datetime(2026, 11, 29, 23, 30, tzinfo=b.JST)
        event = {
            "id": "performance-candy-birthday",
            "entityType": "performance",
            "group": "CANDY TUNE",
            "title": "2026.11.10 「CANDY TUNE 福山梨乃 生誕祭 2026」 アップグレード抽選受付のお知らせ",
            "eventDate": "2026-12-16",
            "eventScope": "kawaii-lab",
            "ticketType": "複数受付",
            "url": "https://candytune.asobisystem.com/live_information/detail/45890",
            "urls": [
                "https://candytune.asobisystem.com/live_information/detail/45890",
                "https://t.pia.jp/pia/event/event.do?eventBundleCd=test",
            ],
        }
        self.assertTrue(b.is_pia(event))
        self.assertTrue(b.official_only(event))
        self.assertTrue(b.visible_event(event, now.date(), now))

    def test_raw_pia_fc_row_is_still_suppressed(self):
        now = datetime(2026, 11, 29, 23, 30, tzinfo=b.JST)
        event = {
            "id": "raw-ticket-row",
            "group": "CANDY TUNE",
            "title": "「CANDY TUNE 福山梨乃 生誕祭 2026」アップグレード抽選受付のお知らせ",
            "eventDate": "2026-12-16",
            "eventScope": "kawaii-lab",
            "ticketType": "アップグレード抽選",
            "urls": ["https://t.pia.jp/pia/event/event.do?eventBundleCd=test"],
        }
        self.assertFalse(b.visible_event(event, now.date(), now))

    def test_special_card_renders_each_current_offer_instead_of_parent_none(self):
        event = {
            "id": "joint",
            "group": "KAWAII LAB.合同",
            "eventScope": "kawaii-lab",
            "eventCategory": "large-benefit",
            "displayTitle": "CUTIE STREET／MORE STAR 大特典会",
            "eventDate": "2026-11-03",
            "venue": "パシフィコ横浜 展示ホールD",
            "ticketType": "現在受付なし",
            "offers": [
                {"sourceGroup": "KAWAII LAB.合同", "provider": "hmv", "ticketType": "対象商品予約", "applyStart": "2026-10-23T21:00", "applyEnd": "2026-10-27T23:59", "applicationWindowSource": "https://cutiestreet.asobisystem.com/news/detail/1", "url": "https://example.com/cutie"},
                {"sourceGroup": "KAWAII LAB.合同", "provider": "hmv", "ticketType": "対象商品予約", "applyStart": "2026-10-23T21:00", "applyEnd": "2026-10-27T23:59", "applicationWindowSource": "https://morestar.asobisystem.com/news/detail/2", "url": "https://example.com/more"},
                {"sourceGroup": "CUTIE STREET", "provider": "sukisuki", "ticketType": "FC抽選", "applyStart": "2026-10-23T21:00", "applyEnd": "2026-10-24T23:59", "url": "https://example.com/ended"},
            ],
        }
        page = b.build_card(event, datetime(2026, 10, 27, 2, 0, tzinfo=b.JST))
        self.assertIn("受付中（2件）", page)
        self.assertIn("CUTIE STREET / HMV", page)
        self.assertIn("MORE STAR / HMV", page)
        self.assertNotIn("https://example.com/ended", page)
        self.assertNotIn("<b>受付</b>現在受付なし", page)


if __name__ == "__main__":
    unittest.main()
