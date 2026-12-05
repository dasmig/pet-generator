#!/usr/bin/env python3
"""Builds pet-generator's fourteen tables in both tiers (design sections 5, 7 and 8).

Reads raw_data/derived/ (covariates.tsv, predictions.tsv, model.json, odds.json, registers.json,
fci.json, observations.tsv), scripts/curated/*.tsv, the life tables in raw_data/life/, and the
sibling libraries' tables (property's countries, country-generator's codes and locales,
company's name cultures, name-generator's given names). Writes resources/{lite,full}/*.tsv.
Standard library only; the same inputs give the same bytes.

What each table is built from, in short (doc/data.md says it at length):
- countries: households = property's population / relationship's mean household size; the
  dog and cat household rates from fit_model.py (decision 17); animals = households x rate x
  dogs (cats) per owning household; the smaller groups from Brazil's and the US's microdata or
  FEDIAF's European ratios (curated/other_pets.tsv).
- areas: layer 2 of section 5.1: the rural offset fitted in fit_model.py, half of it in towns,
  centred per country on its own mix of areas so the national rate holds; the breed classes,
  small dogs and pedigree cats from the registers where measured, else from income; the place
  slope from Brazil's capitals and Canada's cities.
- ownership_odds: the PNS (Brazil) and AHS (US) odds averaged and damped by 0.5.
- counts: the microdata's count distributions tilted to each country's mean count.
- breeds: curated/breeds.tsv with the FCI group and country of origin.
- breed_shares: the registers (CH: Zürich; US: New York and Seattle; AU: SA DACO, Townsville,
  Adelaide), else the measured mix nearest in income within the region (modelled).
- crosses: the registers' two-breed rows and "X cross" labels; cross_name from the aliases.
- colours: Zürich's register for breeds with at least 50 dogs, else the standard's colours.
- life: VetCompass (dogs: Teng et al. 2022 Table 2; cats: Teng et al. 2024's open data).
- neuter: the measured figures and registers; elsewhere logit(share) linear in log income.
- names: the registers' names held by at least 3 animals (20 in lite), by language and sex.
- chips: curated/chip_rules.tsv, the EU rule from 2028, the ISO numeric codes.
- kinds: curated/kinds.tsv.
"""
import json
import math
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

from breed_labels import Mapper
from petgen_data import (AREAS, CAT_COLOURS, CURATED, DERIVED, DOG_COLOURS, DOG_SIZES, RAW,
                         SIBLINGS, inv_logit, logit, read_tsv, sibling, write_all_tiers,
                         write_table, xlsx_sheets)

LITE_DOG_BREEDS = 120
LITE_CAT_BREEDS = 30
NAME_MIN = {"full": 3, "lite": 20}
COLOUR_MIN_DOGS = 50
DAMPING = 0.5
TOWN_FRACTION = 0.5          # a town's offset as a share of the rural one
EU = ("AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU", "IE", "IT",
      "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK")
EU_RULE_YEAR = 2028
# Register pools per country (design 5.4): the classes, the breed mix, colours and names.
BREED_REGISTERS = {"CH": ("zurich",), "US": ("nyc", "seattle"), "AU": ("sa_daco", "townsville", "adelaide")}
# Kennel clubs (design 5.4): registrations of the last 15 years, aged by the dog life table,
# give a country's named-breed mix where no register does; its classes stay modelled.
KENNEL = {"JP": "jkc"}
KENNEL_YEARS = 15
NAME_REGISTERS = {"de": ("zurich",), "en": ("nyc", "seattle", "toronto", "adelaide", "sa_daco"), "fr": ("laval",)}
NAME_CULTURE = {"de": "german", "en": "american", "fr": "french", "pt": "brazilian", "es": "spanish",
                "ru": "russian", "hi": "indian"}
# The registers whose ranked names give a published list's rank shape: sexed, single-year
# stocks (Zürich's names are pooled over years, Toronto's are a top 100, the Australian
# councils' are small or top-only).
RANK_REGISTERS = {"dog": ("laval", "nyc"), "cat": ("laval", "seattle")}
RANK_DEPTH = 20
# Cat crosses: a "Ragdoll Cross" is a domestic cat of the parent's coat.
LONGHAIR_CATS = {"ragdoll", "persian", "maine_coon", "norwegian_forest_cat", "birman", "siberian",
                 "turkish_angora", "balinese", "somali", "domestic_longhair"}
# The low-income end of the class model: dog-ecology sites, where nearly all dogs are local
# (design 5.4), and the cat fancies' absence.
LOW_CLASSES = {"named": 0.04, "cross": 0.01, "mixed": 0.95}
LOW_PEDIGREE = 0.01
# Village and local dogs are mostly medium-sized; the share of small dogs among mixed dogs runs
# from this at the sites to the registers' size hints, by the same income position.
LOW_MIXED_SMALL = 0.1
# A region with no measured breed mix borrows the nearest one in income from this region.
REFERENCE_REGION = {"Latin America": "Northern America", "Africa": "Europe"}
# Place slope (logits per log population): Brazil's capitals against the rest of their
# metropolitan regions (PNS) and Canada's largest CMAs against its smallest (HES 2023). The
# population ratios are the places' typical sizes: capitals about 1.5 million against
# municipalities of about 60,000; Toronto and Vancouver CMAs (6.2 and 2.6 million) against
# Saint John and Sherbrooke (130,000 and 227,000).
PLACE_PAIRS = (  # (country, species, larger place, smaller place, ln population ratio)
    ("BR", "dog", "place:state capitals", "place:rest of metropolitan regions", math.log(1.5e6 / 6e4)),
    ("BR", "cat", "place:state capitals", "place:rest of metropolitan regions", math.log(1.5e6 / 6e4)),
    ("CA", "cat", ("place:Toronto", "place:Vancouver"), ("place:Saint John", "place:Sherbrooke"),
     (math.log(6.2e6) + math.log(2.6e6) - math.log(1.3e5) - math.log(2.27e5)) / 2),
)
# Manufacturer prefixes (ICAR codes) where no country code is used; curated, read against
# ICAR's list in Milestone 5.
MANUFACTURER_MIX = {"900": 0.2, "941": 0.1, "956": 0.1, "977": 0.1, "981": 0.2, "982": 0.1, "985": 0.2}
MANUFACTURER_MIX_NA = {"900": 0.2, "981": 0.3, "982": 0.1, "985": 0.4}
COUNTRY_CODE_SHARE = 0.9     # the rest: imported animals and old chips, manufacturer codes
CHIP_RATE_AFTER = 0.9
CHIP_RATE_BEFORE = {"High income": 0.4, "Upper middle income": 0.15, "Lower middle income": 0.05,
                    "Low income": 0.02}
# Neutering by age, as a share of the adult rate: none before six months.
NEUTER_BANDS = (("0", 0.0, 0.5, 0.02), ("0.5", 0.5, 1.0, 0.5), ("1", 1.0, 2.0, 0.85), ("2", 2.0, None, 1.0))
FOUR_PLUS_MEAN = 4.6         # mean count in the 4-or-more class (the microdata cap at 4+)


# ---------------------------------------------------------------------------------- inputs

def load_json(name):
    return json.loads((DERIVED / name).read_text(encoding="utf-8"))


def by_country(rows, key="country_code"):
    return {r[key]: r for r in rows}


