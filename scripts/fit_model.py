#!/usr/bin/env python3
"""The country model of pet ownership (design section 5.1; decided in Milestone 1b, decision 17).

Reads raw_data/derived/covariates.tsv (read_covariates.py), raw_data/derived/observations.tsv
(read_surveys.py) and scripts/curated/studies.tsv. Fits the decided model (DECIDED,
FALLBACK_MIN), prints its table and writes raw_data/derived/predictions.tsv (the household dog
and cat rates by country, with their evidence) and raw_data/derived/model.json (coefficients,
variance components, the settlement offsets and the leave-one-out errors).

    python fit_model.py [--review]

--review also prints the Milestone 1b review (selection, nested test, candidate sets, site
treatments; about ten minutes).
"""
import json
import math
import sys

from petgen_data import CURATED, DERIVED

SPECIES = ("dog", "cat")
FEATURES = ("ln_income", "urban_share", "city_share", "flat_share", "household_size",
            "muslim_share")
MAX_FEATURES = 5
# The owner's review of Milestone 1b (2026-11-28, pet-generator.md decision 17): these
# characteristics, not the selection rule's, give the shipped figures; a region with at
# least FALLBACK_MIN household surveys where they lose to the subregion mean falls back to it
DECIDED = {"dog": ("muslim_share",), "cat": ()}
FALLBACK_MIN = 4
# The regions decision 17 sends to the fallback. The test is still run and printed; when new
# observations change its answer, the fallback is not moved until the owner reviews the refit
# (decision 17: the decision is reopened only if the refit's table changes which regions win).
DECIDED_FALLBACK = {"dog": {"Latin America"}, "cat": {"Asia"}}
GRID = (0.0, 0.005, 0.01, 0.02, 0.04, 0.07, 0.1, 0.15, 0.22, 0.32, 0.5, 0.8, 1.3)


def rows_of(path):
    lines = [l for l in path.read_text(encoding="utf-8").splitlines()
             if l and not l.startswith("#")]
    head = lines[0].split("\t")
    return [dict(zip(head, l.split("\t"))) for l in lines[1:]]


def logit(p):
    return math.log(p / (1 - p))


def inv_logit(x):
    return 1 / (1 + math.exp(-x))


def mean(values):
    values = list(values)
    return sum(values) / len(values)


# ---------------------------------------------------------------- linear algebra

def cholesky(a):
    n = len(a)
    low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        li = low[i]
        for j in range(i + 1):
            lj = low[j]
            s = a[i][j] - sum(map(float.__mul__, li[:j], lj[:j]))
            if i == j:
                if s <= 0:
                    raise ValueError("matrix is not positive definite")
                li[j] = math.sqrt(s)
            else:
                li[j] = s / lj[j]
    return low


def forward(low, b):
    x = []
    for i, row in enumerate(low):
        x.append((b[i] - sum(map(float.__mul__, row[:i], x))) / row[i])
    return x


def backward(low, b):
    n = len(low)
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (b[i] - sum(low[k][i] * x[k] for k in range(i + 1, n))) / low[i][i]
    return x


def solve(low, b):
    return backward(low, forward(low, b))


def dot(a, b):
    return sum(map(float.__mul__, a, b))


# ---------------------------------------------------------------- layer 2

def settlement_pairs(obs, inputs):
    """(country, target, logit rural - logit urban) for every source that splits."""
    table = {}
    for r in obs:
        table.setdefault((r["country"], r["target"], r["source"]), {})[r["area"]] = float(r["value"])
    pairs = []
    for (code, target, _), areas in sorted(table.items()):
        if "rural" not in areas:
            continue
        urban = areas.get("urban")
        if urban is None and "all" in areas:
            rural_share = 1 - inputs[code]["urban_share"]
            urban = (areas["all"] - rural_share * areas["rural"]) / (1 - rural_share)
        if urban is None:
            # the national figure may come from another source of the same office and year
            continue
        pairs.append((code, target, logit(areas["rural"]) - logit(urban)))
    # Peru's rural dog rate and its national rate come from one release but two rows
    peru = {r["area"]: float(r["value"]) for r in obs
            if r["country"] == "PE" and r["target"] == "dog_households" and r["weight"] == "1"}
    if {"all", "rural"} <= set(peru) and not any(p[:2] == ("PE", "dog_households") for p in pairs):
        rural_share = 1 - inputs["PE"]["urban_share"]
        urban = (peru["all"] - rural_share * peru["rural"]) / (1 - rural_share)
        pairs.append(("PE", "dog_households", logit(peru["rural"]) - logit(urban)))
    return pairs


