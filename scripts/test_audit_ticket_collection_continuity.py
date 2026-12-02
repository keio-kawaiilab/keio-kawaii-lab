import unittest
from types import SimpleNamespace
from unittest.mock import patch

import audit_ticket_collection_continuity as audit


class TicketCollectionContinuityTests(unittest.TestCase):
    def test_lawson_health_check_uses_browser_profile_and_slow_edge_budget(self):
        response = SimpleNamespace(
            status_code=200,
            text="x" * 400,
            raise_for_status=lambda: None,
        )
        with patch.object(audit.requests, "get", return_value=response) as get:
            ok, message, status = audit.fetch_check("https://l-tike.com/artist/test/")

        self.assertTrue(ok)
        self.assertEqual("ok", message)
        self.assertEqual(200, status)
        self.assertEqual("https://cdn.l-tike.com/artist/test/", get.call_args.args[0])
        self.assertEqual(audit.LAWSON_HTTP_TIMEOUT, get.call_args.kwargs["timeout"])
        self.assertIn("Mozilla/5.0", get.call_args.kwargs["headers"]["User-Agent"])

    def test_official_health_check_keeps_explicit_integrity_bot_identity(self):
        response = SimpleNamespace(
            status_code=200,
            text='<a href="/news/detail/123">news</a>' + "x" * 400,
            raise_for_status=lambda: None,
        )
        with patch.object(audit.requests, "get", return_value=response) as get:
            ok, _, _ = audit.fetch_check(
                "https://candytune.asobisystem.com/news/1/",
                "/news/detail/",
            )

        self.assertTrue(ok)
        self.assertEqual(audit.HTTP_TIMEOUT, get.call_args.kwargs["timeout"])
        self.assertEqual(audit.USER_AGENT, get.call_args.kwargs["headers"]["User-Agent"])


if __name__ == "__main__":
    unittest.main()
