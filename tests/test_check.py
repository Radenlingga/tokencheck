"""Verdict-engine tests: recorded fixtures plus synthetic edge cases."""

import unittest
from datetime import datetime, timedelta, timezone

from helpers import NOW, load_fixture
from tokencheck import models
from tokencheck.check import (
    BAD,
    GOOD,
    INFO,
    WARN,
    VERDICT_CAREFUL,
    VERDICT_ESTABLISHED,
    VERDICT_RISKY,
    analyze,
)
from tokencheck.models import Pool, Token, TxWindow
from tokencheck.solana import HolderFacts, MintFacts, OnchainFacts


def make_pool(age_days, reserve, buys=0, sells=0, volume_h24=None, address="pool1"):
    created = NOW - timedelta(days=age_days)
    return Pool(
        address=address,
        name="TEST / SOL",
        created_at=created,
        reserve_usd=reserve,
        volume_usd={"h24": volume_h24} if volume_h24 is not None else {},
        transactions={"h24": TxWindow(buys=buys, sells=sells)},
    )


def make_token(**overrides):
    fields = dict(
        address="TestTokenAddress1111111111111111111111111",
        name="Test Token",
        symbol="TEST",
        price_usd=1.0,
        volume_h24_usd=50_000.0,
        total_reserve_usd=None,
    )
    fields.update(overrides)
    return Token(**fields)


class TestRecordedFixtures(unittest.TestCase):
    def test_established_token_verdict(self):
        token = models.parse_token(load_fixture("established_token.json"))
        pools = models.parse_pools(load_fixture("established_pools.json"))
        result = analyze(token, pools, now=NOW)
        self.assertEqual(result.verdict, VERDICT_ESTABLISHED)
        self.assertGreaterEqual(result.score, 3)
        self.assertEqual(result.pool_count, 5)
        self.assertAlmostEqual(result.total_liquidity_usd, 3463422.29, places=1)
        self.assertTrue(any(r.level == GOOD for r in result.reasons))

    def test_brand_new_token_verdict(self):
        token = models.parse_token(load_fixture("new_token.json"))
        pools = models.parse_pools(load_fixture("new_pools.json"))
        result = analyze(token, pools, now=NOW)
        self.assertEqual(result.verdict, VERDICT_RISKY)
        self.assertLess(result.score, 0)
        # Age and empty liquidity must both be flagged as bad.
        bad_texts = " ".join(r.text for r in result.reasons if r.level == BAD)
        self.assertIn("ago", bad_texts)


class TestSyntheticCases(unittest.TestCase):
    def test_no_pools_is_very_risky(self):
        result = analyze(make_token(), [], now=NOW)
        self.assertEqual(result.verdict, VERDICT_RISKY)
        self.assertEqual(result.pool_count, 0)
        self.assertTrue(any(r.level == BAD for r in result.reasons))

    def test_old_token_thin_liquidity_is_not_established(self):
        pools = [make_pool(400, 5_000)]
        result = analyze(make_token(total_reserve_usd=5_000), pools, now=NOW)
        self.assertNotEqual(result.verdict, VERDICT_ESTABLISHED)

    def test_concentration_in_one_pool_is_flagged(self):
        pools = [
            make_pool(400, 990_000, address="big"),
            make_pool(400, 10_000, address="small"),
        ]
        result = analyze(
            make_token(total_reserve_usd=1_000_000), pools, now=NOW
        )
        self.assertAlmostEqual(result.top_pool_share_pct, 99.0, places=0)
        self.assertTrue(
            any(
                r.level == BAD and "one single pool" in r.text
                for r in result.reasons
            )
        )

    def test_zero_volume_is_flagged_bad(self):
        pools = [make_pool(400, 500_000)]
        result = analyze(
            make_token(volume_h24_usd=0.0, total_reserve_usd=500_000),
            pools,
            now=NOW,
        )
        self.assertTrue(
            any(
                r.level == BAD and "Nobody traded" in r.text
                for r in result.reasons
            )
        )

    def test_one_sided_selling_is_flagged(self):
        pools = [make_pool(400, 500_000, buys=10, sells=90)]
        result = analyze(
            make_token(total_reserve_usd=500_000), pools, now=NOW
        )
        self.assertEqual(result.buys_h24, 10)
        self.assertEqual(result.sells_h24, 90)
        self.assertTrue(
            any(
                r.level == WARN and "far more sells" in r.text
                for r in result.reasons
            )
        )

    def test_healthy_midrange_token_is_be_careful(self):
        # 60 days old (+1), $50K liquidity (0), some volume (0): score 1.
        pools = [make_pool(60, 50_000)]
        result = analyze(
            make_token(volume_h24_usd=5_000.0, total_reserve_usd=50_000),
            pools,
            now=NOW,
        )
        self.assertEqual(result.verdict, VERDICT_CAREFUL)

    def test_unknown_age_is_reported_not_invented(self):
        pool = make_pool(400, 500_000)
        pool.created_at = None
        result = analyze(
            make_token(total_reserve_usd=500_000), [pool], now=NOW
        )
        self.assertIsNone(result.age_days)
        self.assertTrue(
            any("could not tell when trading started" in r.text
                for r in result.reasons)
        )


def make_facts(mint_available=True, mint_active=False, freeze_active=False,
               holders_available=True, top10=None):
    return OnchainFacts(
        mint=MintFacts(
            available=mint_available,
            mint_authority_active=mint_active,
            freeze_authority_active=freeze_active,
        ),
        holders=HolderFacts(
            available=holders_available,
            top10_share_pct=top10,
            top1_share_pct=None,
            accounts_seen=20 if top10 is not None else 0,
        ),
    )


