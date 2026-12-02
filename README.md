# TokenCheck

**A plain-language safety check for Solana tokens, for people who are about to swap.**

Someone sends you a token. It is "about to explode". Before you swap,
paste its address into TokenCheck. In about ten seconds you get a card
that explains, in everyday words:

- **How old is it?** When its first trading pool appeared.
- **How much money sits in its trading pools?** (liquidity — thin pools
  mean wild price swings and trouble selling)
- **How does trading look?** Volume in the last 24 hours, and whether
  buys or sells dominate in the biggest pool.
- **Is the money all in one pool?** If nearly everything sits in a
  single pool and that pool is emptied, trading effectively stops.
- **Can the creator still print more tokens, or freeze your wallet?**
  Read straight from the Solana blockchain (the mint and freeze
  authorities). A creator who kept those powers keeps them over you.
- **Do a few wallets hold almost everything?** The share of all
  tokens sitting in the 10 biggest accounts, also read on-chain.
- **A simple verdict:** *Looks established*, *Be careful*, or
  *Very risky* — with the reasons listed in plain words.

TokenCheck gives **safety information only**. It is not financial
advice, and it never recommends buying or selling any token.

Built for the Superteam **Long Tail** hackathon (CoinGecko API ×
Solana), Consumer Apps track. Pure Python standard library — no
dependencies to install.

## Quick start

You need Python 3.10 or newer. Nothing else.

```bash
# 1. Get a CoinGecko API key (free Demo plan works) at
#    https://www.coingecko.com/en/api
#    Hackathon builders receive an Analyst key.
cp .env.example .env
#    ... then put your key in .env ...

# 2a. Check a token from the command line
python run.py --env-file .env check JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN

# 2b. ... or start the web app and open http://127.0.0.1:8000/
python run.py --env-file .env serve --port 8000
```

No key handy? Skip `.env` entirely — TokenCheck then uses the public
GeckoTerminal API, which serves the same CoinGecko on-chain data model
without authentication (lower rate limits):

```bash
python run.py check JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN
```

Example output (real run, 2 Dec 2026):

```
TokenCheck — JUP (Jupiter)
VERDICT: LOOKS ESTABLISHED
  [ok] Trading started about 2.8 years ago, so this token is not brand new...
  [ok] About $3.48M sits in its trading pools...
```

A brand-new token checked in the same session got **VERY RISKY** with
reasons "trading started less than an hour ago", "100% of the money
sits in one single pool", and thin liquidity. Full sample outputs are
in [docs/sample-output.md](docs/sample-output.md).

## How it works

```
address ──> CoinGecko on-chain API ──> parsers (models.py)
        ──> Solana public RPC ──> authority + holder reads (solana.py)
        ──> plain-language checks + score (check.py)
        ──> verdict card: terminal text or web page (report.py, server.py)
```

The verdict is a simple points system over the market checks (age,
liquidity depth, pool concentration, 24h volume, buy/sell balance)
plus the on-chain findings (mint authority, freeze authority, holder
concentration). Every threshold and every sentence lives in
`src/tokencheck/check.py`, so the reasoning is fully auditable. A
value a data source did not provide is reported as *unknown* and
never silently treated as zero, and a check that could not be
completed is reported as exactly that.

## How CoinGecko API is used

All market data comes from the **CoinGecko on-chain API**, Solana
network, through two endpoints:

| Endpoint | What TokenCheck takes from it |
| --- | --- |
| `GET /onchain/networks/solana/tokens/{address}` | Token name and symbol, current price, total liquidity across pools (`total_reserve_in_usd`), 24h trading volume |
| `GET /onchain/networks/solana/tokens/{address}/pools` | Every trading pool: creation time (token age), liquidity per pool (concentration), 24h volume, and buy/sell counts in the biggest pool |

With an API key, requests go to the Pro API host
(`https://pro-api.coingecko.com/api/v3/onchain`, header
`x-cg-pro-api-key`) for Analyst/Pro keys, or the Demo host for Demo
keys. Without a key, the same paths are read from the public
GeckoTerminal API (`https://api.geckoterminal.com/api/v2`), CoinGecko's
public face for the same on-chain data. The client
(`src/tokencheck/client.py`) adds request throttling, retries with
backoff on HTTP 429/5xx, and a short in-memory cache so repeat lookups
do not burn quota. Every number on the result card comes from a live
API response at the moment of the check — nothing is hard-coded.

## How Solana is used

