import unittest
from datetime import date

from update_official_schedule import (
    OfficialRow, build_event, collapse_missing, enrich_existing, event_key, merge,
    match_existing, parse_detail, parse_schedule_list, physical_venue_from_title,
    propagate_official_schedule_urls, propagate_ticket_scopes,
)


class DummyResponse:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        return None


class DummySession:
    def get(self, _url, timeout=25):
        return DummyResponse('''
        <div class="block--title"><p class="tit">完全新規公演</p></div>
        <ul class="block--liveinfo">
          <li><p class="item-tit">公演日</p><p class="item-detail">2026.10.20</p></li>
          <li><p class="item-tit">開催場所・会場</p><p class="item-detail">東京都 新規ホール</p></li>
        </ul>
        <div>OPEN 17:00 / START 18:00</div>
        ''')


class PhysicalBenefitSession:
    def __init__(self):
        self.calls = 0

    def get(self, _url, timeout=25):
        self.calls += 1
        return DummyResponse('''
        <div class="block--title"><p class="tit">CUTIE STREET大特典会＠インテックス大阪【1部・3部・6部】</p></div>
        <ul class="block--liveinfo">
          <li><p class="item-tit">開催場所・会場</p><p class="item-detail">オンライン（SUKISUKI）</p></li>
        </ul>
        ''')


class OnlineBenefitSession:
    def __init__(self):
        self.calls = 0

    def get(self, _url, timeout=25):
        self.calls += 1
        return DummyResponse('''
        <div class="block--title"><p class="tit">☀️Dreamy衣装💫 オンライン特典会</p></div>
        <ul class="block--liveinfo">
          <li><p class="item-tit">公演日</p><p class="item-detail">2026.11.16</p></li>
          <li><p class="item-tit">開催場所・会場</p><p class="item-detail">MORE STAR YouTube</p></li>
        </ul>
        <div>START 18:00</div>
        ''')


