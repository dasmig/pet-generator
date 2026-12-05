#!/usr/bin/env python3
"""Compare the generator's draws with the tables and the sources (design section 11; doc/data.md,
"How well it matches").

Builds scripts/sample_pet.cpp, draws --count pets and households per country from a tier and
compares:
- species shares with countries.tsv's animals (0.01);
- households with a dog and a cat with the rates the tables carry (areas.tsv over the country's
  areas, 0.015), and, for information, with the household surveys (observations.tsv);
- the dog classes and the top 20 breeds' shares with breed_shares.tsv where it is measured (0.01);
- the dogs' mean age and share over 10 with Zurich's register (0.5 years, 0.02), and New York's
  for information (licences repeat across extracts);
- the female share with the registers that record sex (0.03);
- the colour shares of Zurich's 20 commonest breeds and its mixed dogs, each drawn as a forced
  breed, with colours.tsv's measured rows (0.03);
- the mean dogs and cats per owning household with the PNS and AHS microdata, over ten times the
  count of households (0.05);
- Brazil's and the US's joint structure: the slope of the drawn log-odds on the microdata's, for
  each dimension, against the damping of 0.5 (0.3 to 0.7).
Names are read by hand (Milestone 5).

Usage, from the library root:
    python scripts/validate_pet.py [--tier lite] [--count 20000] [--cxx clang++]
Exits 1 when a check fails.
"""
import argparse
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from petgen_data import DERIVED, RESOURCES, SPECIES, logit, read_tsv  # noqa: E402

ANIMALS = ("dogs", "cats", "birds", "small_mammals", "fish", "reptiles")


def build_and_sample(tier, count, cxx):
    exe = ROOT / "build" / ("sample_pet.exe" if sys.platform == "win32" else "sample_pet")
    exe.parent.mkdir(exist_ok=True)
    subprocess.run([cxx, "-std=c++23", "-O2", "-DNDEBUG", "-I", str(ROOT), "-o", str(exe),
                    str(ROOT / "scripts" / "sample_pet.cpp")], check=True)
    out = ROOT / "build" / f"sample_pet_{tier}"
    subprocess.run([str(exe), str(RESOURCES / tier), str(count), str(out)], check=True)
    return {name: read_tsv(out / f"{name}.tsv") for name in ("pets", "homes", "counts", "breeds", "colours", "joint", "names")}


class Report:
    def __init__(self):
        self.failed = []

    def check(self, name, rows, tolerance, allowed=0):
        """rows: (label, drawn, target). Fails when more than `allowed` rows miss by more than
        `tolerance`; prints the largest gaps."""
        gaps = sorted(((abs(d - t), label, d, t) for label, d, t in rows), reverse=True)
        bad = [g for g in gaps if g[0] > tolerance]
        ok = len(bad) <= allowed
        worst = ", ".join(f"{label} {d:.3f}/{t:.3f}" for _, label, d, t in gaps[:4])
        print(f"{'ok  ' if ok else 'FAIL'} {name}: {len(rows)} compared, {len(bad)} beyond {tolerance}"
              f"{f' (allowed {allowed})' if allowed else ''}; largest: {worst}")
        if not ok:
            self.failed.append(name)

    @staticmethod
    def info(name, rows):
        gaps = sorted(((abs(d - t), label, d, t) for label, d, t in rows), reverse=True)
        mean_gap = sum(g[0] for g in gaps) / len(gaps) if gaps else 0.0
        worst = ", ".join(f"{label} {d:.3f}/{t:.3f}" for _, label, d, t in gaps[:4])
        print(f"info {name}: {len(rows)} compared, mean gap {mean_gap:.3f}; largest: {worst}")


def by_country(rows):
    return {r["country"]: {k: (float(v) if k != "country" else v) for k, v in r.items()} for r in rows}


def check_species(rep, tables, pets):
    rows = []
    for c in tables["countries"]:
        total = sum(float(c[a]) for a in ANIMALS)
        if total <= 0:
            continue
        for s, a in zip(SPECIES, ANIMALS):
            rows.append((f"{c['country_code']} {s}", pets[c["country_code"]][s], float(c[a]) / total))
    rep.check("species shares against countries.tsv", rows, 0.01)


def area_rates(tables):
    """The national rate the areas carry: the households' area mix times each area's rate."""
    countries = {c["country_code"]: c for c in tables["countries"]}
    out = defaultdict(dict)
    for a in tables["areas"]:
        c = countries[a["country_code"]]
        for target in ("dog_households", "cat_households", "other_households"):
            out[a["country_code"]][target] = (out[a["country_code"]].get(target, 0.0)
                                              + float(c[a["area"]]) * float(a[target]))
    return out


