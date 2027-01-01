import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from find_used_medians import (
    build_entry,
    build_report,
    canonical_url,
    load_known,
    load_targets,
    parse_chrono24,
    parse_ebay,
    parse_olx,
    pick_batch,
    render_markdown,
)

RATES = {"PLN": 1.0, "EUR": 4.4, "USD": 4.2}
ROOT = Path(__file__).resolve().parent.parent
TARGET = {"watchId": "seiko-srpe53", "brand": "Seiko", "model": "5 Sports",
          "ref": "SRPE53K1", "curated": True, "pricePln": 1400}

OLX_HTML = """
<a href="/d/oferta/seiko-srpe53k1-CID87-ID1.html?search_reason=search">
 <p>Seiko SRPE53K1 automat</p><p>900 zł</p><p>Używane</p></a>
<a href="/d/oferta/seiko-srpe53k1-nowy-CID87-ID2.html">
 <p>Seiko SRPE53K1</p><p>1 400 zł</p><p>Nowe</p></a>
<a href="/d/oferta/pasek-srpe53k1-CID87-ID3.html">
 <p>Sam pasek SRPE53K1</p><p>100 zł</p><p>Używane</p></a>
<a href="/d/oferta/seiko-srpe55k1-CID87-ID4.html">
 <p>Seiko SRPE55K1</p><p>800 zł</p><p>Używane</p></a>
"""

EBAY_HTML = """
<a href="https://www.ebay.com/itm/111?hash=x">Seiko SRPE53K1 used $200.00</a>
<a href="https://www.ebay.com/itm/222">Seiko SRPE53K1 for parts $50.00</a>
<a href="https://www.ebay.com/itm/333">Seiko SRPE55K1 used $180.00</a>
"""

CHRONO_HTML = """
<a href="/seiko/5--id123.htm">Seiko 5 SRPE53K1 220 €</a>
<a href="https://www.chrono24.com/seiko/5--id124.htm">Seiko SRPE53K1 damaged 90 €</a>
"""


def offer(url, pln, source="OLX"):
    return {"source": source, "amount": pln, "currency": "PLN",
            "url": url, "title": "Seiko SRPE53K1", "pln": pln}


class ParseTest(unittest.TestCase):
    def test_olx_only_used_exact_ref_no_parts(self):
        offers = parse_olx(OLX_HTML, "SRPE53K1", RATES)
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["pln"], 900)
        self.assertEqual(offers[0]["source"], "OLX")
        self.assertTrue(offers[0]["url"].startswith("https://www.olx.pl/d/oferta/"))

    def test_ebay_exact_ref_no_parts_currency(self):
        offers = parse_ebay(EBAY_HTML, "SRPE53K1", RATES)
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["currency"], "USD")
        self.assertEqual(offers[0]["pln"], 840)

    def test_chrono24_exact_ref_no_damaged(self):
        offers = parse_chrono24(CHRONO_HTML, "SRPE53K1", RATES)
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["pln"], 968)

    def test_currency_without_rate_rejected(self):
        html = '<a href="https://www.ebay.com/itm/9">Seiko SRPE53K1 CHF 200</a>'
        self.assertEqual(parse_ebay(html, "SRPE53K1", RATES), [])


class BuildEntryTest(unittest.TestCase):
    def test_median_only_at_five_offers(self):
        offers = [offer(f"https://x.pl/{i}", p)
                  for i, p in enumerate([800, 900, 1000, 1100, 1200])]
        entry = build_entry(TARGET, offers, "2027-01-01")
        self.assertEqual(entry["status"], "median")
        self.assertEqual(entry["medianPln"], 1000)
        self.assertEqual(entry["q1Pln"], 900)
        self.assertEqual(entry["q3Pln"], 1100)
        self.assertEqual(entry["offerCount"], 5)
        self.assertEqual(entry["checkedAt"], "2027-01-01")
        self.assertEqual(entry["sources"], ["OLX"])

    def test_too_few_and_none(self):
        entry = build_entry(TARGET, [offer("https://x.pl/1", 900)], "2027-01-01")
        self.assertEqual(entry["status"], "too_few")
        self.assertNotIn("medianPln", entry)
        entry = build_entry(TARGET, [], "2027-01-01")
        self.assertEqual(entry["status"], "none")
        self.assertEqual(entry["offerCount"], 0)

    def test_dedup_by_url_and_known_urls(self):
        offers = [offer("https://x.pl/1?a=1", 900), offer("https://x.pl/1", 850),
                  offer("https://x.pl/2", 950)]
        entry = build_entry(TARGET, offers, "2027-01-01",
                            known_urls={canonical_url("https://x.pl/2")})
        self.assertEqual(entry["offerCount"], 1)
        self.assertEqual(entry["offers"][0]["pln"], 850)


class TargetsTest(unittest.TestCase):
    def test_checked_models_not_in_queue(self):
        checked, _ = load_known(ROOT)
        targets = load_targets(ROOT)
        self.assertTrue(targets)
        self.assertFalse(any(t["watchId"] in checked for t in targets))
        self.assertTrue(all(t["ref"] for t in targets))

    def test_pick_batch_size_and_rotation(self):
        targets = [{"watchId": str(i)} for i in range(25)]
        batch, chunk = pick_batch(targets, 30, today=date(2027, 1, 1))
        self.assertEqual(len(batch), 10)
        batch2, _ = pick_batch(targets, 30, chunk=chunk + 1)
        self.assertNotEqual(batch[0], batch2[0])


class ReportTest(unittest.TestCase):
    def test_report_and_markdown(self):
        entry = build_entry(TARGET, [offer(f"https://x.pl/{i}", 900 + i * 100)
                                     for i in range(5)], "2027-01-01")
        candidate = {**TARGET, "checkedAt": "2027-01-01", "entry": entry,
                     "sourcesChecked": ["OLX"], "sourcesFailed": ["eBay"]}
        report = build_report([TARGET], [candidate],
                              [{**TARGET, "status": "median"}], [],
                              3, "2027-01-01", "2026-12-31")
        self.assertEqual(report["summary"]["withMedian"], 1)
        md = render_markdown(report)
        self.assertIn("mediana 1100 zl", md)
        self.assertIn("Decyzja nalezy do Sebastiana", md)


if __name__ == "__main__":
    unittest.main()