class Inputs:
    def __init__(self):
        self.cov = by_country(read_tsv(DERIVED / "covariates.tsv"), "country")
        self.pred = by_country(read_tsv(DERIVED / "predictions.tsv"), "country")
        self.model = load_json("model.json")
        self.odds = load_json("odds.json")
        self.registers = load_json("registers.json")
        self.kennel = load_json("kennel.json")
        self.fci = load_json("fci.json")
        self.obs = read_tsv(DERIVED / "observations.tsv")
        self.studies = read_tsv(CURATED / "studies.tsv")
        self.mapper = Mapper(self.fci)
        self.breeds = {r["breed_key"]: r for r in read_tsv(CURATED / "breeds.tsv")}
        self.property = by_country(read_tsv(sibling("property-generator", "full", "countries.tsv")))
        self.country = by_country(read_tsv(sibling("country-generator", "full", "countries.tsv")), "cca2")
        self.company = by_country(read_tsv(sibling("company-generator", "full", "countries.tsv")))
        self.locales = read_tsv(sibling("country-generator", "full", "locales.tsv"))
        self.codes = sorted(self.cov)


def main_language(inp, code):
    best = None
    for r in inp.locales:
        if r["country"] == code and (best is None or float(r["share"] or 0) > float(best["share"] or 0)):
            best = r
    return best["language"] if best else "en"


# --------------------------------------------------------------------------- the registers

def register_classes(inp, regs, species):
    """Counts per class key over the registers: breed keys, 'cross', 'mixed' (dogs) or the
    domestic classes (cats); and the cross pairs."""
    shares, pairs = Counter(), Counter()
    for reg in regs:
        r = inp.registers[reg]
        e = r["species"].get(species)
        if not e:
            continue
        for pair, n in e.get("breeds", {}).items():
            kind, a, b = classify(inp, species, pair, r["country"])
            if kind is None:
                continue
            if kind == "cross":
                shares["cross"] += n
                pairs[(a, b)] += n
            elif kind == "breed":
                shares[a] += n
            else:
                shares[kind] += n
    return shares, pairs


def classify(inp, species, pair, country):
    """(kind, breed_a, breed_b) of a register's 'primary|secondary' label pair."""
    labels = [x for x in pair.split("|") if x]
    if not labels:
        return (None, "", "")
    maps = [inp.mapper.map(species, x, country) for x in dict.fromkeys(labels)]
    maps = [m for m in maps if m and m[0] != "unknown"]
    if not maps:
        return (None, "", "")
    if species == "cat":
        m = maps[0]
        if m[0] == "breed":
            return ("breed", m[1], "")
        if m[0] == "cross":
            return ("domestic_longhair" if m[1] in LONGHAIR_CATS else "domestic_shorthair", "", "")
        return (m[0], "", "")
    named = []
    for m in maps:
        if m[0] == "breed":
            named.append(m[1])
        elif m[0] == "cross":
            named += [m[1], m[2]]
    named = list(dict.fromkeys(x for x in named if x and x != "mixed"))
    any_mixed = any(m[0] == "mixed" or (m[0] == "cross" and "mixed" in (m[1], m[2])) for m in maps)
    if len(named) >= 2:
        return ("cross",) + tuple(sorted(named[:2]))
    if len(named) == 1:
        return ("cross", named[0], "mixed") if any_mixed else ("breed", named[0], "")
    return ("mixed", "", "")


def mixed_sizes(inp):
    """Size of mixed dogs from the registers' size hints (Seattle's mixed-breed sizes, the
    terrier and retriever types): animals per size."""
    sizes = Counter()
    for reg, r in inp.registers.items():
        for pair, n in r["species"].get("dog", {}).get("breeds", {}).items():
            for label in pair.split("|"):
                m = inp.mapper.map("dog", label, r["country"]) if label else None
                if m and m[0] == "mixed" and m[3]:
                    sizes[m[3]] += n
    return sizes


# ------------------------------------------------------------------------------- countries

def households(inp, code):
    return float(inp.property[code]["population"]) / float(inp.cov[code]["household_size"])


def area_mix(inp, code):
    p = inp.property[code]
    return {a: float(p[a]) for a in AREAS}


def mean_counts(inp):
    """Dogs (cats) per owning household per country: the microdata (BR, US), the sites' mean for
    dogs, else the microdata's mean; with the source distribution to tilt."""
    out = {}
    pooled = {}
    for sp in ("dog", "cat"):
        dists = [inp.odds[s]["species"][sp]["counts"] for s in sorted(inp.odds) if "counts" in inp.odds[s]["species"].get(sp, {})]
        pooled[sp] = {k: sum(d[k] for d in dists) / len(dists) for k in ("1", "2", "3", "4plus")}
    site_dogs = defaultdict(list)
    for s in inp.studies:
        if s["dogs_per_owning_household"]:
            site_dogs[s["country"]].append(float(s["dogs_per_owning_household"]))
    for code in inp.codes:
        for sp in ("dog", "cat"):
            if code in inp.odds and sp in inp.odds[code]["species"] and "counts" in inp.odds[code]["species"][sp]:
                e = inp.odds[code]["species"][sp]
                dist = dict(e["counts"])
                dist["mean_4plus"] = four_plus_mean(dist, e["mean_count"])
                out[(code, sp)] = (dist_mean(dist), dist, "measured", f"{code} household microdata")
            elif sp == "dog" and code in site_dogs:
                m = sum(site_dogs[code]) / len(site_dogs[code])
                out[(code, sp)] = (m, tilt(pooled[sp], m), "modelled",
                                   f"dog-ecology sites' mean ({len(site_dogs[code])})")
            else:
                m = dist_mean(pooled[sp])
                out[(code, sp)] = (m, pooled[sp], "modelled", "the BR and US microdata's mean")
    return out


def dist_mean(d):
    return d["1"] + 2 * d["2"] + 3 * d["3"] + d.get("mean_4plus", FOUR_PLUS_MEAN) * d["4plus"]


def four_plus_mean(dist, mean_count):
    """The mean count in the 4-or-more class that gives the source's mean, where it is above
    FOUR_PLUS_MEAN; a source below it records '4 or more' as 4 (AHS), so FOUR_PLUS_MEAN stands."""
    own = (mean_count - dist["1"] - 2 * dist["2"] - 3 * dist["3"]) / dist["4plus"] if dist["4plus"] else 0.0
    return round(max(own, FOUR_PLUS_MEAN), 2)


def tilt(dist, target):
    """dist reweighted by exp(theta k) so its mean is target (bisection on theta)."""
    ks = (("1", 1), ("2", 2), ("3", 3), ("4plus", FOUR_PLUS_MEAN))
    target = min(max(target, 1.0001), FOUR_PLUS_MEAN - 0.01)

    def shifted(t):
        w = {k: dist[k] * math.exp(t * x) for k, x in ks}
        s = sum(w.values())
        return {k: v / s for k, v in w.items()}

    lo, hi = -20.0, 20.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if dist_mean(shifted(mid)) < target:
            lo = mid
        else:
            hi = mid
    return shifted((lo + hi) / 2)


