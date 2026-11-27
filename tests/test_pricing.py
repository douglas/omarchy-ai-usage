"""Tests for local usage pricing, Codex spend_limit, Antigravity CLI fallback, and Claude read-only mode."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import time
import unittest
from unittest import mock

from support import PAST_EXP, ProviderCase, write
from local_usage import fireworks as local_fireworks, pricing, report, scan
from providers import antigravity, claude, codex, common


class PricingAndImprovementsTests(ProviderCase):
    def test_pricing_defaults_and_overrides(self):
        self.assertAlmostEqual(
            pricing.estimate_cost("claude", "claude-opus-5-5", 1_000_000, 100_000, 0, 0, {}),
            7.5,
        )
        write(self.home, ".config/omarchy/agents/pricing.json",
              {"claude-opus-5-5": {"input": 10.0, "output": 30.0, "cacheRead": 1.0, "cacheWrite": 0.0}})
        overrides = pricing.load_overrides(self.home, {})
        self.assertAlmostEqual(
            pricing.estimate_cost("claude", "claude-opus-5-5", 1_000_000, 100_000, 0, 0, overrides),
            13.0,
        )

    def test_report_includes_cost_usd(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = scan.open_database(os.path.join(tmp, "usage.db"))
            now = time.time()
            conn.execute(
                "INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?)",
                ("k1", now, "claude", "s1", "claude-opus-5-5", 1_000_000, 0, 0, 100_000, 0),
            )
            conn.commit()
            windows = report.windows(conn, now, ["claude"], overrides={})
            conn.close()
            self.assertAlmostEqual(windows["today"]["costUsd"], 7.5)
            self.assertAlmostEqual(windows["today"]["models"][0]["costUsd"], 7.5)
            self.assertAlmostEqual(windows["today"]["providers"][0]["costUsd"], 7.5)

    def test_codex_parses_enterprise_spend_limit(self):
        payload = {
            "plan_type": "enterprise",
            "spend_limit": {"used_percent": 56.4, "reset_at": "2026-12-01T00:00:00Z"},
        }
        metrics = codex.parse(payload)
        self.assertEqual(len(metrics), 1)
        self.assertEqual(metrics[0]["label"], "Spend limit")
        self.assertAlmostEqual(metrics[0]["percent"], 56.4)

    def test_antigravity_cli_fallback_parses_tsv(self):
        tsv = (
            "Gemini Models\tWeekly Limit Remaining\t74%\t2026-12-04T10:26:21Z\n"
            "Gemini Models\tFive Hour Limit Remaining\t95%\t2026-11-27T20:26:21Z\n"
        )
        metrics = antigravity._parse_cli_usage(tsv)
        self.assertEqual([m["label"] for m in metrics], ["Gemini", "Gemini Weekly"])
        self.assertAlmostEqual(metrics[0]["percent"], 5.0)
        self.assertAlmostEqual(metrics[1]["percent"], 26.0)

    def test_claude_readonly_creds_skips_refresh_write(self):
        write(self.home, ".claude/.credentials.json",
              {"claudeAiOauth": {"accessToken": "old", "refreshToken": "ref", "expiresAt": PAST_EXP * 1000}})
        called = []

        def fake_request(*args, **kwargs):
            called.append(args)
            return common.Response(200, {})

        row = claude.collect(fake_request, self.home, {"OMARCHY_AI_USAGE_READONLY_CREDS": "1"})
        self.assertEqual(row["status"], common.EXPIRED)
        self.assertEqual(called, [])

    def test_local_fireworks_query_and_mtd_window(self):
        now = time.time()
        iso = time.strftime("%Y-%m-%dT12:00:00Z", time.gmtime(now))
        write(self.home, ".cache/omarchy/agent-usage/fireworks-usage-test.json", {
            "serverlessCosts": [{
                "startTime": iso,
                "modelName": "accounts/fireworks/models/kimi-k3",
                "uncachedPromptTokens": "1000000",
                "cachedPromptTokens": "0",
                "completionTokens": "1000000",
            }]
        })
        with tempfile.TemporaryDirectory() as tmp:
            conn = scan.open_database(os.path.join(tmp, "usage.db"))
            scan.scan(conn, [local_fireworks.query(self.home, {"XDG_CACHE_HOME": os.path.join(self.home, ".cache")})], now=now)
            windows = report.windows(conn, now, ["fireworks"], overrides={})
            conn.close()
            self.assertIn("mtd", windows)
            self.assertAlmostEqual(windows["mtd"]["costUsd"], 3.1)
            self.assertEqual(windows["mtd"]["models"][0]["name"], "kimi-k3")


if __name__ == "__main__":
    unittest.main()
