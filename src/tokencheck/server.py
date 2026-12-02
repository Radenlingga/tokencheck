"""A tiny web app for TokenCheck, built only on http.server.

One page: a big input box where a beginner pastes a Solana token
address, a "Check this token" button, a loading state while the check
runs, and the plain-language result card. The page calls
``POST /api/check`` with JSON and renders the card HTML returned by
the server, so the wording lives in exactly one place (``report.py``)
and the command line and the web app can never disagree. Alongside
the CoinGecko market data, the handler also attempts the on-chain
authority and holder reads (``solana.py``) when an RPC client is
configured; those degrade inside the card, never as a failed page.
No JavaScript frameworks, no build step.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config
from .check import analyze
from .client import ApiError, TokenNotFound
from .report import render_html_card, result_to_dict
from .solana import fetch_onchain_facts

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TokenCheck — is this Solana token sketchy?</title>
<style>
  :root { color-scheme: light; }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
         background: #f6f7f9; color: #1c2330; }
  main { max-width: 640px; margin: 0 auto; padding: 32px 16px 64px; }
  h1 { font-size: 28px; margin: 0 0 8px; }
  .lede { color: #45506b; margin: 0 0 24px; line-height: 1.5; }
  form { display: flex; flex-direction: column; gap: 12px; }
  label { font-weight: 600; }
  input[type="text"] { padding: 14px; font-size: 16px; border: 2px solid #c6cdd9;
    border-radius: 10px; width: 100%; font-family: ui-monospace, monospace; }
  button { padding: 14px; font-size: 17px; font-weight: 700; border: 0;
    border-radius: 10px; background: #2563eb; color: #fff; cursor: pointer; }
  button:disabled { background: #93a7c9; cursor: wait; }
  .hint { color: #68738c; font-size: 14px; margin: 0; line-height: 1.5; }
  .error { background: #fdecec; border: 1px solid #e5a3a3; color: #7a1d1d;
    padding: 14px; border-radius: 10px; margin-top: 20px; line-height: 1.5; }
  .loading { display: flex; align-items: center; gap: 14px; background: #fff;
    border: 1px solid #dde2ec; border-radius: 14px; padding: 18px 20px;
    margin-top: 24px; color: #45506b; line-height: 1.5; }
  .spinner { flex: none; width: 26px; height: 26px; border-radius: 50%;
    border: 3px solid #dbe4f5; border-top-color: #2563eb;
    animation: spin 0.9s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  .card { background: #fff; border: 1px solid #dde2ec; border-radius: 14px;
    padding: 20px; margin-top: 24px; overflow: hidden;
    box-shadow: 0 6px 24px rgba(28, 35, 48, 0.08); }
  .token-title { font-size: 24px; font-weight: 800; }
  .token-name { color: #45506b; }
  .token-address { color: #68738c; font-family: ui-monospace, monospace;
    font-size: 12px; word-break: break-all; margin-top: 4px; }
  .verdict-banner { margin: -20px -20px 18px; padding: 16px 20px;
    display: flex; flex-direction: column; gap: 2px; }
  .verdict-label { font-size: 12px; font-weight: 700; letter-spacing: 0.12em;
    text-transform: uppercase; opacity: 0.75; }
  .verdict-text { font-size: 27px; font-weight: 800; line-height: 1.2; }
  .verdict-good { background: #cdeeda; color: #14532d; }
  .verdict-warn { background: #fbeec0; color: #713f12; }
  .verdict-bad  { background: #fbd5d5; color: #7a1d1d; }
  .card h3 { margin: 18px 0 8px; font-size: 16px; }
  ul.reasons { list-style: none; padding: 0; margin: 0; }
  ul.reasons li { display: flex; gap: 10px; padding: 10px 12px;
    border-radius: 8px; margin-bottom: 8px; line-height: 1.5;
    background: #f6f7f9; border-left: 4px solid #9aa5b5; }
  ul.reasons li.good { background: #eefaf0; border-left-color: #34a853; }
  ul.reasons li.warn { background: #fffaf0; border-left-color: #e0a800; }
  ul.reasons li.bad  { background: #fdf1f1; border-left-color: #d64545; }
  .reason-mark { flex: none; width: 20px; text-align: center;
    font-weight: 800; }
  li.good .reason-mark { color: #1e7e34; }
  li.warn .reason-mark { color: #9a6b00; }
  li.bad .reason-mark  { color: #b3261e; }
  li.info .reason-mark { color: #68738c; }
  .numbers { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  @media (max-width: 480px) {
    .numbers { grid-template-columns: 1fr; }
    .verdict-text { font-size: 23px; }
  }
  .num { background: #f6f7f9; border-radius: 8px; padding: 10px 12px;
    display: flex; flex-direction: column; }
  .num-label { color: #68738c; font-size: 13px; }
  .num-value { font-weight: 700; font-size: 16px; }
  .disclaimer { color: #45506b; font-size: 14px; line-height: 1.5; }
  .attribution { color: #68738c; font-size: 13px; }
  footer { color: #68738c; font-size: 13px; margin-top: 40px; line-height: 1.6; }
</style>
</head>
<body>
<main>
  <h1>TokenCheck</h1>
  <p class="lede">About to swap into a Solana token you have never heard of?
  Paste its address here first. TokenCheck looks at how old it is, how much
  money sits in its trading pools, how trading looks, whether the creator
  can still print more tokens or freeze your wallet, and whether a few
  wallets hold almost everything — and explains it all in plain words.
  It takes about ten seconds.</p>
  <form id="check-form">
    <label for="address">Token address</label>
    <input type="text" id="address" name="address" autocomplete="off"
      spellcheck="false" placeholder="Paste the token address here">
    <button type="submit" id="submit">Check this token</button>
    <p class="hint">Where do you find the address? In your wallet, open the
    token and look for "mint address", or copy it from the token's page in
    your swap app. Never type an address by hand — one wrong character
    means a different token.</p>
  </form>
  <div id="output" aria-live="polite"></div>
  <footer>
    TokenCheck gives safety information only. It is not financial advice
    and never recommends buying or selling any token.<br>
    Data by CoinGecko API
  </footer>
</main>
<script>
  const form = document.getElementById("check-form");
  const output = document.getElementById("output");
  const button = document.getElementById("submit");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const address = document.getElementById("address").value.trim();
    output.innerHTML = '<div class="loading"><div class="spinner"></div>' +
      '<div>Checking this token — reading the market data and the ' +
      'Solana blockchain. This usually takes about ten seconds.</div></div>';
    button.disabled = true;
    button.textContent = "Checking...";
    try {
      const resp = await fetch("/api/check", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({address})
      });
      const data = await resp.json();
      if (!resp.ok) {
        output.innerHTML = '<div class="error"></div>';
        output.firstChild.textContent = data.error || "Something went wrong.";
      } else {
        output.innerHTML = data.card_html;
      }
    } catch (err) {
      output.innerHTML = '<div class="error">The checker could not be reached. Please try again.</div>';
    } finally {
      button.disabled = false;
      button.textContent = "Check this token";
    }
  });
</script>
</body>
</html>
"""


