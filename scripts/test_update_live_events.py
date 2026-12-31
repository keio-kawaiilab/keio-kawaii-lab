import unittest

from bs4 import BeautifulSoup

import update_live_events as u


class ParserTests(unittest.TestCase):
    def test_repeated_deadline_is_not_a_window(self):
        deadline = "受付期間：～2026年9月14日（月）25:00まで"
        body = f"最速先行\n{deadline}\nFC先行\n{deadline}"
        self.assertEqual([], u.extract_windows(body, 2026))
        self.assertEqual([("2026-09-22T00:00", "2026-09-27T23:59")],
                         u.extract_windows(body + "\n受付期間：9/22 0:00〜9/27 23:59", 2026))
        self.assertEqual([("2026-09-22", "2026-09-22")],
                         u.extract_windows("受付期間：9/22〜9/22", 2026))

    def test_annx_fc_uses_organizer_window_not_pia_deadline_as_start(self):
        from unittest.mock import Mock
        session = Mock()
        session.get.return_value.text = (
            "<p>2026.09.01</p><p>日程：2027年1月23日(土)</p>"
            "<p>会場：横浜アリーナ</p><p>開場15:00 開演16:30</p>"
            "<p>最速先行</p><p>受付期間：～2026年9月14日（月）25:00まで</p>"
            "<p>＜FRUITS ZIPPER OFFICIAL FANCLUB 先行受付＞</p>"
            "<p>受付期間：～2026年9月14日（月）25:00まで</p>"
        )
        title = "FRUITS ZIPPERのオールナイトニッポンX in 横浜アリーナ FC先行受付開始"
        url = "https://fruitszipper.asobisystem.com/news/detail/88520"
        candidate = u.Candidate("FRUITS ZIPPER", title, url)
        rows, review = u.parse_candidate(session, candidate)
        self.assertIsNone(review)
        row, = rows
        self.assertEqual(("FC先行", "2026-09-01T00:25", "2026-09-15T01:00"),
                         (row["ticketType"], row["applyStart"], row["applyEnd"]))
        self.assertEqual("https://event.1242.com/events/fzannx/", row["windowEvidenceUrl"])
        self.assertEqual(([], None), u.parse_candidate(session, u.Candidate(candidate.group, title, url+"1")))
        session.get.return_value.text = session.get.return_value.text.replace("25:00", "23:59")
        self.assertEqual(([], None), u.parse_candidate(session, candidate))

    def test_window_with_years(self):
        text = "受付期間：2026年7月26日(日)12:00～2026年8月2日(日)23:59"
        self.assertEqual(
            u.extract_window(text, 2026),
            ("2026-07-26T12:00", "2026-08-02T23:59"),
        )

    def test_window_without_years(self):
        text = "受付期間：6月6日(土)18:00〜6月14日(日)23:59"
        self.assertEqual(
            u.extract_window(text, 2026),
            ("2026-06-06T18:00", "2026-06-14T23:59"),
        )

    def test_window_slash_format_from_real_style(self):
        text = "受付期間：8/3（日）20:00〜8/25（月）23:59"
        self.assertEqual(
            u.extract_window(text, 2025),
            ("2025-08-03T20:00", "2025-08-25T23:59"),
        )

    def test_late_night_24h_plus_window_is_normalized(self):
        text = "受付期間：2026年8月31日(月)24:25〜9月14日(月)25:00"
        self.assertEqual(
            u.extract_window(text, 2026),
            ("2026-09-01T00:25", "2026-09-15T01:00"),
        )

    def test_cross_year_window(self):
        text = "受付期間：2026年12月28日(月)18:00〜1月3日(日)23:59"
        self.assertEqual(
            u.extract_window(text, 2026),
            ("2026-12-28T18:00", "2027-01-03T23:59"),
        )

    def test_multiple_event_dates_with_venues(self):
        lines = [
            "日程：2026年8月29日（土）",
            "会場：戸田市文化会館",
            "日程：9月4日（金）",
            "会場：カルッツかわさき",
        ]
        self.assertEqual(
            u.extract_event_occurrences(lines, "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -", "2026-06-06"),
            [
                ("2026-08-29", "戸田市文化会館", None, None),
                ("2026-09-04", "カルッツかわさき", None, None),
            ],
        )

    def test_labeled_deadlines(self):
        text = "当落発表：2026年8月5日(水)18:00\n入金期限：8/8(土)23:59"
        self.assertEqual(u.extract_labeled_date(text, u.RESULT_LABELS, 2026), "2026-08-05T18:00")
        self.assertEqual(u.extract_labeled_date(text, u.PAYMENT_LABELS, 2026), "2026-08-08T23:59")

    def test_multiple_distinct_windows_are_detected(self):
        text = (
            "受付期間：2026年8月1日(土)12:00〜8月5日(水)23:59\n"
            "受付期間：2026年8月8日(土)12:00〜8月12日(水)23:59"
        )
        self.assertEqual(len(u.extract_windows(text, 2026)), 2)

    def test_fruits_zipper_real_article_style(self):
        text = (
            "2026.05.26\n"
            "日程：2026年9月3日（木）\n"
            "時間：OPEN 17:30 / START 18:30\n"
            "会場：神奈川県 よこすか芸術劇場（大劇場）\n"
            "日程：2026年9月16日（水）\n"
            "会場：埼玉県 大宮ソニックシティ 大ホール\n"
            "受付期間：2026年5月26日（火）18:00～2026年6月1日（月）23:59"
        )
        self.assertEqual(u.article_date_from_text(text), "2026-05-26")
        self.assertEqual(
            u.extract_window(text, 2026),
            ("2026-05-26T18:00", "2026-06-01T23:59"),
        )
        lines = [u.normalize_space(x) for x in text.splitlines() if u.normalize_space(x)]
        self.assertEqual(
            u.extract_event_occurrences(lines, "FRUITS ZIPPER JAPAN TOUR 2026 - AUTUMN -", "2026-05-26"),
            [
                ("2026-09-03", "神奈川県 よこすか芸術劇場（大劇場）", "17:30", "18:30"),
                ("2026-09-16", "埼玉県 大宮ソニックシティ 大ホール", None, None),
            ],
        )

    def test_japanese_open_and_start_labels(self):
        self.assertEqual(
            u.extract_performance_time(["開場：16:00／開演：17:00"]),
            ("16:00", "17:00"),
        )

    def test_japanese_time_before_open_and_start_labels(self):
        self.assertEqual(
            u.extract_performance_time(["【時間】17:00開場／18:00開演（両日共通）"]),
            ("17:00", "18:00"),
        )

    def test_bracketed_event_labels_include_venue_and_shared_time(self):
        lines = [
            "【開催日】2027年1月19日（火）・20日（水）",
            "【会場】[東京]日本武道館",
            "【時間】17:00開場／18:00開演（両日共通）",
        ]
        self.assertEqual(
            u.extract_event_occurrences(lines, "災害支援基金コンサート", "2026-10-19"),
            [("2027-01-19", "[東京]日本武道館", "17:00", "18:00")],
        )

    def test_multiday_external_performers_are_scoped_to_requested_date(self):
        text = (
            "開催日 2027年1月19日・20日\n"
            "2027年1月19日公演\n"
            "CANDY TUNE／SWEET STEADY／FRUITS ZIPPER\n"
            "2027年1月20日公演\n"
            "OTHER ARTIST"
        )
        self.assertEqual(
            u.extract_target_participants(text, "2027-01-19"),
            ["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY"],
        )

    def test_ticket_support_link_is_not_used_as_application_url(self):
        soup = BeautifulSoup(
            '<a href="https://pia.jp/info/ticket_support/">問い合わせ</a>',
            "html.parser",
        )
        self.assertIsNone(u.extract_application_url(soup))

    def test_uniharu_fc_application_link_beats_lawson_faq(self):
        for host, article, feature in (
            ("candytune", "98076", "e986a23a46f91c62bb3141596256945f"),
            ("cutiestreet", "98077", "71f1414b746ab6cdfcbc948993ad78cd"),
        ):
            source = f"https://{host}.asobisystem.com/news/detail/{article}"
            target = f"https://{host}.asobisystem.com/feature/{feature}?_normalbrowse_=1"
            soup = BeautifulSoup(
                f'<a href="https://faq.l-tike.com/">問い合わせ</a>'
                f'<a href="{target}">お申込みはこちら</a>', "html.parser",
            )
            self.assertEqual(u.extract_application_url(soup, source, "FC先行"), target)
            self.assertIsNone(u.extract_application_url(soup, source, "一般発売"))

    def test_fc_feature_must_be_same_site_and_unambiguous(self):
        source = "https://candytune.asobisystem.com/news/detail/98076"
        soup = BeautifulSoup(
            '<a href="https://cutiestreet.asobisystem.com/feature/71f1414b746ab6cdfcbc948993ad78cd">お申込みはこちら</a>'
            '<a href="https://faq.l-tike.com/">問い合わせ</a>', "html.parser",
        )
        self.assertIsNone(u.extract_application_url(soup, source, "FC先行"))

    def test_official_pia_reception_link_is_used(self):
        soup = BeautifulSoup(
            '<a href="https://w.pia.jp/t/charityconcert2027/">お申し込みはこちら</a>',
            "html.parser",
        )
        self.assertEqual(
            u.extract_application_url(soup),
            "https://w.pia.jp/t/charityconcert2027/",
        )


if __name__ == "__main__":
    unittest.main()