def other_groups(inp):
    """Animals of the smaller groups per country: households x rate for BR and US (one animal
    per owning household), else (dogs + cats) x the region's ratio."""
    groups = ("bird", "small_mammal", "fish", "reptile")
    ratios = {r["region"]: {g: float(r[g]) for g in groups} for r in read_tsv(CURATED / "other_pets.tsv")}
    own = {}
    for code in sorted(inp.odds):
        e = inp.odds[code]["species"]
        dogs_cats = (e["dog"]["rate"] * dist_mean(e["dog"]["counts"]) + e["cat"]["rate"] * dist_mean(e["cat"]["counts"]))
        own[code] = {g: e[g]["rate"] / dogs_cats for g in groups if g in e}
    us, br = own["US"], own["BR"]
    ratios["Northern America"] = dict(us)
    ratios["Latin America"] = {g: br.get(g, us[g]) for g in groups}
    eu = ratios["Europe"]
    world = {g: (eu[g] + ratios["Northern America"][g] + ratios["Latin America"][g]) / 3 for g in groups}
    return own, ratios, world


def build_countries(inp, counts):
    own, ratios, world = other_groups(inp)
    rows = []
    for code in inp.codes:
        hh = households(inp, code)
        p = inp.pred[code]
        mix = area_mix(inp, code)
        dogs = hh * float(p["dog_kept"]) * counts[(code, "dog")][0]
        cats = hh * float(p["cat_kept"]) * counts[(code, "cat")][0]
        region = inp.cov[code]["region"]
        if code in own:
            ratio = {g: own[code].get(g, ratios[region][g]) for g in own[code] | ratios[region]}
            other_ev, other_src = "measured", f"{code} household microdata, one animal per owning household"
        else:
            ratio = ratios.get(region, world)
            other_ev = "modelled"
            other_src = ("FEDIAF 2022 European ratios to dogs and cats" if region == "Europe" else
                         f"{region} ratios to dogs and cats" if region in ratios else "the mean of the European, US and Brazilian ratios")
        lang = main_language(inp, code)
        rows.append({
            "country_code": code, "households": round(hh), **{a: mix[a] for a in AREAS},
            "dogs": round(dogs), "cats": round(cats),
            "birds": round((dogs + cats) * ratio["bird"]), "small_mammals": round((dogs + cats) * ratio["small_mammal"]),
            "fish": round((dogs + cats) * ratio["fish"]), "reptiles": round((dogs + cats) * ratio["reptile"]),
            "name_language": lang if lang in name_languages() else "en",
            "name_culture": inp.company[code]["culture"] if code in inp.company else "american",
            "subregion": inp.cov[code]["subregion"],
            "dog_evidence": evidence(p["dog_evidence"]), "cat_evidence": evidence(p["cat_evidence"]),
            "other_evidence": other_ev,
            "source": f"households: property-generator population / relationship-generator household size; "
                      f"dogs {p['dog_evidence']}, cats {p['cat_evidence']} (fit_model.py, decision 17); "
                      f"counts per owning household: {counts[(code, 'dog')][3]}; smaller groups: {other_src}",
        })
    return rows


def evidence(fit_evidence):
    return "measured" if fit_evidence == "survey" else "modelled"


# ----------------------------------------------------------------------------------- areas

def centred(national, mix, offsets):
    """Per-area rates: logit(national) + offset - c, with c so the mix-weighted mean is national."""
    base = logit(national)
    lo, hi = -10.0, 10.0
    for _ in range(200):
        c = (lo + hi) / 2
        mean = sum(mix[a] * inv_logit(base + offsets[a] - c) for a in AREAS)
        if mean > national:
            lo = c
        else:
            hi = c
    c = (lo + hi) / 2
    return {a: inv_logit(base + offsets[a] - c) for a in AREAS}


def place_slopes(inp):
    obs = defaultdict(list)
    for o in inp.obs:
        obs[(o["country"], o["area"], o["target"].split("_")[0])].append(float(o["value"]))
    slopes = defaultdict(list)
    for country, sp, big, small, ln_ratio in PLACE_PAIRS:
        big, small = (big,) if isinstance(big, str) else big, (small,) if isinstance(small, str) else small
        lb = sum(logit(obs[(country, b, sp)][0]) for b in big) / len(big)
        ls = sum(logit(obs[(country, s, sp)][0]) for s in small) / len(small)
        slopes[sp].append((lb - ls) / ln_ratio)
    return {sp: sum(v) / len(v) for sp, v in slopes.items()}


