#!/usr/bin/env python3
"""Survey figures and the household odds (design sections 5.1 and 5.3).

Reads:
- scripts/curated/surveys.tsv: one row per published figure, typed from reports (country,
  area, target, value, year, quantity, weight, source, evidence);
- the Brazil PNS 2019 microdata (IBGE): one fixed-width row per resident; the household items
  are A001 (dwelling type), A02305 to A02308 (cats, dogs, birds and fish kept), V0026 (urban or
  rural), V00281 (household weight); C004 and C008 give the reference person and each
  resident's age;
- the US AHS 2021 national PUF (Census Bureau): PETSDOG, PETSCAT, PETSBIRD, PETSFISH,
  PETSREPT, PETSSMAM by household, with BLD, NUMPEOPLE, the children and the householder's age.

Writes raw_data/derived/:
- observations.tsv: the curated figures plus the microdata's national and area rates (the
  US AHS rates enter as a national statistic, weight 1);
- odds.json: per source and species, the log-odds of keeping the species for each dimension
  (dwelling, size, children, age; for cats also `dog`, a dog in the household), from one
  weighted logistic regression with all dimensions and the area together, so each is net of
  the others; and the distribution of the number kept per owning household.
"""
import csv
import io
import json
import math
import zipfile

from petgen_data import CURATED, DERIVED, RAW, read_tsv, write_tsv

SIZES = ("1", "2", "3", "4", "5", "6+")
CHILDREN = ("0", "1", "2+")
AGES = ("16-29", "30-44", "45-59", "60-74", "75+")
REFERENCE = {"dwelling": "detached", "size": "1", "children": "0", "age": "16-29", "dog": "0"}


def size_band(n):
    return SIZES[min(n, 6) - 1]


def children_band(n):
    return CHILDREN[min(n, 2)]


def age_band(a):
    return AGES[0 if a < 30 else 1 if a < 45 else 2 if a < 60 else 3 if a < 75 else 4]


def count_band(n):
    return str(min(n, 4)) if n < 4 else "4plus"


# ---------------------------------------------------------------- Brazil, PNS 2019

def read_pns():
    """One record per interviewed household."""
    path = RAW / "surveys" / "br" / "PNS_2019_20220525.zip"

    def f(line, start, width):
        return line[start - 1:start - 1 + width].strip()

    homes = {}
    with zipfile.ZipFile(path) as z, z.open("PNS_2019.txt") as fh:
        for line in io.TextIOWrapper(fh, encoding="latin-1"):
            if f(line, 23, 2) != "01":          # V0015: interview carried out
                continue
            key = line[0:22]                     # V0001, V0024, UPA_PNS, V0006_PNS
            home = homes.get(key)
            if home is None:
                counts = [f(line, s, 2) for s in (86, 88, 90, 92)]
                home = homes[key] = {
                    "weight": float(f(line, 1412, 14)),
                    "area": "urban" if f(line, 31, 1) == "1" else "rural",
                    "dwelling": {"1": "house", "2": "flat", "3": "other"}.get(f(line, 35, 1), "other"),
                    "cat": int(counts[0] or 0), "dog": int(counts[1] or 0),
                    "bird": int(counts[2] or 0), "fish": int(counts[3] or 0),
                    "members": 0, "children": 0, "age": None,
                }
            age = int(f(line, 117, 3) or 0)
            home["members"] += 1
            home["children"] += age < 18
            if f(line, 106, 2) == "01":          # C004: the household's reference person
                home["age"] = age
    out = []
    for h in homes.values():
        if h["age"] is None or h["age"] < 16:
            h["age"] = 16 if h["age"] is None else max(h["age"], 16)
        out.append(h)
    return out


# ---------------------------------------------------------------- US, AHS 2021

AHS_TYPE = {1: "other", 2: "detached", 3: "semi_detached", 4: "flat_small", 5: "flat_small",
            6: "flat_small", 7: "flat_large", 8: "flat_large", 9: "flat_large", 10: "other"}


