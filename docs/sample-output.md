# Sample output

Both checks below are real, unedited outputs of TokenCheck against the
live CoinGecko API on 2 December 2026. Numbers move with the market;
the wording and structure are what a user sees.

## 1. An established token — Jupiter (JUP), command line

Command:

```
python run.py check JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN
```

Output:

```
TokenCheck — JUP (Jupiter)
Address: JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN
Price right now: $0.23947808

VERDICT: LOOKS ESTABLISHED

Why:
  [ok] Trading started about 2.8 years ago, so this token is not brand new. New tokens are where most scams live.
  [ok] About $3.48M sits in its trading pools. That is a deep cushion: normal buying and selling does not move the price much, and getting out is usually possible.
  [ok] The money is spread across 20 pools and the biggest holds only 47% of it, so no single pool controls this token's trading.
  [ok] Trading is active: about $3.77M changed hands in the last 24 hours, so there is a real market on both sides.

The numbers behind this:
  Trading pools found: 20
  Trading since: about 2.8 years ago
  Money in all pools: $3.48M
  Biggest pool's share of that money: 47%
  Traded in the last 24 hours: $3.77M
  Buys / sells in the biggest pool (24h): 746 / 771

This is safety information only, not financial advice. TokenCheck never recommends buying or selling any token. Even a token that looks established can lose all of its value.
Data by CoinGecko API
```

## 2. A token less than an hour old — command line

This token was picked from the live "new pools" feed minutes after its
first pool appeared. Command:

```
python run.py check 93DZJuTXeNvUcyBDm14PqsTwHRQ45mkeTbaSwEZXzMNJ
```

Output:

```
TokenCheck — FAIL (FAILCoin)
Address: 93DZJuTXeNvUcyBDm14PqsTwHRQ45mkeTbaSwEZXzMNJ
Price right now: $0.00007146

VERDICT: VERY RISKY

Why:
  [x] Trading started only less than an hour ago. Tokens this new are a common setup for scams that disappear within days or hours.
  [!] Only about $15.8K sits in its trading pools. That is thin: even modest trades can push the price around, and selling a large amount can be difficult.
  [x] Almost all of the money (100%) sits in one single pool. If that pool is emptied — which whoever controls it may be able to do — trading effectively stops and the price can collapse.
  [ok] Trading is active: about $45.8K changed hands in the last 24 hours, so there is a real market on both sides.
  [..] In the biggest pool over the last day there were far more buys (354) than sells (172). A busy day is not the same as a safe token — excitement fades, the other checks above still matter.

The numbers behind this:
  Trading pools found: 3
  Trading since: less than an hour ago
  Money in all pools: $15.8K
  Biggest pool's share of that money: 100%
  Traded in the last 24 hours: $45.8K
  Buys / sells in the biggest pool (24h): 354 / 172

This is safety information only, not financial advice. TokenCheck never recommends buying or selling any token. Even a token that looks established can lose all of its value.
Data by CoinGecko API
```

## 3. What the web app shows (screenshot description)

The web page (`python run.py serve`) is a single clean page:

- A short headline and one sentence explaining the tool, then a large
  input box labelled "Token address" and a blue "Check this token"
  button. A hint under the box tells beginners where to find a token
  address and warns never to type one by hand.
- While a check runs, a loading box with a spinner explains that the
  market data and the Solana blockchain are being read.
- After a check, a white result card appears under the form:
  - a full-width coloured verdict banner across the top of the card —
    green for "Looks established", amber for "Be careful", red for
    "Very risky" — so the answer is obvious at a glance;
  - the token symbol in large type, its full name, and the full
    address in small monospace text;
  - a "Why" list where each reason is a soft-tinted row with a
    coloured edge and a simple mark (✓, •, !, ✕), in the same plain
    sentences as the terminal output — including the two on-chain
    findings (creator control and holder spread) when those reads
    answered, or an honest "could not check" row when they did not;
  - a "The numbers behind this" grid with the market numbers plus,
    when the on-chain reads were attempted, whether the creator can
    still print tokens or freeze wallets and the share held by the
    biggest 10 wallets;
  - the not-financial-advice note and the lines "Data by CoinGecko
    API" and "On-chain checks via Solana public RPC" at the bottom of
    the card.
- A mistyped address shows a friendly red message explaining what a
  Solana address should look like; an address with no data shows a
  message asking the user to double-check the address.

