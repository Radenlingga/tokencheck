"""Render a CheckResult as terminal text or as an HTML result card.

Both renderers show the same content: the verdict in plain words, the
reasons behind it, the numbers those reasons came from, a short
"this is not financial advice" note, and the attributions — "Data by
CoinGecko API" for the market data, plus an on-chain attribution
wherever the Solana RPC lines appear.
"""

from __future__ import annotations

import html

from .check import BAD, GOOD, INFO, WARN, VERDICT_CAREFUL, VERDICT_ESTABLISHED
from .check import _fmt_money, _human_age

DISCLAIMER = (
    "This is safety information only, not financial advice. TokenCheck "
    "never recommends buying or selling any token. Even a token that "
    "looks established can lose all of its value."
)
ATTRIBUTION = "Data by CoinGecko API"
RPC_ATTRIBUTION = "On-chain checks via Solana public RPC"

_LEVEL_MARKS = {GOOD: "[ok]", INFO: "[..]", WARN: "[!]", BAD: "[x]"}
_LEVEL_SYMBOLS = {GOOD: "✓", INFO: "•", WARN: "!", BAD: "✕"}
_LEVEL_CLASSES = {GOOD: "good", INFO: "info", WARN: "warn", BAD: "bad"}
_VERDICT_CLASSES = {
    VERDICT_ESTABLISHED: "good",
    VERDICT_CAREFUL: "warn",
}


def _verdict_class(verdict):
    return _VERDICT_CLASSES.get(verdict, "bad")


def render_text(result):
    """Plain-text card for the terminal."""
    lines = []
    title = result.symbol or result.name or "Unknown token"
    if result.name and result.symbol and result.name != result.symbol:
        title = f"{result.symbol} ({result.name})"
    lines.append(f"TokenCheck — {title}")
    lines.append(f"Address: {result.address}")
    if result.price_usd is not None:
        lines.append(f"Price right now: ${_fmt_price(result.price_usd)}")
    lines.append("")
    lines.append(f"VERDICT: {result.verdict.upper()}")
    lines.append("")
    lines.append("Why:")
    for reason in result.reasons:
        mark = _LEVEL_MARKS.get(reason.level, "[..]")
        lines.append(f"  {mark} {reason.text}")
    lines.append("")
    lines.append("The numbers behind this:")
    lines.append(f"  Trading pools found: {result.pool_count}")
    if result.age_days is not None:
        lines.append(
            f"  Trading since: {_human_age(result.age_days)} ago"
        )
    lines.append(
        f"  Money in all pools: {_fmt_money(result.total_liquidity_usd)}"
    )
    if result.top_pool_share_pct is not None:
        lines.append(
            f"  Biggest pool's share of that money: "
            f"{result.top_pool_share_pct:.0f}%"
        )
    lines.append(
        f"  Traded in the last 24 hours: {_fmt_money(result.volume_h24_usd)}"
    )
    if result.buys_h24 is not None and result.sells_h24 is not None:
        lines.append(
            f"  Buys / sells in the biggest pool (24h): "
            f"{result.buys_h24} / {result.sells_h24}"
        )
    if result.onchain_attempted:
        lines.append(
            "  Creator can still print more tokens: "
            + _authority_text(result.mint_authority_active)
        )
        lines.append(
            "  Creator can freeze wallets: "
            + _authority_text(result.freeze_authority_active)
        )
        if result.top10_holder_share_pct is not None:
            lines.append(
                "  Biggest 10 wallets hold: about "
                f"{result.top10_holder_share_pct:.0f}% of all tokens"
            )
    lines.append("")
    lines.append(DISCLAIMER)
    lines.append(ATTRIBUTION)
    if result.onchain_attempted:
        lines.append(RPC_ATTRIBUTION)
    return "\n".join(lines)


def _authority_text(active):
    """Plain words for an authority answer: True, False, or unknown."""
    if active is None:
        return "could not be checked"
    if active:
        return "yes — that power is still switched on"
    return "no — that power is switched off for good"


def _fmt_price(value):
    if value is None:
        return "unknown"
    if value >= 1:
        return f"{value:,.4f}".rstrip("0").rstrip(".")
    return f"{value:.8f}".rstrip("0").rstrip(".")


