import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from find_missing_fields import (
    build_report,
    load_targets,
    map_color,
    map_strap,
    missing_fields,
    parse_source_page,
    pick_batch,
    render_markdown,
)

ROOT = Path(__file__).resolve().parent.parent
TARGET = {"watchId": "x-1", "brand": "Seiko", "model": "Test",
          "ref": "SRPE53K1", "missing": ["color", "strap"],
          "url": "https://example.com/srpe53k1", "manufacturerPage": True}

JSON_LD_HTML = """
<html><head><script type="application/ld+json">
{"@type":"Product","name":"Seiko SRPE53K1","sku":"SRPE53K1",
 "color":"Blue","material":"Stainless steel bracelet"}
</script></head><body><p>Seiko SRPE53K1</p></body></html>
"""
LABEL_HTML = """<html><body><h1>SRPE53K1</h1>
<p>Dial colour: Green</p><p>Strap: brown leather</p></body></html>"""
NO_FIELD_HTML = "<html><body><p>Seiko SRPE53K1 blue dial watch</p></body></html>"
WRONG_REF_HTML = LABEL_HTML.replace("SRPE53K1", "SRPE55K1")


class MappingTest(unittest.TestCase):
    def test_color_mapping(self):
        self.assertEqual(map_color("Navy blue"), "niebieski")
        self.assertEqual(map_color("czarna"), "czarny")
        self.assertIsNone(map_color("rainbow"))

    def test_strap_mapping(self):
        self.assertEqual(map_strap("steel bracelet"), "bransoleta")
        self.assertEqual(map_strap("calfskin leather"), "skora")
        self.assertEqual(map_strap("NATO textile"), "nato")
        self.assertEqual(map_strap("rubber"), "guma")
        self.assertIsNone(map_strap("unknown"))


class ParseTest(unittest.TestCase):
    def test_json_ld_fields(self):
        result = parse_source_page(JSON_LD_HTML, TARGET)
        values = {c["field"]: c["value"] for c in result["candidates"]}
        self.assertEqual(values, {"color": "niebieski", "strap": "bransoleta"})

    def test_labeled_fields(self):
        result = parse_source_page(LABEL_HTML, TARGET)
        values = {c["field"]: c["value"] for c in result["candidates"]}
        self.assertEqual(values, {"color": "zielony", "strap": "skora"})

    def test_no_guessing_from_name(self):
        result = parse_source_page(NO_FIELD_HTML, TARGET)
        self.assertEqual(result["candidates"], [])

    def test_wrong_ref_rejected(self):
        result = parse_source_page(WRONG_REF_HTML, TARGET)
        self.assertEqual(result["candidates"], [])
        self.assertIn("referencja", result["reason"])

    def test_only_missing_fields(self):
        target = dict(TARGET, missing=["strap"])
        result = parse_source_page(JSON_LD_HTML, target)
        self.assertEqual([c["field"] for c in result["candidates"]], ["strap"])


class TargetsTest(unittest.TestCase):
    def test_skeleton_color_not_a_gap(self):
        watch = {"color": None, "strap": "skora", "finishStyles": ["skeleton"]}
        self.assertEqual(missing_fields(watch), [])
        watch = {"color": None, "strap": None, "finishStyles": []}
        self.assertEqual(missing_fields(watch), ["color", "strap"])

    def test_targets_have_ref_url_and_missing(self):
        targets = load_targets(ROOT)
        self.assertGreater(len(targets), 100)
        self.assertTrue(all(t["ref"] and t["url"] and t["missing"] for t in targets))
        # Strony producentow/dealerow na poczatku kolejki.
        self.assertTrue(targets[0]["manufacturerPage"])

    def test_pick_batch_rotates_within_budget(self):
        targets = [{"watchId": f"w{i}"} for i in range(65)]
        batch, _ = pick_batch(targets, 30, chunk=0)
        self.assertEqual(len(batch), 30)
        batch2, _ = pick_batch(targets, 30, chunk=2)
        self.assertEqual(len(batch2), 5)


class ReportTest(unittest.TestCase):
    def test_dedup_and_markdown(self):
        candidate = {"watchId": "x-1", "brand": "Seiko", "model": "Test",
                     "ref": "SRPE53K1", "field": "color", "value": "niebieski",
                     "evidence": "JSON-LD color: Blue",
                     "url": "https://example.com", "checkedAt": "2027-01-01"}
        report = build_report([], [candidate, dict(candidate)], [], [],
                              total=10, checked_at="2027-01-01")
        self.assertEqual(report["summary"]["candidates"], 1)
        self.assertIn("niebieski", render_markdown(report))


if __name__ == "__main__":
    unittest.main()
