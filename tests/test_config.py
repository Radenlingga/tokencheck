"""Solana address validation tests."""

import unittest

from tokencheck.config import is_valid_solana_address

JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


class TestAddressValidation(unittest.TestCase):
    def test_real_address_is_valid(self):
        self.assertTrue(is_valid_solana_address(JUP))

    def test_surrounding_spaces_are_tolerated(self):
        self.assertTrue(is_valid_solana_address(f"  {JUP}  "))

    def test_too_short_is_rejected(self):
        self.assertFalse(is_valid_solana_address("JUPyiwrY"))

    def test_non_base58_characters_are_rejected(self):
        # 0, O, I and l are not in the base58 alphabet.
        self.assertFalse(is_valid_solana_address("0OIl" + "1" * 40))

    def test_empty_and_none_are_rejected(self):
        self.assertFalse(is_valid_solana_address(""))
        self.assertFalse(is_valid_solana_address(None))


if __name__ == "__main__":
    unittest.main()