TokenCheck is a read-only consumer of Solana on-chain data, in two
ways:

- **Through CoinGecko's index** (above): SPL token pools on Solana
  DEXes (Raydium, Orca, Meteora, Pump.fun and others), their creation
  times on-chain, the reserves locked in them, and the buys and sells
  executed against them. Token age is the on-chain creation time of
  the token's oldest Solana pool; pool concentration is measured
  across the token's Solana pools.
- **Directly from a public Solana RPC** (`src/tokencheck/solana.py`,
  default `https://api.mainnet-beta.solana.com`, override with
  `SOLANA_RPC_URL`; no key involved):
  - `getAccountInfo` with `jsonParsed` encoding on the mint account
    reads the **mint authority** (who can still create tokens), the
    **freeze authority** (who can freeze the token in wallets), and
    the total supply.
  - `getTokenLargestAccounts` on the mint gives the biggest token
    accounts; against the total supply that becomes the **share held
    by the 10 biggest accounts**.
  - Both reads are best-effort with a clear timeout and one retry.
    Public endpoints throttle the holder read hard; when a read
    fails, the card says that check could not be completed instead
    of guessing.

The input is a **Solana token (mint) address**, validated as base58.
No wallet connection, signing, or transaction is involved — checking a
token must be safe for a beginner, so TokenCheck never asks for keys
or signatures.

## Tests

76 automated tests, all offline (recorded, sanitized fixtures —
real responses captured from the live APIs, trimmed to the fields the
parsers use; no API key anywhere in the test suite):

```bash
python -m unittest discover -s tests
```

They cover the CoinGecko parsers, the verdict engine (recorded
established and brand-new tokens plus synthetic edge cases: no pools,
99% concentration, zero volume, one-sided selling), the HTTP client
(plan/host selection, caching, 404, 429 retry), address validation,
rendering (including HTML escaping of token names), and full HTTP
round trips through the web app with a fake client. The Solana side
is covered too: mint-info parsing from two real captured mints (JUP
with both authorities revoked, USDC with both still set), holder
share computation, RPC retry and error behaviour, per-check graceful
degradation, and verdict integration for every on-chain signal. The
one synthetic fixture is the largest-accounts response — the public
RPC throttles that method too hard to record — built in the exact
documented response shape with amounts whose expected shares are
known exactly.

## Screenshots

![Terminal check of JUP, an established token](docs/images/terminal-jup-established.png)

*The command line checking Jupiter (JUP), a token that has traded for
about 2.8 years: verdict "Looks established", including the on-chain
authority checks — nobody can print more JUP, and nobody can freeze it
in a wallet. Real output of a live check on 2 Dec 2026.*

![Terminal check of FAILCoin, a token less than an hour old](docs/images/terminal-failcoin-very-risky.png)

*The same check on FAILCoin, a token whose first pool was less than an
hour old: verdict "Very risky" — thin liquidity, and the money
concentrated in a single pool (the 155% share is the API's lagging
token-level total against its own top pool on a minutes-old token,
shown as computed; see the note in docs/sample-output.md). Real output
of a live check on 2 Dec 2026.*

![Web app result card for JUP](docs/images/web-card-jup.png)

*The result card the web app (`python run.py serve`) shows for the
same JUP check: the verdict banner, the plain-language reasons with
the two on-chain findings, and the numbers grid behind the verdict.*

See [docs/sample-output.md](docs/sample-output.md) for the full text of
these outputs and a description of the web result cards.

## Project layout

```
run.py                  entry point (CLI + web server)
src/tokencheck/
  client.py             CoinGecko on-chain API client (stdlib only)
  models.py             JSON:API payload parsers
  solana.py             Solana RPC reads: authorities + holders
  check.py              the plain-language checks + verdict
  report.py             terminal text and HTML card renderers
  server.py             the web app (http.server only)
  cli.py                command line interface
  config.py             env config + Solana address validation
tests/                  unittest suite + recorded fixtures
docs/sample-output.md   sample outputs and screenshot descriptions
```

## Attribution and disclaimer

Data by CoinGecko API — shown on every result card, as required.
On-chain checks via Solana public RPC — shown on every card that
attempted the on-chain reads.

TokenCheck provides safety information only and is not financial
advice. A token that "looks established" can still lose all of its
value; a "very risky" verdict is a summary of the listed data points,
not a guarantee about the future.

## License

MIT — see [LICENSE](LICENSE).
