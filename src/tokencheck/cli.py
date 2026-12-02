"""Command line interface for TokenCheck.

Usage:
    python run.py check <solana-token-address>
    python run.py serve [--host 127.0.0.1] [--port 8000]
    python run.py [--env-file PATH] check <address>

``check`` prints the plain-language card to the terminal. ``serve``
starts the small web app. Both read the CoinGecko API key from the
environment (see .env.example); without a key the public GeckoTerminal
API is used instead.
"""

from __future__ import annotations

import argparse
import sys

from . import config
from .check import analyze
from .client import ApiError, TokenNotFound
from .report import render_text
from .solana import fetch_onchain_facts


def run_check(address, client, rpc_client=None):
    """Fetch data for one address and print the plain-language card.

    When ``rpc_client`` is given, the on-chain authority and holder
    reads are attempted too; they degrade to "could not be checked"
    inside the card rather than failing the whole check.
    """
    if not config.is_valid_solana_address(address):
        print(
            "That does not look like a Solana token address. It should "
            "be 32-44 letters and numbers, copied from your wallet or "
            "the token's page.",
            file=sys.stderr,
        )
        return 2
    try:
        token = client.get_token(address)
        pools = client.get_token_pools(address)
    except TokenNotFound:
        print(
            "We could not find that token in the CoinGecko data. "
            "Double-check the address — one wrong character means a "
            "different token, or a token that does not really exist.",
            file=sys.stderr,
        )
        return 1
    except ApiError as exc:
        print(f"The data source could not be reached: {exc}", file=sys.stderr)
        return 1
    onchain = None
    if rpc_client is not None:
        onchain = fetch_onchain_facts(address, rpc_client)
    result = analyze(token, pools, onchain=onchain)
    print(render_text(result))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="tokencheck",
        description="Plain-language safety check for Solana tokens.",
    )
    parser.add_argument(
        "--env-file",
        default=None,
        help="Path to a .env file with COINGECKO_API_KEY (optional).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Check one token address.")
    p_check.add_argument("address", help="Solana token address to check.")

    p_serve = sub.add_parser("serve", help="Run the web app.")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)

    args = parser.parse_args(argv)
    if args.env_file:
        config.load_env_file(args.env_file)

    if args.command == "check":
        return run_check(
            args.address,
            config.client_from_env(),
            rpc_client=config.rpc_from_env(),
        )
    if args.command == "serve":
        from .server import serve

        serve(
            config.client_from_env(),
            host=args.host,
            port=args.port,
            rpc_client=config.rpc_from_env(),
        )
        return 0
    return 2  # pragma: no cover


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
