#!/usr/bin/env python3
"""Tageskurse für das Zonenlabor abrufen und als CSV ablegen.

Prototyp-Werkzeug, bewusst unter `tools/` und ohne Bezug zu `stockbot/` — kein
Import aus dem Produktionscode, kein Signalpfad. Nutzt `yfinance` (ohnehin
Repo-Abhängigkeit, im Produktionssignalpfad verboten, für Research erlaubt).

Hintergrund: Das Zielpapier (WisdomTree NASDAQ 100 5x Daily Leveraged,
ISIN XS2771642134) ist jung und an mehreren Börsen notiert; welches
Yahoo-Kürzel die Reihe liefert, steht nicht fest. Das Skript probiert die
Kandidaten der Reihe nach durch und nimmt den ersten mit genug Historie.

Aufruf:
    python tools/zonenlabor/fetch_prices.py
    python tools/zonenlabor/fetch_prices.py --symbols LQS5.L QS5L.MI --out /tmp/qs5l.csv

Ausgabeformat passt zum CSV-Leser des Artefakts: `Datum;Schluss`, ISO-Datum,
Punkt als Dezimaltrenner.
"""

from __future__ import annotations

import argparse
import sys

# Yahoo-Kandidaten für XS2771642134 / WKN A4AFDW.
# QS5L = Borsa Italiana, LQS5 = London Stock Exchange, QSL5 = deutsche Plätze.
DEFAULT_SYMBOLS = ["LQS5.L", "QS5L.MI", "QS5L.L", "QSL5.SG", "QSL5.F", "QSL5.DE"]

# Auflage des Papiers war der 30.04.2024 — alles darunter ist eine Teilreihe.
MIN_BARS = 100


def write_csv(path: str, rows: list[tuple[str, float]]) -> None:
    """Schreibt `Datum;Schluss` — genau das Format, das der Artefakt-Leser erwartet."""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("Datum;Schluss\n")
        for day, close in rows:
            fh.write(f"{day};{close:.4f}\n")


def fetch(symbol: str) -> list[tuple[str, float]]:
    """Tagesschlusskurse eines Symbols; leere Liste, wenn Yahoo nichts liefert."""
    import yfinance as yf

    df = yf.Ticker(symbol).history(period="max", auto_adjust=False)
    if df is None or len(df) == 0 or "Close" not in df.columns:
        return []
    out: list[tuple[str, float]] = []
    for ts, close in df["Close"].items():
        if close is None or close != close or close <= 0:   # NaN/0 überspringen
            continue
        out.append((ts.strftime("%Y-%m-%d"), float(close)))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Tageskurse für das Zonenlabor abrufen.")
    ap.add_argument("--symbols", nargs="+", default=DEFAULT_SYMBOLS,
                    help="Yahoo-Symbole in Probierreihenfolge.")
    ap.add_argument("--out", default="qs5l.csv", help="Zieldatei (CSV).")
    ap.add_argument("--min-bars", type=int, default=MIN_BARS,
                    help="Mindestzahl Handelstage, damit ein Symbol zählt.")
    args = ap.parse_args()

    try:
        import yfinance  # noqa: F401
    except ImportError:
        print("yfinance fehlt — `pip install -e .` oder `pip install yfinance`.", file=sys.stderr)
        return 2

    best: tuple[str, list[tuple[str, float]]] | None = None
    for sym in args.symbols:
        try:
            rows = fetch(sym)
        except Exception as exc:                      # Netz-/Symbolfehler nicht verschlucken
            print(f"  {sym:10} Fehler: {type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        if not rows:
            print(f"  {sym:10} keine Daten")
            continue
        print(f"  {sym:10} {len(rows):4d} Bars   {rows[0][0]} – {rows[-1][0]}")
        if len(rows) >= args.min_bars and (best is None or len(rows) > len(best[1])):
            best = (sym, rows)

    if best is None:
        print(f"\nKein Symbol lieferte mindestens {args.min_bars} Bars.", file=sys.stderr)
        print("Ersatzweise CSV bei investing.com oder finanzen.net ziehen "
              "(siehe tools/zonenlabor/README.md).", file=sys.stderr)
        return 1

    sym, rows = best
    write_csv(args.out, rows)
    print(f"\n{sym}: {len(rows)} Bars, {rows[0][0]} – {rows[-1][0]}, "
          f"{rows[0][1]:.2f} → {rows[-1][1]:.2f}")
    print(f"geschrieben: {args.out}")
    print("Diese Datei im Zonenlabor unter „Kursdaten“ laden.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