def class_model(inp, measured):
    """Breed classes (and pedigree cats) by log income between the sites' local dogs and the
    registers' countries, linear on the logit scale; measured countries keep theirs."""
    inc = {c: float(inp.cov[c]["ln_income"]) for c in inp.codes}
    low_inc = sorted(inc[s["country"]] for s in inp.studies if s["country"] in inc)
    low = low_inc[len(low_inc) // 2]
    high = sum(inc[c] for c in measured) / len(measured)
    out = {}
    for code in inp.codes:
        t = min(max((inc[code] - low) / (high - low), 0.0), 1.0)
        out[code] = t
    return out, low, high


def build_breed_mix(inp):
    """Measured class shares and breed mixes per country and species, and the cross pairs."""
    mixes, crosses = {}, {"dog": Counter(), "cat": Counter()}
    for code, regs in BREED_REGISTERS.items():
        for sp in ("dog", "cat"):
            shares, pairs = register_classes(inp, regs, sp)
            if sum(shares.values()) < 1000:
                continue
            total = sum(shares.values())
            mixes[(code, sp)] = ({k: v / total for k, v in shares.items()}, regs, total)
            crosses[sp].update(pairs)
    return mixes, crosses


def kennel_mixes(inp, life):
    """{(country, 'dog'): (named-breed shares, source)}: each year's registrations times the
    survival to the latest year's end."""
    s = [r["survival"] for r in life if r["species"] == "dog" and r["size"] == "all"]
    out = {}
    for code, club in KENNEL.items():
        k = inp.kennel[club]
        years = sorted(k["years"], key=int)[-KENNEL_YEARS:]
        last = int(years[-1])
        stock = Counter()
        for y in years:
            age = last - int(y)
            for breed, n in k["years"][y].items():
                stock[breed] += n * s[min(age, len(s) - 1)]
        total = sum(stock.values())
        out[(code, "dog")] = ({b: v / total for b, v in stock.items()},
                              f"{k['source']}, {years[0]}-{years[-1]}, aged by VetCompass survival; classes modelled")
    return out


def classes_of(mix, species):
    if species == "dog":
        named = sum(v for k, v in mix.items() if k not in ("cross", "mixed"))
        return {"named": named, "cross": mix.get("cross", 0.0), "mixed": mix.get("mixed", 0.0)}
    pedigree = sum(v for k, v in mix.items() if not k.startswith("domestic_"))
    return {"pedigree": pedigree}


def small_share(inp, mix, msizes, t):
    """Share of small dogs (toy and small) over named breeds and over crosses and mixed dogs,
    whose small share runs from LOW_MIXED_SMALL to the registers' size hints by income (t)."""
    total_m = sum(msizes.values())
    hinted = msizes.get("small", 0) / total_m if total_m else 0.3
    mixed_small = (1 - t) * LOW_MIXED_SMALL + t * hinted
    s = 0.0
    for k, v in mix.items():
        if k == "mixed":
            s += v * mixed_small
        elif k == "cross":
            s += v * mixed_small
        elif k in inp.breeds and inp.breeds[k]["size"] in ("toy", "small"):
            s += v
    return s


def nearest_mix(inp, code, species, mixes):
    """The measured country nearest in income within the region, else within the region
    REFERENCE_REGION names, else in the world."""
    cands = [c for (c, sp) in mixes if sp == species]
    inc = float(inp.cov[code]["ln_income"])
    region = inp.cov[code]["region"]
    same = [c for c in cands if inp.cov[c]["region"] == region]
    near = [c for c in cands if inp.cov[c]["region"] == REFERENCE_REGION.get(region)]
    pool = same or near or cands
    return min(pool, key=lambda c: (abs(float(inp.cov[c]["ln_income"]) - inc), c))


def interp_classes(t, high, species):
    if species == "dog":
        out = {k: inv_logit((1 - t) * logit(LOW_CLASSES[k]) + t * logit(high[k])) for k in LOW_CLASSES}
        s = sum(out.values())
        return {k: v / s for k, v in out.items()}
    return {"pedigree": inv_logit((1 - t) * logit(LOW_PEDIGREE) + t * logit(high["pedigree"]))}


def build_shares(inp, mixes, kennel):
    """breed_shares rows per country and species: the measured mix, a kennel club's aged mix
    scaled to the modelled classes, or the nearest measured country's named-breed mix scaled
    likewise. Returns the rows, the classes and the final mix per country and species."""
    measured = sorted({c for (c, sp) in mixes})
    references = dict(mixes)
    for key, (named, src) in kennel.items():
        references[key] = (named, (src,), 0)
    t, _, _ = class_model(inp, measured)
    high = {}
    for sp in ("dog", "cat"):
        cl = [classes_of(mixes[(c, s)][0], sp) for (c, s) in sorted(mixes) if s == sp]
        high[sp] = {k: sum(x[k] for x in cl) / len(cl) for k in cl[0]}
    rows, classes, finals = [], {}, {}
    for code in inp.codes:
        for sp in ("dog", "cat"):
            if (code, sp) in mixes:
                mix, regs, total = mixes[(code, sp)]
                ev, src = "measured", f"registers: {', '.join(regs)} ({total} animals)"
                cls = classes_of(mix, sp)
            elif (code, sp) in kennel:
                named, src = kennel[(code, sp)]
                cls = interp_classes(t[code], high[sp], sp)
                mix = {b: v * cls["named"] for b, v in named.items()}
                mix["cross"], mix["mixed"] = cls["cross"], cls["mixed"]
                ev = "measured"
            else:
                ref = nearest_mix(inp, code, sp, references)
                ref_mix = references[(ref, sp)][0]
                cls = interp_classes(t[code], high[sp], sp)
                mix = rescale(ref_mix, cls, sp)
                ev, src = "modelled", (f"classes by log income between the dog-ecology sites and the "
                                       f"registers' countries; breed mix of {ref}")
            classes[(code, sp)] = cls
            finals[(code, sp)] = mix
            for k, v in sorted(mix.items(), key=lambda kv: (-kv[1], kv[0])):
                rows.append({"country_code": code, "species": sp, "breed_key": k, "share": v,
                             "evidence": ev, "source": src})
    return rows, classes, finals


def rescale(ref_mix, cls, species):
    if species == "dog":
        named = {k: v for k, v in ref_mix.items() if k not in ("cross", "mixed")}
        s = sum(named.values())
        out = {k: v / s * cls["named"] for k, v in named.items()}
        out["cross"], out["mixed"] = cls["cross"], cls["mixed"]
        return out
    ped = {k: v for k, v in ref_mix.items() if not k.startswith("domestic_")}
    dom = {k: v for k, v in ref_mix.items() if k.startswith("domestic_")}
    sp_, sd = sum(ped.values()), sum(dom.values())
    out = {k: v / sp_ * cls["pedigree"] for k, v in ped.items()}
    out.update({k: v / sd * (1 - cls["pedigree"]) for k, v in dom.items()})
    return out


def drop_tiny(rows, digits, group):
    """Rows whose share rounds to zero at `digits` are dropped and their group renormalised."""
    floor = 10 ** -digits
    kept = [r for r in rows if r["share"] >= floor]
    totals = defaultdict(float)
    for r in kept:
        totals[tuple(r[g] for g in group)] += r["share"]
    return [dict(r, share=r["share"] / totals[tuple(r[g] for g in group)]) for r in kept]


def lite_shares(rows):
    """Top 120 dog and 30 cat breeds per country; the rest of the named (pedigree) share is
    spread over the kept breeds, so the classes hold."""
    out = []
    groups = defaultdict(list)
    for r in rows:
        groups[(r["country_code"], r["species"])].append(r)
    for (code, sp), rs in groups.items():
        keep_n = LITE_DOG_BREEDS if sp == "dog" else LITE_CAT_BREEDS
        classes = [r for r in rs if r["breed_key"] in ("cross", "mixed") or r["breed_key"].startswith("domestic_")]
        named = sorted((r for r in rs if r not in classes), key=lambda r: (-r["share"], r["breed_key"]))
        kept = named[:keep_n]
        total, kept_total = sum(r["share"] for r in named), sum(r["share"] for r in kept)
        for r in kept:
            out.append(dict(r, share=r["share"] * total / kept_total))
        out += classes
    out.sort(key=lambda r: (r["country_code"], r["species"], -r["share"], r["breed_key"]))
    return out


def build_areas(inp, counts, classes, finals):
    off = inp.model["settlement_offsets"]
    slopes = place_slopes(inp)
    msizes = mixed_sizes(inp)
    own, ratios, world = other_groups(inp)
    position, _, _ = class_model(inp, sorted(BREED_REGISTERS))
    rows = []
    for code in inp.codes:
        p = inp.pred[code]
        mix = area_mix(inp, code)
        rates = {}
        for sp in ("dog", "cat"):
            o = {"city": 0.0, "town": TOWN_FRACTION * off[sp], "rural": off[sp]}
            rates[sp] = centred(float(p[f"{sp}_kept"]), mix, o)
        region = inp.cov[code]["region"]
        ratio = own.get(code) or ratios.get(region, world)
        ratio = {g: ratio.get(g, (ratios.get(region) or world)[g]) for g in ("bird", "small_mammal", "fish", "reptile")}
        dc = classes[(code, "dog")]
        small = small_share(inp, finals[(code, "dog")], msizes, position[code])
        for a in AREAS:
            dogs = rates["dog"][a] * counts[(code, "dog")][0]
            cats = rates["cat"][a] * counts[(code, "cat")][0]
            others = {g: (dogs + cats) * ratio[g] for g in ratio}
            total = dogs + cats + sum(others.values())
            other_hh = 1 - math.prod(1 - min(v, 0.9) for v in others.values())
            rows.append({
                "country_code": code, "area": a,
                "dog_households": rates["dog"][a], "cat_households": rates["cat"][a],
                "other_households": other_hh,
                "pets_per_household": total,
                "dog": dogs / total, "cat": cats / total, "bird": others["bird"] / total,
                "small_mammal": others["small_mammal"] / total, "fish": others["fish"] / total,
                "reptile": others["reptile"] / total,
                "named": dc["named"], "cross": dc["cross"], "mixed": dc["mixed"],
                "small_dogs": small, "pedigree_cats": classes[(code, "cat")]["pedigree"],
                "place_slope_dog": slopes["dog"], "place_slope_cat": slopes["cat"],
                "evidence": "modelled",
            })
    return rows, slopes


# ---------------------------------------------------------------------------- odds, counts

def build_odds(inp):
    """Average of the sources' log-odds per dimension and value, damped; dwelling values are
    property's types (Brazil's house, flat and other spread over them)."""
    br_dwelling = {"detached": "house", "semi_detached": "house", "flat_small": "flat",
                   "flat_large": "flat", "informal": "other", "other": "other"}
    groups = ("bird", "small_mammal", "fish", "reptile")
    rows = []
    for target in ("dog", "cat", "other"):
        collected = defaultdict(list)
        for src in sorted(inp.odds):
            e = inp.odds[src]["species"]
            members = [target] if target != "other" else [g for g in groups if g in e]
            if not members:
                continue
            weights = [e[g]["rate"] for g in members]
            for dim in ("dwelling", "size", "children", "age", "dog"):
                values = set()
                for g in members:
                    values |= set(e[g]["odds"].get(dim, {}))
                if not values:
                    continue
                if dim == "dwelling":
                    keys = br_dwelling if src == "BR" else {v: v for v in values}
                    for value, from_ in keys.items():
                        lo = [e[g]["odds"]["dwelling"].get(from_) for g in members]
                        if all(x is not None for x in lo):
                            collected[(dim, value)].append(sum(w * x for w, x in zip(weights, lo)) / sum(weights))
                    continue
                for value in values:
                    lo = [e[g]["odds"][dim].get(value) for g in members]
                    if all(x is not None for x in lo):
                        collected[(dim, value)].append(sum(w * x for w, x in zip(weights, lo)) / sum(weights))
        if target == "dog":
            collected = {k: v for k, v in collected.items() if k[0] != "dog"}
        mix = household_mix(inp, br_dwelling)
        for (dim, value), xs in sorted(collected.items()):
            rows.append({"species": target, "dimension": dim, "value": value,
                         "log_odds": DAMPING * sum(xs) / len(xs),
                         "share": mix.get(dim, {}).get(value, "")})
    return rows


def household_mix(inp, br_dwelling):
    """The sources' household shares per dimension and value, averaged over the sources that
    have the value and normalised per dimension; Brazil's house, flat and other are spread
    evenly over the types they stand for. The 'dog' dimension has none: the runtime uses the
    household's own chance of a dog."""
    collected = defaultdict(list)
    for src in sorted(inp.odds):
        mix = inp.odds[src]["shares"]
        for dim, values in mix.items():
            if dim == "dwelling" and src == "BR":
                for value, from_ in br_dwelling.items():
                    n = sum(1 for f in br_dwelling.values() if f == from_)
                    collected[(dim, value)].append(values.get(from_, 0.0) / n)
                continue
            for value, share in values.items():
                collected[(dim, value)].append(share)
    means = {k: sum(v) / len(v) for k, v in collected.items()}
    out = defaultdict(dict)
    for (dim, value), m in means.items():
        out[dim][value] = m
    for dim, values in out.items():
        total = sum(values.values())
        for value in values:
            values[value] = round(values[value] / total, 4)
    return out


def build_counts(inp, counts):
    rows = []
    for code in inp.codes:
        for a in AREAS:
            for sp in ("dog", "cat"):
                mean, dist, ev, _ = counts[(code, sp)]
                d = dist if ev == "measured" else tilt(dist, mean)
                rows.append({"country_code": code, "area": a, "species": sp, "n1": d["1"], "n2": d["2"],
                             "n3": d["3"], "n4plus": d["4plus"],
                             "mean_4plus": dist.get("mean_4plus", FOUR_PLUS_MEAN), "evidence": ev})
    return rows


# ----------------------------------------------------------------------- breeds and crosses

def build_breeds(inp):
    rows = []
    for key, b in sorted(inp.breeds.items(), key=lambda kv: (kv[1]["species"], kv[0])):
        f = inp.fci.get(b["fci"]) if b["fci"] else None
        rows.append({"breed_key": key, "species": b["species"], "name": b["name"], "fci": b["fci"],
                     "size": b["size"], "group": f["group"] if f else "",
                     "colours": b["colours"], "origin": f["country"] if f else "",
                     "aliases": b["aliases"]})
    return rows


def cross_names(inp):
    names = {}
    for (sp, n, c), (kind, a, b, _) in sorted(inp.mapper.aliases.items()):
        if kind == "cross" and b != "mixed" and not c:
            pair = tuple(sorted((a, b)))
            label = next(r["label"] for r in read_tsv(CURATED / "breed_aliases.tsv")
                         if r["species"] == sp and r["breed_key"] == a and r["breed_b"] == b and not r["country"])
            if "cross" not in label.lower() and " " not in label:
                names.setdefault((sp, pair), label)
    return names


def build_crosses(inp, crosses, minimum):
    names = cross_names(inp)
    rows = []
    for sp in ("dog",):
        pairs = {k: v for k, v in crosses[sp].items() if v >= minimum}
        total = sum(pairs.values())
        for (a, b), n in sorted(pairs.items(), key=lambda kv: (-kv[1], kv[0])):
            rows.append({"species": sp, "breed_a": a, "breed_b": b, "share": n / total,
                         "cross_name": names.get((sp, tuple(sorted((a, b)))), "")})
    return rows


# ---------------------------------------------------------------------------------- colours

def build_colours(inp):
    aliases = {r["label"].lower(): r["colour"] for r in read_tsv(CURATED / "colour_aliases.tsv")}
    z = inp.registers["zurich"]
    measured = defaultdict(Counter)
    for label, cols in z["colours"]["dog"]["by_breed"].items():
        m = inp.mapper.map("dog", label, "CH")
        if not m:
            continue
        key = m[1] if m[0] == "breed" else "mixed" if m[0] == "mixed" else None
        if key is None:
            continue
        for c, n in cols.items():
            col = aliases.get(c.lower(), "unknown")
            if col != "unknown":
                measured[key][col] += n
    rows = []
    for key, b in sorted(inp.breeds.items(), key=lambda kv: (kv[1]["species"], kv[0])):
        rows += colour_rows(b["species"], key, measured.get(key), b["colours"].split(";"))
    rows += colour_rows("dog", "mixed", measured.get("mixed"), list(DOG_COLOURS))
    rows += colour_rows("cat", "domestic", None, [c for c in CAT_COLOURS if c not in ("colourpoint", "brown")])
    return rows


def colour_rows(species, key, counts, standard):
    if counts and sum(counts.values()) >= COLOUR_MIN_DOGS:
        total = sum(counts.values())
        kept = {c: n for c, n in counts.items() if n / total >= 0.01}
        s = sum(kept.values())
        shares, ev = {c: n / s for c, n in kept.items()}, "measured"
    else:
        shares, ev = {c: 1 / len(standard) for c in standard}, "standard"
    out = []
    for c, v in sorted(shares.items(), key=lambda kv: (-kv[1], kv[0])):
        female = 0.5
        if species == "cat":
            female = {"tortoiseshell": 0.9997, "calico": 0.9997, "ginger": 0.25, "ginger_white": 0.25}.get(c, 0.5)
        out.append({"species": species, "breed_key": key, "colour": c, "share": v,
                    "female_share": female, "evidence": ev})
    return out


# --------------------------------------------------------------------------------- life

def life_tables():
    rows = []
    t = ET.parse(RAW / "life" / "teng2022_dogs.xml")
    table = next(tw for tw in t.iter("table-wrap") if tw.get("id") == "Tab2")
    lx = []
    for tr in table.iter("tr"):
        cells = ["".join(c.itertext()).strip() for c in tr]
        if cells and re.match(r"^\d", cells[0]):
            lx.append(int(cells[2].replace(",", "")))
    for age, n in enumerate(lx):
        rows.append({"species": "dog", "size": "all", "age": age, "survival": n / lx[0],
                     "source": "VetCompass, Teng et al. 2022 (Sci Rep 12:6415), Table 2; 30,563 dogs"})
    rows.append({"species": "dog", "size": "all", "age": len(lx), "survival": 0.0,
                 "source": "VetCompass, Teng et al. 2022 (Sci Rep 12:6415), Table 2; 30,563 dogs"})
    sheet = next(iter(xlsx_sheets(RAW / "life" / "vetcompass_cat_lifetable.xlsx").values()))
    ages = [float(r[4]) for r in sheet[1:] if len(r) > 4 and r[4]]
    top = int(max(ages)) + 1
    for age in range(top + 1):
        rows.append({"species": "cat", "size": "all", "age": age,
                     "survival": sum(1 for a in ages if a >= age) / len(ages),
                     "source": f"VetCompass, Teng et al. 2024 (JFMS), open data; {len(ages):,} cats"})
    return rows


def stationary_weights(life, species):
    """Share of living animals per neuter band (stationary population: survival integrated)."""
    s = [r["survival"] for r in life if r["species"] == species]

    def alive(a, b):
        total, x = 0.0, a
        step = 0.05
        while x < (b if b is not None else len(s) - 1):
            i = int(x)
            total += s[min(i, len(s) - 1)] * step
            x += step
        return total
    w = {band: alive(lo, hi) for band, lo, hi, _ in NEUTER_BANDS}
    t = sum(w.values())
    return {k: v / t for k, v in w.items()}


# ---------------------------------------------------------------------------------- neuter

def build_neuter(inp, life):
    figures = defaultdict(dict)   # (country, species) -> {sex: (share, weight, evidence, source)}
    for r in read_tsv(CURATED / "neuter.tsv"):
        figures[(r["country"], r["species"])][r["sex"]] = (float(r["share"]), float(r["weight"]), r["evidence"], r["source"])
    reg_pool = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for reg, r in sorted(inp.registers.items()):
        for sp, e in r["species"].items():
            for sex, (yes, total) in e.get("neuter", {}).items():
                reg_pool[(r["country"], sp)][sex][0] += yes
                reg_pool[(r["country"], sp)][sex][1] += total
    for key, sexes in reg_pool.items():
        if key not in figures:
            for sex, (yes, total) in sexes.items():
                figures[key][sex] = (yes / total, 0.5, "measured", "registers (SA DACO, Townsville), all ages")
    fits = {}
    for sp in ("dog", "cat"):
        pts = []
        for (c, s), sexes in figures.items():
            if s == sp and c in inp.cov:
                share = sum(v[0] for v in sexes.values()) / len(sexes)
                w = max(v[1] for v in sexes.values())
                pts.append((float(inp.cov[c]["ln_income"]), logit(min(max(share, 0.01), 0.99)), w))
        sw = sum(w for _, _, w in pts)
        mx = sum(w * x for x, _, w in pts) / sw
        my = sum(w * y for _, y, w in pts) / sw
        sxx = sum(w * (x - mx) ** 2 for x, _, w in pts)
        b = sum(w * (x - mx) * (y - my) for x, y, w in pts) / sxx if sxx > 0 else 0.0
        fits[sp] = (my - b * mx, b, len(pts))
    rows = []
    for code in inp.codes:
        for sp in ("dog", "cat"):
            weights = stationary_weights(life, sp)
            norm = sum(weights[band] * f for band, _, _, f in NEUTER_BANDS)
            fig = figures.get((code, sp))
            for sex in ("female", "male"):
                if fig:
                    share, _, ev, _ = fig.get(sex) or fig.get("all") or next(iter(fig.values()))
                    ev = "measured" if ev in ("measured", "checked") else "modelled"
                else:
                    a, b, _ = fits[sp]
                    share, ev = inv_logit(a + b * float(inp.cov[code]["ln_income"])), "modelled"
                adult = min(share / norm, 0.99)
                for band, _, _, f in NEUTER_BANDS:
                    rows.append({"country_code": code, "species": sp, "sex": sex, "age_band": band,
                                 "share": adult * f, "evidence": ev})
    return rows, fits


# ----------------------------------------------------------------------------------- names

# What registers write where an owner gave no name.
NAME_PLACEHOLDERS = {"unknown", "unknowed", "unknow", "none", "name", "not", "tbd", "no name", "noname",
                     "na", "nn", "dog", "cat", "puppy", "kitten", "test", "inconnu", "aucun"}
NAME_OK = re.compile(r"^[^\W\d_]+(?:[ '\-][^\W\d_]+)?$")
# Breed labels entered as names: in New York's licences (2026-12-05) at least half of the dogs
# carrying each of these names are of the breed it names (Shihtzu 100%, Poodle and Yorkie 99%,
# Golden 70%), and the designer crosses, which New York files under one parent or as mixed.
# Names that are also breeds' names but are given across breeds are kept: Kai 2%, Savannah,
# Tiffany, Napoleon, Munchkin, Lacy and Brittany 0%, Boxer 46%, Chi 34%, Collie 10%.
# Compared with the letters only, so Shih-Tzu, Shih Tzu and Shihtzu are one.
BREED_NAMES = {"poodle", "yorkie", "shihtzu", "havanese", "shiba", "maltese", "dachshund", "pom", "frenchie",
               "pug", "golden", "husky", "doxie", "pomeranian", "chihuahua", "schnauzer", "bichon", "beagle",
               "corgi", "lab", "bulldog", "terrier", "sharpei", "siberian", "rottweiler", "pitbull", "labrador",
               "morkie", "maltipoo", "shihpoo", "cavapoo", "goldendoodle", "labradoodle", "cockapoo", "cavachon",
               "pomsky", "puggle", "schnoodle", "yorkipoo", "yorkiepoo"}


def clean_name(name):
    name = unicodedata.normalize("NFC", name).strip().strip("'\".")
    if not NAME_OK.match(name) or not 2 <= len(name) <= 15 or name.lower() in NAME_PLACEHOLDERS:
        return None
    if re.sub(r"[^a-z]", "", name.lower()) in BREED_NAMES:
        return None
    if name.isupper() or name.islower():
        name = "-".join(p.capitalize() for p in name.split("-"))
        name = " ".join(w[:1].upper() + w[1:] for w in name.split(" "))
    return name


def given_names(culture):
    out = set()
    for sex in ("female", "male"):
        path = SIBLINGS / "name-generator" / "resources" / "full" / culture / f"{sex}.names"
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line and not line.startswith("#"):
                    out.add(line.split("\t")[0].strip().lower())
    return out


def name_languages():
    return set(NAME_REGISTERS) | {r["language"] for r in read_tsv(CURATED / "name_lists.tsv")}


def register_names(inp, reg, species, sex=None):
    """A register's names for a species, cleaned: all sexes, or one."""
    out = Counter()
    for s, names in inp.registers[reg]["species"].get(species, {}).get("names", {}).items():
        if sex is None or s == sex:
            for raw, n in names.items():
                name = clean_name(raw)
                if name:
                    out[name] += n
    return out


def rank_shape(inp, species, sex=None):
    """The share of animals the r-th commonest name holds (r = 1 to RANK_DEPTH), averaged over
    RANK_REGISTERS; over both sexes, or within one."""
    shapes = []
    for reg in RANK_REGISTERS[species]:
        c = register_names(inp, reg, species, sex)
        total = sum(c.values())
        if sex is not None and not any(s == sex for s in inp.registers[reg]["species"][species]["names"]):
            continue
        if total:
            shapes.append([n / total for _, n in c.most_common(RANK_DEPTH)])
    return [sum(s[r] for s in shapes) / len(shapes) for r in range(RANK_DEPTH)]


def sex_ratios(inp):
    """Each name's female share over every register's sexed counts, all species: for splitting a
    register's unsexed counts (Seattle's, Toronto's) where the species' own counts are missing."""
    counts = defaultdict(lambda: [0, 0])
    for r in inp.registers.values():
        for e in r["species"].values():
            for sex, names in e.get("names", {}).items():
                if sex in ("female", "male"):
                    for raw, n in names.items():
                        name = clean_name(raw)
                        if name:
                            counts[name][sex == "male"] += n
    return {k: f / (f + m) for k, (f, m) in counts.items() if f + m}


def register_totals(inp, regs, sp, ratios):
    """A language's registers' animals per name, (female, male): an unsexed count split by the
    name's sex ratio in these registers, else over every register (sex_ratios), else evenly."""
    sexed = defaultdict(lambda: [0, 0])
    unsexed = Counter()
    for reg in regs:
        e = inp.registers[reg]["species"].get(sp)
        for sex, names in (e or {}).get("names", {}).items():
            for raw, n in names.items():
                name = clean_name(raw)
                if not name:
                    continue
                if sex in ("female", "male"):
                    sexed[name][sex == "male"] += n
                else:
                    unsexed[name] += n
    totals = {}
    for name in set(sexed) | set(unsexed):
        f, m = sexed.get(name, [0, 0])
        share = f / (f + m) if f + m else ratios.get(name, 0.5)
        u = unsexed.get(name, 0)
        totals[name] = (f + u * share, m + u * (1 - share))
    return totals


def list_shares(inp, entries, sp, english):
    """A published list's names as shares of each sex's animals (design 5.8, point 2): the r-th
    name takes the share the r-th commonest name holds in the registers (rank_shape)."""
    own = defaultdict(lambda: [0.0, 0.0])
    shape = {None: rank_shape(inp, sp), "female": rank_shape(inp, sp, "female"),
             "male": rank_shape(inp, sp, "male")}
    for r in entries:
        rank = int(r["rank"]) - 1
        if rank >= RANK_DEPTH:
            raise SystemExit(f"name_lists.tsv: {r['language']} {sp} {r['name']}: rank past {RANK_DEPTH}")
        if r["scope"] == "overall":
            w = shape[None][rank]
            if r["sex"] == "any":
                f, m = english.get(r["name"], (1.0, 1.0))
                female = f / (f + m) if f + m else 0.5
            else:
                female = 1.0 if r["sex"] == "female" else 0.0
            # a share of all animals; each sex is half of them
            own[r["name"]][0] += 2 * w * female
            own[r["name"]][1] += 2 * w * (1 - female)
        else:
            own[r["name"]][0 if r["scope"] == "female" else 1] += shape[r["scope"]][rank]
    return own


def build_names(inp, tier):
    """English: the English registers' names held by NAME_MIN animals, normalised among them.
    Every other language: its own names as shares of each sex's animals (a register's names held
    by NAME_MIN animals, or a published list's); the runtime names the rest of each sex from the
    English rows, as the registers of other languages show: most of Zürich's and Laval's animals
    carry names the English registers also hold (design 5.8)."""
    ratios = sex_ratios(inp)
    english = {}
    rows = []
    src_en = ", ".join(sorted(NAME_REGISTERS["en"]))
    human = given_names(NAME_CULTURE["en"])
    for sp in ("dog", "cat"):
        totals = {k: v for k, v in register_totals(inp, NAME_REGISTERS["en"], sp, ratios).items()
                  if v[0] + v[1] >= NAME_MIN[tier]}
        sf = sum(f for f, _ in totals.values())
        sm = sum(m for _, m in totals.values())
        english[sp] = {k: (f / sf, m / sm) for k, (f, m) in totals.items()}
        for name, (f, m) in sorted(english[sp].items()):
            rows.append({"language": "en", "species": sp, "name": name, "weight_female": f,
                         "weight_male": m, "human": name.lower() in human, "source": src_en})

    lists = defaultdict(list)
    for r in read_tsv(CURATED / "name_lists.tsv"):
        lists[(r["language"], r["species"])].append(r)
    languages = sorted((set(NAME_REGISTERS) - {"en"}) | {k[0] for k in lists})
    for lang in languages:
        human = given_names(NAME_CULTURE[lang])
        for sp in ("dog", "cat"):
            if lang in NAME_REGISTERS:
                totals = register_totals(inp, NAME_REGISTERS[lang], sp, ratios)
                if not totals:
                    continue
                tf = sum(f for f, _ in totals.values())
                tm = sum(m for _, m in totals.values())
                own = {k: [f / tf, m / tm] for k, (f, m) in totals.items() if f + m >= NAME_MIN[tier]}
                src = ", ".join(r for r in NAME_REGISTERS[lang]
                                if inp.registers[r]["species"].get(sp, {}).get("names"))
            else:
                entries = lists.get((lang, sp), [])
                own = list_shares(inp, entries, sp, english[sp])
                src = "; ".join(sorted({r["source"].split(",")[0].split(":")[0] for r in entries}))
            # the weights are shares of each sex's animals; the runtime names the rest from
            # the English rows
            for name, (f, m) in sorted(own.items()):
                rows.append({"language": lang, "species": sp, "name": name, "weight_female": f,
                             "weight_male": m, "human": name.lower() in human, "source": src})
    return rows


# ----------------------------------------------------------------------------------- chips

def build_chips(inp):
    rules = by_country(read_tsv(CURATED / "chip_rules.tsv"), "country")
    rows = []
    for code in inp.codes:
        r = rules.get(code, {})
        income = inp.country.get(code, {}).get("income_level", "")
        dog, cat = r.get("compulsory_dog", ""), r.get("compulsory_cat", "")
        if code in EU:
            dog = dog or str(EU_RULE_YEAR)
            cat = cat or str(EU_RULE_YEAR)
        after = r.get("rate_after") or (str(CHIP_RATE_AFTER) if (dog or cat) else "")
        before = r.get("rate_before") or str(CHIP_RATE_BEFORE.get(income, 0.05))
        ev = "curated"
        if r.get("prefix") == "country" and code in inp.country:
            mix = {inp.country[code]["ccn3"]: COUNTRY_CODE_SHARE}
            mix.update({p: s * (1 - COUNTRY_CODE_SHARE) for p, s in MANUFACTURER_MIX.items()})
        else:
            mix = MANUFACTURER_MIX_NA if code in ("US", "CA") else MANUFACTURER_MIX
        for prefix, share in sorted(mix.items()):
            kind = "country" if int(prefix) < 900 else "shared" if prefix == "900" else "manufacturer"
            rows.append({"country_code": code, "prefix": prefix, "share": share, "kind": kind,
                         "compulsory_dog": dog, "compulsory_cat": cat,
                         "scope": r.get("scope", "") if (dog or cat) and r.get("compulsory_dog", "") + r.get("compulsory_cat", "") else "",
                         "rate_before": before,
                         "rate_after": after, "evidence": ev})
    return rows


def build_kinds():
    return [{k: r[k] for k in ("country_code", "species", "kind", "share", "lifespan", "chipped")}
            for r in read_tsv(CURATED / "kinds.tsv")]


# ---------------------------------------------------------------------------------- model

def build_model(inp):
    rows = []
    for sp in ("dog", "cat"):
        m = inp.model["species"][sp]
        for term, coef in sorted(m["coefficients"].items()):
            rows.append({"target": f"{sp}_households", "term": term, "coefficient": coef, "se": "",
                         "loo_error": m["loo_mae_points"] if term == "intercept" else ""})
        for level, v in sorted(m["variance"].items()):
            rows.append({"target": f"{sp}_households", "term": f"variance:{level}", "coefficient": v,
                         "se": "", "loo_error": ""})
        rows.append({"target": f"{sp}_households", "term": "settlement:rural",
                     "coefficient": inp.model["settlement_offsets"][sp], "se": "", "loo_error": ""})
    return rows


# ------------------------------------------------------------------------------------ main

def main():
    inp = Inputs()
    counts = mean_counts(inp)
    mixes, crosses = build_breed_mix(inp)
    life = life_tables()
    kennel = kennel_mixes(inp, life)
    share_rows, classes, finals = build_shares(inp, mixes, kennel)
    neuter, fits = build_neuter(inp, life)
    areas, slopes = build_areas(inp, counts, classes, finals)

    write_all_tiers("countries.tsv",
                    "pet-generator countries: households, area mix, animals by group, the names' language and culture; see doc/data.md",
                    ("country_code", "households", "city", "town", "rural", "dogs", "cats", "birds",
                     "small_mammals", "fish", "reptiles", "name_language", "name_culture", "subregion",
                     "dog_evidence", "cat_evidence", "other_evidence", "source"),
                    build_countries(inp, counts))
    write_all_tiers("areas.tsv",
                    "pet-generator areas: household rates centred on the national ones (section 5.1, layer 2), species shares, breed classes, place slopes",
                    ("country_code", "area", "dog_households", "cat_households", "other_households",
                     "pets_per_household", "dog", "cat", "bird", "small_mammal", "fish", "reptile",
                     "named", "cross", "mixed", "small_dogs", "pedigree_cats", "place_slope_dog",
                     "place_slope_cat", "evidence"), areas)
    write_table("full", "model.tsv", "pet-generator country model (fit_model.py, decision 17); the runtime does not read it",
                ("target", "term", "coefficient", "se", "loo_error"), build_model(inp))
    write_all_tiers("ownership_odds.tsv",
                    f"pet-generator household odds: IBGE PNS 2019 (BR) and US Census AHS 2021 microdata, averaged, damped by {DAMPING}; share: the sources' household mix the odds are centred on",
                    ("species", "dimension", "value", "log_odds", "share"), build_odds(inp))
    write_all_tiers("counts.tsv",
                    "pet-generator animals per owning household: PNS and AHS microdata, tilted to each country's mean; mean_4plus: the mean in the 4-or-more class",
                    ("country_code", "area", "species", "n1", "n2", "n3", "n4plus", "mean_4plus", "evidence"),
                    build_counts(inp, counts))
    write_all_tiers("breeds.tsv",
                    "pet-generator breeds: curated, with the FCI nomenclature's group and country of origin (fci.be)",
                    ("breed_key", "species", "name", "fci", "size", "group", "colours", "origin", "aliases"),
                    build_breeds(inp))
    write_all_tiers("breed_shares.tsv",
                    "pet-generator breed shares: registers (Zürich, New York, Seattle, SA DACO, Townsville, Adelaide), the Japan Kennel Club's registrations aged by survival, or modelled",
                    ("country_code", "species", "breed_key", "share", "evidence", "source"),
                    drop_tiny(share_rows, 6, ("country_code", "species")),
                    lite_rows=drop_tiny(lite_shares(share_rows), 5, ("country_code", "species")), digits=6)
    cross_full = build_crosses(inp, crosses, 3)
    cross_lite = build_crosses(inp, crosses, 10)
    comment = "pet-generator crosses: the registers' two-breed rows and 'X cross' labels (breed_b mixed: one parent named)"
    write_table("full", "crosses.tsv", comment, ("species", "breed_a", "breed_b", "share", "cross_name"), cross_full, 6)
    write_table("lite", "crosses.tsv", comment, ("species", "breed_a", "breed_b", "share", "cross_name"), cross_lite, 5)
    write_all_tiers("colours.tsv",
                    f"pet-generator colours: Zürich's register for breeds with at least {COLOUR_MIN_DOGS} dogs (measured), else the standard's colours (standard)",
                    ("species", "breed_key", "colour", "share", "female_share", "evidence"), build_colours(inp), digits=4)
    write_all_tiers("life.tsv", "pet-generator life tables: survival to each age (VetCompass)",
                    ("species", "size", "age", "survival", "source"), life)
    write_all_tiers("neuter.tsv",
                    "pet-generator neutering by age band (0: under 6 months, 0.5, 1, 2: years); measured figures, else logit-linear in log income",
                    ("country_code", "species", "sex", "age_band", "share", "evidence"), neuter)
    name_cols = ("language", "species", "name", "weight_female", "weight_male", "human", "source")
    write_table("full", "names.tsv", f"pet-generator names: register names held by at least {NAME_MIN['full']} animals (de: Zürich; en: New York, Seattle, Toronto, Adelaide, SA DACO; fr: Laval); es, hi, pt, ru: published lists (curated/name_lists.tsv); outside English the weights are shares of each sex's animals and the rest is named from the English rows; human: in name-generator's given names",
                name_cols, build_names(inp, "full"), 7)
    write_table("lite", "names.tsv", f"pet-generator names: register names held by at least {NAME_MIN['lite']} animals (de: Zürich; en: New York, Seattle, Toronto, Adelaide, SA DACO; fr: Laval); es, hi, pt, ru: published lists (curated/name_lists.tsv); outside English the weights are shares of each sex's animals and the rest is named from the English rows; human: in name-generator's given names",
                [c for c in name_cols if c != "source"], build_names(inp, "lite"), 6)
    write_all_tiers("chips.tsv",
                    "pet-generator microchips: prefix shares and compulsory years (curated/chip_rules.tsv; EU Regulation 2026/1818 from 2028); scope: born (animals born from the year) or all (every animal from the year), empty born",
                    ("country_code", "prefix", "share", "kind", "compulsory_dog", "compulsory_cat", "scope",
                     "rate_before", "rate_after", "evidence"), build_chips(inp))
    write_all_tiers("kinds.tsv", "pet-generator kinds within the smaller groups (curated/kinds.tsv)",
                    ("country_code", "species", "kind", "share", "lifespan", "chipped"), build_kinds())

    print("place slopes:", {k: round(v, 3) for k, v in slopes.items()})
    print("neuter fits (a, b, points):", {k: (round(a, 3), round(b, 3), n) for k, (a, b, n) in fits.items()})
    for (c, sp), (mix, regs, total) in sorted(mixes.items()):
        print(f"measured {c} {sp}: {total} animals,", {k: round(v, 3) for k, v in classes_of(mix, sp).items()})


if __name__ == "__main__":
    main()
