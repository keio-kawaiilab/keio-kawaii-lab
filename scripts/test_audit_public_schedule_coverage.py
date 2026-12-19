import json
import unittest

from audit_public_schedule_coverage import audit


def page(events, cards=True):
    snapshot = json.dumps({"events": events}, ensure_ascii=False, separators=(",", ":"))
    articles = ""
    if cards:
        articles = "\n".join(
            f'<article class="card" data-event-id="{event["id"]}"></article>'
            for event in events
            if event.get("eventScope") == "kawaii-lab"
        )
    return (
        '<div class="cards" id="cards">' + articles + '</div>'
        '<script id="snapshot-data" type="application/json">' + snapshot + '</script>'
    )


class PublicScheduleCoverageTests(unittest.TestCase):
    def fixture(self):
        official_url = "https://candytune.asobisystem.com/live_information/detail/45890"
        entry = {
            "group": "CANDY TUNE",
            "date": "2026-12-16",
            "title": "福山梨乃 生誕祭2026",
            "url": official_url,
            "eventScope": "kawaii-lab",
            "representedBy": "raw-birthday",
        }
        event = {
            "id": "performance-candy-2026-12-16",
            "entityType": "performance",
            "group": "CANDY TUNE",
            "participants": ["CANDY TUNE"],
            "title": "CANDY TUNE 福山梨乃 生誕祭 2026",
            "eventDate": "2026-12-16",
            "eventDates": ["2026-12-16"],
            "eventScope": "kawaii-lab",
            "sourceRowIds": ["raw-birthday", "pia-general"],
            "urls": [official_url, "https://t.pia.jp/pia/event/event.do?eventCd=2637488"],
            "offers": [
                {"provider": "official", "ticketType": "FC先行"},
                {"provider": "pia", "ticketType": "一般発売"},
            ],
        }
        return {"publicEvents": [event]}, {"entries": [entry]}, event

    def test_complete_public_chain_passes(self):
        data, index, event = self.fixture()
        self.assertEqual([], audit(data, index, page([event])))

    def test_missing_from_snapshot_blocks_even_when_public_model_has_it(self):
        data, index, _ = self.fixture()
        self.assertTrue(any(
            "missing from schedule snapshot" in error
            for error in audit(data, index, page([]))
        ))

    def test_ended_online_benefit_is_required_in_model_but_not_in_calendar(self):
        from datetime import datetime

        data, index, event = self.fixture()
        event.update(group="FRUITS ZIPPER", participants=["FRUITS ZIPPER"],
                     title="FRUITS ZIPPER クリスマス オンライン特典会", eventCategory="online-benefit",
                     eventDate="2026-12-18", eventDates=["2026-12-18"], startTime="12:00")
        index["entries"][0].update(group="FRUITS ZIPPER", date="2026-12-18")
        before = datetime.fromisoformat("2026-12-18T17:36:37+09:00")
        after = datetime.fromisoformat("2026-12-18T17:36:38+09:00")
        self.assertTrue(audit(data, index, page([]), now=before))
        self.assertEqual([], audit(data, index, page([]), now=after))
        other = dict(event, sourceRowIds=[], urls=[])
        errors = audit({"publicEvents": [other]}, index, page([]), now=after)
        self.assertTrue(any("missing from publicEvents" in error for error in errors))
        event.update(title="FRUITS ZIPPER コンサート", eventCategory="live")
        self.assertTrue(audit(data, index, page([]), now=after))

    def test_candy_christmas_live_end_is_not_the_purchase_cutoff(self):
        from datetime import datetime
        from build_schedule_snapshot import online_benefit_ended

        day = "2026-12-19"
        event = {"group": "CANDY TUNE", "title": "CANDY TUNE クリスマス オンライン特典会",
                 "eventCategory": "online-benefit"}
        for time in ("18:00:00", "21:46:34"):
            self.assertFalse(online_benefit_ended(event, day, "17:00",
                                                 datetime.fromisoformat(day + "T" + time + "+09:00")))
        end = datetime.fromisoformat(day + "T21:46:35+09:00")
        self.assertTrue(online_benefit_ended(event, day, "17:00", end))
        self.assertFalse(online_benefit_ended(dict(event, title="別のオンライン特典会"), day, "17:00", end))

    def test_already_installed_online_benefit_table_can_update_safely(self):
        from fix_schedule_shell import install_online_benefit_visibility

        page = ("function onlineBenefitEnded(e,o){"
                "var match=[[\"old\"]].find(function(x){return x[0]===e.group&&x[1]===day&&true});}")
        updated = install_online_benefit_visibility(page)
        self.assertIn("2026-12-19T21:46:35", updated)
        self.assertNotIn('[["old"]]', updated)
        self.assertEqual(updated, install_online_benefit_visibility(updated))

    def test_missing_from_public_model_blocks(self):
        data, index, event = self.fixture()
        data["publicEvents"] = []
        self.assertTrue(audit(data, index, page([event])))

    def test_missing_static_card_blocks(self):
        data, index, event = self.fixture()
        self.assertTrue(any(
            "missing static card" in error or "snapshot/static-card mismatch" in error
            for error in audit(data, index, page([event], cards=False))
        ))

    def test_joint_public_entity_can_represent_participant_schedule_row(self):
        data, index, event = self.fixture()
        event["id"] = "performance-joint"
        event["group"] = "KAWAII LAB.合同"
        event["participants"] = ["CANDY TUNE", "FRUITS ZIPPER"]
        self.assertEqual([], audit(data, index, page([event])))

    def test_punctuation_only_hosted_venue_blocks_publication(self):
        data, index, event = self.fixture()
        event["venue"] = "："
        self.assertTrue(any(
            "punctuation-only venue" in error
            for error in audit(data, index, page([event]))
        ))

    def test_duplicate_hosted_same_show_blocks_publication(self):
        data, index, event = self.fixture()
        event["startTime"] = "19:00"
        duplicate = dict(event)
        duplicate["id"] = "performance-candy-duplicate"
        duplicate["venue"] = "："
        data["publicEvents"] = [event, duplicate]
        self.assertTrue(any(
            "duplicate hosted physical performance" in error
            for error in audit(data, index, page([event, duplicate]))
        ))

    def test_official_url_fallback_survives_canonical_id_change(self):
        data, index, event = self.fixture()
        event["sourceRowIds"] = ["different-id"]
        self.assertEqual([], audit(data, index, page([event])))


if __name__ == "__main__":
    unittest.main()