def make_handler(client, rpc_client=None):
    """Build a request handler class bound to one CoinGeckoClient.

    ``rpc_client`` is an optional SolanaRpcClient for the on-chain
    authority and holder reads; without one, checks run on market
    data alone (the test suite uses that mode).
    """

    class Handler(BaseHTTPRequestHandler):
        server_version = "TokenCheck/0.1"

        def log_message(self, *args):  # keep the console quiet
            pass

        def _send(self, status, body, content_type):
            payload = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _send_json(self, status, obj):
            self._send(status, json.dumps(obj), "application/json")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, PAGE, "text/html; charset=utf-8")
            elif self.path == "/health":
                self._send_json(200, {"status": "ok"})
            else:
                self._send_json(404, {"error": "Not found."})

        def do_POST(self):
            if self.path != "/api/check":
                self._send_json(404, {"error": "Not found."})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, json.JSONDecodeError):
                self._send_json(400, {"error": "That request was not understood."})
                return
            address = str(body.get("address") or "").strip()
            if not config.is_valid_solana_address(address):
                self._send_json(
                    400,
                    {
                        "error": "That does not look like a Solana token "
                        "address. It should be 32-44 letters and numbers, "
                        "copied from your wallet or the token's page."
                    },
                )
                return
            try:
                token = client.get_token(address)
                pools = client.get_token_pools(address)
            except TokenNotFound:
                self._send_json(
                    404,
                    {
                        "error": "We could not find that token in the "
                        "CoinGecko data. Double-check the address — one "
                        "wrong character means a different token, or a "
                        "token that does not really exist."
                    },
                )
                return
            except ApiError as exc:
                self._send_json(
                    502,
                    {"error": f"The data source could not be reached: {exc}"},
                )
                return
            onchain = None
            if rpc_client is not None:
                onchain = fetch_onchain_facts(address, rpc_client)
            result = analyze(token, pools, onchain=onchain)
            payload = result_to_dict(result)
            payload["card_html"] = render_html_card(result)
            self._send_json(200, payload)

    return Handler


def serve(client, host="127.0.0.1", port=8000, rpc_client=None):
    """Run the web app until interrupted."""
    server = ThreadingHTTPServer(
        (host, port), make_handler(client, rpc_client=rpc_client)
    )
    print(f"TokenCheck is running at http://{host}:{port}/")
    print("Data by CoinGecko API")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
