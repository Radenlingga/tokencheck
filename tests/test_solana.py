"""Solana RPC tests: parsers, client behaviour, graceful degradation.

All offline. The two mint fixtures are real ``getAccountInfo``
responses captured from the public RPC on 2 Dec 2026 and trimmed to
the fields the parser reads: JUP (both authorities revoked) and USDC
(both authorities still set). The largest-accounts fixture is
synthetic but in the exact documented response shape — the public RPC
throttles ``getTokenLargestAccounts`` too hard to record one — with
amounts chosen so the expected shares are known exactly: top 10 =
83.0% and top 1 = 42.0% of a 1,000,000,000,000 raw-unit supply.
"""

import json
import unittest
import urllib.error

from helpers import load_fixture
from tokencheck.solana import (
    MintInfo,
    SolanaRpcClient,
    SolanaRpcError,
    fetch_onchain_facts,
    parse_holder_stats,
    parse_mint_info,
)

SUPPLY = 1_000_000_000_000


class FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")
        self.headers = {}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def make_rpc(opener, **kwargs):
    kwargs.setdefault("sleeper", lambda seconds: None)
    return SolanaRpcClient(opener=opener, **kwargs)


class TestParseMintInfo(unittest.TestCase):
    def test_revoked_authorities_fixture(self):
        info = parse_mint_info(load_fixture("mint_info_revoked.json"))
        self.assertIsNone(info.mint_authority)
        self.assertIsNone(info.freeze_authority)
        self.assertEqual(info.supply_raw, 6861485400283845)
        self.assertEqual(info.decimals, 6)

    def test_active_authorities_fixture(self):
        info = parse_mint_info(load_fixture("mint_info_active.json"))
        self.assertEqual(
            info.mint_authority,
            "BJE5MMbqXjVwjAF7oxwPYXnTXDyspzZyt4vwenNw5ruG",
        )
        self.assertEqual(
            info.freeze_authority,
            "7dGbd2QZcCKcTndnHcTL8q7SMVXAkp688NTQYwrRCrar",
        )
        self.assertEqual(info.decimals, 6)

    def test_rpc_error_payload_raises(self):
        payload = {"jsonrpc": "2.0", "error": {"code": 429,
                                               "message": "slow down"},
                   "id": 1}
        with self.assertRaises(SolanaRpcError):
            parse_mint_info(payload)

    def test_missing_account_raises(self):
        payload = {"jsonrpc": "2.0",
                   "result": {"context": {"slot": 1}, "value": None},
                   "id": 1}
        with self.assertRaises(SolanaRpcError):
            parse_mint_info(payload)

    def test_non_mint_account_raises(self):
        payload = {
            "jsonrpc": "2.0",
            "result": {"value": {"data": {"parsed": {"type": "account",
                                                     "info": {}}}}},
            "id": 1,
        }
        with self.assertRaises(SolanaRpcError):
            parse_mint_info(payload)

    def test_garbage_payload_raises(self):
        with self.assertRaises(SolanaRpcError):
            parse_mint_info({"unexpected": True})


class TestParseHolderStats(unittest.TestCase):
    def test_shares_from_fixture(self):
        stats = parse_holder_stats(
            load_fixture("largest_accounts.json"), SUPPLY
        )
        self.assertEqual(stats.accounts_seen, 20)
        self.assertAlmostEqual(stats.top10_share_pct, 83.0, places=6)
        self.assertAlmostEqual(stats.top1_share_pct, 42.0, places=6)

    def test_unknown_supply_keeps_shares_unknown(self):
        stats = parse_holder_stats(
            load_fixture("largest_accounts.json"), None
        )
        self.assertEqual(stats.accounts_seen, 20)
        self.assertIsNone(stats.top10_share_pct)
        self.assertIsNone(stats.top1_share_pct)

    def test_zero_supply_keeps_shares_unknown(self):
        stats = parse_holder_stats(load_fixture("largest_accounts.json"), 0)
        self.assertIsNone(stats.top10_share_pct)

    def test_empty_account_list(self):
        payload = {"jsonrpc": "2.0",
                   "result": {"context": {"slot": 1}, "value": []},
                   "id": 1}
        stats = parse_holder_stats(payload, SUPPLY)
        self.assertEqual(stats.accounts_seen, 0)
        self.assertEqual(stats.top10_share_pct, 0.0)
        self.assertIsNone(stats.top1_share_pct)

    def test_rpc_error_payload_raises(self):
        payload = {"jsonrpc": "2.0",
                   "error": {"code": -32602, "message": "blocked"},
                   "id": 1}
        with self.assertRaises(SolanaRpcError):
            parse_holder_stats(payload, SUPPLY)

    def test_malformed_entry_raises(self):
        payload = {"jsonrpc": "2.0",
                   "result": {"value": [{"address": "x"}]},
                   "id": 1}
        with self.assertRaises(SolanaRpcError):
            parse_holder_stats(payload, SUPPLY)