def render_html_card(result):
    """HTML fragment for one result card (used by the web app)."""
    title = result.symbol or result.name or "Unknown token"
    subtitle = ""
    if result.name and result.symbol and result.name != result.symbol:
        subtitle = f"<div class='token-name'>{html.escape(result.name)}</div>"
    verdict_class = _verdict_class(result.verdict)
    reasons_html = "\n".join(
        f"<li class='reason {_LEVEL_CLASSES.get(r.level, 'info')}'>"
        f"<span class='reason-mark'>"
        f"{_LEVEL_SYMBOLS.get(r.level, '•')}</span>"
        f"<span class='reason-text'>{html.escape(r.text)}</span></li>"
        for r in result.reasons
    )
    numbers = []
    numbers.append(("Trading pools found", str(result.pool_count)))
    if result.age_days is not None:
        numbers.append(
            ("Trading since", f"{_human_age(result.age_days)} ago")
        )
    numbers.append(
        ("Money in all pools", _fmt_money(result.total_liquidity_usd))
    )
    if result.top_pool_share_pct is not None:
        numbers.append(
            ("Biggest pool's share", f"{result.top_pool_share_pct:.0f}%")
        )
    numbers.append(
        ("Traded in the last 24 hours", _fmt_money(result.volume_h24_usd))
    )
    if result.buys_h24 is not None and result.sells_h24 is not None:
        numbers.append(
            (
                "Buys / sells in biggest pool (24h)",
                f"{result.buys_h24} / {result.sells_h24}",
            )
        )
    if result.price_usd is not None:
        numbers.append(("Price right now", f"${_fmt_price(result.price_usd)}"))
    if result.onchain_attempted:
        numbers.append(
            (
                "Creator can print more tokens",
                _authority_short(result.mint_authority_active),
            )
        )
        numbers.append(
            (
                "Creator can freeze wallets",
                _authority_short(result.freeze_authority_active),
            )
        )
        if result.top10_holder_share_pct is not None:
            numbers.append(
                (
                    "Biggest 10 wallets hold",
                    f"about {result.top10_holder_share_pct:.0f}% of all tokens",
                )
            )
    numbers_html = "\n".join(
        f"<div class='num'><span class='num-label'>{html.escape(label)}</span>"
        f"<span class='num-value'>{html.escape(value)}</span></div>"
        for label, value in numbers
    )
    rpc_attribution = ""
    if result.onchain_attempted:
        rpc_attribution = (
            f'\n  <p class="attribution">{RPC_ATTRIBUTION}</p>'
        )
    return f"""<article class="card verdict-{verdict_class}">
  <div class="verdict-banner verdict-{verdict_class}">
    <span class="verdict-label">Verdict</span>
    <span class="verdict-text">{html.escape(result.verdict)}</span>
  </div>
  <header>
    <div class="token-title">{html.escape(title)}</div>
    {subtitle}
    <div class="token-address">{html.escape(result.address)}</div>
  </header>
  <h3>Why</h3>
  <ul class="reasons">
{reasons_html}
  </ul>
  <h3>The numbers behind this</h3>
  <div class="numbers">
{numbers_html}
  </div>
  <p class="disclaimer">{html.escape(DISCLAIMER)}</p>
  <p class="attribution">{ATTRIBUTION}</p>{rpc_attribution}
</article>"""


def _authority_short(active):
    """Short plain words for an authority answer in the numbers grid."""
    if active is None:
        return "Could not be checked"
    if active:
        return "Yes — still switched on"
    return "No — switched off for good"


def result_to_dict(result):
    """JSON-friendly view of a CheckResult (used by the web API)."""
    return {
        "address": result.address,
        "name": result.name,
        "symbol": result.symbol,
        "price_usd": result.price_usd,
        "pool_count": result.pool_count,
        "age_days": result.age_days,
        "total_liquidity_usd": result.total_liquidity_usd,
        "top_pool_share_pct": result.top_pool_share_pct,
        "volume_h24_usd": result.volume_h24_usd,
        "buys_h24": result.buys_h24,
        "sells_h24": result.sells_h24,
        "onchain_attempted": result.onchain_attempted,
        "mint_authority_active": result.mint_authority_active,
        "freeze_authority_active": result.freeze_authority_active,
        "top10_holder_share_pct": result.top10_holder_share_pct,
        "largest_holder_share_pct": result.largest_holder_share_pct,
        "score": result.score,
        "verdict": result.verdict,
        "reasons": [
            {"level": r.level, "text": r.text} for r in result.reasons
        ],
        "attribution": ATTRIBUTION,
        "solana_attribution": (
            RPC_ATTRIBUTION if result.onchain_attempted else None
        ),
    }