def least_squares(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    mx, my = mean(xs), mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in points) / sxx if sxx else 0.0
    return my - slope * mx, slope


def layer_two(obs, inputs):
    pairs = settlement_pairs(obs, inputs)
    print("== Layer 2: settlement (logit rural - logit urban)")
    for code, target, d in pairs:
        print(f"  {code} {target:22s} {d:+.2f}   ln income {inputs[code]['ln_income']:.2f}")
    offsets = {}
    for species in SPECIES:
        points = [(inputs[c]["ln_income"], d) for c, t, d in pairs if t == f"{species}_households"]
        offsets[species] = mean(d for _, d in points)
        print(f"  {species}: {len(points)} countries, mean offset {offsets[species]:+.2f}")
        if len(points) >= 3:
            const, slope_error, none = [], [], []
            for i, (x, y) in enumerate(points):
                rest = points[:i] + points[i + 1:]
                a, b = least_squares(rest)
                const.append(abs(y - mean(p[1] for p in rest)))
                slope_error.append(abs(y - (a + b * x)))
                none.append(abs(y))
            a, b = least_squares(points)
            print(f"      slope on ln income {b:+.2f}; leave-one-out |error| in logits: "
                  f"no offset {mean(none):.2f}, constant {mean(const):.2f}, "
                  f"with slope {mean(slope_error):.2f}")
        else:
            x, y = points[0], points[1]
            print(f"      too few for leave-one-out beyond a swap: each predicts the other "
                  f"within {abs(x[1] - y[1]):.2f} logits")
    return offsets


# ---------------------------------------------------------------- layer 1

SITES = ("pooled as measured", "with their own bias", "left out")


def sites_for(studies, species, inputs, offsets, treatment):
    """Local dog-ecology sites, moved from their setting to the national mix by layer 2."""
    if treatment == "left out":
        return []
    out = []
    for r in studies:
        if not r[f"{species}_households"]:
            continue
        rural = 1 - inputs[r["country"]]["urban_share"]
        shift = {"rural": rural - 1, "town": rural, "city": rural, "mixed": 0}[r["setting"]]
        out.append({"country": r["country"], "weight": 0.25,
                    "group": "site" if treatment == "with their own bias" else "site_pooled",
                    "y": logit(float(r[f"{species}_households"])) + shift * offsets[species]})
    return out

def source_group(r):
    if r["quantity"] == "households":
        return None
    if r["source"].startswith("WIN"):
        return "win_online" if r["quantity"] == "persons_online" else "win_persons"
    if r["source"].startswith("Rakuten"):
        return "rakuten"
    if r["source"].startswith("GfK"):
        return "gfk"
    return "other_person"


def observations_for(obs, species, inputs, offsets):
    out = []
    for r in obs:
        if r["target"] != f"{species}_households":
            continue
        code, value = r["country"], float(r["value"])
        y = logit(value)
        if r["area"] == "urban" and r["source"].startswith("WIN"):
            y += (1 - inputs[code]["urban_share"]) * offsets[species]
        elif r["area"] != "all":
            continue
        out.append({"country": code, "y": y, "weight": float(r["weight"]),
                    "group": source_group(r)})
    return out


