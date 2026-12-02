"""Client tests with a fake transport: no network, no API key."""

import io
import json
import unittest
import urllib.error

from tokencheck.client import (
    DEMO_BASE_URL,
    PRO_BASE_URL,
    PUBLIC_BASE_URL,
    ApiError,
    CoinGeckoClient,
    TokenNotFound,
)


class FakeResponse:
    def __init__(self, payload, status=200):
        self._body = json.dumps(payload).encode("utf-8")
        self.headers = {}
        self.status = status

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def make_client(opener, **kwargs):
    kwargs.setdefault("sleeper", lambda seconds: None)
    kwargs.setdefault("min_interval", 0)
    return CoinGeckoClient(opener=opener, **kwargs)


class TestPlanSelection(unittest.TestCase):
    def test_analyst_key_uses_pro_host_and_header(self):
        client = CoinGeckoClient(api_key="secret", plan="analyst")
        self.assertEqual(client.base_url, PRO_BASE_URL)
        self.assertEqual(client._headers, {"x-cg-pro-api-key": "secret"})

    def test_demo_key_uses_demo_host_and_header(self):
        client = CoinGeckoClient(api_key="secret", plan="demo")
        self.assertEqual(client.base_url, DEMO_BASE_URL)
        self.assertEqual(client._headers, {"x-cg-demo-api-key": "secret"})

    def test_no_key_uses_public_geckoterminal(self):
        client = CoinGeckoClient()
        self.assertEqual(client.base_url, PUBLIC_BASE_URL)
        self.assertEqual(client._headers, {})


class TestRequests(unittest.TestCase):
    def test_get_token_parses_and_caches(self):
        calls = []

        def opener(request, timeout=None):
            calls.append(request.full_url)
            return FakeResponse(
                {"data": {"id": "solana_x", "attributes": {
                    "address": "x", "symbol": "X",
                    "volume_usd": {"h24": "12.5"}}}}
            )

        client = make_client(opener, api_key="k", plan="analyst")
        token = client.get_token("x")
        self.assertEqual(token.symbol, "X")
        self.assertEqual(token.volume_h24_usd, 12.5)
        client.get_token("x")  # second call must hit the cache
        self.assertEqual(len(calls), 1)
        self.assertIn("/networks/solana/tokens/x", calls[0])

    def test_404_raises_token_not_found(self):
        def opener(request, timeout=None):
            raise urllib.error.HTTPError(
                request.full_url, 404, "not found", None, None
            )

        client = make_client(opener)
        with self.assertRaises(TokenNotFound):
            client.get_token("missing")

    def test_429_is_retried_then_succeeds(self):
        attempts = []

        def opener(request, timeout=None):
            attempts.append(1)
            if len(attempts) == 1:
                raise urllib.error.HTTPError(
                    request.full_url, 429, "slow down", None, None
                )
            return FakeResponse({"data": []})

        client = make_client(opener)
        pools = client.get_token_pools("x")
        self.assertEqual(pools, [])
        self.assertEqual(len(attempts), 2)

    def test_persistent_500_raises_api_error(self):
        def opener(request, timeout=None):
            raise urllib.error.HTTPError(
                request.full_url, 500, "boom", None, None
            )

        client = make_client(opener, max_retries=1)
        with self.assertRaises(ApiError):
            client.get_token("x")


if __name__ == "__main__":
    unittest.main()