class TestRpcClient(unittest.TestCase):
    def test_get_mint_info_request_shape(self):
        seen = {}

        def opener(request, timeout=None):
            seen["url"] = request.full_url
            seen["timeout"] = timeout
            seen["body"] = json.loads(request.data.decode("utf-8"))
            return FakeResponse(load_fixture("mint_info_revoked.json"))

        client = make_rpc(opener, rpc_url="https://rpc.example/")
        info = client.get_mint_info("SomeMint111111111111111111111111111111111")
        self.assertIsNone(info.mint_authority)
        self.assertEqual(seen["url"], "https://rpc.example/")
        self.assertEqual(seen["body"]["method"], "getAccountInfo")
        self.assertEqual(
            seen["body"]["params"][1], {"encoding": "jsonParsed"}
        )
        self.assertEqual(seen["timeout"], client.timeout)

    def test_http_429_is_retried(self):
        attempts = []

        def opener(request, timeout=None):
            attempts.append(1)
            if len(attempts) == 1:
                raise urllib.error.HTTPError(
                    request.full_url, 429, "too many", None, None
                )
            return FakeResponse(load_fixture("mint_info_revoked.json"))

        client = make_rpc(opener)
        info = client.get_mint_info("x")
        self.assertIsNone(info.freeze_authority)
        self.assertEqual(len(attempts), 2)

    def test_rpc_429_error_is_retried(self):
        attempts = []

        def opener(request, timeout=None):
            attempts.append(1)
            if len(attempts) == 1:
                return FakeResponse(
                    {"jsonrpc": "2.0",
                     "error": {"code": 429, "message": "throttled"},
                     "id": 1}
                )
            return FakeResponse(load_fixture("largest_accounts.json"))

        client = make_rpc(opener)
        stats = client.get_holder_stats("x", SUPPLY)
        self.assertAlmostEqual(stats.top10_share_pct, 83.0, places=6)
        self.assertEqual(len(attempts), 2)

    def test_persistent_rpc_error_raises(self):
        def opener(request, timeout=None):
            return FakeResponse(
                {"jsonrpc": "2.0",
                 "error": {"code": -32602, "message": "blocked"},
                 "id": 1}
            )

        client = make_rpc(opener)
        with self.assertRaises(SolanaRpcError):
            client.get_mint_info("x")

    def test_unreachable_rpc_raises(self):
        def opener(request, timeout=None):
            raise urllib.error.URLError("no route to host")

        client = make_rpc(opener)
        with self.assertRaises(SolanaRpcError):
            client.get_mint_info("x")


class StubRpc:
    """Stand-in RPC client whose two reads can fail independently."""

    def __init__(self, mint_info=None, stats=None,
                 mint_fails=False, holders_fail=False):
        self._mint_info = mint_info
        self._stats = stats
        self._mint_fails = mint_fails
        self._holders_fail = holders_fail

    def get_mint_info(self, address):
        if self._mint_fails:
            raise SolanaRpcError("mint read failed")
        return self._mint_info

    def get_holder_stats(self, address, supply_raw=None):
        if self._holders_fail:
            raise SolanaRpcError("holder read failed")
        return self._stats


class TestFetchOnchainFacts(unittest.TestCase):
    def test_both_reads_succeed(self):
        stub = StubRpc(
            mint_info=MintInfo(mint_authority="Creator111",
                               freeze_authority=None,
                               supply_raw=SUPPLY, decimals=6),
            stats=parse_holder_stats(
                load_fixture("largest_accounts.json"), SUPPLY
            ),
        )
        facts = fetch_onchain_facts("addr", stub)
        self.assertTrue(facts.mint.available)
        self.assertTrue(facts.mint.mint_authority_active)
        self.assertFalse(facts.mint.freeze_authority_active)
        self.assertTrue(facts.holders.available)
        self.assertAlmostEqual(facts.holders.top10_share_pct, 83.0)

    def test_mint_failure_degrades_independently(self):
        stub = StubRpc(mint_fails=True,
                       stats=parse_holder_stats(
                           load_fixture("largest_accounts.json"), None
                       ))
        facts = fetch_onchain_facts("addr", stub)
        self.assertFalse(facts.mint.available)
        self.assertTrue(facts.holders.available)
        # Without the mint read there is no supply, so no share.
        self.assertIsNone(facts.holders.top10_share_pct)

    def test_holder_failure_degrades_independently(self):
        stub = StubRpc(
            mint_info=MintInfo(supply_raw=SUPPLY, decimals=6),
            holders_fail=True,
        )
        facts = fetch_onchain_facts("addr", stub)
        self.assertTrue(facts.mint.available)
        self.assertFalse(facts.holders.available)

    def test_both_fail(self):
        stub = StubRpc(mint_fails=True, holders_fail=True)
        facts = fetch_onchain_facts("addr", stub)
        self.assertFalse(facts.mint.available)
        self.assertFalse(facts.holders.available)


if __name__ == "__main__":
    unittest.main()
