# Build log — TokenCheck (Long Tail, Consumer Apps track)

Built 2 December 2026, in `~/workspace/longtail-hackathon/track-consumer/`.
Pure Python standard library; no third-party dependencies.

## What was built

- `src/tokencheck/client.py` — CoinGecko on-chain API client with
  Analyst/Pro, Demo, and keyless GeckoTerminal modes; throttling,
  retry with backoff on 429/5xx, in-memory cache.
- `src/tokencheck/models.py` — JSON:API payload parsers (token, pools).
- `src/tokencheck/check.py` — the five plain-language checks (age,
  liquidity, concentration, 24h volume, buy/sell balance) and the
  three-level verdict (Looks established / Be careful / Very risky).
- `src/tokencheck/report.py` — terminal text card, HTML card, JSON view.
- `src/tokencheck/server.py` — web app on `http.server`: one page,
  `POST /api/check`, `GET /health`.
- `src/tokencheck/cli.py`, `config.py`, `run.py` — CLI (`check`,
  `serve`), env-file loading, Solana base58 address validation.
- `tests/` — unittest suite with recorded, sanitized fixtures.
- `README.md`, `.env.example`, `docs/sample-output.md`, `LICENSE`.

## Tests

```
$ python -m unittest discover -s tests
.....................................
Ran 37 tests in 0.572s
OK
```

37 tests, all passing, fully offline. Fixtures were recorded from the
live API on 2 Dec 2026 (Jupiter/JUP as the established token; a token
from the live new-pools feed, minutes old, as the risky one) and then
sanitized: trimmed to the fields the parsers read, pool list capped at
5. No API key exists anywhere in the project or the fixtures.

## Live verification (real API, Analyst key, Pro host)

The key was loaded from the existing hackathon `.env` into the process
environment only (`--env-file`); it was never copied into this project.

1. CLI, established token:
   `python run.py --env-file <env> check JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN`
   → VERDICT: LOOKS ESTABLISHED (score 5 in the web API view).
   Live numbers at run time: 20 pools, oldest pool ≈2.8 years old,
   $3.48M total liquidity, biggest pool 47%, $3.77M traded in 24h,
   746 buys / 771 sells in the top pool, price $0.23947808.
2. CLI, brand-new token (from the live new-pools feed):
   `... check 93DZJuTXeNvUcyBDm14PqsTwHRQ45mkeTbaSwEZXzMNJ`
   → VERDICT: VERY RISKY. Trading started less than an hour before the
   check; $15.8K liquidity; 100% of it in one pool; $45.8K volume;
   354 buys / 172 sells.
3. CLI, invalid address `hello` → friendly error, exit code 2.
4. Web app live: server started on port 8123 with the same env file;
   `GET /health` → `{"status": "ok"}`; `GET /` returned the page;
   `POST /api/check` for JUP → verdict "Looks established", score 5,
   pool_count 20, total_liquidity_usd 3476026.11, card HTML contains
   "Data by CoinGecko API"; `POST /api/check` for a bad address → 400
   with the friendly message. Server stopped afterwards.
5. Full outputs of runs 1–3 are preserved verbatim in
   `docs/sample-output.md`.

## Limitations

- Verdict thresholds are deliberately simple, hand-set points; they
  summarize the five listed data points and nothing else. TokenCheck
  does not inspect mint/freeze authority, holder concentration, or
  contract code — the Consumer Apps brief mentions those signals, and
  adding the token info endpoint is the natural next step.
- Liquidity and volume are point-in-time values from the API; a token
  can change minutes after a check (the brand-new token above went
  from $0 liquidity at fixture capture to $15.8K by the live CLI run).
- The keyless GeckoTerminal fallback has low rate limits; the client
  throttles and caches, but heavy use needs a key.
- The web app is a demo server (http.server, no TLS, no accounts);
  it is meant to be run locally or behind a real host for judging.
- Prices shown are the API's spot price at check time and are labelled
  as information only.

## Not done (per instructions)

No GitHub repo created, nothing submitted, no video made.

---

## Strengthening round — on-chain authority + holder checks, page polish

2 December 2026, later session. This round closes the first
limitation named above ("does not inspect mint/freeze authority,
holder concentration"). Still pure Python standard library, still no
new dependencies, and the API-key rule is unchanged (verified by
scan: the key value appears 0 times anywhere in this project;
`.env.example` remains a placeholder).

### What changed

- **New module `src/tokencheck/solana.py`** — a minimal JSON-RPC
  client for a public Solana RPC (default
  `https://api.mainnet-beta.solana.com`, override `SOLANA_RPC_URL`,
  no key), 12s timeout per call, one retry on HTTP/JSON-RPC 429 and
  transient 5xx/network failures:
  - `getAccountInfo` (jsonParsed) on the mint account → mint
    authority, freeze authority, total supply, decimals.
  - `getTokenLargestAccounts` on the mint → largest accounts;
    shares computed against the mint's total supply only (never a
    made-up denominator).
  - `fetch_onchain_facts()` never raises: each read degrades
    independently into an "unavailable" fact.
