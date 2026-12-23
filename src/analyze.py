"""Case-mix-adjusted inpatient cost vs CMS outcomes for NYC hospitals.

Steps
1. Map SPARCS campuses (PFI) to operating certificates, then to CMS CCNs (data/crosswalk.csv).
2. For each condition (APR-DRG; joint replacement = elective hip 324 + elective knee 326), build a cost index per hospital:
   sum(discharges * hospital mean cost) / sum(discharges * NYC mean cost for the same DRG and severity).
   1.00 = NYC average for the same mix of severity. Same for charges.
3. Pair each condition with the CMS outcome measure for that condition (lower is better for all).
4. Report Spearman rank correlation (with a permutation p-value), and how much 2021 cost sits above
   the median cost index of the hospitals with top-half outcomes on the same measure.
Writes results/*.csv and results/summary.json.
"""
import csv, json, math, pathlib, random, statistics
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
D, R = ROOT / "data", ROOT / "results"
MIN_DISCHARGES = 25

CONDITIONS = {
    "joint_replacement": {"drg": ["324", "326"], "label": "Elective hip/knee replacement", "measures": ["COMP_HIP_KNEE", "READM_30_HIP_KNEE"]},
    "heart_failure": {"drg": ["194"], "label": "Heart failure", "measures": ["MORT_30_HF", "READM_30_HF"]},
    "pneumonia": {"drg": ["139"], "label": "Pneumonia", "measures": ["MORT_30_PN", "READM_30_PN"]},
    "copd": {"drg": ["140"], "label": "COPD", "measures": ["MORT_30_COPD", "READM_30_COPD"]},
}


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def load_crosswalk():
    xw = {r["opcert"]: r for r in csv.DictReader(open(D / "crosswalk.csv"))}
    pfi_to_ccn = {}
    facs = list(csv.DictReader(open(D / "ny_facilities_nyc.csv"))) + list(csv.DictReader(open(D / "pfi_extra.csv")))
    for f in facs:
        if f["opcert_num"] in xw:
            pfi_to_ccn[f["fac_id"]] = xw[f["opcert_num"]]["ccn"]
    names = {r["ccn"]: r["hospital"] for r in xw.values()}
    return pfi_to_ccn, names


def load_cost(pfi_to_ccn):
    """cells[(drg, soi)][ccn] = [discharges, sum_cost, sum_charge]"""
    cells = defaultdict(lambda: defaultdict(lambda: [0, 0.0, 0.0]))
    unmapped = defaultdict(int)
    for r in csv.DictReader(open(D / "ny_cost_2021_nyc.csv")):
        n, c, ch = num(r["discharges"]), num(r["mean_cost"]), num(r["mean_charge"])
        if not n or c is None or ch is None:
            continue
        ccn = pfi_to_ccn.get(r["pfi"])
        if ccn is None:
            unmapped[r["facility_name"]] += int(n)
            continue
        cell = cells[(r["apr_drg_code"], r["apr_severity_of_illness_code"])][ccn]
        cell[0] += n
        cell[1] += n * c
        cell[2] += n * ch
    return cells, dict(unmapped)


def index_for(cells, drgs=None):
    """Return {ccn: (discharges, cost_index, charge_index, actual_cost)} across the given DRGs."""
    acc = defaultdict(lambda: [0, 0.0, 0.0, 0.0, 0.0])  # n, actual cost, expected cost, actual charge, expected charge
    for (drg, soi), hosp in cells.items():
        if drgs is not None and drg not in drgs:
            continue
        tn = sum(v[0] for v in hosp.values())
        ref_c = sum(v[1] for v in hosp.values()) / tn
        ref_ch = sum(v[2] for v in hosp.values()) / tn
        for ccn, (n, sc, sch) in hosp.items():
            a = acc[ccn]
            a[0] += n
            a[1] += sc
            a[2] += n * ref_c
            a[3] += sch
            a[4] += n * ref_ch
    return {k: (v[0], v[1] / v[2], v[3] / v[4], v[1]) for k, v in acc.items() if v[2] > 0}


