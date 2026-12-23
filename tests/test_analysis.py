import csv, json, pathlib, sys, unittest
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import analyze  # noqa: E402

NYC = {"NEW YORK", "KINGS", "QUEENS", "BRONX", "RICHMOND"}


class TestCrosswalk(unittest.TestCase):
    def test_every_rated_nyc_acute_hospital_mapped_once(self):
        xw = list(csv.DictReader(open(ROOT / "data/crosswalk.csv")))
        ccns = [r["ccn"] for r in xw]
        self.assertEqual(len(ccns), len(set(ccns)), "a CCN is mapped twice")
        self.assertEqual(len(xw), len({r["opcert"] for r in xw}), "an operating certificate is mapped twice")
        rated = {r["Facility ID"] for r in csv.DictReader(open(ROOT / "data/cms_general_ny.csv"))
                 if r["County/Parish"].upper() in NYC and r["Hospital Type"] == "Acute Care Hospitals"
                 and r["Hospital overall rating"].isdigit()}
        self.assertEqual(rated - set(ccns), set(), "rated NYC acute hospitals missing from crosswalk")

    def test_all_cost_discharges_accounted_for(self):
        pfi_to_ccn, _ = analyze.load_crosswalk()
        cells, unmapped = analyze.load_cost(pfi_to_ccn)
        mapped = sum(v[0] for hosp in cells.values() for v in hosp.values())
        raw = sum(int(r["discharges"]) for r in csv.DictReader(open(ROOT / "data/ny_cost_2021_nyc.csv"))
                  if r["discharges"] and r["mean_cost"] and r["mean_charge"])
        self.assertEqual(mapped + sum(unmapped.values()), raw)
        self.assertLess(sum(unmapped.values()) / raw, 0.01)


class TestMath(unittest.TestCase):
    def test_spearman(self):
        self.assertAlmostEqual(analyze.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertAlmostEqual(analyze.spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)
        self.assertAlmostEqual(analyze.spearman([1, 2, 2, 3], [1, 2, 2, 3]), 1.0)

    def test_cost_index_controls_for_severity(self):
        # A sees only severe cases, B only mild. Both cost exactly the NYC average for their severity.
        cells = defaultdict(lambda: defaultdict(lambda: [0, 0.0, 0.0]))
        cells[("194", "1")]["A"] = [0, 0.0, 0.0]
        cells[("194", "1")]["B"] = [10, 10 * 5000.0, 10 * 9000.0]
        cells[("194", "1")]["C"] = [10, 10 * 5000.0, 10 * 9000.0]
        cells[("194", "4")]["A"] = [10, 10 * 40000.0, 10 * 90000.0]
        cells[("194", "4")]["C"] = [10, 10 * 40000.0, 10 * 90000.0]
        del cells[("194", "1")]["A"]
        idx = analyze.index_for(cells, {"194"})
        self.assertAlmostEqual(idx["A"][1], 1.0)
        self.assertAlmostEqual(idx["B"][1], 1.0)
        # doubling B's cost doubles its index relative to the cell mean
        cells[("194", "1")]["B"] = [10, 10 * 10000.0, 10 * 9000.0]
        idx = analyze.index_for(cells, {"194"})
        self.assertAlmostEqual(idx["B"][1], 10000 / 7500)

    def test_median_cap_gap(self):
        rows = [{"n": 10, "cost_index": c, "actual": 10 * c, "m": s} for c, s in [(0.5, 1), (1.0, 2), (2.0, 3), (4.0, 4)]]
        n_ok, m, pct = analyze.median_cap_gap(rows, "m")
        self.assertEqual(n_ok, 2)
        self.assertEqual(m, 0.5)
        self.assertAlmostEqual(pct, 100 * (5 + 15 + 35) / 75)


class TestResults(unittest.TestCase):
    def test_results_reproduce(self):
        saved = json.load(open(ROOT / "results/summary.json"))
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            analyze.main()
        self.assertEqual(saved, json.load(open(ROOT / "results/summary.json")))


if __name__ == "__main__":
    unittest.main()
