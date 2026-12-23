# nyc-hospital-value

Does a New York City hospital that spends more to treat the same patients get better outcomes? This repo lines up public New York State inpatient cost data with CMS outcome measures for 35 NYC hospitals and checks, condition by condition.

## Why this exists

[Rovi Health](https://www.rovi.health) (YC Fall 2025, New York) calls itself the clinical intelligence layer for employer health plans. Per its [YC profile](https://www.ycombinator.com/companies/rovi-health), it scores in-network providers on price and quality and pays members back for picking the best options. Its launch post points out that price and quality are only weakly linked (an MRI at $700 vs $2,500 in the same network). This is a small, fully public test of that idea for NYC inpatient care.

## What I built

- `src/fetch_data.py` pulls five public files and keeps only the columns the analysis needs (no phone or street-address columns).
- `data/crosswalk.csv` maps New York's campus IDs (SPARCS PFI) to operating certificates and then to the CMS hospital ID (CCN), because CMS reports one row per certificate while New York reports one row per campus. For example, all five NewYork-Presbyterian campuses on certificate 7002054H roll up to CCN 330101. `data/pfi_extra.csv` adds two campuses that report 2021 discharges but are missing from the current facility list.
- `src/analyze.py` builds a severity-adjusted cost index for each hospital and condition. In each APR-DRG and severity cell it compares the hospital's mean cost to the NYC discharge-weighted mean, then sums across cells. 1.00 means NYC average for that exact mix of severity. It does the same with charges (list price).
- It pairs each condition with the matching CMS outcome measure (lower is better for all of them), then reports a Spearman rank correlation with a 5,000-shuffle permutation p-value.
- Cost gap metric. Take the hospitals whose CMS score is at or better than the NYC median on that measure (the top-half outcome group). Find that group's discharge-weighted median cost index. Then ask how much of the 2021 cost would go away if every hospital above that index were costed at it.

## Results

Hospital-level overall view (33 hospitals with a CMS star rating and at least 1,000 discharges in 2021)

- All-condition cost index vs CMS overall star rating, Spearman **0.03** (permutation p = 0.891). No relationship.
- All-condition charge index (list price) vs star rating, Spearman **0.71**. Hospitals with higher list prices have higher stars, but the cost of the care they deliver does not track stars at all.

Condition view (hospitals with at least 25 discharges for the condition in 2021)

| Condition | CMS measure | Hospitals | Cost spread (max/min) | Cost vs outcome rho (p) | Charge vs outcome rho | Cost gap |
|---|---|---|---|---|---|---|
| Elective hip/knee replacement | COMP_HIP_KNEE | 26 | 4.01x | +0.36 (p=0.072) | -0.37 | 2.1% |
| Elective hip/knee replacement | READM_30_HIP_KNEE | 26 | 4.01x | +0.32 (p=0.1212) | -0.30 | 2.1% |
| Heart failure | MORT_30_HF | 32 | 4.2x | -0.13 (p=0.4651) | -0.58 | 18.9% |
| Heart failure | READM_30_HF | 32 | 4.2x | -0.14 (p=0.4591) | -0.62 | 20.0% |
| Pneumonia | MORT_30_PN | 32 | 4.37x | -0.03 (p=0.8728) | -0.45 | 10.8% |
| Pneumonia | READM_30_PN | 32 | 4.37x | +0.08 (p=0.6583) | -0.13 | 10.8% |
| COPD | MORT_30_COPD | 26 | 5.74x | -0.22 (p=0.2777) | -0.50 | 23.5% |
| COPD | READM_30_COPD | 32 | 5.74x | -0.27 (p=0.1376) | -0.13 | 10.1% |

What it says

1. For the same severity mix, the most expensive NYC hospital spends 4.0x to 5.7x what the cheapest one does.
2. None of the 8 cost-vs-outcome correlations is significant at 5%. For hip and knee replacement the sign even leans the wrong way (costlier hospitals have slightly higher complication rates, rho +0.36, p = 0.072).
3. Costing every hospital above the top-half-outcome group's median at that median would remove about 19% to 20% of 2021 heart failure cost and 10% to 24% for pneumonia and COPD. Joint replacement is only 2.1% because one high-volume specialty hospital sets the median.
4. List price and cost tell different stories. Charges line up with stars and with lower mortality, which is what a member sees on a bill. Cost, the closer proxy for resources used, does not. So a price-and-quality score has to pick its price measure carefully.

Per-hospital numbers are in `results/hospital_condition.csv` and `results/hospital_overall.csv`. They contain only the cost index, charge index, and CMS's own published scores.

## How to run

```
python3 src/fetch_data.py      # optional, data/ is already committed
python3 src/analyze.py         # writes results/
python3 -m unittest discover -s tests -v
python3 tests/check_readme.py  # fails if any README number differs from results/summary.json
```

Python 3.10+ standard library only.

## Sources

- NY SPARCS [Hospital Inpatient Cost Transparency](https://health.data.ny.gov/d/7dtz-qxmr), 2021 (latest year published), mean cost and mean charge by facility, APR-DRG, and severity
- NY [Health Facility General Information](https://health.data.ny.gov/d/vn5v-hh5r) for campus to operating certificate mapping
- CMS Care Compare [Hospital General Information](https://data.cms.gov/provider-data/dataset/xubh-q36u), [Complications and Deaths](https://data.cms.gov/provider-data/dataset/ynj2-r877), and [Unplanned Hospital Visits](https://data.cms.gov/provider-data/dataset/632h-zaca)

NY open data and CMS provider data are public and free to reuse.

## Limits

- SPARCS "cost" is the hospital's estimated cost from its cost-to-charge ratios. It is not what an employer plan pays. Negotiated rates live in the Transparency in Coverage files, which this repo does not use.
- Cost data is from 2021 and the CMS measure windows run from mid-2022 to mid-2025.
- CMS measures are mostly Medicare fee-for-service patients, while the cost data covers all payers.
- CMS does not publish better or worse than national bands for these measures in the current release, so the top-half split uses the raw score, and small score differences may be noise.
- Multi-campus systems are compared at the operating-certificate level because that is how CMS reports quality.
- Calvary Hospital and Henry J. Carter Specialty Hospital are long-term or specialty hospitals with no CMS acute row, so they are left out (about 3,200 discharges, under 1% of the total).
