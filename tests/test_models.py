"""Parser tests against recorded, sanitized API fixtures."""

import unittest

from helpers import load_fixture
from tokencheck import models


class TestParseToken(unittest.TestCase):
    def test_established_token_fields(self):
        token = models.parse_token(load_fixture("established_token.json"))
        self.assertEqual(token.symbol, "JUP")
        self.assertEqual(token.name, "Jupiter")
        self.assertAlmostEqual(token.total_reserve_usd, 3463422.29, places=1)
        self.assertAlmostEqual(token.volume_h24_usd, 3772886.40, places=1)
        self.assertIsNotNone(token.price_usd)

    def test_new_token_missing_numbers_stay_none(self):
        token = models.parse_token(load_fixture("new_token.json"))
        self.assertEqual(token.symbol, "FAIL")
        # Unknown must stay unknown, never silently become zero.
        self.assertIsNone(token.total_reserve_usd)
        self.assertIsNone(token.volume_h24_usd)

    def test_bad_numbers_become_none(self):
        payload = {
            "data": {
                "id": "solana_abc",
                "attributes": {
                    "address": "abc",
                    "price_usd": "not-a-number",
                    "volume_usd": {"h24": None},
                },
            }
        }
        token = models.parse_token(payload)
        self.assertIsNone(token.price_usd)
        self.assertIsNone(token.volume_h24_usd)
        self.assertEqual(token.address, "abc")


class TestParsePools(unittest.TestCase):
    def test_established_pools(self):
        pools = models.parse_pools(load_fixture("established_pools.json"))
        self.assertEqual(len(pools), 5)
        top = pools[0]
        self.assertAlmostEqual(top.reserve_usd, 1638955.22, places=1)
        self.assertEqual(top.created_at.year, 2024)
        # Symbols come from the included resources.
        self.assertEqual(top.base_token_symbol, "JUP")
        self.assertEqual(top.quote_token_symbol, "SOL")
        tx = top.transactions["h24"]
        self.assertEqual(tx.buys, 746)
        self.assertEqual(tx.sells, 771)

    def test_new_pool_zero_reserve_and_today_creation(self):
        pools = models.parse_pools(load_fixture("new_pools.json"))
        self.assertEqual(len(pools), 1)
        self.assertEqual(pools[0].reserve_usd, 0.0)
        self.assertEqual(pools[0].created_at.day, 2)
        self.assertEqual(pools[0].created_at.month, 12)

    def test_empty_payload(self):
        self.assertEqual(models.parse_pools({}), [])
        self.assertEqual(models.parse_pools({"data": None}), [])


if __name__ == "__main__":
    unittest.main()
