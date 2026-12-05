#!/usr/bin/env python3
"""Checks pet-generator's tables in both tiers (design section 8): shares that sum to one, keys
that every table needs, colours inside the vocabulary, values in range. Prints coverage by
evidence. Exits non-zero on any failure.

    python check_pet.py [lite|full ...]
"""
import sys
from collections import Counter, defaultdict

from petgen_data import (AREAS, CAT_COLOURS, DOG_COLOURS, DOG_SIZES, EVIDENCE_ORDER, RESOURCES,
                         TIERS, read_tsv)

TABLES = ("countries.tsv", "areas.tsv", "ownership_odds.tsv", "counts.tsv", "breeds.tsv",
          "breed_shares.tsv", "crosses.tsv", "colours.tsv", "life.tsv", "neuter.tsv", "names.tsv",
          "chips.tsv", "kinds.tsv")
TOLERANCE = {"full": 1e-3, "lite": 5e-3}
CLASSES = {"dog": ("cross", "mixed"), "cat": ("domestic_shorthair", "domestic_longhair")}
SPECIES_SHARES = ("dog", "cat", "bird", "small_mammal", "fish", "reptile")
EVIDENCE = set(EVIDENCE_ORDER) | {"standard"}


class Check:
    def __init__(self, tier):
        self.tier = tier
        self.errors = []

    def fail(self, table, message):
        self.errors.append(f"{self.tier}/{table}: {message}")

    def sums(self, table, rows, key, column, expect=1.0):
        totals = defaultdict(float)
        for r in rows:
            totals[key(r)] += float(r[column])
        bad = [(k, t) for k, t in totals.items() if abs(t - expect) > TOLERANCE[self.tier]]
        for k, t in sorted(bad)[:5]:
            self.fail(table, f"{column} sums to {t:.4f} for {k}")
        if len(bad) > 5:
            self.fail(table, f"... and {len(bad) - 5} more groups")

    def share_range(self, table, rows, columns, positive=False):
        for r in rows:
            for c in columns:
                if r[c] == "":
                    continue
                v = float(r[c])
                if not 0 <= v <= 1 or (positive and v == 0):
                    self.fail(table, f"{c} = {r[c]} out of range in {dict(list(r.items())[:3])}")
                    return


