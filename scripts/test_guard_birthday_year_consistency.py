import unittest

from guard_birthday_year_consistency import birthday_year_problem


class BirthdayGuardArchiveTest(unittest.TestCase):
    def test_verified_ppv_can_end_after_the_performance_but_not_ordinary_admission(self):
        seller = "https://www.mellow-fan.com/ppv/fukuyamarino2026"
        row = dict(title="CANDY TUNE 福山梨乃 生誕祭 2026", eventDate="2026-12-16",
                   ticketType="PPV視聴券（アーカイブ視聴は1/3 23:59まで）",
                   applyStart="2026-12-15T17:00", applyEnd="2027-01-03T20:00",
                   archiveViewEnd="2027-01-03T23:59", url=seller, deadlineSource=seller,
                   applicationWindowSource=seller, deadlineVerified=True, applicationWindowVerified=True,
                   sourceChannel="known-official-correction")
        self.assertIsNone(birthday_year_problem(row))
        for extra in (
            dict(ticketType="一般発売"), dict(deadlineVerified=False),
            dict(url="https://t.pia.jp/"), dict(archiveViewEnd="2027-01-03T19:59"),
        ):
            self.assertEqual("applyEnd-is-after-performance-date", birthday_year_problem({**row, **extra}))
        self.assertEqual("explicit-title-year-does-not-match-performance-year",
                         birthday_year_problem(dict(row, eventDate="2025-12-16")))
        self.assertEqual("applyStart-is-after-performance-date",
                         birthday_year_problem(dict(row, applyStart="2027-01-01T18:00")))
