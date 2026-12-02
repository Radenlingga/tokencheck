"""Direct reads from a public Solana RPC: who controls this token?

CoinGecko's API describes the market around a token, but two safety
questions can only be answered on-chain:

1. **Mint and freeze authority.** Every SPL token mint records who may
   create more tokens (the mint authority) and who may freeze the
   token in people's wallets (the freeze authority). TokenCheck reads
   them with ``getAccountInfo`` (``jsonParsed`` encoding) on the mint
   account itself. If an authority is still set, whoever holds it
   keeps that power; if it is null, the power is gone for good.

2. **Holder concentration.** ``getTokenLargestAccounts`` returns the
   biggest token accounts for a mint. Combined with the total supply
   from the mint account, TokenCheck can say what share of everything
   that exists sits in the 10 biggest accounts.

Both reads are best-effort. Public RPC endpoints throttle the heavier
``getTokenLargestAccounts`` call hard, and any read can fail or time
out. Nothing here guesses: a failed read raises :class:`SolanaRpcError`
at the client level, and :func:`fetch_onchain_facts` converts each
failure into an "unavailable" fact so the report can say plainly that
the check could not be completed. The RPC URL can be overridden with
``SOLANA_RPC_URL``; no API key is involved. Standard library only.
"""

from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

DEFAULT_RPC_URL = "https://api.mainnet-beta.solana.com"
USER_AGENT = "TokenCheck/0.2 (CoinGecko API hackathon project)"
RETRYABLE_HTTP = {429, 500, 502, 503, 504}


class SolanaRpcError(Exception):
    """Raised when a Solana RPC call fails or cannot be understood."""


@dataclass
class MintInfo:
    """What the mint account itself says about control and supply."""

    mint_authority: str | None = None
    freeze_authority: str | None = None
    supply_raw: int | None = None
    decimals: int | None = None


@dataclass
class HolderStats:
    """Largest-account concentration for one mint."""

    accounts_seen: int = 0
    top10_share_pct: float | None = None
    top1_share_pct: float | None = None


@dataclass
class MintFacts:
    """Authority check outcome: unavailable, or the two answers."""

    available: bool
    mint_authority_active: bool = False
    freeze_authority_active: bool = False


@dataclass
class HolderFacts:
    """Holder check outcome: unavailable, or the concentration shares."""

    available: bool
    top10_share_pct: float | None = None
    top1_share_pct: float | None = None
    accounts_seen: int = 0


@dataclass
class OnchainFacts:
    """Everything the on-chain reads could (or could not) establish."""

    mint: MintFacts
    holders: HolderFacts


# -- payload parsing -------------------------------------------------------


def _error_text(payload):
    err = payload.get("error") or {}
    return str(err.get("message") or err.get("code") or "unknown RPC error")


def parse_mint_info(payload):
    """Parse a ``getAccountInfo`` (jsonParsed) payload into MintInfo.

    Raises SolanaRpcError when the RPC reported an error, the account
    does not exist, or the payload is not a parsed token mint — the
    caller must treat all of those as "check could not be completed".
    """
    if not isinstance(payload, dict):
        raise SolanaRpcError("RPC response was not a JSON object")
    if payload.get("error"):
        raise SolanaRpcError(f"RPC error: {_error_text(payload)}")
    result = payload.get("result")
    if not isinstance(result, dict):
        raise SolanaRpcError("RPC response had no result")
    value = result.get("value")
    if value is None:
        raise SolanaRpcError("RPC found no account at this address")
    data = value.get("data") or {}
    parsed = data.get("parsed")
    if not isinstance(parsed, dict) or parsed.get("type") != "mint":
        raise SolanaRpcError("account is not a parsed token mint")
    info = parsed.get("info")
    if not isinstance(info, dict):
        raise SolanaRpcError("mint account had no parsed info")
    supply_raw = None
    if info.get("supply") is not None:
        try:
            supply_raw = int(info["supply"])
        except (TypeError, ValueError):
            supply_raw = None
    decimals = info.get("decimals")
    if not isinstance(decimals, int):
        decimals = None
    return MintInfo(
        mint_authority=info.get("mintAuthority"),
        freeze_authority=info.get("freezeAuthority"),
        supply_raw=supply_raw,
        decimals=decimals,
    )