- **`check.py`** — `analyze()` takes an optional `onchain` facts
  object. Findings, in plain words: mint authority still on → WARN,
  −1 ("the creator can still create more of it"); freeze authority
  still on → WARN, −1 ("the creator can freeze this token in
  people's wallets"); both off → GOOD reasons, no score change.
  Top-10 holder share: ≥80% → BAD, −2; ≥50% → WARN, −1; 25–80% →
  INFO; <25% → GOOD. Any read that could not be completed → an INFO
  reason saying exactly that, with no score effect in either
  direction. `CheckResult` carries the raw answers
  (`mint_authority_active`, `freeze_authority_active`,
  `top10_holder_share_pct`, `largest_holder_share_pct`,
  `onchain_attempted`) for the renderers and the JSON view.
- **`report.py`** — text and HTML cards show the authority answers
  and the top-10 share in the numbers section, and add the line
  "On-chain checks via Solana public RPC" next to "Data by CoinGecko
  API" on every output that attempted the reads. `result_to_dict`
  exposes the new fields plus `solana_attribution`.
- **`server.py`** — the result card is polished: a full-width
  coloured verdict banner across the top of the card (obvious at a
  glance), reason rows with a coloured edge and a simple mark
  (✓ / • / ! / ✕), a subtle card shadow, a one-column numbers grid
  on narrow screens, and a loading state (spinner + plain sentence)
  while a check runs. The handler takes an optional RPC client and
  runs the on-chain reads per check. `cli.py` wires the same reads
  into `check`; `config.rpc_from_env()` builds the RPC client;
  `.env.example` documents the optional `SOLANA_RPC_URL`.

### Tests

```
$ python -m unittest discover -s tests
............................................................................
Ran 76 tests in 1.199s
OK
```

76 tests, all passing, fully offline (was 37; +39). New coverage:

- `tests/test_solana.py` (21): mint-info parsing from two **real**
  captured `getAccountInfo` responses, trimmed — JUP (both
  authorities null, supply 6861485400283845) and USDC (mint authority
  `BJE5MMbqXjVwjAF7oxwPYXnTXDyspzZyt4vwenNw5ruG`, freeze authority
  `7dGbd2QZcCKcTndnHcTL8q7SMVXAkp688NTQYwrRCrar`); holder-share
  computation (top 10 = 83.0%, top 1 = 42.0% of a known supply);
  unknown/zero supply keeps shares unknown; RPC request shape,
  HTTP-429 and JSON-RPC-429 retries, persistent-error and
  unreachable-endpoint failures; per-check degradation in
  `fetch_onchain_facts`.
- `tests/test_check.py` (+10): every on-chain signal's level and
  score delta against a market-only baseline, the combined
  −4 flip from "Looks established" territory to "Be careful",
  degradation paths (both reads down; holders up but share unknown),
  and on-chain findings on the no-pools path.
- `tests/test_report.py` (+6) and `tests/test_server.py` (+2):
  authority lines and RPC attribution in text, HTML, and JSON;
  banner markup; absence of RPC lines when no read was attempted;
  a full web round trip with a fixture RPC client.
- Fixture honesty note: `tests/fixtures/largest_accounts.json` is
  the one synthetic fixture — the public RPC refused every attempt
  to record a real response (see below) — built in the exact
  documented response shape, with `uiAmount` values arithmetically
  consistent with `amount`/`decimals`, and labelled as synthetic in
  the test module docstring.

### Live verification (real CoinGecko Analyst key via `--env-file`,
### real public Solana RPC)

1. CLI, JUP → **LOOKS ESTABLISHED**, ~8.7s end to end. On-chain
   answers are real: mint authority **revoked**, freeze authority
   **revoked** (both GOOD reasons on the card). Holder read degraded
   honestly (INFO "could not check how the tokens are spread").
2. CLI, the same minutes-old token from the first round,
   `93DZJuTXeNvUcyBDm14PqsTwHRQ45mkeTbaSwEZXzMNJ` (FAILCoin) — still
   resolvable → **VERY RISKY**. Authorities both revoked (the
   expected pump.fun shape); holder read degraded the same way.
3. Web app live on port 8124 with the RPC client wired in:
   `POST /api/check` for JUP → 200, verdict "Looks established",
   score 5, `onchain_attempted: true`, `mint_authority_active:
   false`, `freeze_authority_active: false`,
   `top10_holder_share_pct: null`, card HTML contains the verdict
   banner, reason marks, both attributions, and the disclaimer.
   Server stopped afterwards.
4. Full outputs of runs 1–2 are preserved in
   `docs/sample-output.md` section 5.

### Why the holder read degraded live (measured, not assumed)

`getTokenLargestAccounts` was attempted against every free public
endpoint reachable from this machine: Solana's official public RPC
returned JSON-RPC 429 "Too many requests for a specific RPC call" on
every attempt (JUP and USDC mints, repeated over ~an hour), and
PublicNode, dRPC, OnFinality, Alchemy's demo host, Omniatech, and
extrnode each blocked, paywalled, or throttled the same method.
`getAccountInfo` on the official endpoint answered immediately every
time. So the authority check is fully live on the default endpoint,
while the holder check completes only when the endpoint allows the
method (a less-throttled public endpoint can be named via
`SOLANA_RPC_URL`); everywhere else the card says the check could not
be completed — which is the behaviour this round was required to
have, exercised end-to-end in production conditions, with the
successful path proven by the fixture-based test suite.

### New limitations

- Holder concentration depends on an endpoint that allows
  `getTokenLargestAccounts`; on Solana's default public RPC it
  currently degrades (see above). The share, when shown, counts
  token *accounts*, so exchange and program vault accounts appear
  as single "holders" — the wording says "accounts" for that reason.
- On minutes-old tokens the CoinGecko token-level total liquidity
  can lag its own top-pool figure, so the pool-concentration share
  can exceed 100% (155% observed live in this round). The number is
  shown as computed rather than silently capped.
- The two RPC reads add a few seconds to a check (one retry with a
  2s wait when throttled); the web page's loading state covers this.

### Not done (per instructions)

No GitHub repo created, nothing submitted, no video made.
