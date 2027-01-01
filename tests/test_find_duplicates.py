import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from find_duplicates import (
    build_report,
    find_duplicate_groups,
    load_catalog,
    normalize,
    render_markdown,
)

ROOT = Path(__file__).resolve().parent.parent


def watch(wid, brand="Seiko", model="Test", ref="SRPE53K1", **extra):
    base = {"id": wid, "brand": brand, "model": model, "ref": ref,
            "color": "niebieski", "category": "sportowy",
            "movement": "automatyczny", "diameterMm": 40.0,
            "thicknessMm": 13.0, "waterResistanceM": 100,
            "strap": "bransoleta", "pricePln": 1500}
    base.update(extra)
    return base


class NormalizeTest(unittest.TestCase):
    def test_punctuation_and_case(self):
        self.assertEqual(normalize("103.079"), normalize("103079"))
        self.assertEqual(normalize("GA-2100-1A1"), "ga21001a1")

    def test_diacritics(self):
        self.assertEqual(normalize("NOMOS Glashütte"),
                         normalize("Nomos Glashutte"))

    def test_empty(self):
        self.assertEqual(normalize(None), "")
        self.assertEqual(normalize(""), "")


class GroupsTest(unittest.TestCase):
    def test_same_brand_and_ref_is_candidate(self):
        items = [watch("a"), watch("b", color="czarny"), watch("c", ref="X1")]
        candidates, known, skipped = find_duplicate_groups(items)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["recordCount"], 2)
        self.assertEqual(candidates[0]["differingFields"], ["color"])
        self.assertEqual(known, [])
        self.assertEqual(skipped, 0)

    def test_ref_punctuation_variant_grouped(self):
        items = [watch("a", brand="Sinn", ref="103.079"),
                 watch("b", brand="Sinn", ref="103079")]
        candidates, _, _ = find_duplicate_groups(items)
        self.assertEqual(len(candidates), 1)

    def test_same_ref_different_brand_not_grouped(self):
        items = [watch("a", brand="Ultramarine", ref="1111"),
                 watch("b", brand="NOMOS Glashütte", ref="1111")]
        candidates, known, _ = find_duplicate_groups(items)
        self.assertEqual(candidates, [])
        self.assertEqual(known, [])

    def test_placeholder_and_missing_ref_skipped(self):
        items = [watch("a", ref="N/A"), watch("b", ref="N/A"),
                 watch("c", ref=None), watch("d", ref="")]
        candidates, _, skipped = find_duplicate_groups(items)
        self.assertEqual(candidates, [])
        self.assertEqual(skipped, 4)

    def test_same_id_twice_not_candidate(self):
        items = [watch("a"), watch("a")]
        candidates, _, _ = find_duplicate_groups(items)
        self.assertEqual(candidates, [])

    def test_known_traska_group_separated(self):
        items = [
            watch("traska-venturer-gmt", brand="Traska",
                  model="Venturer GMT", ref="4217", color="bialy"),
            watch("traska-venturer-gmt-meteorite-original", brand="Traska",
                  model="Venturer GMT Meteorite Original - 2026 edition",
                  ref="4217", color="srebrny"),
        ]
        candidates, known, _ = find_duplicate_groups(items)
        self.assertEqual(candidates, [])
        self.assertEqual(len(known), 1)
        self.assertIn("2026-12-31", known[0]["decision"])

    def test_working_ref_flagged(self):
        items = [watch("a", ref="Observatoire", refWorkingName=True),
                 watch("b", ref="Observatoire", refWorkingName=True)]
        candidates, _, _ = find_duplicate_groups(items)
        self.assertTrue(candidates[0]["records"][0]["refWorkingName"])


class ReportTest(unittest.TestCase):
    def test_report_counts_and_markdown(self):
        items = [watch("a"), watch("b"), watch("c", ref=None)]
        report = build_report(items, checked_at="2027-01-01")
        self.assertEqual(report["catalogModels"], 3)
        self.assertEqual(report["candidateGroups"], 1)
        self.assertEqual(report["candidateRecords"], 2)
        self.assertEqual(report["skippedNoRef"], 1)
        markdown = render_markdown(report)
        self.assertIn("Kandydaci (1 grup, 2 rekordow)", markdown)
        self.assertIn("nic nie zostalo scalone", markdown)

    def test_empty_report_says_no_candidates(self):
        report = build_report([watch("a")], checked_at="2027-01-01")
        self.assertIn("Brak nowych kandydatow", render_markdown(report))

    def test_max_groups_truncates(self):
        items = []
        for i in range(3):
            items += [watch(f"a{i}", ref=f"R{i}"), watch(f"b{i}", ref=f"R{i}")]
        report = build_report(items, checked_at="2027-01-01", max_groups=2)
        self.assertEqual(report["candidateGroups"], 3)
        self.assertEqual(len(report["candidates"]), 2)
        self.assertTrue(report["truncated"])


class CatalogTest(unittest.TestCase):
    def test_load_catalog_reads_batches(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "watches-001.json").write_text(
                json.dumps([watch("a")]), encoding="utf-8")
            Path(tmp, "watches-002.json").write_text(
                json.dumps([watch("b")]), encoding="utf-8")
            Path(tmp, "search-index.json").write_text(
                json.dumps([watch("x")]), encoding="utf-8")
            items = load_catalog(tmp)
        self.assertEqual([i["id"] for i in items], ["a", "b"])

    def test_real_catalog_has_no_new_candidates(self):
        items = load_catalog(ROOT / "data" / "generated-watch-catalog")
        report = build_report(items, checked_at="2027-01-01")
        self.assertEqual(report["candidateGroups"], 0)
        self.assertEqual(report["knownGroups"], 1)


if __name__ == "__main__":
    unittest.main()
