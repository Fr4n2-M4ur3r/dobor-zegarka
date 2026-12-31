import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from find_promotions import (
    chunk_targets,
    evaluate_promotions,
    parse_offer_page,
    pick_chunk,
    render_markdown,
    build_report,
)

RATES = {"PLN": 1.0, "EUR": 4.4}

JSON_LD_HTML = """
<html><head>
<script type="application/ld+json">
{"@type":"Product","name":"Casio GA-B2100-1AER","sku":"GA-B2100-1AER",
 "offers":{"price":"489.00","priceCurrency":"PLN",
 "availability":"https://schema.org/InStock"}}
</script></head>
<body><p>Casio GA-B2100-1AER dostepny od reki.</p></body></html>
"""

TEXT_HTML = "<html><body><p>Seiko SRPE53K1</p><p>Cena: 1 190,00 zl</p></body></html>"


def offer(watch_id, url, price, shop="Sklep.pl"):
    return {
        "watchId": watch_id, "brand": "Casio", "model": "GA-B2100",
        "ref": "GA-B2100-1AER", "shop": shop, "url": url,
        "pricePln": price, "checkedAt": "2026-12-31",
        "priceSource": "dane strukturalne strony",
    }


class ParseOfferPageTest(unittest.TestCase):
    def test_json_ld_price_pln(self):
        parsed = parse_offer_page(JSON_LD_HTML, RATES)
        self.assertEqual(parsed["pricePln"], 489.0)
        self.assertTrue(parsed["available"])
        self.assertEqual(parsed["sku"], "GA-B2100-1AER")

    def test_polish_text_price(self):
        parsed = parse_offer_page(TEXT_HTML, RATES)
        self.assertEqual(parsed["pricePln"], 1190.0)
        self.assertEqual(parsed["priceSource"], "tekst strony")

    def test_out_of_stock(self):
        html = JSON_LD_HTML.replace("InStock", "OutOfStock")
        self.assertFalse(parse_offer_page(html, RATES)["available"])


class EvaluatePromotionsTest(unittest.TestCase):
    def test_msrp_rule_15pct_and_100zl(self):
        fresh = [offer("casio-ga-b2100", "https://sklep.pl/a", 489)]
        candidates = evaluate_promotions(fresh, {"casio-ga-b2100": 699}, {})
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["basis"], "msrp")
        self.assertEqual(candidates[0]["discountPct"], 30)
        self.assertFalse(candidates[0]["alreadyKnown"])

    def test_msrp_rule_rejects_small_discount(self):
        # 10% ponizej MSRP albo mniej niz 100 zl roznicy: nie promocja.
        fresh = [offer("x", "https://sklep.pl/a", 630)]
        self.assertEqual(evaluate_promotions(fresh, {"x": 699}, {}), [])
        fresh = [offer("x", "https://sklep.pl/a", 80)]
        self.assertEqual(evaluate_promotions(fresh, {"x": 100}, {}), [])

    def test_median_rule_needs_three_others(self):
        fresh = [
            offer("x", "https://sklep.pl/a", 700),
            offer("x", "https://sklep.pl/b", 1000),
            offer("x", "https://sklep.pl/c", 1000),
            offer("x", "https://sklep.pl/d", 1000),
        ]
        candidates = evaluate_promotions(fresh, {}, {})
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["basis"], "median")
        self.assertEqual(evaluate_promotions(fresh[:3], {}, {}), [])

    def test_already_known_in_base_is_flagged(self):
        fresh = [offer("casio-ga-b2100", "https://sklep.pl/a", 489)]
        known = {("casio-ga-b2100", "https://sklep.pl/a"): 489}
        candidates = evaluate_promotions(fresh, {"casio-ga-b2100": 699}, known)
        self.assertTrue(candidates[0]["alreadyKnown"])
        report = build_report(1, fresh, candidates, [], [])
        self.assertEqual(report["summary"]["promotionCandidates"], 0)
        self.assertEqual(report["summary"]["alreadyKnown"], 1)

    def test_price_drop_below_known_is_new_candidate(self):
        fresh = [offer("casio-ga-b2100", "https://sklep.pl/a", 450)]
        known = {("casio-ga-b2100", "https://sklep.pl/a"): 489}
        candidates = evaluate_promotions(fresh, {"casio-ga-b2100": 699}, known)
        self.assertFalse(candidates[0]["alreadyKnown"])


class RotationTest(unittest.TestCase):
    def targets(self):
        return [
            {"watchId": f"w{i}", "offers": [{"url": f"https://s.pl/{i}-{j}"} for j in range(2)]}
            for i in range(10)
        ]

    def test_chunks_respect_max_requests(self):
        chunks = chunk_targets(self.targets(), 6)
        self.assertEqual(len(chunks), 4)
        for chunk in chunks:
            self.assertLessEqual(sum(len(t["offers"]) for t in chunk), 6)

    def test_pick_chunk_rotates_by_date(self):
        first = pick_chunk(self.targets(), 6, today=date(2027, 1, 4))
        later = pick_chunk(self.targets(), 6, today=date(2027, 1, 7))
        self.assertNotEqual(
            [t["watchId"] for t in first], [t["watchId"] for t in later]
        )


class ReportTest(unittest.TestCase):
    def test_markdown_lists_candidate(self):
        fresh = [offer("casio-ga-b2100", "https://sklep.pl/a", 489)]
        candidates = evaluate_promotions(fresh, {"casio-ga-b2100": 699}, {})
        report = build_report(1, fresh, candidates, [], [], "2026-12-31")
        md = render_markdown(report)
        self.assertIn("promocja -30% wzgledem MSRP", md)
        self.assertIn("Nic nie zostalo wdrozene", md)


if __name__ == "__main__":
    unittest.main()
