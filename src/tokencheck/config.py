"""Configuration: environment variables and Solana address validation.

Settings come from environment variables only (optionally seeded from a
``.env`` file the user points at explicitly). The API key is never
printed, logged, or written anywhere by this project.
"""

from __future__ import annotations

import os
import re

# Solana addresses are base58 strings of 32-44 characters.
_BASE58 = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def is_valid_solana_address(value):
    """True when ``value`` looks like a Solana base58 address."""
    return bool(value) and bool(_BASE58.match(value.strip()))


def load_env_file(path):
    """Load KEY=VALUE lines from ``path`` into os.environ (no override)."""
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def client_from_env():
    """Build a CoinGeckoClient from COINGECKO_API_KEY / COINGECKO_API_PLAN."""
    from .client import CoinGeckoClient

    return CoinGeckoClient(
        api_key=os.environ.get("COINGECKO_API_KEY", ""),
        plan=os.environ.get("COINGECKO_API_PLAN", "analyst"),
    )


def rpc_from_env():
    """Build a SolanaRpcClient from SOLANA_RPC_URL (public default).

    No key is involved: the default is Solana's public RPC endpoint.
    A different public endpoint can be named when the default one is
    throttling the heavier holder read.
    """
    from .solana import SolanaRpcClient

    return SolanaRpcClient(
        rpc_url=os.environ.get("SOLANA_RPC_URL") or None
    )
