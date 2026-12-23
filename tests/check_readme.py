"""Fail if any headline number in README.md differs from results/summary.json."""
import json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
s = json.loads((ROOT / "results/summary.json").read_text())
readme = (ROOT / "README.md").read_text()
need = []

o = s["overall"]
need += [f"{s['hospitals_mapped']} NYC hospitals",
         f"{o['hospitals']} hospitals with a CMS star rating",
         f"Spearman **{o['spearman_cost_vs_star']:.2f}** (permutation p = {o['perm_p']})",
         f"Spearman **{o['spearman_charge_vs_star']:.2f}**"]

for c in s["conditions"].values():
    for m, v in c["measures"].items():
        need.append(f"| {c['label']} | {m} | {v['hospitals']} | {c['cost_index_max_over_min']}x | "
                    f"{v['spearman_cost_vs_outcome']:+.2f} (p={v['perm_p']}) | {v['spearman_charge_vs_outcome']:+.2f} | {v['cost_gap_pct']}% |")

spreads = [c["cost_index_max_over_min"] for c in s["conditions"].values()]
need.append(f"{min(spreads):.1f}x to {max(spreads):.1f}x")
all_p = [v["perm_p"] for c in s["conditions"].values() for v in c["measures"].values()]
assert all(p >= 0.05 for p in all_p), "README says none significant at 5%"
need.append(f"None of the {len(all_p)} cost-vs-outcome")
j = s["conditions"]["joint_replacement"]["measures"]["COMP_HIP_KNEE"]
need.append(f"rho {j['spearman_cost_vs_outcome']:+.2f}, p = {j['perm_p']}")
need.append(f"only {j['cost_gap_pct']}%")
hf = [v["cost_gap_pct"] for v in s["conditions"]["heart_failure"]["measures"].values()]
need.append(f"about {round(min(hf))}% to {round(max(hf))}% of 2021 heart failure cost")
other = [v["cost_gap_pct"] for k in ("pneumonia", "copd") for v in s["conditions"][k]["measures"].values()]
need.append(f"{int(min(other))}% to {round(max(other))}% for pneumonia and COPD")
unm = sum(s["unmapped_campuses"].values())
need.append(f"about {round(unm, -2):,.0f} discharges")

missing = [n for n in need if n not in readme]
for n in need:
    print(("OK      " if n not in missing else "MISSING ") + n)
if missing:
    sys.exit(f"FAIL: {len(missing)} README numbers do not match results/summary.json")
print(f"PASS: all {len(need)} README numbers match results/summary.json")