def check_households(rep, tables, homes):
    rates = area_rates(tables)
    rows = [(f"{cc} {t.split('_')[0]}", homes[cc][t], v) for cc, r in rates.items() for t, v in r.items()]
    rep.check("household rates against areas.tsv", rows, 0.015)
    surveys = defaultdict(list)
    for o in read_tsv(DERIVED / "observations.tsv"):
        if o["area"] == "all" and o["quantity"] == "households" and o["target"] in ("dog_households", "cat_households"):
            surveys[(o["country"], o["target"])].append(float(o["value"]))
    rows = [(f"{cc} {t.split('_')[0]}", homes[cc][t], sum(v) / len(v)) for (cc, t), v in sorted(surveys.items())
            if cc in homes]
    rep.info("household rates against the household surveys (the fit pools them)", rows)


def check_breeds(rep, tables, breeds):
    measured = defaultdict(dict)
    for r in tables["breed_shares"]:
        if r.get("evidence") == "measured":
            measured[(r["country_code"], r["species"])][r["breed_key"]] = float(r["share"])
    drawn = defaultdict(dict)
    for r in breeds:
        drawn[(r["country"], r["species"])][r["breed_key"]] = float(r["share"])
    classes, top = [], []
    for (cc, sp), shares in sorted(measured.items()):
        d = drawn[(cc, sp)]
        if sp == "dog":
            for k in ("mixed", "cross"):
                classes.append((f"{cc} {k}", d.get(k, 0.0), shares.get(k, 0.0)))
        named = sorted(((v, k) for k, v in shares.items() if k not in ("mixed", "cross")), reverse=True)[:20]
        top += [(f"{cc} {sp} {k}", d.get(k, 0.0), v) for v, k in named]
    rep.check("dog classes against breed_shares.tsv (measured)", classes, 0.01)
    rep.check("top 20 breeds against breed_shares.tsv (measured)", top, 0.01)


def register_ages(reg):
    years = reg["species"]["dog"].get("birth_years", {})
    total = sum(years.values())
    if not total:
        return None
    ages = {int(reg["year"]) - int(y): n for y, n in years.items()}
    mean = sum(a * n for a, n in ages.items()) / total
    over = sum(n for a, n in ages.items() if a > 10) / total
    return mean, over


