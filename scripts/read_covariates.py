#!/usr/bin/env python3
"""The country model's characteristics (design section 5.1), from this repository's data.

Reads, from the sibling checkouts (full tier):
- property-generator countries.tsv: the served countries, households' city, town and rural
  shares, the subregion; types.tsv: flat shares by area;
- country-generator countries.tsv: the region (the Americas split into Northern America, the
  repository's North America subregion, and Latin America);
- occupation-generator income.tsv: median earnings, in local currency;
- relationship-generator households.tsv: mean household size;
- interest-generator religion.tsv: the Muslim share;
and raw_data/covariates/: the World Bank's PA.NUS.PRVT.PP and the IMF's PPPEX for Taiwan.

Writes raw_data/derived/covariates.tsv, one row per country: ln_income (median earnings over
the PPP factor), urban_share, city_share, flat_share, household_size, muslim_share, and
`filled` naming the characteristics taken from the subregion's (else the region's, else the
world's) mean.
"""
import json
import math

from petgen_data import DERIVED, RAW, mean, read_tsv, sibling, write_tsv

FEATURES = ("ln_income", "urban_share", "city_share", "flat_share", "household_size",
            "muslim_share")


def region_of(row):
    if row["region"] == "Americas":
        return "Northern America" if row["subregion"] == "North America" else "Latin America"
    return row["region"]


def ppp_factors():
    ppp = {}
    for r in json.loads((RAW / "covariates" / "wb_ppp.json").read_text(encoding="utf-8"))[1]:
        code, value, year = r["country"]["id"], r["value"], int(r["date"])
        if value and (code not in ppp or year > ppp[code][1]):
            ppp[code] = (value, year)
    imf = json.loads((RAW / "covariates" / "imf_pppex.json").read_text(encoding="utf-8"))
    taiwan = imf["values"]["PPPEX"]["TWN"]
    year = "2025" if "2025" in taiwan else max(taiwan)
    ppp["TW"] = (taiwan[year], int(year))
    return ppp


def main():
    prop = {r["country_code"]: r for r in read_tsv(sibling("property-generator", "full", "countries.tsv"))}
    regions = {r["cca2"]: region_of(r) for r in read_tsv(sibling("country-generator", "full", "countries.tsv"))}
    income = {r["country_code"]: (float(r["median_male"]) + float(r["median_female"])) / 2
              for r in read_tsv(sibling("occupation-generator", "full", "income.tsv"))}
    flats = {(r["country_code"], r["area"]): float(r["flat_small"]) + float(r["flat_large"])
             for r in read_tsv(sibling("property-generator", "full", "types.tsv"))}
    size = {r["cca2"]: float(r["size"])
            for r in read_tsv(sibling("relationship-generator", "full", "households.tsv"))}
    muslim, religion = {}, set()
    for r in read_tsv(sibling("interest-generator", "full", "religion.tsv")):
        religion.add(r["country_code"])
        if r["group"] == "muslim":
            muslim[r["country_code"]] = muslim.get(r["country_code"], 0) + float(r["weight"]) / 100
    ppp = ppp_factors()

    table = []
    for code in sorted(prop):
        p = prop[code]
        row = {"country": code, "subregion": p["subregion"], "region": regions[code], "_filled": []}
        if code in income and code in ppp:
            value = income[code] / ppp[code][0]
            # a currency change between the two sources gives an absurd figure
            if 300 <= value <= 200000:
                row["ln_income"] = math.log(value)
        shares = {a: float(p[a]) for a in ("city", "town", "rural")}
        total = sum(shares.values())
        row["urban_share"] = (shares["city"] + shares["town"]) / total
        row["city_share"] = shares["city"] / total
        if all((code, a) in flats for a in shares):
            row["flat_share"] = sum(shares[a] * flats[(code, a)] for a in shares) / total
        if code in size:
            row["household_size"] = size[code]
        if code in religion:
            row["muslim_share"] = min(muslim.get(code, 0.0), 1.0)
        table.append(row)

    for row in table:
        for f in FEATURES:
            if f in row:
                continue
            for level in ("subregion", "region", None):
                known = [r[f] for r in table if f in r and f not in r["_filled"]
                         and (level is None or r[level] == row[level])]
                if known:
                    row[f] = mean(known)
                    break
            row["_filled"].append(f)
        row["filled"] = ",".join(row["_filled"])
    for row in table:
        for f in FEATURES:
            row[f] = f"{row[f]:.4f}"

    path = write_tsv(
        DERIVED / "covariates.tsv",
        "pet-generator model inputs. ln_income: median earnings (occupation-generator income.tsv) / "
        "World Bank PA.NUS.PRVT.PP, latest year (IMF PPPEX for TW); urban_share, city_share: "
        "property-generator countries.tsv; flat_share: its types.tsv weighted by area; household_size: "
        "relationship-generator; muslim_share: interest-generator religion.tsv. filled: taken from the "
        "subregion or region mean.",
        ("country", "subregion", "region") + FEATURES + ("filled",), table)
    print(f"{path.relative_to(RAW.parent)}: {len(table)} countries")
    for f in FEATURES:
        print(f"  {f}: {sum(f in r['_filled'] for r in table)} filled")


if __name__ == "__main__":
    main()
