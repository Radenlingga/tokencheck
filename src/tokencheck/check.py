"""Turn CoinGecko market data and Solana on-chain reads into a check.

The analysis looks at things a beginner can understand. From the
CoinGecko market data:

1. Age — how long the token's oldest trading pool has existed.
2. Liquidity — how much money sits in the token's trading pools. This is
   the money other people can trade against; very little of it means the
   price can jump wildly and selling can be hard.
3. Trading activity — how much was traded in the last 24 hours, and
   whether buys or sells dominate in the biggest pool.
4. Pool concentration — what share of all the money sits in a single
   pool. If nearly everything is in one pool and that pool is emptied,
   trading effectively stops.

And from reading the Solana blockchain directly (see ``solana.py``):

5. Control — whether the token's creator can still create more tokens
   (mint authority) or freeze the token in people's wallets (freeze
   authority). A switched-off authority is gone for good; a live one
   is power the creator keeps.
6. Holder concentration — what share of all the tokens that exist sits
   in the 10 biggest accounts.

Those points build a simple overall verdict: "Looks established",
"Be careful", or "Very risky".

Every number comes from the responses passed in. A missing value is
reported as unknown and never silently treated as zero, and a check
that could not be completed is reported as exactly that. The verdict
is safety information only — it is not financial advice and it is not
a recommendation to buy or sell anything.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

VERDICT_ESTABLISHED = "Looks established"
VERDICT_CAREFUL = "Be careful"
VERDICT_RISKY = "Very risky"

# Reason levels, from reassuring to alarming.
GOOD = "good"
INFO = "info"
WARN = "warn"
BAD = "bad"


@dataclass
class Reason:
    """One plain-language finding that feeds the verdict."""

    level: str
    text: str


@dataclass
class CheckResult:
    """Everything the report layer needs to render one token check."""

    address: str
    name: str = ""
    symbol: str = ""
    price_usd: float | None = None
    pool_count: int = 0
    age_days: float | None = None
    oldest_pool_created_at: datetime | None = None
    total_liquidity_usd: float | None = None
    top_pool_address: str | None = None
    top_pool_name: str = ""
    top_pool_liquidity_usd: float | None = None
    top_pool_share_pct: float | None = None
    volume_h24_usd: float | None = None
    buys_h24: int | None = None
    sells_h24: int | None = None
    onchain_attempted: bool = False
    mint_authority_active: bool | None = None
    freeze_authority_active: bool | None = None
    top10_holder_share_pct: float | None = None
    largest_holder_share_pct: float | None = None
    score: int = 0
    verdict: str = VERDICT_RISKY
    reasons: list = field(default_factory=list)
    checked_at: datetime | None = None


def _fmt_money(value):
    """Format a USD amount compactly, e.g. 1234567 -> '$1.23M'."""
    if value is None:
        return "unknown"
    if value == 0:
        return "$0"
    if value >= 1_000_000_000:
        return f"${value / 1_000_000_000:.2f}B"
    if value >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"
    if value >= 1_000:
        return f"${value / 1_000:.1f}K"
    if value >= 1:
        return f"${value:,.2f}"
    return f"${value:.4f}"


def _human_age(days):
    """Describe an age in days in plain words."""
    if days is None:
        return "an unknown time"
    if days < 1:
        hours = days * 24
        if hours < 1:
            return "less than an hour"
        return f"about {hours:.0f} hours"
    if days < 2:
        return "about 1 day"
    if days < 60:
        return f"about {days:.0f} days"
    if days < 730:
        return f"about {days / 30.44:.0f} months"
    return f"about {days / 365.25:.1f} years"


def _onchain_findings(result, onchain):
    """Fold the Solana on-chain reads into reasons and a score delta.

    Mutates ``result`` with the raw on-chain answers and returns
    ``(score_delta, reasons)``. A read that could not be completed
    becomes an honest "we could not check" reason with no score
    effect — never a guess in either direction.
    """
    reasons = []
    delta = 0
    result.onchain_attempted = True

    mint = onchain.mint
    if mint.available:
        result.mint_authority_active = mint.mint_authority_active
        result.freeze_authority_active = mint.freeze_authority_active
        if mint.mint_authority_active:
            delta -= 1
            reasons.append(
                Reason(
                    WARN,
                    "The creator of this token can still create more "
                    "of it whenever they like — the power to print new "
                    "tokens (called the mint authority) is still "
                    "switched on. New tokens appearing out of nowhere "
                    "can push the price down for everyone who holds it.",
                )
            )
        else:
            reasons.append(
                Reason(
                    GOOD,
                    "Nobody can create more of this token: the power "
                    "to print new tokens (the mint authority) has been "
                    "switched off for good, so the supply cannot be "
                    "inflated behind your back.",
                )
            )
        if mint.freeze_authority_active:
            delta -= 1
            reasons.append(
                Reason(
                    WARN,
                    "The creator can freeze this token in people's "
                    "wallets (the freeze authority is still switched "
                    "on). A frozen wallet cannot move or sell its "
                    "tokens — including, potentially, yours.",
                )
            )
        else:
            reasons.append(
                Reason(
                    GOOD,
                    "Nobody can freeze this token in your wallet: the "
                    "freeze authority has been switched off for good.",
                )
            )
    else:
        reasons.append(
            Reason(
                INFO,
                "We could not check who controls this token — the "
                "Solana blockchain read did not answer, so whether "
                "the creator can still print more tokens or freeze "
                "wallets is unknown. Treat that part as unchecked, "
                "not as safe.",
            )
        )

    holders = onchain.holders
    if holders.available and holders.top10_share_pct is not None:
        share = holders.top10_share_pct
        result.top10_holder_share_pct = share
        result.largest_holder_share_pct = holders.top1_share_pct
        if share >= 80:
            delta -= 2
            reasons.append(
                Reason(
                    BAD,
                    f"A tiny group of wallets holds almost "
                    f"everything: the 10 biggest accounts hold about "
                    f"{share:.0f}% of all the tokens that exist. If "
                    "even one of them sells, the price can collapse — "
                    "and they can sell whenever they choose.",
                )
            )
        elif share >= 50:
            delta -= 1
            reasons.append(
                Reason(
                    WARN,
                    f"The tokens sit in few hands: the 10 biggest "
                    f"accounts hold about {share:.0f}% of all the "
                    "tokens that exist. When big holders sell, the "
                    "price can move sharply.",
                )
            )
        elif share >= 25:
            reasons.append(
                Reason(
                    INFO,
                    f"The 10 biggest accounts hold about {share:.0f}% "
                    "of all the tokens that exist. Some concentration "
                    "is common, but it is worth knowing.",
                )
            )
        else:
            reasons.append(
                Reason(
                    GOOD,
                    f"Ownership is spread out: the 10 biggest "
                    f"accounts together hold only about {share:.0f}% "
                    "of all the tokens that exist, so no small group "
                    "controls the supply.",
                )
            )
    else:
        reasons.append(
            Reason(
                INFO,
                "We could not check how the tokens are spread across "
                "wallets — the Solana blockchain read did not answer, "
                "so how much a few big holders control is unknown.",
            )
        )
    return delta, reasons


def analyze(token, pools, now=None, onchain=None):
    """Build a CheckResult from a parsed Token and its pools.

    ``pools`` is expected in API order (largest liquidity first), as
    returned by ``CoinGeckoClient.get_token_pools``. ``now`` is
    injectable so tests are deterministic. ``onchain`` is an optional
    ``solana.OnchainFacts``; when given, the authority and holder
    findings join the reasons and the score.
    """
    now = now or datetime.now(timezone.utc)
    reasons = []
    score = 0

    pools = list(pools or [])
    result = CheckResult(
        address=token.address,
        name=token.name,
        symbol=token.symbol,
        price_usd=token.price_usd,
        pool_count=len(pools),
        volume_h24_usd=token.volume_h24_usd,
        checked_at=now,
    )

    if not pools:
        reasons.append(
            Reason(
                BAD,
                "We could not find any trading pool for this token. "
                "Without a pool there is no normal way to trade it, "
                "and any offer to sell it to you deserves extra suspicion.",
            )
        )
        result.score = -5
        if onchain is not None:
            delta, extra = _onchain_findings(result, onchain)
            result.score += delta
            reasons.extend(extra)
        result.verdict = VERDICT_RISKY
        result.reasons = reasons
        return result

    # -- Age: the oldest pool is when public trading effectively began. --
    dated = [p for p in pools if p.created_at is not None]
    if dated:
        oldest = min(dated, key=lambda p: p.created_at)
        age = oldest.age_days(now)
        result.oldest_pool_created_at = oldest.created_at
        result.age_days = age
        age_text = _human_age(age)
        if age >= 180:
            score += 2
            reasons.append(
                Reason(
                    GOOD,
                    f"Trading started {age_text} ago, so this token is "
                    "not brand new. New tokens are where most scams live.",
                )
            )
        elif age >= 30:
            score += 1
            reasons.append(
                Reason(
                    GOOD,
                    f"Trading started {age_text} ago. It has survived "
                    "its first weeks, which many scam tokens never do.",
                )
            )
        elif age >= 7:
            reasons.append(
                Reason(
                    INFO,
                    f"Trading started {age_text} ago. That is still "
                    "young for a token.",
                )
            )
        elif age >= 1:
            score -= 1
            reasons.append(
                Reason(
                    WARN,
                    f"Trading started only {age_text} ago. Very new "
                    "tokens are the riskiest kind: there is almost no "
                    "track record to judge.",
                )
            )
        else:
            score -= 2
            reasons.append(
                Reason(
                    BAD,
                    f"Trading started only {age_text} ago. Tokens this "
                    "new are a common setup for scams that disappear "
                    "within days or hours.",
                )
            )
    else:
        reasons.append(
            Reason(
                INFO,
                "We could not tell when trading started, because the "
                "data source did not give a start date for any pool.",
            )
        )

    # -- Liquidity: prefer the token-level total, else sum the pools. --
    known_reserves = [p.reserve_usd for p in pools if p.reserve_usd is not None]
    if token.total_reserve_usd is not None:
        total_liquidity = token.total_reserve_usd
    elif known_reserves:
        total_liquidity = sum(known_reserves)
    else:
        total_liquidity = None
    result.total_liquidity_usd = total_liquidity

    if total_liquidity is None:
        reasons.append(
            Reason(
                INFO,
                "We could not tell how much money sits in this token's "
                "trading pools.",
            )
        )
    elif total_liquidity >= 1_000_000:
        score += 2
        reasons.append(
            Reason(
                GOOD,
                f"About {_fmt_money(total_liquidity)} sits in its "
                "trading pools. That is a deep cushion: normal buying "
                "and selling does not move the price much, and getting "
                "out is usually possible.",
            )
        )
    elif total_liquidity >= 100_000:
        score += 1
        reasons.append(
            Reason(
                GOOD,
                f"About {_fmt_money(total_liquidity)} sits in its "
                "trading pools. That is a reasonable cushion for "
                "everyday trading.",
            )
        )
    elif total_liquidity >= 10_000:
        reasons.append(
            Reason(
                WARN,
                f"Only about {_fmt_money(total_liquidity)} sits in its "
                "trading pools. That is thin: even modest trades can "
                "push the price around, and selling a large amount "
                "can be difficult.",
            )
        )
    elif total_liquidity >= 1_000:
        score -= 1
        reasons.append(
            Reason(
                BAD,
                f"Only about {_fmt_money(total_liquidity)} sits in its "
                "trading pools. That is very thin: prices can swing "
                "wildly and you may not be able to sell when you want.",
            )
        )
    else:
        score -= 2
        reasons.append(
            Reason(
                BAD,
                f"Only about {_fmt_money(total_liquidity)} sits in its "
                "trading pools — almost nothing. Treat any price you "
                "see as unreliable and expect selling to be hard or "
                "impossible.",
            )
        )

    # -- Concentration: how much of the money is in the single top pool. --
    top = pools[0]
    result.top_pool_address = top.address
    result.top_pool_name = top.name
    result.top_pool_liquidity_usd = top.reserve_usd
    share = None
    if top.reserve_usd is not None and total_liquidity:
        share = 100.0 * top.reserve_usd / total_liquidity
    result.top_pool_share_pct = share

    if share is not None:
        if share >= 90:
            score -= 1
            reasons.append(
                Reason(
                    BAD,
                    f"Almost all of the money ({share:.0f}%) sits in "
                    "one single pool. If that pool is emptied — which "
                    "whoever controls it may be able to do — trading "
                    "effectively stops and the price can collapse.",
                )
            )
        elif share >= 75:
            reasons.append(
                Reason(
                    WARN,
                    f"Most of the money ({share:.0f}%) sits in one "
                    "single pool, so this token depends heavily on "
                    "that one pool staying in place.",
                )
            )
        elif len(pools) >= 3:
            reasons.append(
                Reason(
                    GOOD,
                    f"The money is spread across {len(pools)} pools and "
                    f"the biggest holds only {share:.0f}% of it, so no "
                    "single pool controls this token's trading.",
                )
            )

    # -- Activity: 24h volume, then buy/sell balance in the top pool. --
    volume = token.volume_h24_usd
    if volume is None:
        top_volume = top.volume_usd.get("h24")
        if top_volume is not None:
            volume = top_volume
            result.volume_h24_usd = volume
    if volume is None:
        reasons.append(
            Reason(
                INFO,
                "We could not tell how much trading happened in the "
                "last 24 hours.",
            )
        )
    elif volume == 0:
        score -= 2
        reasons.append(
            Reason(
                BAD,
                "Nobody traded this token in the last 24 hours. A "
                "token nobody trades is one you may never be able to "
                "sell.",
            )
        )
    elif volume < 1_000:
        score -= 1
        reasons.append(
            Reason(
                WARN,
                f"Trading is very quiet: only about "
                f"{_fmt_money(volume)} changed hands in the last 24 "
                "hours, so there may be nobody to sell to later.",
            )
        )
    elif volume >= 10_000:
        score += 1
        reasons.append(
            Reason(
                GOOD,
                f"Trading is active: about {_fmt_money(volume)} "
                "changed hands in the last 24 hours, so there is a "
                "real market on both sides.",
            )
        )
    else:
        reasons.append(
            Reason(
                INFO,
                f"About {_fmt_money(volume)} changed hands in the "
                "last 24 hours — some activity, but not a busy market.",
            )
        )

    tx = top.transactions.get("h24")
    if tx is not None and tx.total >= 20:
        result.buys_h24 = tx.buys
        result.sells_h24 = tx.sells
        if tx.buys > 0 and tx.sells >= 2 * tx.buys:
            score -= 1
            reasons.append(
                Reason(
                    WARN,
                    f"In the biggest pool over the last day there were "
                    f"far more sells ({tx.sells}) than buys "
                    f"({tx.buys}). Heavy one-sided selling can be a "
                    "sign that holders are heading for the exit.",
                )
            )
        elif tx.sells > 0 and tx.buys >= 2 * tx.sells:
            reasons.append(
                Reason(
                    INFO,
                    f"In the biggest pool over the last day there were "
                    f"far more buys ({tx.buys}) than sells "
                    f"({tx.sells}). A busy day is not the same as a "
                    "safe token — excitement fades, the other checks "
                    "above still matter.",
                )
            )

    # -- On-chain: who controls the token, and who holds it. --
    if onchain is not None:
        delta, extra = _onchain_findings(result, onchain)
        score += delta
        reasons.extend(extra)

    # -- Verdict from the total score. --
    result.score = score
    if score >= 3:
        result.verdict = VERDICT_ESTABLISHED
    elif score >= 0:
        result.verdict = VERDICT_CAREFUL
    else:
        result.verdict = VERDICT_RISKY
    result.reasons = reasons
    return result
