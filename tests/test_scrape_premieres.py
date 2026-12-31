import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from scrape_premieres import mark_duplicates, parse_product_page

SHOPIFY_HTML = """
<html><head>
<script type="application/ld+json">
{"@type":"Product","name":"Aqua Compressor Endeavour IV","sku":"FAR-EN4",
 "offers":{"price":"1550.00","priceCurrency":"EUR",
 "availability":"https://schema.org/InStock"}}
</script></head>
<body><p>Case diameter: 41.5 mm. Thickness: 12.5 mm.
Lug to lug: 45 mm. Water resistance: 300 m. Price incl. VAT.</p></body></html>
"""

META_HTML = """
<html><head>
<meta property="og:title" content="Venturer GMT Meteorite">
<meta property="og:price:amount" content="1250">
<meta property="og:price:currency" content="USD">
</head><body><p>38.5mm case, price excluding VAT and duties.</p></body></html>
"""


class ScrapePremieresTest(unittest.TestCase):
    def test_json_ld_product_and_specs(self):
        c = parse_product_page(SHOPIFY_HTML, "Farer", "https://eur.farer.com/products/endeavour-iv")
        self.assertEqual(c["model"], "Aqua Compressor Endeavour IV")
        self.assertEqual(c["ref"], "FAR-EN4")
        self.assertEqual(c["price"], 1550.0)
        self.assertEqual(c["currency"], "EUR")
        self.assertEqual(c["diameterMm"], 41.5)
        self.assertEqual(c["waterResistanceM"], 300)
        self.assertEqual(c["vatStatus"], "included")

    def test_meta_price_and_vat_excluded(self):
        c = parse_product_page(META_HTML, "Traska", "https://www.traskawatch.com/products/x")
        self.assertEqual(c["price"], 1250.0)
        self.assertEqual(c["currency"], "USD")
        self.assertEqual(c["vatStatus"], "excluded")

    def test_no_vat_guess(self):
        c = parse_product_page("<p>Watch 1 550 EUR</p>", "X", "https://example.com")
        self.assertEqual(c["price"], 1550.0)
        self.assertNotIn("vatStatus", c)

    def test_dedupe_against_catalog(self):
        candidates = [
            {"brand": "Farer", "model": "Aqua Compressor Endeavour IV"},
            {"brand": "Farer", "model": "Nowy Model"},
        ]
        keys = {("farer", "aquacompressorendeavouriv")}
        mark_duplicates(candidates, keys)
        self.assertTrue(candidates[0]["inCatalog"])
        self.assertFalse(candidates[1]["inCatalog"])


if __name__ == "__main__":
    unittest.main()