def parse_holder_stats(payload, supply_raw):
    """Parse a ``getTokenLargestAccounts`` payload into HolderStats.

    ``supply_raw`` is the mint's total supply in raw units (from
    :func:`parse_mint_info`). Shares are percentages of that supply;
    when the supply is unknown or zero the shares stay None — a share
    is never computed against a made-up denominator.
    """
    if not isinstance(payload, dict):
        raise SolanaRpcError("RPC response was not a JSON object")
    if payload.get("error"):
        raise SolanaRpcError(f"RPC error: {_error_text(payload)}")
    result = payload.get("result")
    if not isinstance(result, dict):
        raise SolanaRpcError("RPC response had no result")
    value = result.get("value")
    if not isinstance(value, list):
        raise SolanaRpcError("largest-accounts response was not a list")
    amounts = []
    for entry in value:
        try:
            amounts.append(int(entry["amount"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise SolanaRpcError(
                "a largest-accounts entry had no usable amount"
            ) from exc
    amounts.sort(reverse=True)
    top10_share = None
    top1_share = None
    if supply_raw:
        top10_share = 100.0 * sum(amounts[:10]) / supply_raw
        if amounts:
            top1_share = 100.0 * amounts[0] / supply_raw
    return HolderStats(
        accounts_seen=len(amounts),
        top10_share_pct=top10_share,
        top1_share_pct=top1_share,
    )


# -- RPC client ------------------------------------------------------------


class SolanaRpcClient:
    """Minimal JSON-RPC client for the two reads TokenCheck needs.

    One retry on transient failures (HTTP 429/5xx, JSON-RPC 429, or a
    dropped connection) because public endpoints throttle aggressively;
    a clear timeout on every call so a slow endpoint degrades the check
    instead of hanging the page.
    """

    def __init__(
        self,
        rpc_url=None,
        timeout=12,
        max_retries=1,
        sleeper=time.sleep,
        opener=None,
    ):
        self.rpc_url = rpc_url or DEFAULT_RPC_URL
        self.timeout = timeout
        self.max_retries = max_retries
        self._sleeper = sleeper
        self._opener = opener or urllib.request.urlopen

    def _call(self, method, params):
        """POST one JSON-RPC call; return the payload or raise."""
        body = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        ).encode("utf-8")
        last_error = None
        for attempt in range(self.max_retries + 1):
            request = urllib.request.Request(
                self.rpc_url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": USER_AGENT,
                },
            )
            try:
                with self._opener(request, timeout=self.timeout) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                last_error = SolanaRpcError(
                    f"{method} failed with HTTP {exc.code}"
                )
                if exc.code in RETRYABLE_HTTP and attempt < self.max_retries:
                    self._sleeper(2.0)
                    continue
                raise last_error from exc
            except (
                urllib.error.URLError,
                TimeoutError,
                http.client.HTTPException,
                UnicodeDecodeError,
                json.JSONDecodeError,
            ) as exc:
                last_error = SolanaRpcError(f"{method} failed: {exc}")
                if attempt < self.max_retries:
                    self._sleeper(2.0)
                    continue
                raise last_error from exc
            if isinstance(payload, dict) and payload.get("error"):
                err = payload["error"]
                last_error = SolanaRpcError(
                    f"{method} refused by the RPC: {_error_text(payload)}"
                )
                if err.get("code") == 429 and attempt < self.max_retries:
                    self._sleeper(2.0)
                    continue
                raise last_error
            return payload
        raise SolanaRpcError(  # pragma: no cover
            f"{method} failed: {last_error}"
        )

    def get_mint_info(self, mint_address):
        """Mint/freeze authority and supply for one token mint."""
        payload = self._call(
            "getAccountInfo",
            [mint_address, {"encoding": "jsonParsed"}],
        )
        return parse_mint_info(payload)

    def get_holder_stats(self, mint_address, supply_raw=None):
        """Largest-account concentration for one token mint."""
        payload = self._call("getTokenLargestAccounts", [mint_address])
        return parse_holder_stats(payload, supply_raw)


def fetch_onchain_facts(address, rpc_client):
    """Gather OnchainFacts for one mint; never raises.

    Each read degrades independently: if the authority read fails, the
    holder read is still attempted (its share then stays unknown,
    because the total supply comes from the mint account), and the
    report layer turns every "unavailable" into plain words.
    """
    mint_info = None
    try:
        mint_info = rpc_client.get_mint_info(address)
        mint = MintFacts(
            available=True,
            mint_authority_active=mint_info.mint_authority is not None,
            freeze_authority_active=mint_info.freeze_authority is not None,
        )
    except SolanaRpcError:
        mint = MintFacts(available=False)
    try:
        supply = mint_info.supply_raw if mint_info is not None else None
        stats = rpc_client.get_holder_stats(address, supply)
        holders = HolderFacts(
            available=True,
            top10_share_pct=stats.top10_share_pct,
            top1_share_pct=stats.top1_share_pct,
            accounts_seen=stats.accounts_seen,
        )
    except SolanaRpcError:
        holders = HolderFacts(available=False)
    return OnchainFacts(mint=mint, holders=holders)