def check_registers(rep, pets):
    regs = json.loads((DERIVED / "registers.json").read_text(encoding="utf-8"))
    z = register_ages(regs["zurich"])
    rep.check("dog mean age against Zurich", [("CH mean age", pets["CH"]["dog_age"], z[0])], 0.5)
    rep.check("dogs over 10 against Zurich", [("CH over 10", pets["CH"]["dog_over_10"], z[1])], 0.02)
    ny = register_ages(regs["nyc"])
    rep.info("dog age against New York's licences", [("US mean age", pets["US"]["dog_age"], ny[0]),
                                                     ("US over 10", pets["US"]["dog_over_10"], ny[1])])
    rows = []
    for name, reg in sorted(regs.items()):
        for sp in ("dog", "cat"):
            sex = reg["species"].get(sp, {}).get("sex")
            if not sex or sum(sex.values()) < 1000:
                continue
            rows.append((f"{name} {sp}", pets[reg["country"]][f"{sp}_female"],
                         sex.get("female", 0) / sum(sex.values())))
    rep.check("female share against the registers", rows, 0.03, allowed=len(rows) // 3)


def check_colours(rep, tables, colours, breeds):
    """Zurich's 20 commonest measured breeds and its mixed dogs, each drawn as a forced breed."""
    measured = defaultdict(dict)
    for r in tables["colours"]:
        if r["species"] == "dog" and r.get("evidence") == "measured":
            measured[r["breed_key"]][r["colour"]] = float(r["share"])
    drawn = defaultdict(dict)
    for r in colours:
        drawn[r["breed_key"]][r["colour"]] = float(r["count"])
    ch = sorted(((float(r["share"]), r["breed_key"]) for r in breeds
                 if r["country"] == "CH" and r["species"] == "dog" and r["breed_key"] in measured
                 and r["breed_key"] != "mixed"), reverse=True)[:20]
    rows = []
    for key in [k for _, k in ch] + (["mixed"] if "mixed" in measured else []):
        total = sum(drawn[key].values())
        target_total = sum(measured[key].values())
        for colour, share in measured[key].items():
            rows.append((f"{key} {colour}", drawn[key].get(colour, 0.0) / total, share / target_total))
    rep.check("colours of Zurich's commonest breeds against colours.tsv", rows, 0.03)


def check_counts(rep, counts):
    odds = json.loads((DERIVED / "odds.json").read_text(encoding="utf-8"))
    rows = []
    for cc in ("BR", "US"):
        for sp in ("dog", "cat"):
            rows.append((f"{cc} {sp}s per owner", counts[cc][f"{sp}s_per_owner"], odds[cc]["species"][sp]["mean_count"]))
    rep.check("animals per owning household against the microdata", rows, 0.05)


def check_names(rep, names_table, drawn):
    """Outside English a language's weights are shares of each sex's animals and the rest is
    named from English: each of the language's 20 commonest names, drawn with the language,
    species and sex forced, against its share plus the English share of the rest."""
    own = defaultdict(dict)
    english = defaultdict(dict)
    for r in names_table:
        for sex in ("female", "male"):
            w = float(r[f"weight_{sex}"])
            (english if r["language"] == "en" else own)[(r["language"], r["species"], sex)][r["name"]] = w
    counts = defaultdict(dict)
    for r in drawn:
        counts[(r["language"], r["species"], r["sex"])][r["name"]] = float(r["count"])
    rows = []
    for key, got in sorted(counts.items()):
        lang, sp, sex = key
        mine = own.get(key, {})
        cover = min(1.0, sum(mine.values()))
        en = english[("en", sp, sex)]
        en_total = sum(en.values())
        total = sum(got.values())
        expect = {n: (w / sum(mine.values()) * cover if mine else 0.0) for n, w in mine.items()}
        for n, w in en.items():
            expect[n] = expect.get(n, 0.0) + (1 - cover) * w / en_total
        for n, e in sorted(expect.items(), key=lambda x: -x[1])[:20]:
            rows.append((f"{lang} {sp} {sex} {n}", got.get(n, 0.0) / total, e))
    rep.check("names against names.tsv (own shares, the rest English)", rows, 0.005)


def check_joint(rep, joint):
    """Per country and species, the slope of the drawn log-odds (each value less the dimension's
    reference) on the microdata's undamped log-odds, through the origin."""
    odds = json.loads((DERIVED / "odds.json").read_text(encoding="utf-8"))
    groups = ("bird", "small_mammal", "fish", "reptile")
    br_dwelling = {"detached": "house", "flat_large": "flat", "informal": "other"}
    rows = []
    for cc in ("BR", "US"):
        drawn = defaultdict(dict)
        for r in joint:
            if r["country"] == cc:
                drawn[r["dimension"]][r["value"]] = r
        for sp in ("dog", "cat", "other"):
            members = [sp] if sp != "other" else [g for g in groups if g in odds[cc]["species"]]
            weights = [odds[cc]["species"][g]["rate"] for g in members]
            xs, ys = [], []
            for dim, values in drawn.items():
                ref = "detached" if dim == "dwelling" else next(iter(values))
                for value, r in values.items():
                    src_value = br_dwelling.get(value) if (cc == "BR" and dim == "dwelling") else value
                    src_ref = "house" if (cc == "BR" and dim == "dwelling") else ref
                    if value == ref or src_value is None:
                        continue
                    lo = [odds[cc]["species"][g]["odds"].get(dim, {}).get(src_value) for g in members]
                    lr = [odds[cc]["species"][g]["odds"].get(dim, {}).get(src_ref, 0.0) for g in members]
                    if any(x is None for x in lo):
                        continue
                    measured = sum(w * (a - b) for w, a, b in zip(weights, lo, lr)) / sum(weights)
                    xs.append(measured)
                    ys.append(logit(float(r[sp])) - logit(float(values[ref][sp])))
            slope = sum(x * y for x, y in zip(xs, ys)) / sum(x * x for x in xs)
            rows.append((f"{cc} {sp} ({len(xs)} values)", slope, 0.5))
    rep.check("joint structure: slope of the drawn log-odds on the microdata's", rows, 0.2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", default="lite")
    ap.add_argument("--count", type=int, default=20000)
    ap.add_argument("--cxx", default="clang++")
    args = ap.parse_args()

    tables = {name: read_tsv(RESOURCES / args.tier / f"{name}.tsv")
              for name in ("countries", "areas", "breed_shares", "colours", "names")}
    s = build_and_sample(args.tier, args.count, args.cxx)
    pets, homes = by_country(s["pets"]), by_country(s["homes"])
    print(f"{args.tier}: {args.count:,} pets of each kind and {args.count:,} households per country, "
          f"{len(pets)} countries")

    rep = Report()
    check_species(rep, tables, pets)
    check_households(rep, tables, homes)
    check_breeds(rep, tables, s["breeds"])
    check_registers(rep, pets)
    check_colours(rep, tables, s["colours"], s["breeds"])
    check_counts(rep, by_country(s["counts"]))
    check_joint(rep, s["joint"])
    check_names(rep, tables["names"], s["names"])
    if rep.failed:
        sys.exit("failed: " + "; ".join(rep.failed))
    print("validate_pet: all checks pass")


if __name__ == "__main__":
    main()