class OfficialScheduleTests(unittest.TestCase):
    def test_list_parses_only_live_and_event(self):
        html = '''<a href="/live_information/detail/1"><span class="block--date__month">09</span><span class="block--date__date">20</span><p class="category">EVENT</p><p class="tit">IDOL RUNWAY COLLECTION</p></a>
        <a href="/live_information/detail/2"><span class="block--date__month">09</span><span class="block--date__date">21</span><p class="category">TV</p><p class="tit">TV番組</p></a>'''
        rows = parse_schedule_list(html, "CANDY TUNE", "https://example.com", 2026, 9, date(2026, 8, 24))
        self.assertEqual(1, len(rows))
        self.assertEqual("external", rows[0].event_scope)

    def test_same_day_irc_and_agestock_with_tgc_suffix_are_distinct(self):
        day = "2027-03-07"
        age = OfficialRow("CANDY TUNE", day, "EVENT", "AGESTOCK2027 supported by TGC CAMPUS",
                          "https://candytune.asobisystem.com/live_information/detail/48449", "external")
        irc = OfficialRow("CUTIE STREET", day, "EVENT", "IDOL RUNWAY COLLECTION 2027 Supported by TGC",
                          "https://cutiestreet.asobisystem.com/live_information/detail/48719", "external")
        self.assertEqual("AGESTOCK", event_key(age.title))
        self.assertEqual("IDOL-RUNWAY", event_key(irc.title))
        self.assertEqual("TOKYO-GIRLS-COLLECTION", event_key("マイナビ TGC 2027"))
        self.assertEqual([[age], [irc]], collapse_missing([age, irc]))
        payload, report = merge({"events": []}, [age, irc], DummySession())
        self.assertEqual(2, report["addedEvents"])
        self.assertNotEqual(age.represented_by, irc.represented_by)

    def test_kawaiilab_fc_free_live_list_row_is_hosted_for_line(self):
        html = (
            '<a href="/live_information/detail/46742">'
            '<span class="block--date__month">11</span>'
            '<span class="block--date__date">06</span>'
            '<p class="category">LIVE</p>'
            '<p class="tit">KAWAII LAB. ファンクラブ限定フリーライブ</p>'
            '</a>'
        )
        rows = parse_schedule_list(
            html, "CUTIE STREET", "https://cutiestreet.asobisystem.com",
            2026, 11, date(2026, 10, 24),
        )
        self.assertEqual(1, len(rows))
        self.assertEqual("kawaii-lab", rows[0].event_scope)
        self.assertEqual("2026-11-06", rows[0].day)

    def test_detail_parses_venue_and_times(self):
        html = '''<div class="block--title"><p class="tit">生誕祭</p></div><ul class="block--liveinfo">
        <li><p class="item-tit">公演日</p><p class="item-detail">2026.10.01</p></li>
        <li><p class="item-tit">開催場所・会場</p><p class="item-detail">東京都 Veats Shibuya</p></li></ul>
        <div>OPEN 17:30 / START 19:00</div>'''
        row = parse_detail(html)
        self.assertEqual("東京都 Veats Shibuya", row["venue"])
        self.assertEqual("17:30", row["openTime"])
        self.assertEqual("19:00", row["startTime"])

    def test_detail_parses_compact_open_start_pair(self):
        html = '''<div class="block--title"><p class="tit">対バンライブ</p></div><ul class="block--liveinfo">
        <li><p class="item-tit">公演日</p><p class="item-detail">2027.03.17</p></li>
        <li><p class="item-tit">開催場所・会場</p><p class="item-detail">東京都 Zepp Haneda</p></li>
        <li><p class="item-tit">OPEN/START</p><p class="item-detail">17:30 / 18:30</p></li></ul>'''
        row = parse_detail(html)
        self.assertEqual("17:30", row["openTime"])
        self.assertEqual("18:30", row["startTime"])

    def test_physical_venue_is_parsed_from_official_title(self):
        self.assertEqual(
            "インテックス大阪",
            physical_venue_from_title("『大特典会 in 大阪』@インテックス大阪"),
        )
        self.assertEqual(
            "インテックス大阪",
            physical_venue_from_title("CUTIE STREET大特典会＠インテックス大阪【1部・3部・6部】"),
        )
        self.assertEqual("", physical_venue_from_title("オンライン特典会＠オンライン"))

    def test_shared_external_rows_collapse(self):
        rows = [
            OfficialRow("CANDY TUNE", "2026-09-21", "LIVE", "ROCK IN JAPAN FESTIVAL 2026", "a", "external"),
            OfficialRow("CUTIE STREET", "2026-09-21", "LIVE", "ROCK IN JAPAN FESTIVAL 2026", "b", "external"),
        ]
        self.assertEqual(1, len(collapse_missing(rows)))
        self.assertEqual(event_key(rows[0].title), event_key(rows[1].title))

    def test_same_festival_listing_is_one_calendar_event(self):
        rows = [
            OfficialRow("FRUITS ZIPPER", "2026-09-19", "EVENT", "東京ガールズコレクション 2026", "a", "external"),
            OfficialRow("FRUITS ZIPPER", "2026-09-19", "EVENT", "東京ガールズコレクション 2026（櫻井・鎮西）", "b", "external"),
            OfficialRow("SWEET STEADY", "2026-09-19", "EVENT", "TGC 2026", "c", "external"),
        ]
        self.assertEqual(1, len(collapse_missing(rows)))

    def test_external_schedule_row_joins_ticket_article_from_another_group(self):
        event = {
            "group": "FRUITS ZIPPER",
            "eventDate": "2027-01-19",
            "eventTitle": "2027/1/19・20開催「災害支援基金コンサート」詳細発表＆オフィシャル先行受付スタート！",
            "ticketType": "チケット受付",
            "eventScope": "external",
        }
        row = OfficialRow(
            "CANDY TUNE", "2027-01-19", "LIVE", "「災害支援基金コンサート」",
            "https://example.com/candy", "external",
        )
        matched = match_existing(row, [event])
        self.assertIs(event, matched)
        enrich_existing(matched, row, {})
        self.assertEqual("KAWAII LAB.合同", event["group"])
        self.assertEqual({"FRUITS ZIPPER", "CANDY TUNE"}, set(event["participants"]))

    def test_fifth_tour_listings_collapse_by_date_across_groups(self):
        titles = (
            "KAWAII LAB. 5th ANNIVERSARY TOUR@Kアリーナ横浜",
            "KAWAII LAB. 5th ANNIVERSARY TOUR @Kアリーナ横浜",
            "KAWAII LAB. 5th ANNIVERSARY TOUR 神奈川公演 DAY1",
        )
        groups = ("FRUITS ZIPPER", "CUTIE STREET", "MORE STAR")
        rows = [
            OfficialRow(group, "2027-02-13", "LIVE", title, f"https://example.com/{i}", "kawaii-lab")
            for i, (group, title) in enumerate(zip(groups, titles))
        ]
        collapsed = collapse_missing(rows)
        self.assertEqual(1, len(collapsed))
        combined = build_event(collapsed[0], {"venue": "神奈川県 Kアリーナ横浜"})
        self.assertEqual("KAWAII LAB.合同", combined["group"])
        self.assertEqual("kawaii-lab", combined["eventScope"])
        self.assertEqual(set(groups), set(combined["participants"]))

    def test_ticket_row_inherits_official_performance_scope(self):
        event = {
            "group": "CANDY TUNE", "eventDate": "2026-12-01", "title": "CANDY TUNE",
            "sourceType": "eplus", "eventScope": "external",
        }
        row = OfficialRow(
            "CANDY TUNE", "2026-12-01", "LIVE", "CANDY TUNE JAPAN TOUR 2026",
            "https://example.com/official", "kawaii-lab",
        )
        self.assertEqual(1, propagate_ticket_scopes([event], [row]))
        self.assertEqual("kawaii-lab", event["eventScope"])

    def test_schedule_only_large_benefit_is_never_rendered_as_a_live(self):
        row = OfficialRow(
            "FRUITS ZIPPER", "2026-09-06", "EVENT",
            "FRUITS ZIPPER 5thシングルCD発売記念イベント 大特典会@ベルサール汐留",
            "https://example.com/official", "kawaii-lab",
        )
        event = build_event([row], {"venue": "東京都 ベルサール汐留"})
        self.assertEqual("large-benefit", event["eventCategory"])
        self.assertEqual("awaiting-details", event["specialDetailsStatus"])

    def test_existing_schedule_special_gets_category(self):
        event = {"sourceType": "official-schedule", "title": "大特典会", "url": "https://example.com/old"}
        row = OfficialRow(
            "SWEET STEADY", "2026-09-06", "EVENT", "SWEET STEADY 大特典会",
            "https://example.com/official", "kawaii-lab",
        )
        enrich_existing(event, row, {})
        self.assertEqual("large-benefit", event["eventCategory"])
        self.assertEqual("schedule-only", event["applicationDisplayMode"])

    def test_physical_large_benefit_schedule_overrides_sukisuki_venue(self):
        event = {
            "sourceType": "official-special",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET大特典会＠インテックス大阪【1部・3部・6部】",
            "eventDate": "2026-12-06",
            "eventCategory": "large-benefit",
            "venue": "オンライン（SUKISUKI）",
            "schedule": [{"date": "2026-12-06", "venue": "オンライン（SUKISUKI）"}],
            "venues": ["オンライン（SUKISUKI）"],
            "url": "https://sukisuki-shop.com/goods/6500000005354",
        }
        row = OfficialRow(
            "CUTIE STREET", "2026-12-06", "EVENT",
            "『大特典会 in 大阪』@インテックス大阪",
            "https://cutiestreet.asobisystem.com/live_information/detail/46743",
            "kawaii-lab",
        )

        enrich_existing(event, row, {"venue": "大阪府 インテックス大阪 3号館"})

        self.assertEqual("大阪府 インテックス大阪 3号館", event["venue"])
        self.assertEqual("大阪府 インテックス大阪 3号館", event["schedule"][0]["venue"])
        self.assertEqual(["大阪府 インテックス大阪 3号館"], event["venues"])
        self.assertEqual(row.url, event["officialScheduleUrl"])

    def test_merge_fetches_official_detail_for_online_large_benefit_placeholder(self):
        event = {
            "id": "special-dfe9270997481f22",
            "sourceType": "official-special",
            "group": "CUTIE STREET",
            "title": "CUTIE STREET大特典会＠インテックス大阪【1部・3部・6部】",
            "eventDate": "2026-12-06",
            "eventCategory": "large-benefit",
            "venue": "オンライン（SUKISUKI）",
            "schedule": [{"date": "2026-12-06", "venue": "オンライン（SUKISUKI）"}],
            "venues": ["オンライン（SUKISUKI）"],
        }
        row = OfficialRow(
            "CUTIE STREET", "2026-12-06", "EVENT",
            "『大特典会 in 大阪』@インテックス大阪",
            "https://cutiestreet.asobisystem.com/live_information/detail/46743",
            "kawaii-lab",
        )
        session = PhysicalBenefitSession()

        merged, _diagnostics = merge({"events": [event]}, [row], session)

        self.assertEqual(1, session.calls)
        self.assertEqual("インテックス大阪", merged["events"][0]["venue"])
        self.assertEqual("インテックス大阪", merged["events"][0]["schedule"][0]["venue"])

    def test_online_retailer_title_is_replaced_by_official_detail_heading(self):
        event = {
            "id": "special-more-star-online",
            "sourceType": "sukisuki",
            "primarySource": "sukisuki",
            "group": "MORE STAR",
            "title": "/18日 MORE STAR オンライン特典会",
            "eventDate": "2026-11-16",
            "eventCategory": "online-benefit",
            "startTime": "18:00",
            "venue": "オンライン（SUKISUKI）",
            "url": "https://sukisuki-shop.com/goods/6500000005430",
        }
        row = OfficialRow(
            "MORE STAR", "2026-11-16", "EVENT",
            "/18日 MORE STAR オンライン特典会",
            "https://morestar.asobisystem.com/live_information/detail/47369",
            "kawaii-lab",
        )
        session = OnlineBenefitSession()

        merged, _diagnostics = merge({"events": [event]}, [row], session)

        self.assertEqual(1, session.calls)
        self.assertEqual("☀️Dreamy衣装💫 オンライン特典会", merged["events"][0]["title"])
        self.assertEqual(merged["events"][0]["title"], merged["events"][0]["eventTitle"])
        self.assertEqual(row.url, merged["events"][0]["officialScheduleUrl"])

    def test_hosted_daily_rows_do_not_share_a_multi_date_ticket_bundle(self):
        bundled = {
            "id": "candy-resale-tour-bundle",
            "group": "CANDY TUNE",
            "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - TUNE UP! -",
            "sourceType": "pia-resale",
            "schedule": [
                {"date": "2026-12-08", "venue": "東京ガーデンシアター"},
                {"date": "2026-12-09", "venue": "東京ガーデンシアター"},
            ],
            "eventScope": "kawaii-lab",
        }
        rows = [
            OfficialRow(
                "CANDY TUNE", day, "LIVE", "CANDY TUNE JAPAN TOUR 2026 - TUNE UP! -",
                f"https://candytune.asobisystem.com/live_information/detail/{detail_id}",
                "kawaii-lab",
            )
            for day, detail_id in (("2026-12-08", "40742"), ("2026-12-09", "40743"))
        ]

        self.assertIsNone(match_existing(rows[0], [bundled]))
        self.assertIsNone(match_existing(rows[1], [bundled]))
        self.assertEqual(2, len(collapse_missing(rows)))

        built = [build_event(cluster, {}) for cluster in collapse_missing(rows)]
        self.assertEqual(
            {
                "2026-12-08": "https://candytune.asobisystem.com/live_information/detail/40742",
                "2026-12-09": "https://candytune.asobisystem.com/live_information/detail/40743",
            },
            {event["eventDate"]: event["url"] for event in built},
        )

    def test_daily_schedule_url_is_propagated_to_every_matching_ticket_row(self):
        events = [
            {
                "id": "resale-day-1",
                "group": "CANDY TUNE",
                "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
                "eventDate": "2026-12-08",
                "sourceType": "auto",
                "officialScheduleUrl": "https://candytune.asobisystem.com/live_information/detail/40743",
                "urls": [
                    "https://kawaiilab.asobisystem.com/news/detail/88214",
                    "https://candytune.asobisystem.com/live_information/detail/40743",
                ],
            },
            {
                "id": "resale-day-2",
                "group": "CANDY TUNE",
                "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
                "eventDate": "2026-12-09",
                "sourceType": "auto",
                "officialScheduleUrl": "https://candytune.asobisystem.com/live_information/detail/40743",
                "urls": ["https://candytune.asobisystem.com/live_information/detail/40743"],
            },
        ]
        rows = [
            OfficialRow(
                "CANDY TUNE", day, "LIVE", "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
                f"https://candytune.asobisystem.com/live_information/detail/{detail_id}",
                "kawaii-lab",
            )
            for day, detail_id in (("2026-12-08", "40742"), ("2026-12-09", "40743"))
        ]

        self.assertEqual(1, propagate_official_schedule_urls(events, rows))
        self.assertEqual(rows[0].url, events[0]["officialScheduleUrl"])
        self.assertIn(rows[0].url, events[0]["urls"])
        self.assertNotIn(rows[1].url, events[0]["urls"])
        self.assertEqual(rows[1].url, events[1]["officialScheduleUrl"])

    def test_multi_date_bundle_keeps_its_existing_scalar_link(self):
        event = {
            "group": "CANDY TUNE",
            "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
            "eventDates": ["2026-12-08", "2026-12-09"],
            "officialScheduleUrl": "https://candytune.asobisystem.com/live_information/detail/40743",
        }
        rows = [
            OfficialRow(
                "CANDY TUNE", day, "LIVE", event["eventTitle"],
                f"https://candytune.asobisystem.com/live_information/detail/{detail_id}",
                "kawaii-lab",
            )
            for day, detail_id in (("2026-12-08", "40742"), ("2026-12-09", "40743"))
        ]

        self.assertEqual(0, propagate_official_schedule_urls([event], rows))
        self.assertEqual(rows[1].url, event["officialScheduleUrl"])

    def test_unmatched_official_schedule_row_is_automatically_added(self):
        row = OfficialRow(
            "CANDY TUNE",
            "2026-10-20",
            "LIVE",
            "完全新規公演",
            "https://example.com/live_information/detail/new",
            "kawaii-lab",
        )
        merged, diagnostics = merge({"events": []}, [row], DummySession())

        self.assertEqual(1, diagnostics["addedEvents"])
        self.assertEqual(1, len(merged["events"]))
        event = merged["events"][0]
        self.assertEqual("完全新規公演", event["title"])
        self.assertEqual("2026-10-20", event["eventDate"])
        self.assertEqual("東京都 新規ホール", event["venue"])
        self.assertEqual("17:00", event["openTime"])
        self.assertEqual("18:00", event["startTime"])
        self.assertEqual("official-schedule", event["sourceType"])

    def test_same_group_date_scope_does_not_merge_different_hosted_events(self):
        existing = {
            "id": "hosted-live",
            "group": "CUTIE STREET",
            "eventDate": "2026-12-06",
            "title": "CUTIE STREET 単独ライブ",
            "eventScope": "kawaii-lab",
        }
        row = OfficialRow(
            "CUTIE STREET",
            "2026-12-06",
            "EVENT",
            "『大特典会 in 大阪』",
            "https://cutiestreet.asobisystem.com/live_information/detail/46743",
            "kawaii-lab",
        )
        self.assertIsNone(match_existing(row, [existing]))


if __name__ == "__main__":
    unittest.main()
