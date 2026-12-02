"""Parsers for CoinGecko / GeckoTerminal on-chain API payloads.

The CoinGecko on-chain API (and its public face, the GeckoTerminal API)
returns JSON:API-style payloads: a ``data`` object or array of resource
objects with ``attributes`` and ``relationships``, plus an optional
``included`` array with related resources (tokens, DEXes). This module
converts those payloads into plain dataclasses so the rest of the code
never touches raw JSON.

Every numeric field in the API arrives as a string or null, so all
parsing goes through the ``_to_float`` / ``_to_int`` helpers and yields
``None`` when the API did not provide a value. Downstream code treats
``None`` as "unknown", never as zero.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

WINDOWS = ("m5", "m15", "m30", "h1", "h6", "h24")


def _to_float(value):
    """Convert an API numeric string to float, or None when absent/bad."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value):
    """Convert an API numeric value to int, or None when absent/bad."""
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None


def _parse_time(value):
    """Parse an ISO-8601 timestamp such as 2026-12-01T21:17:31Z."""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
    except (TypeError, ValueError):
        return None


def _strip_network(resource_id):
    """Turn a JSON:API id like 'solana_<address>' into '<address>'."""
    if not resource_id:
        return None
    return resource_id.split("_", 1)[-1]


@dataclass
class TxWindow:
    """Buy/sell counts for one time window (for example the last day)."""

    buys: int = 0
    sells: int = 0
    buyers: int = 0
    sellers: int = 0

    @property
    def total(self):
        return self.buys + self.sells


@dataclass
class Pool:
    """One Solana liquidity pool with its market data."""

    address: str
    name: str = ""
    dex_id: str | None = None
    base_token_address: str | None = None
    base_token_symbol: str | None = None
    quote_token_address: str | None = None
    quote_token_symbol: str | None = None
    created_at: datetime | None = None
    reserve_usd: float | None = None
    volume_usd: dict = field(default_factory=dict)  # window -> USD volume
    transactions: dict = field(default_factory=dict)  # window -> TxWindow

    def age_days(self, now=None):
        """Age of the pool in days, or None when creation time is unknown."""
        if self.created_at is None:
            return None
        now = now or datetime.now(timezone.utc)
        return max(0.0, (now - self.created_at).total_seconds() / 86400.0)


@dataclass
class Token:
    """Core market data for one Solana token."""

    address: str
    name: str = ""
    symbol: str = ""
    decimals: int | None = None
    price_usd: float | None = None
    fdv_usd: float | None = None
    market_cap_usd: float | None = None
    volume_h24_usd: float | None = None
    total_reserve_usd: float | None = None


def _included_index(payload):
    """Map (type, id) -> attributes for every resource in ``included``."""
    index = {}
    for item in payload.get("included") or []:
        index[(item.get("type"), item.get("id"))] = item.get("attributes") or {}
    return index


def _rel_id(resource, relation):
    rel = (resource.get("relationships") or {}).get(relation) or {}
    data = rel.get("data") or {}
    return data.get("id")


def parse_pool(resource, included=None):
    """Parse one pool resource object into a Pool."""
    included = included or {}
    attrs = resource.get("attributes") or {}

    base_id = _rel_id(resource, "base_token")
    quote_id = _rel_id(resource, "quote_token")
    dex_id = _rel_id(resource, "dex")

    base_attrs = included.get(("token", base_id), {})
    quote_attrs = included.get(("token", quote_id), {})

    volume = {}
    for window, value in (attrs.get("volume_usd") or {}).items():
        volume[window] = _to_float(value)

    transactions = {}
    for window, counts in (attrs.get("transactions") or {}).items():
        counts = counts or {}
        transactions[window] = TxWindow(
            buys=_to_int(counts.get("buys")) or 0,
            sells=_to_int(counts.get("sells")) or 0,
            buyers=_to_int(counts.get("buyers")) or 0,
            sellers=_to_int(counts.get("sellers")) or 0,
        )

    return Pool(
        address=attrs.get("address") or _strip_network(resource.get("id")),
        name=attrs.get("name") or "",
        dex_id=_strip_network(dex_id) if dex_id else None,
        base_token_address=_strip_network(base_id),
        base_token_symbol=base_attrs.get("symbol"),
        quote_token_address=_strip_network(quote_id),
        quote_token_symbol=quote_attrs.get("symbol"),
        created_at=_parse_time(attrs.get("pool_created_at")),
        reserve_usd=_to_float(attrs.get("reserve_in_usd")),
        volume_usd=volume,
        transactions=transactions,
    )


def parse_pools(payload):
    """Parse a payload whose ``data`` is a list of pools."""
    included = _included_index(payload)
    return [parse_pool(item, included) for item in payload.get("data") or []]


def parse_token(payload):
    """Parse a single-token payload into a Token."""
    data = payload.get("data") or {}
    attrs = data.get("attributes") or {}
    volume = attrs.get("volume_usd") or {}
    return Token(
        address=attrs.get("address") or _strip_network(data.get("id")),
        name=attrs.get("name") or "",
        symbol=attrs.get("symbol") or "",
        decimals=_to_int(attrs.get("decimals")),
        price_usd=_to_float(attrs.get("price_usd")),
        fdv_usd=_to_float(attrs.get("fdv_usd")),
        market_cap_usd=_to_float(attrs.get("market_cap_usd")),
        volume_h24_usd=_to_float(volume.get("h24")),
        total_reserve_usd=_to_float(attrs.get("total_reserve_in_usd")),
    )
