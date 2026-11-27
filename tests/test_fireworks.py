"""Tests for the Fireworks provider."""

from __future__ import annotations

import unittest

from support import ProviderCase, write
from providers import common, fireworks


class FireworksTests(ProviderCase):
    def test_not_signed_in_when_no_key(self):
        row = fireworks.collect(lambda *a, **k: common.Response(500), self.home, {})
        self.assertEqual(row["status"], common.NOT_SIGNED_IN)

    def test_collects_prepaid_spend_against_funded_amount(self):
        write(self.home, ".config/omarchy/agents/fireworks.json",
              {"accountId": "my-acct", "fundedAmount": 100, "fundedAt": "2026-11-01"})

        def fake_request(method, url, hosts, headers, body=None, error_body=False):
            self.assertIn("api.fireworks.ai", hosts)
            if "usageCosts:query" in url:
                return common.Response(200, {"subtotal": {"units": "25", "nanos": 500_000_000}})
            return common.Response(404)

        row = fireworks.collect(fake_request, self.home, {"FIREWORKS_API_KEY": "fw-test"})
        self.assertEqual(row["status"], common.OK)
        self.assertEqual(row["plan"], "Prepaid ($25.50 / $100)")
        self.assertEqual(len(row["metrics"]), 1)
        self.assertEqual(row["metrics"][0]["label"], "Prepaid")
        self.assertAlmostEqual(row["metrics"][0]["percent"], 25.5)

    def test_discovers_account_and_falls_back_to_billing_summary(self):
        def fake_request(method, url, hosts, headers, body=None, error_body=False):
            if "/v1/accounts?" in url:
                return common.Response(200, {"accounts": [{"name": "accounts/auto-acct"}]})
            if "usageCosts:query" in url:
                return common.Response(403)
            if "billing/summary" in url:
                return common.Response(200, {"lineItems": [
                    {"totalCost": {"units": "12", "nanos": 340_000_000}},
                    {"totalCost": {"units": "3", "nanos": 230_000_000}},
                ]})
            return common.Response(404)

        row = fireworks.collect(fake_request, self.home, {"FIREWORKS_API_KEY": "fw-test"})
        self.assertEqual(row["status"], common.OK)
        self.assertEqual(row["plan"], "Prepaid ($15.57 MTD)")
        self.assertEqual(row["metrics"][0]["label"], "MTD spend")


if __name__ == "__main__":
    unittest.main()