class Model:
    def __init__(self, data, inputs, features, scale):
        self.data, self.inputs, self.features, self.scale = data, inputs, tuple(features), scale
        self.groups = sorted({d["group"] for d in data if d["group"] not in (None, "site_pooled")})

    def x(self, code, group):
        row = [1.0]
        for f in self.features:
            centre, spread = self.scale[f]
            row.append((self.inputs[code][f] - centre) / spread)
        row.extend(1.0 if g == group else 0.0 for g in self.groups)
        return row

    def covariance(self, data, theta):
        noise, country, subregion, region = theta
        keys = [(d["country"], self.inputs[d["country"]]["subregion"],
                 self.inputs[d["country"]]["region"]) for d in data]
        v = []
        for i, (c, s, g) in enumerate(keys):
            row = [(country if c == c2 else 0.0) + (subregion if s == s2 else 0.0)
                   + (region if g == g2 else 0.0) for c2, s2, g2 in keys]
            row[i] += noise / data[i]["weight"]
            v.append(row)
        return v

    def gls(self, data, theta):
        low = cholesky(self.covariance(data, theta))
        x = [self.x(d["country"], d["group"]) for d in data]
        # drop the dummies of source groups that are absent from this subset
        live = [j for j in range(len(x[0])) if any(row[j] for row in x) or j == 0]
        cols = [[row[j] for row in x] for j in live]
        white = [forward(low, col) for col in cols]
        wy = forward(low, [d["y"] for d in data])
        gram = [[dot(a, b) + (1e-8 if i == j else 0.0) for j, b in enumerate(white)]
                for i, a in enumerate(white)]
        gram_low = cholesky(gram)
        beta = solve(gram_low, [dot(a, wy) for a in white])
        resid = [wy[i] - sum(b * col[i] for b, col in zip(beta, white)) for i in range(len(data))]
        return low, gram_low, live, white, beta, resid

    def reml(self, theta):
        low, gram_low, _, _, _, resid = self.gls(self.data, theta)
        return -(sum(math.log(low[i][i]) for i in range(len(low)))
                 + sum(math.log(gram_low[i][i]) for i in range(len(gram_low)))
                 + 0.5 * dot(resid, resid))

    def estimate(self):
        theta = [0.1, 0.07, 0.07, 0.07]
        best = self.reml(theta)
        for _ in range(12):
            moved = False
            for k in range(4):
                # walk the grid from the current value while the likelihood rises
                for step in (1, -1):
                    while True:
                        i = GRID.index(theta[k]) + step
                        if not 0 <= i < len(GRID) or (k == 0 and GRID[i] == 0):
                            break
                        trial = theta[:k] + [GRID[i]] + theta[k + 1:]
                        value = self.reml(trial)
                        if value <= best + 1e-6:
                            break
                        theta, best, moved = trial, value, True
            if not moved:
                break
        self.theta = theta
        return theta

    def fit(self, data):
        low, gram_low, live, white, beta, resid = self.gls(data, self.theta)
        full = [0.0] * (1 + len(self.features) + len(self.groups))
        for j, b in zip(live, beta):
            full[j] = b
        return data, full, backward(low, resid)  # data, coefficients, V^-1 residual

    def predict(self, fitted, code):
        """Household-equivalent rate; uses the country's own rows when they are in the fit."""
        data, beta, alpha = fitted
        _, country, subregion, region = self.theta
        me = self.inputs[code]
        value = dot(self.x(code, None), beta)
        for d, a in zip(data, alpha):
            other = self.inputs[d["country"]]
            k = ((country if d["country"] == code else 0.0)
                 + (subregion if other["subregion"] == me["subregion"] else 0.0)
                 + (region if other["region"] == me["region"] else 0.0))
            value += k * a
        return inv_logit(value)

    def held_out(self, code):
        return self.predict(self.fit([d for d in self.data if d["country"] != code]), code)


