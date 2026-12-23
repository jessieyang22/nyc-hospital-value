"""Download public inputs and keep only the columns the analysis needs.

Sources (all public, no login):
  NY SPARCS Hospital Inpatient Cost Transparency (health.data.ny.gov 7dtz-qxmr), 2021
  NY Health Facility General Information (health.data.ny.gov vn5v-hh5r)
  CMS Hospital General Information (xubh-q36u), Complications and Deaths (ynj2-r877),
  Unplanned Hospital Visits (632h-zaca)
Phone and street-address columns are dropped on purpose.
"""
import csv, io, json, pathlib, urllib.request

D = pathlib.Path(__file__).resolve().parent.parent / "data"
NYC = {"New York", "Kings", "Queens", "Bronx", "Richmond"}
UA = {"User-Agent": "curl/8.7.1", "Accept": "*/*"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read().decode("utf-8")


def cms_url(dataset_id):
    meta = json.loads(get(f"https://data.cms.gov/provider-data/api/1/metastore/schemas/dataset/items/{dataset_id}"))
    return meta["distribution"][0]["downloadURL"]


def write(name, rows, cols):
    with open(D / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    fac = list(csv.DictReader(io.StringIO(get("https://health.data.ny.gov/resource/vn5v-hh5r.csv?$limit=5000&description=Hospital"))))
    fac = [r for r in fac if r["county"] in NYC]
    write("ny_facilities_nyc.csv", fac, ["fac_id", "facility_name", "county", "opcert_num", "operator_name"])
    pfis = {r["fac_id"] for r in fac} | {r["fac_id"] for r in csv.DictReader(open(D / "pfi_extra.csv"))}
    cost = list(csv.DictReader(io.StringIO(get("https://health.data.ny.gov/resource/7dtz-qxmr.csv?$limit=500000&year=2021"))))
    cost = [r for r in cost if r["pfi"] in pfis]
    write("ny_cost_2021_nyc.csv", cost, ["year", "pfi", "facility_name", "apr_drg_code", "apr_drg_description",
                                        "apr_severity_of_illness_code", "discharges", "mean_charge", "mean_cost"])
    for did, name, cols in [
        ("xubh-q36u", "cms_general_ny.csv", ["Facility ID", "Facility Name", "County/Parish", "Hospital Type", "Hospital overall rating"]),
        ("ynj2-r877", "cms_complications_ny.csv", ["Facility ID", "Measure ID", "Compared to National", "Denominator", "Score", "Start Date", "End Date"]),
        ("632h-zaca", "cms_readmissions_ny.csv", ["Facility ID", "Measure ID", "Compared to National", "Denominator", "Score", "Start Date", "End Date"]),
    ]:
        rows = [r for r in csv.DictReader(io.StringIO(get(cms_url(did)))) if r["State"] == "NY"]
        write(name, rows, cols)
    print("fetched", len(fac), "NYC facilities,", len(cost), "cost rows")


if __name__ == "__main__":
    main()
