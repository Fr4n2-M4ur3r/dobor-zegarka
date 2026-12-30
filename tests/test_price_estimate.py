import json
import unittest
from pathlib import Path

from scripts.build_watch_catalog import apply_price_snapshots, build_export


SAMPLE_BRANDS = {
    "count": 4,
    "brands": [
        {"id": "casio", "name": "Casio", "aliases": []},
        {"id": "seiko", "name": "Seiko", "aliases": []},
        {"id": "omega", "name": "Omega", "aliases": []},
        {"id": "longines", "name": "Longines", "aliases": []},
    ],
}


def _sample_watches() -> list[dict]:
    return [
        {
            "id": "seiko-srpd55k1",
            "brand": "Seiko",
            "model": "5 Sports",
            "ref": "SRPD55K1",
        },
        {
            "id": "casio-f91w-1",
            "brand": "Casio",
            "model": "F-91W",
            "ref": "F-91W-1YER",
        },
        {
            "id": "omega-smp-300",
            "brand": "Omega",
            "model": "Seamaster Diver 300M",
            "ref": "210.30.42.20.01.001",
        },
        {
            "id": "longines-la-grande",
            "brand": "Longines",
            "model": "La Grande Classique",
            "ref": "L4.209.4.11.6",
        },
    ]


class PriceEstimateTests(unittest.TestCase):
    def test_retail_and_dealer_range_beats_msrp_and_secondary(self) -> None:
        watches = _sample_watches()
        prices_doc = {
            "schemaVersion": 1,
            "prices": [
                {
                    "watchId": "seiko-srpd55k1",
                    "brand": "Seiko",
                    "ref": "SRPD55K1",
                    "amount": 1590,
                    "currency": "PLN",
                    "priceType": "msrp",
                    "source": "manufacturer",
                    "url": "https://seiko.example.org/srpd55k1",
                    "checkedAt": "2026-12-20",
                },
                {
                    "watchId": "seiko-srpd55k1",
                    "brand": "Seiko",
                    "ref": "SRPD55K1",
                    "amount": 1290,
                    "currency": "PLN",
                    "priceType": "retail",
                    "source": "shop-a",
                    "url": "https://shop-a.example.org/srpd55k1",
                    "checkedAt": "2026-12-22",
                },
                {
                    "watchId": "seiko-srpd55k1",
                    "brand": "Seiko",
                    "ref": "SRPD55K1",
                    "amount": 1420,
                    "currency": "PLN",
                    "priceType": "dealer",
                    "source": "dealer-b",
                    "url": "https://dealer-b.example.org/srpd55k1",
                    "checkedAt": "2026-12-24",
                },
                {
                    "watchId": "seiko-srpd55k1",
                    "brand": "Seiko",
                    "ref": "SRPD55K1",
                    "amount": 900,
                    "currency": "PLN",
                    "priceType": "secondary",
                    "source": "chrono-test",
                    "url": "https://secondary.example.org/srpd55k1",
                    "checkedAt": "2026-12-24",
                },
            ],
        }

        updated, report = apply_price_snapshots(watches, prices_doc)
        seiko = next(w for w in updated if w["id"] == "seiko-srpd55k1")

        self.assertEqual(len(updated), len(watches))
        self.assertEqual([w["id"] for w in updated], [w["id"] for w in watches])
        self.assertEqual(report["acceptedObservationCount"], 4)
        self.assertEqual(
            seiko["priceEstimate"],
            {
                "basis": "retail_range",
                "currency": "PLN",
                "min": 1290,
                "max": 1420,
                "offerCount": 2,
                "checkedAt": "2026-12-24",
                "sources": [
                    {
                        "source": "shop-a",
                        "priceType": "retail",
                        "amount": 1290,
                        "originalAmount": 1290,
                        "originalCurrency": "PLN",
                        "ratePln": None,
                        "rateDate": None,
                        "url": "https://shop-a.example.org/srpd55k1",
                        "checkedAt": "2026-12-22",
                        "condition": "nowy",
                        "note": "",
                    },
                    {
                        "source": "dealer-b",
                        "priceType": "dealer",
                        "amount": 1420,
                        "originalAmount": 1420,
                        "originalCurrency": "PLN",
                        "ratePln": None,
                        "rateDate": None,
                        "url": "https://dealer-b.example.org/srpd55k1",
                        "checkedAt": "2026-12-24",
                        "condition": "nowy",
                        "note": "",
                    },
                ],
            },
        )
        self.assertEqual(seiko["pricePln"], 1290)
        self.assertEqual(seiko["priceRange"], {"min": 1290, "max": 1420})
        self.assertEqual(seiko["priceType"], "retail")

    def test_msrp_selected_without_retail_or_dealer(self) -> None:
        watches = _sample_watches()
        prices_doc = {
            "schemaVersion": 1,
            "prices": [
                {
                    "watchId": "casio-f91w-1",
                    "brand": "Casio",
                    "ref": "F-91W-1YER",
                    "amount": 100,
                    "currency": "PLN",
                    "priceType": "msrp",
                    "source": "manufacturer",
                    "url": "https://casio.example.org/f91w",
                    "checkedAt": "2026-12-23",
                },
                {
                    "watchId": "casio-f91w-1",
                    "brand": "Casio",
                    "ref": "F-91W-1YER",
                    "amount": 75,
                    "currency": "PLN",
                    "priceType": "secondary",
                    "source": "olx-archive",
                    "url": "https://secondary.example.org/f91w",
                    "checkedAt": "2026-12-23",
                },
            ],
        }

        updated, _ = apply_price_snapshots(watches, prices_doc)
        casio = next(w for w in updated if w["id"] == "casio-f91w-1")

        self.assertEqual(casio["priceEstimate"]["basis"], "msrp")
        self.assertEqual(casio["priceEstimate"]["min"], 100)
        self.assertEqual(casio["priceEstimate"]["max"], 100)
        self.assertEqual(casio["priceEstimate"]["offerCount"], 1)
        self.assertEqual(casio["pricePln"], 100)
        self.assertEqual(casio["priceRange"], {"min": 100, "max": 100})
        self.assertEqual(casio["priceType"], "msrp")

    def test_secondary_only_when_no_new_or_msrp(self) -> None:
        watches = _sample_watches()
        prices_doc = {
            "schemaVersion": 1,
            "prices": [
                {
                    "watchId": "omega-smp-300",
                    "brand": "Omega",
                    "ref": "210.30.42.20.01.001",
                    "amount": 18500,
                    "currency": "PLN",
                    "priceType": "secondary",
                    "source": "market-1",
                    "url": "https://market.example.org/1",
                    "checkedAt": "2026-12-21",
                },
                {
                    "watchId": "omega-smp-300",
                    "brand": "Omega",
                    "ref": "210.30.42.20.01.001",
                    "amount": 21000,
                    "currency": "PLN",
                    "priceType": "secondary",
                    "source": "market-2",
                    "url": "https://market.example.org/2",
                    "checkedAt": "2026-12-23",
                },
            ],
        }

        updated, _ = apply_price_snapshots(watches, prices_doc)
        omega = next(w for w in updated if w["id"] == "omega-smp-300")

        self.assertEqual(omega["priceEstimate"]["basis"], "secondary")
        self.assertEqual(omega["priceEstimate"]["min"], 18500)
        self.assertEqual(omega["priceEstimate"]["max"], 21000)
        self.assertEqual(omega["priceEstimate"]["offerCount"], 2)
        self.assertEqual(omega["pricePln"], 18500)
        self.assertEqual(omega["priceRange"], {"min": 18500, "max": 21000})
        self.assertEqual(omega["priceType"], "secondary")

    def test_rejects_example_com_url(self) -> None:
        watches = _sample_watches()
        prices_doc = {
            "schemaVersion": 1,
            "prices": [
                {
                    "watchId": "casio-f91w-1",
                    "brand": "Casio",
                    "ref": "F-91W-1YER",
                    "amount": 100,
                    "currency": "PLN",
                    "priceType": "msrp",
                    "source": "manufacturer",
                    "url": "https://example.com/casio-f-91w-1yer",
                    "checkedAt": "2026-12-23",
                },
            ],
        }

        updated, report = apply_price_snapshots(watches, prices_doc)
        casio = next(w for w in updated if w["id"] == "casio-f91w-1")

        self.assertNotIn("priceEstimate", casio)
        self.assertTrue(
            any(
                item.get("reason") == "example_url_rejected"
                for item in report["rejectedObservations"]
            )
        )

    def test_rejects_mismatched_or_empty_ref(self) -> None:
        watches = _sample_watches()
        prices_doc = {
            "schemaVersion": 1,
            "prices": [
                {
                    "watchId": "seiko-srpd55k1",
                    "brand": "Seiko",
                    "ref": "WRONG-REF",
                    "amount": 1350,
                    "currency": "PLN",
                    "priceType": "retail",
                    "source": "shop",
                    "url": "https://shop.example.org/wrong",
                    "checkedAt": "2026-12-23",
                },
                {
                    "watchId": "casio-f91w-1",
                    "brand": "Casio",
                    "ref": "",
                    "amount": 100,
                    "currency": "PLN",
                    "priceType": "msrp",
                    "source": "manufacturer",
                    "url": "https://casio.example.org/empty",
                    "checkedAt": "2026-12-23",
                },
            ],
        }

        updated, report = apply_price_snapshots(watches, prices_doc)
        reasons = {item.get("reason") for item in report["rejectedObservations"]}

        self.assertIn("ref_mismatch", reasons)
        self.assertIn("missing_ref", reasons)
        self.assertTrue(all("priceEstimate" not in w for w in updated))

    def test_converts_eur_with_nbp_rate_and_exports_field(self) -> None:
        watches = _sample_watches()
        prices_doc = {
            "schemaVersion": 1,
            "prices": [
                {
                    "watchId": "longines-la-grande",
                    "brand": "Longines",
                    "ref": "L4.209.4.11.6",
                    "amount": 1450,
                    "currency": "EUR",
                    "priceType": "msrp",
                    "source": "manufacturer",
                    "url": "https://longines.example.org/l4",
                    "checkedAt": "2026-12-23",
                },
            ],
        }

        updated, report = apply_price_snapshots(watches, prices_doc)
        longines = next(w for w in updated if w["id"] == "longines-la-grande")

        self.assertIn("priceEstimate", longines)
        rates = json.loads((Path(__file__).resolve().parent.parent / "data/rates.json").read_text(encoding="utf-8"))
        self.assertEqual(longines["priceEstimate"]["min"], round(1450 * rates["rates"]["EUR"]))
        source = longines["priceEstimate"]["sources"][0]
        self.assertEqual(source["originalAmount"], 1450)
        self.assertEqual(source["originalCurrency"], "EUR")
        self.assertEqual(source["ratePln"], rates["rates"]["EUR"])
        self.assertEqual(source["rateDate"], rates["effectiveDate"])
        self.assertEqual(report["skippedNonPln"], [])

        export = build_export(updated, SAMPLE_BRANDS, chunk_size=500)
        self.assertEqual(export["report"]["watchCount"], len(watches))
        self.assertIn("priceEstimate", export["index"]["items"][0])

    def test_converts_aud_and_cad_with_nbp_rates(self) -> None:
        # AUD/CAD dopisane do update_rates.py 2026-12-29; migawki w tych
        # walutach nie moga wpadac w missing_currency_rate.
        rates = json.loads((Path(__file__).resolve().parent.parent / "data/rates.json").read_text(encoding="utf-8"))
        for currency in ("AUD", "CAD"):
            with self.subTest(currency=currency):
                self.assertIn(currency, rates["rates"])
                watches = _sample_watches()
                prices_doc = {
                    "schemaVersion": 1,
                    "prices": [
                        {
                            "watchId": "longines-la-grande",
                            "brand": "Longines",
                            "ref": "L4.209.4.11.6",
                            "amount": 1000,
                            "currency": currency,
                            "priceType": "msrp",
                            "source": "manufacturer",
                            "url": "https://longines.example.org/l4",
                            "checkedAt": "2026-12-30",
                        },
                    ],
                }
                updated, report = apply_price_snapshots(watches, prices_doc)
                longines = next(w for w in updated if w["id"] == "longines-la-grande")
                self.assertEqual(
                    longines["priceEstimate"]["min"],
                    round(1000 * rates["rates"][currency]),
                )
                source = longines["priceEstimate"]["sources"][0]
                self.assertEqual(source["originalCurrency"], currency)
                self.assertEqual(source["ratePln"], rates["rates"][currency])
                self.assertEqual(source["rateDate"], rates["effectiveDate"])
                reasons = {item.get("reason") for item in report["rejectedObservations"]}
                self.assertNotIn("missing_currency_rate", reasons)


if __name__ == "__main__":
    unittest.main()