def read_ahs():
    path = RAW / "surveys" / "us" / "ahs2021.zip"

    def num(text):
        text = text.strip("'")
        return int(text) if text.lstrip("-").isdigit() else None

    out = []
    with zipfile.ZipFile(path) as z, z.open("household.csv") as fh:
        rows = csv.reader(io.TextIOWrapper(fh, encoding="latin-1"))
        head = next(rows)
        ix = {c: head.index(c) for c in (
            "WEIGHT", "PETSHH", "PETSDOG", "PETSCAT", "PETSBIRD", "PETSFISH", "PETSREPT",
            "PETSSMAM", "BLD", "NUMPEOPLE", "NUMYNGKIDS", "NUMOLDKIDS", "HHAGE", "OMB13CBSA")}
        for row in rows:
            pets = num(row[ix["PETSHH"]])
            if pets not in (1, 2):                # asked in the pets module only
                continue
            people = num(row[ix["NUMPEOPLE"]])
            age = num(row[ix["HHAGE"]])
            dwelling = AHS_TYPE.get(num(row[ix["BLD"]]))
            if not people or people < 1 or age is None or age < 15 or dwelling is None:
                continue
            dogs, cats = num(row[ix["PETSDOG"]]), num(row[ix["PETSCAT"]])
            if pets == 2:
                dogs = cats = 0
            if dogs is None or cats is None or dogs < 0 or cats < 0:
                continue
            flag = {k: num(row[ix[c]]) == 1 for k, c in (
                ("bird", "PETSBIRD"), ("fish", "PETSFISH"), ("reptile", "PETSREPT"),
                ("small_mammal", "PETSSMAM"))}
            cbsa = row[ix["OMB13CBSA"]].strip("'")
            out.append({
                "weight": float(row[ix["WEIGHT"]]),
                # the 15 largest metropolitan areas are named; 99998 is the other metropolitan
                # areas and 99999 the rest of the country (AHS codebook)
                "area": {"99998": "metro_other", "99999": "nonmetro"}.get(cbsa, "metro_largest"),
                "dwelling": dwelling, "dog": dogs, "cat": cats,
                "bird": int(flag["bird"]), "fish": int(flag["fish"]),
                "reptile": int(flag["reptile"]), "small_mammal": int(flag["small_mammal"]),
                "members": people,
                "children": (num(row[ix["NUMYNGKIDS"]]) or 0) + (num(row[ix["NUMOLDKIDS"]]) or 0),
                "age": max(age, 16),
            })
    return out


# ---------------------------------------------------------------- the fit

def logistic(cells, names):
    """Weighted logistic regression by Newton's method on grouped cells.

    cells: [(x vector, weight, weighted positives)]. Returns the coefficients."""
    k = len(names)
    beta = [0.0] * k
    for _ in range(30):
        grad = [0.0] * k
        hess = [[0.0] * k for _ in range(k)]
        for x, w, y in cells:
            eta = sum(b * v for b, v in zip(beta, x))
            p = 1 / (1 + math.exp(-eta))
            r = y - w * p
            s = w * p * (1 - p)
            for i, xi in enumerate(x):
                if xi:
                    grad[i] += r * xi
                    row = hess[i]
                    for j, xj in enumerate(x):
                        if xj:
                            row[j] += s * xi * xj
        for i in range(k):
            hess[i][i] += 1e-6
        step = gauss(hess, grad)
        beta = [b + d for b, d in zip(beta, step)]
        if max(abs(d) for d in step) < 1e-9:
            break
    return dict(zip(names, beta))


def gauss(a, b):
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c] / m[c][c]
                m[r] = [x - f * y for x, y in zip(m[r], m[c])]
    return [m[i][n] / m[i][i] for i in range(n)]


def fit(homes, species, dwellings, areas, with_dog=False):
    levels = {"area": areas[1:], "dwelling": [d for d in dwellings if d != dwellings[0]],
              "size": SIZES[1:], "children": CHILDREN[1:], "age": AGES[1:]}
    names = ["intercept"] + [f"{d}={v}" for d, vs in levels.items() for v in vs]
    if with_dog:
        names.append("dog=1")
    total = sum(h["weight"] for h in homes) / len(homes)
    cells = {}
    for h in homes:
        values = {"area": h["area"], "dwelling": h["dwelling"], "size": size_band(h["members"]),
                  "children": children_band(h["children"]), "age": age_band(h["age"])}
        x = [1.0] + [1.0 if values[d] == v else 0.0 for d, vs in levels.items() for v in vs]
        if with_dog:
            x.append(1.0 if h["dog"] > 0 else 0.0)
        cell = cells.setdefault(tuple(x), [0.0, 0.0])
        w = h["weight"] / total
        cell[0] += w
        cell[1] += w * (h[species] > 0)
    beta = logistic([(list(x), w, y) for x, (w, y) in cells.items()], names)
    out = {}
    for name, b in beta.items():
        if name == "intercept":
            continue
        dim, value = name.split("=")
        out.setdefault(dim, {})[value] = b
    for dim in out:
        ref = dwellings[0] if dim == "dwelling" else areas[0] if dim == "area" else REFERENCE[dim]
        out[dim][ref] = 0.0
    return out


