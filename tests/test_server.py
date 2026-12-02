"""Web app tests against a fake client: full HTTP round trips, no API."""

import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from helpers import load_fixture
from tokencheck import models
from tokencheck.client import TokenNotFound
from tokencheck.server import make_handler
from tokencheck.solana import parse_holder_stats, parse_mint_info

JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
UNKNOWN = "UnknownToken1111111111111111111111111111111"


class FakeClient:
    def get_token(self, address, network="solana"):
        if address == UNKNOWN:
            raise TokenNotFound("no data", status=404)
        return models.parse_token(load_fixture("established_token.json"))

    def get_token_pools(self, address, network="solana"):
        return models.parse_pools(load_fixture("established_pools.json"))


class FakeRpcClient:
    """Recorded-fixture RPC: JUP's real mint (authorities revoked)."""

    def get_mint_info(self, address):
        return parse_mint_info(load_fixture("mint_info_revoked.json"))

    def get_holder_stats(self, address, supply_raw=None):
        return parse_holder_stats(
            load_fixture("largest_accounts.json"), supply_raw
        )


class TestWebApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), make_handler(FakeClient())
        )
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever)
        cls.thread.daemon = True
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def post_check(self, address):
        request = urllib.request.Request(
            self.url("/api/check"),
            data=json.dumps({"address": address}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_home_page(self):
        with urllib.request.urlopen(self.url("/"), timeout=10) as resp:
            page = resp.read().decode("utf-8")
        self.assertIn("TokenCheck", page)
        self.assertIn("Data by CoinGecko API", page)
        self.assertIn("not financial advice", page)

    def test_health(self):
        with urllib.request.urlopen(self.url("/health"), timeout=10) as resp:
            self.assertEqual(json.loads(resp.read()), {"status": "ok"})

    def test_check_known_token(self):
        status, data = self.post_check(JUP)
        self.assertEqual(status, 200)
        self.assertEqual(data["verdict"], "Looks established")
        self.assertIn("verdict-good", data["card_html"])
        self.assertIn("Data by CoinGecko API", data["card_html"])

    def test_check_invalid_address(self):
        status, data = self.post_check("not-an-address")
        self.assertEqual(status, 400)
        self.assertIn("does not look like a Solana token address", data["error"])

    def test_check_unknown_token(self):
        status, data = self.post_check(UNKNOWN)
        self.assertEqual(status, 404)
        self.assertIn("could not find that token", data["error"])

    def test_home_page_has_loading_state(self):
        with urllib.request.urlopen(self.url("/"), timeout=10) as resp:
            page = resp.read().decode("utf-8")
        self.assertIn("spinner", page)
        self.assertIn("Checking this token", page)


class TestWebAppWithRpc(unittest.TestCase):
    """Same round trips, with the on-chain reads wired in."""

    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(FakeClient(), rpc_client=FakeRpcClient()),
        )
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever)
        cls.thread.daemon = True
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_check_includes_onchain_findings(self):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/check",
            data=json.dumps({"address": JUP}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=10) as resp:
            data = json.loads(resp.read())
        self.assertEqual(data["verdict"], "Looks established")
        self.assertTrue(data["onchain_attempted"])
        self.assertFalse(data["mint_authority_active"])
        self.assertFalse(data["freeze_authority_active"])
        self.assertIsNotNone(data["top10_holder_share_pct"])
        self.assertIn("verdict-banner", data["card_html"])
        self.assertIn("switched off for good", data["card_html"])
        self.assertIn(
            "On-chain checks via Solana public RPC", data["card_html"]
        )


if __name__ == "__main__":
    unittest.main()