## 4. Error cases

```
$ python run.py check hello
That does not look like a Solana token address. It should be 32-44
letters and numbers, copied from your wallet or the token's page.
(exit code 2)
```

## 5. Strengthening round — the same two tokens, now with on-chain checks

Real outputs from the strengthening round later on 2 Dec 2026. Both
cards now include the two Solana RPC reads. The authority answers are
real on-chain answers; the holder-spread read shows the honest
degradation line, because Solana's public RPC throttles
`getTokenLargestAccounts` (HTTP 429) — the card says the check could
not be completed instead of guessing.

JUP:

```
TokenCheck — JUP (Jupiter)
Address: JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN
Price right now: $0.23916631

VERDICT: LOOKS ESTABLISHED

Why:
  [ok] Trading started about 2.8 years ago, so this token is not brand new. New tokens are where most scams live.
  [ok] About $3.47M sits in its trading pools. That is a deep cushion: normal buying and selling does not move the price much, and getting out is usually possible.
  [ok] The money is spread across 20 pools and the biggest holds only 47% of it, so no single pool controls this token's trading.
  [ok] Trading is active: about $3.76M changed hands in the last 24 hours, so there is a real market on both sides.
  [ok] Nobody can create more of this token: the power to print new tokens (the mint authority) has been switched off for good, so the supply cannot be inflated behind your back.
  [ok] Nobody can freeze this token in your wallet: the freeze authority has been switched off for good.
  [..] We could not check how the tokens are spread across wallets — the Solana blockchain read did not answer, so how much a few big holders control is unknown.

The numbers behind this:
  Trading pools found: 20
  Trading since: about 2.8 years ago
  Money in all pools: $3.47M
  Biggest pool's share of that money: 47%
  Traded in the last 24 hours: $3.76M
  Buys / sells in the biggest pool (24h): 732 / 774
  Creator can still print more tokens: no — that power is switched off for good
  Creator can freeze wallets: no — that power is switched off for good

This is safety information only, not financial advice. TokenCheck never recommends buying or selling any token. Even a token that looks established can lose all of its value.
Data by CoinGecko API
On-chain checks via Solana public RPC
```

The brand-new token (same address as section 2):

```
TokenCheck — FAIL (FAILCoin)
Address: 93DZJuTXeNvUcyBDm14PqsTwHRQ45mkeTbaSwEZXzMNJ
Price right now: $0.00007494

VERDICT: VERY RISKY

Why:
  [x] Trading started only less than an hour ago. Tokens this new are a common setup for scams that disappear within days or hours.
  [!] Only about $10.9K sits in its trading pools. That is thin: even modest trades can push the price around, and selling a large amount can be difficult.
  [x] Almost all of the money (155%) sits in one single pool. If that pool is emptied — which whoever controls it may be able to do — trading effectively stops and the price can collapse.
  [ok] Trading is active: about $301.9K changed hands in the last 24 hours, so there is a real market on both sides.
  [..] In the biggest pool over the last day there were far more buys (3803) than sells (1779). A busy day is not the same as a safe token — excitement fades, the other checks above still matter.
  [ok] Nobody can create more of this token: the power to print new tokens (the mint authority) has been switched off for good, so the supply cannot be inflated behind your back.
  [ok] Nobody can freeze this token in your wallet: the freeze authority has been switched off for good.
  [..] We could not check how the tokens are spread across wallets — the Solana blockchain read did not answer, so how much a few big holders control is unknown.

The numbers behind this:
  Trading pools found: 3
  Trading since: less than an hour ago
  Money in all pools: $10.9K
  Biggest pool's share of that money: 155%
  Traded in the last 24 hours: $301.9K
  Buys / sells in the biggest pool (24h): 3803 / 1779
  Creator can still print more tokens: no — that power is switched off for good
  Creator can freeze wallets: no — that power is switched off for good

This is safety information only, not financial advice. TokenCheck never recommends buying or selling any token. Even a token that looks established can lose all of its value.
Data by CoinGecko API
On-chain checks via Solana public RPC
```

Note the 155%: on a minutes-old token the API's token-level total
liquidity can lag behind its own top-pool figure, so the computed
share can exceed 100%. The number is shown as computed, not silently
capped; see the limitations in BUILD-LOG.md.