def rates(homes, species, by=None):
    out = {}
    for h in homes:
        key = h[by] if by else "all"
        s = out.setdefault(key, [0.0, 0.0])
        s[0] += h["weight"]
        s[1] += h["weight"] * (h[species] > 0)
    return {k: s[1] / s[0] for k, s in out.items()}


def counts(homes, species):
    out = {}
    for h in homes:
        if h[species] > 0:
            band = count_band(h[species])
            out[band] = out.get(band, 0.0) + h["weight"]
    total = sum(out.values())
    return {k: out[k] / total for k in ("1", "2", "3", "4plus")}


def shares(homes, dwellings):
    """Each dimension's weighted share of households per value: the mix the runtime centres the
    odds on, so a given dwelling, size, children or age moves the rate around the area's own."""
    out = {}
    total = sum(h["weight"] for h in homes)
    for h in homes:
        values = {"dwelling": h["dwelling"], "size": size_band(h["members"]),
                  "children": children_band(h["children"]), "age": age_band(h["age"])}
        for dim, value in values.items():
            d = out.setdefault(dim, {})
            d[value] = d.get(value, 0.0) + h["weight"] / total
    out["dwelling"] = {k: out["dwelling"].get(k, 0.0) for k in dwellings}
    return out


def summarise(source, homes, dwellings, areas, species_list, counted):
    result = {"households": len(homes), "shares": shares(homes, dwellings), "species": {}}
    for species in species_list:
        entry = {"rate": rates(homes, species)["all"],
                 "rate_by_area": rates(homes, species, "area"),
                 "odds": fit(homes, species, dwellings, areas, with_dog=species != "dog")}
        if species in counted:
            entry["counts"] = counts(homes, species)
            entry["mean_count"] = (sum(h["weight"] * h[species] for h in homes if h[species] > 0)
                                   / sum(h["weight"] for h in homes if h[species] > 0))
        result["species"][species] = entry
        print(f"  {source} {species}: {100 * entry['rate']:.1f}% "
              + " ".join(f"{a} {100 * r:.1f}%" for a, r in sorted(entry["rate_by_area"].items())))
    return result


def main():
    surveys = read_tsv(CURATED / "surveys.tsv")
    print(f"curated figures: {len(surveys)}")

    pns = read_pns()
    print(f"PNS 2019: {len(pns):,} households")
    br = summarise("BR", pns, ("house", "flat", "other"), ("urban", "rural"),
                   ("dog", "cat", "bird", "fish"), ("dog", "cat"))
    ahs = read_ahs()
    print(f"AHS 2021: {len(ahs):,} households in the pets module")
    us = summarise("US", ahs, ("detached", "semi_detached", "flat_small", "flat_large", "other"),
                   ("metro_largest", "metro_other", "nonmetro"),
                   ("dog", "cat", "bird", "fish", "reptile", "small_mammal"), ("dog", "cat"))

    rows = list(surveys)
    for species in ("dog", "cat"):
        rows.append({"country": "US", "area": "all", "target": f"{species}_households",
                     "value": f"{us['species'][species]['rate']:.4f}", "year": "2021",
                     "quantity": "households", "weight": "1",
                     "source": "US Census Bureau, American Housing Survey 2021, national PUF",
                     "evidence": "measured"})
    columns = list(surveys[0].keys())
    path = write_tsv(DERIVED / "observations.tsv",
                     "pet-generator observations: scripts/curated/surveys.tsv and the microdata's "
                     "rates (read_surveys.py). Columns as in surveys.tsv.", columns, rows)
    print(f"{path.name}: {len(rows)} rows")
    (DERIVED / "odds.json").write_text(json.dumps({"BR": br, "US": us}, indent=1, sort_keys=True)
                                       + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
