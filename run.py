#!/usr/bin/env python3
"""TokenCheck entry point.

    python run.py check <solana-token-address>
    python run.py serve --port 8000
    python run.py --env-file .env check <address>

See README.md for setup. Data by CoinGecko API.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from tokencheck.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
