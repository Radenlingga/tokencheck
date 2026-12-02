"""TokenCheck — plain-language Solana token safety checks.

TokenCheck answers one question for a beginner who is about to swap:
"what should I know about this token before I touch it?" It reads live
market data from the CoinGecko on-chain API (Solana network) and explains
pool age, liquidity, trading activity, and liquidity concentration in
plain words, ending in a simple three-level verdict. It never gives
financial advice and never recommends buying or selling anything.
"""

__version__ = "0.1.0"
