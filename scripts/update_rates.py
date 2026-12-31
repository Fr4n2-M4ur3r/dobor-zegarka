#!/usr/bin/env python3
"""Pobiera kursy średnie NBP (tabela A) do data/rates.json."""
import json
import urllib.request
from pathlib import Path

URL = "https://api.nbp.pl/api/exchangerates/tables/A/?format=json"
CODES = ["EUR", "CHF", "USD", "GBP", "JPY", "CZK", "AUD", "CAD", "NZD"]

def main():
    with urllib.request.urlopen(URL, timeout=30) as response:
        table = json.load(response)[0]
    rates = {r["code"]: r["mid"] for r in table["rates"] if r["code"] in CODES}
    # Brak kodu w tabeli NBP ma wywalic workflow, a nie po cichu usunac
    # walute z rates.json (migawki tej waluty wpadlyby w missing_currency_rate).
    missing = [code for code in CODES if code not in rates]
    if missing:
        raise SystemExit(f"Brak kursow NBP dla: {', '.join(missing)}")
    doc = {
        "source": "NBP",
        "table": table.get("table", "A"),
        "tableNo": table.get("no"),
        "effectiveDate": table.get("effectiveDate"),
        "rates": rates,
    }
    path = Path(__file__).resolve().parent.parent / "data" / "rates.json"
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Zapisano kursy NBP z {doc['effectiveDate']} do {path}")

if __name__ == "__main__":
    main()