def check(tier):
    t = {name: read_tsv(RESOURCES / tier / name) for name in TABLES}
    c = Check(tier)
    countries = {r["country_code"] for r in t["countries.tsv"]}
    breeds = {r["breed_key"]: r for r in t["breeds.tsv"]}

    # countries and areas
    for r in t["countries.tsv"]:
        if abs(sum(float(r[a]) for a in AREAS) - 1) > TOLERANCE[tier]:
            c.fail("countries.tsv", f"{r['country_code']}: area shares do not sum to 1")
        for k in ("households", "dogs", "cats"):
            if float(r[k]) < 0:
                c.fail("countries.tsv", f"{r['country_code']}: {k} negative")
    area_keys = Counter(r["country_code"] for r in t["areas.tsv"])
    for code in countries:
        if area_keys[code] != len(AREAS):
            c.fail("areas.tsv", f"{code}: {area_keys[code]} areas")
    c.sums("areas.tsv", t["areas.tsv"], lambda r: (r["country_code"], r["area"], "species"), "dog", 1.0) if False else None
    for r in t["areas.tsv"]:
        s = sum(float(r[k]) for k in SPECIES_SHARES)
        if abs(s - 1) > TOLERANCE[tier]:
            c.fail("areas.tsv", f"{r['country_code']} {r['area']}: species shares sum to {s:.4f}")
        s = sum(float(r[k]) for k in ("named", "cross", "mixed"))
        if abs(s - 1) > TOLERANCE[tier]:
            c.fail("areas.tsv", f"{r['country_code']} {r['area']}: breed classes sum to {s:.4f}")
    c.share_range("areas.tsv", t["areas.tsv"], ("dog_households", "cat_households", "other_households",
                                                "named", "cross", "mixed", "small_dogs", "pedigree_cats"))
    # national rates recovered from the areas (section 11, coherence)
    mix = {r["country_code"]: {a: float(r[a]) for a in AREAS} for r in t["countries.tsv"]}
    by_area = defaultdict(dict)
    for r in t["areas.tsv"]:
        by_area[r["country_code"]][r["area"]] = r
    hh = {r["country_code"]: float(r["households"]) for r in t["countries.tsv"]}

    # counts
    keys = Counter((r["country_code"], r["species"]) for r in t["counts.tsv"])
    for code in countries:
        for sp in ("dog", "cat"):
            if keys[(code, sp)] != len(AREAS):
                c.fail("counts.tsv", f"{code} {sp}: {keys[(code, sp)]} rows")
    for r in t["counts.tsv"]:
        s = sum(float(r[k]) for k in ("n1", "n2", "n3", "n4plus"))
        if abs(s - 1) > TOLERANCE[tier]:
            c.fail("counts.tsv", f"{r['country_code']} {r['area']} {r['species']}: sums to {s:.4f}")
            break

    # breeds
    for k, b in breeds.items():
        if b["species"] not in ("dog", "cat"):
            c.fail("breeds.tsv", f"{k}: species {b['species']}")
        if b["species"] == "dog" and b["size"] not in DOG_SIZES:
            c.fail("breeds.tsv", f"{k}: size {b['size']!r}")
        vocab = DOG_COLOURS if b["species"] == "dog" else CAT_COLOURS
        for col in b["colours"].split(";"):
            if col not in vocab:
                c.fail("breeds.tsv", f"{k}: colour {col!r} not in the vocabulary")

    # breed shares
    c.sums("breed_shares.tsv", t["breed_shares.tsv"], lambda r: (r["country_code"], r["species"]), "share")
    c.share_range("breed_shares.tsv", t["breed_shares.tsv"], ("share",), positive=True)
    have = defaultdict(set)
    for r in t["breed_shares.tsv"]:
        k, sp = r["breed_key"], r["species"]
        have[r["country_code"]].add(sp)
        if k not in CLASSES[sp] and (k not in breeds or breeds[k]["species"] != sp):
            c.fail("breed_shares.tsv", f"{r['country_code']}: {k!r} is not a {sp} breed")
    for code in countries:
        if have[code] != {"dog", "cat"}:
            c.fail("breed_shares.tsv", f"{code}: species {sorted(have[code])}")

    # crosses
    c.sums("crosses.tsv", t["crosses.tsv"], lambda r: r["species"], "share")
    for r in t["crosses.tsv"]:
        a, b = r["breed_a"], r["breed_b"]
        if a == b or a not in breeds or (b != "mixed" and b not in breeds):
            c.fail("crosses.tsv", f"{a} x {b}")

    # colours: every breed has colours, all in the vocabulary
    c.sums("colours.tsv", t["colours.tsv"], lambda r: (r["species"], r["breed_key"]), "share")
    c.share_range("colours.tsv", t["colours.tsv"], ("share", "female_share"), positive=True)
    coloured = {(r["species"], r["breed_key"]) for r in t["colours.tsv"]}
    for k, b in breeds.items():
        if (b["species"], k) not in coloured:
            c.fail("colours.tsv", f"{k}: no colours")
    for key in (("dog", "mixed"), ("cat", "domestic")):
        if key not in coloured:
            c.fail("colours.tsv", f"{key}: no colours")
    for r in t["colours.tsv"]:
        vocab = DOG_COLOURS if r["species"] == "dog" else CAT_COLOURS
        if r["colour"] not in vocab:
            c.fail("colours.tsv", f"{r['breed_key']}: colour {r['colour']!r} not in the vocabulary")
        if r["evidence"] not in EVIDENCE:
            c.fail("colours.tsv", f"evidence {r['evidence']!r}")
            break

    # life: each species from 1 down to 0
    tables = defaultdict(list)
    for r in t["life.tsv"]:
        tables[(r["species"], r["size"])].append((int(r["age"]), float(r["survival"])))
    for sp in ("dog", "cat"):
        if (sp, "all") not in tables:
            c.fail("life.tsv", f"{sp}: no table")
    for key, rows in tables.items():
        rows.sort()
        s = [v for _, v in rows]
        if s[0] != 1 or s[-1] != 0 or any(b > a for a, b in zip(s, s[1:])):
            c.fail("life.tsv", f"{key}: survival not from 1 down to 0")

    # neuter
    keys = Counter((r["country_code"], r["species"], r["sex"]) for r in t["neuter.tsv"])
    for code in countries:
        for sp in ("dog", "cat"):
            for sex in ("female", "male"):
                if keys[(code, sp, sex)] != 4:
                    c.fail("neuter.tsv", f"{code} {sp} {sex}: {keys[(code, sp, sex)]} bands")
    c.share_range("neuter.tsv", t["neuter.tsv"], ("share",))
    for r in t["neuter.tsv"]:
        if r["age_band"] == "0" and float(r["share"]) > 0.05:
            c.fail("neuter.tsv", f"{r['country_code']}: {r['share']} neutered under six months")
            break

    for r in t["chips.tsv"]:
        if r.get("scope", "") not in ("", "born", "all"):
            c.fail("chips.tsv", f"{r['country_code']}: scope {r['scope']!r} is not born or all")
            break

    # names: English weights sum to one per species and sex; another language's are shares of its
    # animals, above 0 and at most 1, and the runtime names the rest from English
    english = [r for r in t["names.tsv"] if r["language"] == "en"]
    for sex in ("female", "male"):
        c.sums("names.tsv", english, lambda r: (r["language"], r["species"]), f"weight_{sex}")
        totals = defaultdict(float)
        for r in t["names.tsv"]:
            if r["language"] != "en":
                totals[(r["language"], r["species"])] += float(r[f"weight_{sex}"])
        for k, total in sorted(totals.items()):
            if not 0 < total <= 1 + TOLERANCE[c.tier]:
                c.fail("names.tsv", f"weight_{sex} sums to {total:.4f} for {k}, outside (0, 1]")
    languages = {r["language"] for r in t["names.tsv"]}
    for r in t["countries.tsv"]:
        if r["name_language"] not in languages:
            c.fail("countries.tsv", f"{r['country_code']}: no names for {r['name_language']}")
    seen = Counter((r["language"], r["species"], r["name"]) for r in t["names.tsv"])
    for k, n in seen.items():
        if n > 1:
            c.fail("names.tsv", f"{k} twice")

    # chips: shares per country, 15-digit prefixes, never the test code
    c.sums("chips.tsv", t["chips.tsv"], lambda r: r["country_code"], "share")
    chipped = {r["country_code"] for r in t["chips.tsv"]}
    for code in countries - chipped:
        c.fail("chips.tsv", f"{code}: no prefixes")
    for r in t["chips.tsv"]:
        if len(r["prefix"]) != 3 or not r["prefix"].isdigit() or r["prefix"] == "999":
            c.fail("chips.tsv", f"{r['country_code']}: prefix {r['prefix']!r}")
    c.share_range("chips.tsv", t["chips.tsv"], ("share", "rate_before", "rate_after"))

    # kinds and the ownership odds
    c.sums("kinds.tsv", t["kinds.tsv"], lambda r: (r["country_code"], r["species"]), "share")
    dims = {(r["species"], r["dimension"]) for r in t["ownership_odds.tsv"]}
    for sp in ("dog", "cat", "other"):
        for d in ("dwelling", "size", "children", "age"):
            if (sp, d) not in dims:
                c.fail("ownership_odds.tsv", f"{sp}: no {d} odds")

    # coverage by evidence
    cov = Counter()
    for r in t["countries.tsv"]:
        cov[("dog households", r["dog_evidence"])] += 1
        cov[("cat households", r["cat_evidence"])] += 1
    for r in t["breed_shares.tsv"]:
        if r["breed_key"] in ("mixed", "domestic_shorthair"):
            cov[(f"{r['species']} breeds", r["evidence"])] += 1
    for r in t["neuter.tsv"]:
        if r["sex"] == "female" and r["age_band"] == "2":
            cov[(f"{r['species']} neutering", r["evidence"])] += 1
    fields = sorted({f for f, _ in cov})
    print(f"{tier}: " + "; ".join(
        f"{f} " + ", ".join(f"{e} {cov[(f, e)]}" for e in sorted(EVIDENCE) if cov[(f, e)]) for f in fields))
    return c.errors


def main():
    tiers = sys.argv[1:] or TIERS
    errors = []
    for tier in tiers:
        errors += check(tier)
    for e in errors:
        print("FAIL", e)
    if errors:
        sys.exit(1)
    print("check_pet: all tables pass")


if __name__ == "__main__":
    main()
