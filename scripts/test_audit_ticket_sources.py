import unittest
from pathlib import Path

import audit_ticket_sources as audit


class AuditTicketSourcesTests(unittest.TestCase):
    def test_official_shiraishi_ppv_is_a_direct_source(self):
        registry = audit.load(Path(__file__).resolve().parents[1] / audit.REGISTRY_PATH)
        seller = "https://www.mellow-fan.com/ppv/shiraishimayumi2026"
        announcement = "https://x.com/SWEET_STEADY/status/2129848388086628641"
        event = {
            "group": "SWEET STEADY",
            "eventDate": "2026-12-08",
            "title": "SWEET STEADY 白石まゆみ BIRTHDAY LIVE 2026",
            "eventScope": "kawaii-lab",
            "ticketType": "PPV視聴券",
            "applyStart": "2026-12-07T17:00",
            "applyEnd": "2026-12-27T20:00",
            "urls": [seller, announcement],
        }

        self.assertEqual(audit.audit_registry(registry), [])
        self.assertEqual(audit.audit_live_source_coverage(registry, {"events": [event]}), ([], []))
        errors, warnings = audit.audit_live_source_coverage(
            registry, {"events": [{**event, "urls": [announcement]}]}
        )
        self.assertEqual(len(errors), 1)
        self.assertEqual(warnings, [])

    def test_k_arena_club_membership_window_has_its_own_direct_source(self):
        registry = audit.load(Path(__file__).resolve().parents[1] / audit.REGISTRY_PATH)
        notice = "https://members.k-arena-club.com/sitenews_det.php?id=22262"
        login = "https://members.k-arena-club.com/sitenews_det.php?id=22263"
        listing = "https://k-arena.com/schedule/20270213-1/"
        self.assertEqual("k-arena-club", audit.mapped_source(notice, registry))
        self.assertEqual("k-arena-club", audit.mapped_source(login, registry))
        self.assertIsNone(audit.mapped_source(listing, registry))
        event = dict(group="KAWAII LAB.合同", eventDate="2027-02-13", eventScope="kawaii-lab",
                     ticketType="Ｋアリーナクラブ会員限定抽選", applyStart="2026-12-12T12:00",
                     applyEnd="2026-12-17T23:59", url=login, applicationWindowSource=notice)
        self.assertEqual(([], []), audit.audit_live_source_coverage(registry, {"events": [event]}))

    def test_history_accepts_registered_source_subdomain(self):
        registry = {
            "sources": {
                "promoter": {
                    "label": "Promoter",
                    "kind": "promoter",
                    "publishPolicy": "direct",
                }
            },
            "hostRules": {"red-hot.ne.jp": "promoter"},
        }
        history = {
            "entries": [{
                "id": "general-sale",
                "group": "CANDY TUNE",
                "eventDate": "2026-10-08",
                "ticketType": "一般発売",
                "applyStart": "2026-09-12T10:00",
                "sourceKey": "promoter",
                "sourceUrl": "https://www.red-hot.ne.jp/play/detail.php?pid=example",
                "publishable": True,
                "windowCompleteness": "start-only",
            }]
        }

        errors, report = audit.audit_history(registry, history)

        self.assertEqual(errors, [])
        self.assertEqual(report["bySource"], {"promoter": 1})


if __name__ == "__main__":
    unittest.main()
