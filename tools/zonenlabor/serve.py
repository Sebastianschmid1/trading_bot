#!/usr/bin/env python3
"""Kleiner lokaler Server für das Zonenlabor.

Liefert zwei Dinge auf demselben Ursprung:

    GET /                      die Zonenlabor-Oberfläche
    GET /api/prices?symbol=X   Tagesschlusskurse als JSON

Warum beides aus einem Prozess: das veröffentlichte Artefakt läuft auf
`https://claude.ai` und darf von dort aus **nicht** auf `http://127.0.0.1`
zugreifen — der Browser blockt das als Mixed Content, und CORS käme obendrauf.
Wird die Seite dagegen von diesem Server ausgeliefert, ist der Ursprung
derselbe und der Ticker-Abruf funktioniert ohne Sonderregeln. Das Eingabefeld
dafür blendet sich nur ein, wenn die Seite über localhost geladen wurde.

Bindet absichtlich nur an 127.0.0.1 — der Server ist für diesen Rechner, nicht
fürs Netz. Prototyp unter `tools/`, kein Import aus `stockbot/`.

Aufruf:
    python tools/zonenlabor/serve.py
    python tools/zonenlabor/serve.py --port 9000
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
PAGE = HERE / "zonenlabor.html"

# Die Artefaktquelle beginnt direkt mit <title> — der Artefakt-Host ergänzt sonst
# die Dokumenthülle. Hier übernimmt das der Server.
SHELL_HEAD = (
    '<!doctype html><html><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1">'
    "<style>[hidden]{display:none!important}</style></head><body>"
)
SHELL_TAIL = "</body></html>"

# Yahoo-Symbole sind Buchstaben, Ziffern und ein paar Trennzeichen. Eng halten,
# damit nichts Unerwartetes in die Bibliothek durchrutscht.
SYMBOL_RE = re.compile(r"^[A-Za-z0-9.\-^=]{1,20}$")


def load_rows(symbol: str) -> list[tuple[str, float]]:
    """Kurse über das Abrufskript nebenan holen (eine Quelle, ein Format)."""
    sys.path.insert(0, str(HERE))
    from fetch_prices import fetch

    return fetch(symbol)


class Handler(BaseHTTPRequestHandler):
    server_version = "Zonenlabor/1.0"

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload: dict) -> None:
        self._send(code, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:                                   # noqa: N802 (stdlib-Signatur)
        parsed = urlparse(self.path)
        route = parsed.path

        if route in ("/", "/index.html"):
            if not PAGE.exists():
                self._send(500, f"{PAGE} fehlt.".encode("utf-8"), "text/plain; charset=utf-8")
                return
            html = SHELL_HEAD + PAGE.read_text(encoding="utf-8") + SHELL_TAIL
            self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
            return

        if route == "/api/prices":
            symbol = (parse_qs(parsed.query).get("symbol") or [""])[0].strip()
            if not SYMBOL_RE.match(symbol):
                self._json(400, {"error": "Ungültiges Symbol. Erlaubt sind z. B. LQS5.L oder QS5L.MI."})
                return
            try:
                rows = load_rows(symbol)
            except ImportError:
                self._json(500, {"error": "yfinance fehlt — `pip install -e .` im Repo ausführen."})
                return
            except Exception as exc:                            # Netz-/Symbolfehler durchreichen
                self._json(502, {"error": f"Abruf fehlgeschlagen: {type(exc).__name__}: {exc}"})
                return
            if not rows:
                self._json(404, {"error": f"Keine Kurse für „{symbol}“ gefunden."})
                return
            self._json(200, {"symbol": symbol, "rows": [[d, c] for d, c in rows]})
            return

        self._send(404, b"Nicht gefunden.", "text/plain; charset=utf-8")

    def log_message(self, fmt: str, *args) -> None:             # noqa: A003 (stdlib-Signatur)
        sys.stderr.write(f"  {self.address_string()} {fmt % args}\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="Lokaler Server für das Zonenlabor.")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1",
                    help="Standard 127.0.0.1 — bewusst nicht im Netz erreichbar.")
    args = ap.parse_args()

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Zonenlabor läuft auf http://{args.host}:{args.port}")
    print("Dort das Ticker-Feld unter „Kursdaten“ benutzen. Beenden mit Strg+C.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbeendet.")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