def truths(data):
    """Countries whose figure is a household survey (national, or association with a method)."""
    sums = {}
    for d in data:
        if d["group"] is None and d["weight"] >= 0.5:
            s = sums.setdefault(d["country"], [0.0, 0.0])
            s[0] += d["weight"] * d["y"]
            s[1] += d["weight"]
    return {c: inv_logit(s[0] / s[1]) for c, s in sums.items()}


class Search:
    def __init__(self, data, inputs, scale):
        self.data, self.inputs, self.scale = data, inputs, scale
        self.cache = {}

    def model(self, features):
        key = tuple(f for f in FEATURES if f in features)
        if key not in self.cache:
            model = Model(self.data, self.inputs, key, self.scale)
            model.estimate()
            self.cache[key] = model
        return self.cache[key]

    def errors(self, features, truth, exclude=None):
        """Leave-one-country-out errors in points, over the truth countries but `exclude`."""
        base = self.model(features)
        data = [d for d in self.data if d["country"] != exclude]
        model = Model(data, self.inputs, base.features, self.scale)
        model.theta = base.theta
        return {c: 100 * (model.held_out(c) - truth[c]) for c in truth if c != exclude}

    def select(self, truth, exclude=None, log=False):
        chosen = []
        best = mean(map(abs, self.errors(chosen, truth, exclude).values()))
        if log:
            print(f"  no characteristic (region and subregion effects only): {best:.2f}")
        while len(chosen) < MAX_FEATURES:
            trials = [(mean(map(abs, self.errors(chosen + [f], truth, exclude).values())), f)
                      for f in FEATURES if f not in chosen]
            error, feature = min(trials)
            if error >= best:
                if log:
                    print(f"  next best, {feature}, would give {error:.2f}: stop")
                break
            if log:
                print(f"  + {feature}: {error:.2f} (gain {best - error:.2f})")
            chosen.append(feature)
            best = error
        return chosen


def baseline(code, truth, inputs, level):
    others = {c: p for c, p in truth.items() if c != code}
    for key in (("subregion", "region") if level == "subregion" else ()):
        near = [p for c, p in others.items() if inputs[c][key] == inputs[code][key]]
        if near:
            return mean(near)
    return mean(others.values())


def nested_errors(search, truth):
    """The held-out country takes no part in choosing the characteristics either."""
    out = {}
    for code in sorted(truth):
        chosen = search.select({c: p for c, p in truth.items() if c != code}, exclude=code)
        base = search.model(chosen)
        model = Model(search.data, search.inputs, base.features, search.scale)
        model.theta = base.theta
        out[code] = (100 * (model.held_out(code) - truth[code]), tuple(chosen))
    return out