def load_measures():
    out = defaultdict(dict)
    for fn in ("cms_complications_ny.csv", "cms_readmissions_ny.csv"):
        for r in csv.DictReader(open(D / fn)):
            s = num(r["Score"])
            if s is not None:
                out[r["Measure ID"]][r["Facility ID"]] = (s, r["Compared to National"], f'{r["Start Date"]}-{r["End Date"]}')
    return out


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    rk = [0.0] * len(xs)
    i = 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            rk[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return rk


def spearman(x, y):
    rx, ry = ranks(x), ranks(y)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num_ = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num_ / den if den else 0.0


def perm_p(x, y, n=5000, seed=7):
    rng = random.Random(seed)
    obs = abs(spearman(x, y))
    yy = list(y)
    hits = 0
    for _ in range(n):
        rng.shuffle(yy)
        if abs(spearman(x, yy)) >= obs - 1e-12:
            hits += 1
    return (hits + 1) / (n + 1)


def median_cap_gap(rows, key):
    """Top-half group = hospitals whose CMS score on this measure is at or better (lower) than the NYC median.
    M = discharge-weighted median cost index of that group. Every hospital above M (any outcome) is costed
    at M. Returns (n_top_half, M, percent of all 2021 cost for these rows that would go away).
    CMS publishes no better/worse band for these measures in the current release, so the split is by score."""
    med_score = statistics.median(r[key] for r in rows)
    ok = sorted((r for r in rows if r[key] <= med_score), key=lambda r: r["cost_index"])
    tot_n = sum(r["n"] for r in ok)
    run, m = 0, ok[-1]["cost_index"]
    for r in ok:
        run += r["n"]
        if run >= tot_n / 2:
            m = r["cost_index"]
            break
    total = sum(r["actual"] for r in rows)
    gap = sum(r["actual"] * (1 - m / r["cost_index"]) for r in rows if r["cost_index"] > m)
    return len(ok), m, 100 * gap / total


def main():
    R.mkdir(exist_ok=True)
    pfi_to_ccn, names = load_crosswalk()
    cells, unmapped = load_cost(pfi_to_ccn)
    meas = load_measures()
    general = {r["Facility ID"]: r for r in csv.DictReader(open(D / "cms_general_ny.csv"))}
    summary = {"data_year_cost": 2021, "min_discharges": MIN_DISCHARGES, "hospitals_mapped": len(set(pfi_to_ccn.values())),
               "unmapped_campuses": unmapped, "conditions": {}}
    per_hosp = []

    for key, cfg in CONDITIONS.items():
        idx = index_for(cells, set(cfg["drg"]))
        cs = {"label": cfg["label"], "apr_drg": cfg["drg"], "measures": {}}
        elig = {k: v for k, v in idx.items() if v[0] >= MIN_DISCHARGES}
        cis = sorted(v[1] for v in elig.values())
        cs["hospitals_with_volume"] = len(elig)
        cs["cost_index_min"] = round(cis[0], 3)
        cs["cost_index_max"] = round(cis[-1], 3)
        cs["cost_index_max_over_min"] = round(cis[-1] / cis[0], 2)
        cs["discharges"] = int(sum(v[0] for v in elig.values()))
        for m in cfg["measures"]:
            rows = []
            for ccn, (n, ci, chi, actual) in elig.items():
                if ccn in meas[m]:
                    rows.append({"ccn": ccn, "n": n, "cost_index": ci, "charge_index": chi, "actual": actual, m: meas[m][ccn][0]})
            if len(rows) < 8:
                cs["measures"][m] = {"hospitals": len(rows), "note": "too few hospitals with both cost and outcome"}
                continue
            x = [r["cost_index"] for r in rows]
            y = [r[m] for r in rows]
            rho = spearman(x, y)
            n_ok, med, gap_pct = median_cap_gap(rows, m)
            cs["measures"][m] = {
                "hospitals": len(rows),
                "spearman_cost_vs_outcome": round(rho, 3),
                "perm_p": round(perm_p(x, y), 4),
                "spearman_charge_vs_outcome": round(spearman([r["charge_index"] for r in rows], y), 3),
                "top_half_outcome_hospitals": n_ok,
                "top_half_median_cost_index": round(med, 3),
                "cost_gap_pct": round(gap_pct, 1),
                "window": next(iter(meas[m].values()))[2],
            }
        summary["conditions"][key] = cs
        for ccn, (n, ci, chi, actual) in sorted(idx.items()):
            row = {"condition": key, "ccn": ccn, "hospital": names.get(ccn, ccn), "discharges_2021": int(n),
                   "cost_index": round(ci, 3), "charge_index": round(chi, 3)}
            for m in cfg["measures"]:
                row[m] = meas[m].get(ccn, ("",))[0]
            per_hosp.append(row)

    # Whole-hospital view: all-DRG case-mix cost index vs CMS overall star rating
    allidx = index_for(cells)
    pairs = []
    for ccn, (n, ci, chi, _) in allidx.items():
        star = num(general.get(ccn, {}).get("Hospital overall rating"))
        if star is not None and n >= 1000:
            pairs.append((ci, star, chi, ccn))
    x, y = [p[0] for p in pairs], [p[1] for p in pairs]
    by_star = defaultdict(list)
    for ci, s, _, _ in pairs:
        by_star[int(s)].append(ci)
    summary["overall"] = {
        "hospitals": len(pairs),
        "spearman_cost_vs_star": round(spearman(x, y), 3),
        "perm_p": round(perm_p(x, y), 4),
        "spearman_charge_vs_star": round(spearman([p[2] for p in pairs], y), 3),
        "median_cost_index_by_star": {str(k): round(statistics.median(v), 3) for k, v in sorted(by_star.items())},
        "hospitals_by_star": {str(k): len(v) for k, v in sorted(by_star.items())},
    }
    with open(R / "hospital_overall.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ccn", "hospital", "discharges_2021", "cost_index_all_drg", "charge_index_all_drg", "cms_overall_star"])
        for ccn, (n, ci, chi, _) in sorted(allidx.items()):
            w.writerow([ccn, names.get(ccn, ccn), int(n), round(ci, 3), round(chi, 3), general.get(ccn, {}).get("Hospital overall rating", "")])
    with open(R / "hospital_condition.csv", "w", newline="") as f:
        cols = ["condition", "ccn", "hospital", "discharges_2021", "cost_index", "charge_index"] + sorted({m for c in CONDITIONS.values() for m in c["measures"]})
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(per_hosp)
    (R / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