def strong_market():
    """A token whose market-only score is 5 (age +2, liquidity +2,
    volume +1; two pools so no concentration penalty)."""
    token = make_token(total_reserve_usd=1_000_000,
                       volume_h24_usd=50_000.0)
    pools = [
        make_pool(400, 600_000, address="big"),
        make_pool(400, 400_000, address="small"),
    ]
    return token, pools


class TestOnchainFindings(unittest.TestCase):
    def test_revoked_authorities_and_spread_holders_change_nothing(self):
        token, pools = strong_market()
        baseline = analyze(token, pools, now=NOW)
        result = analyze(
            token, pools, now=NOW,
            onchain=make_facts(top10=10.0),
        )
        self.assertEqual(result.score, baseline.score)
        self.assertEqual(result.verdict, VERDICT_ESTABLISHED)
        self.assertFalse(result.mint_authority_active)
        self.assertFalse(result.freeze_authority_active)
        self.assertAlmostEqual(result.top10_holder_share_pct, 10.0)
        good_texts = " ".join(
            r.text for r in result.reasons if r.level == GOOD
        )
        self.assertIn("switched off for good", good_texts)
        self.assertIn("spread out", good_texts)

    def test_active_mint_authority_is_a_warning_and_costs_a_point(self):
        token, pools = strong_market()
        baseline = analyze(token, pools, now=NOW)
        result = analyze(
            token, pools, now=NOW,
            onchain=make_facts(mint_active=True, top10=10.0),
        )
        self.assertEqual(result.score, baseline.score - 1)
        self.assertTrue(result.mint_authority_active)
        self.assertTrue(
            any(
                r.level == WARN and "create more" in r.text
                for r in result.reasons
            )
        )

    def test_active_freeze_authority_is_a_warning_and_costs_a_point(self):
        token, pools = strong_market()
        baseline = analyze(token, pools, now=NOW)
        result = analyze(
            token, pools, now=NOW,
            onchain=make_facts(freeze_active=True, top10=10.0),
        )
        self.assertEqual(result.score, baseline.score - 1)
        self.assertTrue(result.freeze_authority_active)
        self.assertTrue(
            any(
                r.level == WARN and "freeze" in r.text
                for r in result.reasons
            )
        )

    def test_very_concentrated_holders_are_bad(self):
        token, pools = strong_market()
        baseline = analyze(token, pools, now=NOW)
        result = analyze(
            token, pools, now=NOW, onchain=make_facts(top10=83.0)
        )
        self.assertEqual(result.score, baseline.score - 2)
        self.assertTrue(
            any(
                r.level == BAD and "10 biggest accounts" in r.text
                for r in result.reasons
            )
        )

    def test_moderately_concentrated_holders_warn(self):
        token, pools = strong_market()
        baseline = analyze(token, pools, now=NOW)
        result = analyze(
            token, pools, now=NOW, onchain=make_facts(top10=60.0)
        )
        self.assertEqual(result.score, baseline.score - 1)
        self.assertTrue(
            any(r.level == WARN for r in result.reasons)
        )

    def test_some_concentration_is_info_only(self):
        token, pools = strong_market()
        baseline = analyze(token, pools, now=NOW)
        result = analyze(
            token, pools, now=NOW, onchain=make_facts(top10=30.0)
        )
        self.assertEqual(result.score, baseline.score)
        self.assertTrue(
            any(
                r.level == INFO and "10 biggest accounts" in r.text
                for r in result.reasons
            )
        )

    def test_all_bad_onchain_signals_can_flip_the_verdict(self):
        token, pools = strong_market()
        result = analyze(
            token, pools, now=NOW,
            onchain=make_facts(mint_active=True, freeze_active=True,
                               top10=83.0),
        )
        # Market score 5, on-chain delta -1 -1 -2 -> 1: Be careful.
        self.assertEqual(result.score, 1)
        self.assertEqual(result.verdict, VERDICT_CAREFUL)

    def test_unavailable_reads_are_reported_not_guessed(self):
        token, pools = strong_market()
        baseline = analyze(token, pools, now=NOW)
        result = analyze(
            token, pools, now=NOW,
            onchain=make_facts(mint_available=False,
                               holders_available=False),
        )
        self.assertEqual(result.score, baseline.score)
        self.assertTrue(result.onchain_attempted)
        self.assertIsNone(result.mint_authority_active)
        self.assertIsNone(result.top10_holder_share_pct)
        info_texts = " ".join(
            r.text for r in result.reasons if r.level == INFO
        )
        self.assertIn("could not check who controls", info_texts)
        self.assertIn("could not check how the tokens are spread",
                      info_texts)

    def test_holders_available_but_share_unknown_degrades(self):
        token, pools = strong_market()
        result = analyze(
            token, pools, now=NOW,
            onchain=make_facts(top10=None),
        )
        self.assertIsNone(result.top10_holder_share_pct)
        self.assertTrue(
            any("could not check how the tokens are spread" in r.text
                for r in result.reasons)
        )

    def test_no_pools_still_reports_onchain_findings(self):
        result = analyze(
            make_token(), [], now=NOW,
            onchain=make_facts(mint_active=True, top10=10.0),
        )
        self.assertEqual(result.verdict, VERDICT_RISKY)
        self.assertTrue(result.mint_authority_active)
        self.assertTrue(
            any("create more" in r.text for r in result.reasons)
        )


if __name__ == "__main__":
    unittest.main()