def report(species, data, inputs, scale):
    print(f"\n== Layer 1: {species}")
    truth = truths(data)
    search = Search(data, inputs, scale)
    print(f"  {len(data)} observations in {len({d['country'] for d in data})} countries; "
          f"{len(truth)} with a household survey (the held-out targets)")
    print("  forward selection on the leave-one-country-out mean absolute error, points:")
    chosen = search.select(truth, log=True)
    model = search.model(chosen)
    fitted = model.fit(data)
    print("  kept:", ", ".join(chosen) or "none")
    print("  variance (logit^2): noise at weight 1 {0:g}, country {1:g}, subregion {2:g}, "
          "region {3:g}".format(*model.theta))
    beta = fitted[1]
    names = ["intercept"] + [f"{f} (per sd)" for f in model.features] + [
        f"bias of {g}" for g in model.groups]
    for name, b in zip(names, beta):
        print(f"    {name:28s} {b:+.2f}")

    errors = search.errors(chosen, truth)
    nested = nested_errors(search, truth)
    none = search.errors([], truth)
    table = {
        "model": errors,
        "model, nested": {c: e for c, (e, _) in nested.items()},
        "effects only": none,
        "subregion mean": {c: 100 * (baseline(c, truth, inputs, "subregion") - truth[c])
                           for c in truth},
        "world mean": {c: 100 * (baseline(c, truth, inputs, "world") - truth[c]) for c in truth},
    }
    regions = sorted({inputs[c]["region"] for c in truth})
    print("\n  leave-one-country-out mean absolute error, points")
    print("  " + "region".ljust(18) + "n".rjust(3) + "".join(k.rjust(16) for k in table))
    for region in regions + [None]:
        members = [c for c in truth if region is None or inputs[c]["region"] == region]
        print("  " + (region or "all").ljust(18) + str(len(members)).rjust(3)
              + "".join(f"{mean(abs(t[c]) for c in members):16.2f}" for t in table.values()))
    worst = sorted(errors.items(), key=lambda kv: -abs(kv[1]))[:5]
    print("  worst five (predicted - measured):",
          ", ".join(f"{c} {e:+.1f} (measured {100 * truth[c]:.0f})" for c, e in worst))
    counts = {}
    for _, features in nested.values():
        counts[features] = counts.get(features, 0) + 1
    print("  characteristics chosen across the nested folds:",
          "; ".join(f"{', '.join(f) or 'none'}: {n}"
                    for f, n in sorted(counts.items(), key=lambda kv: -kv[1])[:4]))

    panel_only = sorted({d["country"] for d in data
                         if d["group"] not in ("site", "site_pooled")} - set(truth))
    gaps = []
    for code in panel_only:
        rest = [d for d in data if d["country"] != code]
        held = model.predict(model.fit(rest), code)
        _, held_beta, _ = model.fit(rest)
        for d in data:
            if d["country"] == code and d["group"] in model.groups and d["group"] != "site":
                bias = held_beta[1 + len(model.features) + model.groups.index(d["group"])]
                gaps.append(abs(100 * (held - inv_logit(d["y"] - bias))))
    print(f"  against the {len(panel_only)} countries with only panel or estimated figures "
          f"(bias removed; a weaker test): {mean(gaps):.1f} points over {len(gaps)} figures")
    return model, fitted, truth


def compare_sites(species, base, studies, inputs, offsets, scale):
    print(f"\n== Local sites in the {species} fit (not nested)")
    for treatment in SITES:
        sites = sites_for(studies, species, inputs, offsets, treatment)
        data = base + sites
        truth = truths(data)
        search = Search(data, inputs, scale)
        chosen = search.select(truth)
        errors = search.errors(chosen, truth)
        model = search.model(chosen)
        fitted = model.fit(data)
        modelled = {}
        for code, row in inputs.items():
            if not any(d["country"] == code for d in data):
                modelled.setdefault(row["region"], []).append(model.predict(fitted, code))
        bias = (f", site bias {fitted[1][1 + len(model.features) + model.groups.index('site')]:+.2f}"
                if "site" in model.groups else "")
        print(f"  {treatment:20s} {len(sites):2d} sites; kept {', '.join(chosen) or 'none'}; "
              f"error {mean(map(abs, errors.values())):.2f}{bias}; modelled mean "
              + ", ".join(f"{g} {100 * mean(v):.0f}" for g, v in sorted(modelled.items())))


CANDIDATES = ((), ("muslim_share",), ("household_size",), ("ln_income",),
              ("muslim_share", "household_size"))


