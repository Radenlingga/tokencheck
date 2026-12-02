"""Rendering tests: wording, attribution, and HTML safety."""

import unittest

from helpers import NOW, load_fixture
from tokencheck import models
from tokencheck.check import analyze
from tokencheck.models import Token
from tokencheck.report import (
    ATTRIBUTION,
    DISCLAIMER,
    RPC_ATTRIBUTION,
    render_html_card,
    render_text,
    result_to_dict,
)
from tokencheck.solana import HolderFacts, MintFacts, OnchainFacts


def fixture_result():
    token = models.parse_token(load_fixture("established_token.json"))
    pools = models.parse_pools(load_fixture("established_pools.json"))
    return analyze(token, pools, now=NOW)


def onchain_result():
    token = models.parse_token(load_fixture("established_token.json"))
    pools = models.parse_pools(load_fixture("established_pools.json"))
    facts = OnchainFacts(
        mint=MintFacts(available=True),
        holders=HolderFacts(available=True, top10_share_pct=12.0,
                            top1_share_pct=3.0, accounts_seen=20),
    )
    return analyze(token, pools, now=NOW, onchain=facts)


class TestTextReport(unittest.TestCase):
    def test_text_card_contents(self):
        text = render_text(fixture_result())
        self.assertIn("VERDICT: LOOKS ESTABLISHED", text)
        self.assertIn("JUP", text)
        self.assertIn(ATTRIBUTION, text)
        self.assertIn("not financial advice", text)

    def test_text_card_never_recommends_trading(self):
        text = render_text(fixture_result()).lower()
        self.assertNotIn("you should buy", text)
        self.assertNotIn("you should sell", text)
        self.assertNotIn("we recommend", text)


class TestHtmlCard(unittest.TestCase):
    def test_html_card_contents(self):
        card = render_html_card(fixture_result())
        self.assertIn("verdict-good", card)
        self.assertIn("Looks established", card)
        self.assertIn(ATTRIBUTION, card)
        self.assertIn(DISCLAIMER[:30], card)

    def test_html_escapes_token_name(self):
        token = Token(
            address="SomeAddress111111111111111111111111111111",
            name="<script>alert(1)</script>",
            symbol="EVIL",
        )
        result = analyze(token, [], now=NOW)
        card = render_html_card(result)
        self.assertNotIn("<script>alert(1)</script>", card)
        self.assertIn("&lt;script&gt;", card)


class TestDictView(unittest.TestCase):
    def test_dict_shape(self):
        data = result_to_dict(fixture_result())
        self.assertEqual(data["verdict"], "Looks established")
        self.assertEqual(data["attribution"], "Data by CoinGecko API")
        self.assertTrue(data["reasons"])
        self.assertIn("level", data["reasons"][0])
        self.assertIn("text", data["reasons"][0])


class TestOnchainRendering(unittest.TestCase):
    def test_text_card_shows_authority_lines_and_rpc_attribution(self):
        text = render_text(onchain_result())
        self.assertIn(
            "Creator can still print more tokens: "
            "no — that power is switched off for good",
            text,
        )
        self.assertIn("Creator can freeze wallets:", text)
        self.assertIn("Biggest 10 wallets hold: about 12%", text)
        self.assertIn(RPC_ATTRIBUTION, text)
        self.assertIn(ATTRIBUTION, text)

    def test_text_card_without_onchain_has_no_rpc_lines(self):
        text = render_text(fixture_result())
        self.assertNotIn(RPC_ATTRIBUTION, text)
        self.assertNotIn("Creator can", text)

    def test_html_card_has_banner_and_rpc_attribution(self):
        card = render_html_card(onchain_result())
        self.assertIn("verdict-banner", card)
        self.assertIn("verdict-text", card)
        self.assertIn(RPC_ATTRIBUTION, card)
        self.assertIn("Biggest 10 wallets hold", card)
        self.assertIn("reason-mark", card)

    def test_html_card_without_onchain_has_no_rpc_attribution(self):
        card = render_html_card(fixture_result())
        self.assertIn("verdict-banner", card)
        self.assertNotIn(RPC_ATTRIBUTION, card)

    def test_dict_includes_onchain_fields(self):
        data = result_to_dict(onchain_result())
        self.assertTrue(data["onchain_attempted"])
        self.assertFalse(data["mint_authority_active"])
        self.assertFalse(data["freeze_authority_active"])
        self.assertAlmostEqual(data["top10_holder_share_pct"], 12.0)
        self.assertEqual(data["solana_attribution"], RPC_ATTRIBUTION)

    def test_dict_without_onchain_marks_attempt_absent(self):
        data = result_to_dict(fixture_result())
        self.assertFalse(data["onchain_attempted"])
        self.assertIsNone(data["mint_authority_active"])
        self.assertIsNone(data["solana_attribution"])


if __name__ == "__main__":
    unittest.main()
