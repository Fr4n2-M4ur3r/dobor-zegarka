import json
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from find_lowest_new import (
    build_candidates,
    build_report,
    load_shops,
    load_targets,
    parse_offer_page,
    parse_shop_search_links,
    pick_batch,
    render_markdown,
    shop_pair,
)

RATES = {"PLN": 1.0, "EUR": 4.4}
ROOT = Path(__file__).resolve().parent.parent

JSON_LD_HTML = """
<html><head>
<script type="application/ld+json">
{"@type":"Product","name":"Seiko SRPE53K1","sku":"SRPE53K1",
 "offers":{"@type":"Offer","price":"1400.00","priceCurrency":"PLN",
 "availability":"https://schema.org/InStock"}}
</script></head><body><p>Seiko SRPE53K1</p></body></html>
"""

OUT_OF_STOCK_HTML = JSON_LD_HTML.replace("InStock", "OutOfStock")
WRONG_SKU_HTML = JSON_LD_HTML.replace("SRPE53K1", "SRPE55K1")
NO_JSON_LD_HTML = "<html><body><p>Seiko SRPE53K1, cena 1 400 zl</p></body></html>"

SEARCH_HTML = """
<a href="https://westwatches.pl/pl/szukaj?s=SRPE53K1">szukaj</a>
<a href="https://westwatches.pl/55320-home_default/seiko-srpe53k1.jpg">img</a>
<a href="https://westwatches.pl/pl/seiko-automatic-srpe53k1">Seiko SRPE53K1</a>
<a href="https://www.ebay.com/itm/123-srpe53k1">ebay</a>
"""

SHOP = {"domain": "westwatches.pl", "shop": "Westwatches.pl",
        "url": "https://westwatches.pl/pl/jolisearch?controller=search&s={ref}"}


def offer(watch_id, url, price, shop="Zegarek.net"):
    return {
        "watchId": watch_id, "brand": "Seiko", "model": "5 Sports",
        "ref": "SRPE53K1", "shop": shop, "url": url,
        "pricePln": price, "currency": "PLN", "sku": "SRPE53K1",
        "title": "Seiko SRPE53K1", "availability": "InStock",
        "priceSource": "JSON-LD Offer.price", "checkedAt": "2027-01-01",
    }


class ParseOfferPageTest(unittest.TestCase):
    def test_json_ld_offer_price_with_matching_sku(self):
        parsed = parse_offer_page(JSON_LD_HTML, "SRPE53K1", RATES)
        self.assertEqual(parsed["pricePln"], 1400.0)
        self.assertEqual(parsed["availability"], "InStock")

    def test_out_of_stock_rejected(self):
        parsed = parse_offer_page(OUT_OF_STOCK_HTML, "SRPE53K1", RATES)
        self.assertIn("niedostepna", parsed["reason"])

    def test_wrong_sku_rejected(self):
        parsed = parse_offer_page(WRONG_SKU_HTML, "SRPE53K1", RATES)
        self.assertIn("niezgodne", parsed["reason"])

    def test_no_json_ld_rejected_even_with_text_price(self):
        parsed = parse_offer_page(NO_JSON_LD_HTML, "SRPE53K1", RATES)
        self.assertIn("JSON-LD", parsed["reason"])


class SearchLinksTest(unittest.TestCase):
    def test_only_product_link_of_the_shop_with_ref(self):
        links = parse_shop_search_links(SEARCH_HTML, SHOP, "SRPE53K1")
        self.assertEqual(
            links,
            [{"shop": "Westwatches.pl",
              "url": "https://westwatches.pl/pl/seiko-automatic-srpe53k1"}],
        )

    def test_shop_pair_rotates(self):
        self.assertNotEqual(shop_pair(0), shop_pair(1))
        self.assertEqual(shop_pair(0), shop_pair(3))
        self.assertEqual(len(shop_pair(0)), 2)


class TargetsTest(unittest.TestCase):
    def test_targets_exclude_checked_vintage_and_used_only(self):
        targets = load_targets(ROOT)
        ids = {t["watchId"] for t in targets}
        # Pilot najnizszej ceny jest juz sprawdzony.
        self.assertNotIn("casio-f91w", ids)
        self.assertNotIn("seiko-srpe53", ids)
        # Zaden model z wpisem lowest-new nie wraca do kolejki,
        # niezaleznie od tego, ktore modele juz sprawdzono.
        checked = {
            e["watchId"]
            for e in json.loads(
                (ROOT / "data" / "lowest-new.json").read_text(encoding="utf-8")
            )["entries"]
        }
        self.assertTrue(ids.isdisjoint(checked))
        self.assertTrue(all(t["ref"] for t in targets))
        # Kuratorowane na poczatku kolejki.
        self.assertTrue(targets[0]["curated"])

    def test_shops_from_pilot(self):
        shops = load_shops(ROOT)
        domains = {s["domain"] for s in shops}
        self.assertIn("zegarek.net", domains)
        self.assertIn("westwatches.pl", domains)
        self.assertGreaterEqual(len(shops), 20)

    def test_pick_batch_respects_request_budget_and_rotates(self):
        targets = [{"watchId": f"w{i}"} for i in range(25)]
        batch, chunk = pick_batch(targets, 30, chunk=0)
        self.assertEqual(len(batch), 10)  # 30 zapytan / 3 na model
        self.assertEqual(chunk, 0)
        batch2, _ = pick_batch(targets, 30, today=date(2027, 1, 4))
        self.assertNotEqual(batch, batch2)


class CandidatesTest(unittest.TestCase):
    def test_candidate_entry_format_and_lowest(self):
        offers = [
            offer("seiko-srpe53", "https://www.zegarek.net/x-srpe53k1", 1400),
            offer("seiko-srpe53", "https://westwatches.pl/x-srpe53k1", 1350,
                  shop="Westwatches.pl"),
        ]
        candidates = build_candidates(offers, {}, "2027-01-01")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["lowest"]["pricePln"], 1350)
        entry = candidates[0]["entry"]
        self.assertEqual(entry["watchId"], "seiko-srpe53")
        self.assertEqual(len(entry["offers"]), 2)
        self.assertEqual(entry["offers"][0]["pricePln"], 1350)

    def test_known_offer_same_price_not_new_candidate(self):
        offers = [offer("seiko-srpe53", "https://www.zegarek.net/x-srpe53k1", 1400)]
        known = {("seiko-srpe53", "https://www.zegarek.net/x-srpe53k1"): 1400}
        self.assertEqual(build_candidates(offers, known, "2027-01-01"), [])
        # Spadek ceny ponizej znanej jest nowym kandydatem.
        offers[0]["pricePln"] = 1200
        self.assertEqual(len(build_candidates(offers, known, "2027-01-01")), 1)

    def test_report_and_markdown(self):
        batch = [{"watchId": "a", "brand": "Seiko", "model": "5", "ref": "SRPE53K1"}]
        checked = [{**batch[0], "status": "found"}]
        report = build_report(batch, [], checked, [], [], 3, "2027-01-01")
        self.assertEqual(report["summary"]["modelsChecked"], 1)
        self.assertIn("Kandydaci najnizszej ceny", render_markdown(report))


if __name__ == "__main__":
    unittest.main()