def compare_candidates(species, data, inputs, scale):
    """The same sets on two tests; the survey targets hold only one Muslim-majority country."""
    truth = truths(data)
    muslim = {c for c, row in inputs.items() if row["muslim_share"] > 0.5}
    panel = sorted({d["country"] for d in data if d["group"] not in (None, "site")} - set(truth))
    search = Search(data, inputs, scale)
    regions = ("Asia", "Europe", "Latin America")
    print(f"\n== Candidate sets, {species}: survey targets (Muslim-majority: "
          f"{', '.join(sorted(muslim & set(truth))) or 'none'}) and panel-only countries")
    for features in CANDIDATES:
        errors = search.errors(features, truth)
        model = search.model(features)
        gaps, among_muslim = [], []
        for code in panel:
            fitted = model.fit([d for d in data if d["country"] != code])
            held = model.predict(fitted, code)
            for d in data:
                if d["country"] == code and d["group"] in model.groups and d["group"] != "site":
                    bias = fitted[1][1 + len(model.features) + model.groups.index(d["group"])]
                    gap = abs(100 * (held - inv_logit(d["y"] - bias)))
                    gaps.append(gap)
                    if code in muslim:
                        among_muslim.append(gap)
        by_region = ", ".join(
            f"{g} {mean(abs(errors[c]) for c in truth if inputs[c]['region'] == g):.2f}"
            for g in regions)
        print(f"  {', '.join(features) or 'none':32s} survey {mean(map(abs, errors.values())):5.2f} "
              f"({by_region}); panel-only {mean(gaps):5.1f}, Muslim-majority "
              f"{mean(among_muslim):5.1f} (n={len(among_muslim)})")


def decided(species, data, inputs, scale):
    """The model of decision 17 and the regions where section 11's fallback applies."""
    features = DECIDED[species]
    truth = truths(data)
    search = Search(data, inputs, scale)
    model = search.model(features)
    fitted = model.fit(data)
    errors = search.errors(features, truth)
    print(f"\n== Decided, {species}: {', '.join(features) or 'no characteristic'}")
    names = ["intercept"] + [f"{f} (per sd)" for f in model.features] + [
        f"bias of {g}" for g in model.groups]
    for name, b in zip(names, fitted[1]):
        print(f"    {name:28s} {b:+.2f}")
    print("  " + "region".ljust(18) + "n".rjust(3) + "model".rjust(10)
          + "subregion".rjust(11) + "  used")
    tested = set()
    for region in sorted({inputs[c]["region"] for c in truth}):
        members = [c for c in truth if inputs[c]["region"] == region]
        mine = mean(abs(errors[c]) for c in members)
        sub = mean(abs(100 * (baseline(c, truth, inputs, "subregion") - truth[c]))
                   for c in members)
        falls = len(members) >= FALLBACK_MIN and mine > sub
        if falls:
            tested.add(region)
        used = ("subregion mean" if region in DECIDED_FALLBACK[species] else
                "model" + (" (too few to test)" if len(members) < FALLBACK_MIN else ""))
        flag = "" if falls == (region in DECIDED_FALLBACK[species]) else "  <- the test now disagrees"
        print(f"  {region:18s}{len(members):3d}{mine:10.2f}{sub:11.2f}  {used}{flag}")
    if tested != DECIDED_FALLBACK[species]:
        print(f"  NOTE: section 11's test gives {sorted(tested) or 'none'}; decision 17 keeps "
              f"{sorted(DECIDED_FALLBACK[species])} until the owner reviews the refit")
    fallback = set(DECIDED_FALLBACK[species])
    model.tested_fallback = tested
    model.loo = errors
    return model, fitted, truth, fallback


