import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from scrape_premieres import (
    NEWS_TARGETS,
    NEXT_TARGETS,
    PILOT_TARGETS,
    build_report,
    fetch_with_retries,
    load_catalog_keys,
    mark_duplicates,
    parse_news_article,
    parse_news_listing,
    parse_product_page,
    render_markdown,
)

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
    def test_extended_brand_batch_is_five_targets(self):
        self.assertEqual(len(PILOT_TARGETS), 5)
        self.assertEqual(len(NEXT_TARGETS), 5)
        self.assertEqual(len({t["brand"] for t in NEXT_TARGETS}), 5)

    def test_news_pilot_seiko_citizen(self):
        self.assertEqual([t["brand"] for t in NEWS_TARGETS], ["Seiko", "Citizen"])
        listing = """
        <a href="https://www.citizenwatch-global.com/news/2026/20261119/index.html">a</a>
        <a href="https://www.citizenwatch-global.com/news/2026/20261210/index.html">b</a>
        <a href="/news/2026/index.html">rok</a>
        """
        items = parse_news_listing(listing, "https://www.citizenwatch-global.com/news/")
        self.assertEqual([i["date"] for i in items], ["2026-12-10", "2026-11-19"])
        article = parse_news_article(
            '<meta property="og:title" content="CITIZEN ATTESA New Model | CITIZEN">'
            "<p>Case diameter: 41 mm</p>",
            "Citizen", items[0]["url"], items[0]["date"])
        self.assertEqual(article["model"], "CITIZEN ATTESA New Model")
        self.assertEqual(article["premiereDate"], "2026-12-10")
        self.assertEqual(article["kind"], "news")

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

    def test_meta_price_european_thousands_format(self):
        html = '<meta property="og:price:amount" content="1.550.00">'
        c = parse_product_page(html, "X", "https://example.com")
        self.assertEqual(c["price"], 1550.0)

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

    def test_report_summary_and_markdown(self):
        candidates = [
            {"brand": "Farer", "model": "Nowy", "price": 1550.0, "currency": "EUR",
             "vatStatus": "included", "sourceUrl": "https://example.com/a",
             "inCatalog": False, "fieldsFound": ["model", "price"]},
            {"brand": "Brew", "model": "Stary", "sourceUrl": "https://example.com/b",
             "inCatalog": True, "fieldsFound": ["model"]},
        ]
        errors = [{"brand": "Baltic", "url": "https://example.com/c", "error": "timeout"}]
        report = build_report([{"brand": "Farer"}, {"brand": "Brew"}, {"brand": "Baltic"}],
                              candidates, errors, checked_at="2026-12-31")
        self.assertEqual(report["summary"]["newCandidates"], 1)
        self.assertEqual(report["summary"]["alreadyInCatalog"], 1)
        self.assertEqual(report["summary"]["errors"], 1)
        md = render_markdown(report)
        self.assertIn("NOWY kandydat", md)
        self.assertIn("z VAT", md)
        self.assertIn("Bledy pobrania", md)
        self.assertIn("Nic nie zostalo wdrozene", md)

    def test_catalog_keys_include_accepted_imports(self):
        import json as _json
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "watches.json").write_text(
                _json.dumps([{"brand": "Farer", "model": "A", "ref": "F1"}]), encoding="utf-8")
            accepted = root / "data" / "generated-watch-catalog"
            accepted.mkdir(parents=True)
            (accepted / "accepted-imports.json").write_text(
                _json.dumps({"schemaVersion": 1, "records": [
                    {"brand": "Baltic", "model": "B", "ref": "B2"}]}), encoding="utf-8")
            keys = load_catalog_keys(root)
        self.assertIn(("farer", "f1"), keys)
        self.assertIn(("baltic", "b2"), keys)

    def test_fetch_retries_only_transient(self):
        import scrape_premieres as sp
        from urllib.error import HTTPError
        calls = {"n": 0}
        original = sp.fetch
        def flaky(url, timeout=30, max_bytes=2_000_000):
            calls["n"] += 1
            if calls["n"] == 1:
                raise HTTPError(url, 503, "busy", None, None)
            return "<html>ok</html>"
        sp.fetch = flaky
        try:
            html = fetch_with_retries("https://example.com", retries=1, delay=0, sleep=lambda _: None)
        finally:
            sp.fetch = original
        self.assertEqual(html, "<html>ok</html>")
        self.assertEqual(calls["n"], 2)


if __name__ == "__main__":
    unittest.main()