def main():
    if sys.argv[1:] not in ([], ["--review"]):
        sys.exit(__doc__)
    inputs = {r["country"]: {**r, **{f: float(r[f]) for f in FEATURES}}
              for r in rows_of(DERIVED / "covariates.tsv")}
    obs = rows_of(DERIVED / "observations.tsv")
    scale = {}
    for f in FEATURES:
        values = [r[f] for r in inputs.values()]
        centre = mean(values)
        scale[f] = (centre, math.sqrt(mean((v - centre) ** 2 for v in values)))

    studies = rows_of(CURATED / "studies.tsv")
    offsets = layer_two(obs, inputs)
    review = "--review" in sys.argv
    results = {}
    for species in SPECIES:
        base = observations_for(obs, species, inputs, offsets)
        data = base + sites_for(studies, species, inputs, offsets, "with their own bias")
        if review:
            compare_sites(species, base, studies, inputs, offsets, scale)
            report(species, data, inputs, scale)
            compare_candidates(species, data, inputs, scale)
        results[species] = decided(species, data, inputs, scale)

    out = ["# pet-generator household rates by country (decision 17, 2026-11-28). model: the "
           "prediction of the decided model (dogs: Muslim share; cats: no characteristic; region "
           "and subregion effects) with the country's own figures left out; kept: the figure the "
           "library uses; evidence: survey (the household surveys' mean), panel (bias-corrected "
           "panel figures pooled with the model), sites (local studies pooled likewise), model (no "
           "figure), subregion (no figure, in a region where section 11's fallback applies and "
           "a subregion with household surveys: their mean).",
           "country\tsubregion\tdog_model\tdog_kept\tdog_evidence\tcat_model\tcat_kept\tcat_evidence"]
    outside, by_region = {}, {}
    for code, row in inputs.items():
        cells = []
        for species in SPECIES:
            model, fitted, truth, fallback = results[species]
            has = any(d["country"] == code for d in model.data)
            predicted = (model.held_out(code) if has else model.predict(fitted, code))
            if code in truth:
                kept, evidence = truth[code], "survey"
            elif has:
                kept = model.predict(fitted, code)
                groups = {d["group"] for d in model.data if d["country"] == code}
                evidence = "sites" if groups == {"site"} else "panel"
            elif row["region"] in fallback and any(
                    inputs[c]["subregion"] == row["subregion"] for c in truth):
                # only where the subregion has a household survey, the case section 11's test
                # measured; elsewhere the "subregion mean" would be the region's, built from
                # other subregions and blind to the panel figures, so the pooled model stays
                kept, evidence = baseline(code, truth, inputs, "subregion"), "subregion"
            else:
                kept, evidence = predicted, "model"
            if evidence in ("model", "subregion"):
                by_region.setdefault((species, row["region"]), []).append((kept, evidence))
                near = [p for c, p in truth.items()
                        if abs(inputs[c]["ln_income"] - row["ln_income"]) <= 0.5]
                if len(near) >= 3 and (kept > max(near) + 0.10 or kept < min(near) - 0.10):
                    outside.setdefault(species, []).append(f"{code} {100 * kept:.0f}")
            cells += [f"{predicted:.3f}", f"{kept:.3f}", evidence]
        out.append("\t".join([code, row["subregion"], *cells]))
    (DERIVED / "predictions.tsv").write_text("\n".join(out) + "\n", encoding="utf-8",
                                                        newline="\n")
    model_json = {"settlement_offsets": {s: round(v, 6) for s, v in offsets.items()}, "species": {}}
    for species in SPECIES:
        model, fitted, truth, fallback = results[species]
        names = ["intercept"] + list(model.features) + [f"bias:{g}" for g in model.groups]
        model_json["species"][species] = {
            "features": list(model.features),
            "scale": {f: [round(v, 6) for v in scale[f]] for f in model.features},
            "coefficients": {n: round(b, 6) for n, b in zip(names, fitted[1])},
            "variance": dict(zip(("noise", "country", "subregion", "region"), model.theta)),
            "fallback_regions": sorted(fallback),
            "fallback_regions_tested": sorted(model.tested_fallback),
            "loo_error_points": {c: round(e, 3) for c, e in sorted(model.loo.items())},
            "loo_mae_points": round(mean(map(abs, model.loo.values())), 3),
        }
    (DERIVED / "model.json").write_text(json.dumps(model_json, indent=1, sort_keys=True) + "\n",
                                        encoding="utf-8", newline="\n")
    print("\n== Unmeasured rates outside the measured range at similar income by over 10 points:",
          outside or "none")
    for species in SPECIES:
        print(f"  unmeasured {species} rate, min / mean / max by region:",
              "; ".join(f"{g} {100 * min(k for k, _ in v):.0f}/{100 * mean(k for k, _ in v):.0f}/"
                        f"{100 * max(k for k, _ in v):.0f} (n={len(v)}, {v[0][1]})"
                        for (s, g), v in sorted(by_region.items()) if s == species))


if __name__ == "__main__":
    main()
