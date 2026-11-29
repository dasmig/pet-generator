"""Register breed labels to the library's breed keys (design section 5.4).

A label is mapped, in order, by
1. scripts/curated/breed_aliases.tsv: a hand-read label (normalised: lower case, ASCII, words
   only), for one country or for all (empty `country`); it names `breed_key` and, for a cross,
   `breed_b`, or one of the classes below;
2. a breed's own name in scripts/curated/breeds.tsv (`name` and its `aliases`) or in the FCI
   nomenclature (English, German or the language of origin) for a breed that table holds;
3. the cross rule: "<breed> cross", "<breed> crossbreed", "<breed> mix", "<breed> x" is a
   cross of that breed with a mixed dog;
4. the variety rules, for breeds whose varieties differ in size (poodle, dachshund, schnauzer,
   German spitz, Belgian shepherd);
each tried on the label as written and on "<group>, <breed>" turned round (Seattle:
"Retriever, Labrador").

Classes: `mixed` (no breed named: "Mischling", "Mix", "Unbestimmt"), `unknown` (missing data,
left out of the shares), `domestic_shorthair`, `domestic_longhair` (cats). A mapping is
(kind, breed_a, breed_b): kind is "breed", "cross", "mixed", "unknown" or a cat class.
"""
import re
import unicodedata

from petgen_data import CURATED, read_tsv

CROSS = re.compile(r"^(?:mixed )?(.+?) (?:cross ?breed|crossbreed|cross|crosses|mix|mixed|x)$")
CLASSES = ("mixed", "unknown", "domestic_shorthair", "domestic_longhair")


def norm(label):
    s = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def variety(n):
    """Size varieties named in the label."""
    words = set(n.split())
    if "poodle" in words or "pudel" in n:
        if words & {"toy"} or "toypudel" in n:
            return "poodle_toy"
        if words & {"miniature", "mini", "dwarf"} or "zwergpudel" in n:
            return "poodle_miniature"
        if words & {"medium", "moyen"} or "kleinpudel" in n:
            return "poodle_medium"
        if words & {"standard", "large", "giant"} or "grosspudel" in n or "konigspudel" in n:
            return "poodle_standard"
        if n in ("poodle", "pudel"):
            return "poodle_miniature"
    if "dachshund" in n or "dackel" in n or "teckel" in n:
        if words & {"rabbit"} or "kaninchen" in n:
            return "dachshund_rabbit"
        if words & {"miniature", "mini", "min"} or "zwerg" in n:
            return "dachshund_miniature"
        return "dachshund_standard"
    if "schnauzer" in n:
        if words & {"miniature", "mini"} or "zwerg" in n:
            return "miniature_schnauzer"
        if words & {"giant"} or "riesen" in n:
            return "giant_schnauzer"
        if n == "schnauzer":
            return "miniature_schnauzer"
        return "schnauzer"
    if "spitz" in n and ("german" in n or "deutscher" in n or "zwergspitz" in n or "kleinspitz" in n
                         or "mittelspitz" in n or "grossspitz" in n or "wolfspitz" in n):
        if "zwerg" in n or "pomeranian" in n:
            return "pomeranian"
        if "wolf" in n or "keeshond" in n:
            return "keeshond"
        if "gross" in n or "giant" in n:
            return "german_spitz_giant"
        if "mittel" in n or "medium" in n:
            return "german_spitz_medium"
        return "german_spitz_small"
    if "belgian" in n or "belgischer" in n:
        for v, key in (("malinois", "belgian_malinois"), ("groenendael", "belgian_groenendael"),
                       ("tervuren", "belgian_tervuren"), ("tervueren", "belgian_tervuren"),
                       ("laekenois", "belgian_laekenois")):
            if v in n:
                return key
    return None


class Mapper:
    """Maps (species, label, country) to (kind, breed_a, breed_b, size)."""

    def __init__(self, fci=None):
        self.breeds = {r["breed_key"]: r for r in read_tsv(CURATED / "breeds.tsv")}
        self.aliases = {}
        for r in read_tsv(CURATED / "breed_aliases.tsv"):
            key = (r["species"], norm(r["label"]), r["country"])
            if key in self.aliases:
                raise ValueError(f"breed_aliases.tsv: {r['label']!r} twice for {r['country'] or 'all'}")
            for b in (r["breed_key"], r["breed_b"]):
                if b and b != "mixed" and b not in self.breeds:
                    raise ValueError(f"breed_aliases.tsv: {r['label']!r} names {b!r}, not in breeds.tsv")
            self.aliases[key] = (r["kind"], r["breed_key"], r["breed_b"], r["size"])
        shared = {}
        for b in self.breeds.values():
            if b["fci"]:
                shared[b["fci"]] = shared.get(b["fci"], 0) + 1
        self.names = {}
        for key, b in self.breeds.items():
            names = [key.replace("_", " "), b["name"]] + [a for a in b["aliases"].split(";") if a]
            # an FCI name shared by several variety keys is left to the variety rules
            if fci and b["fci"] and shared[b["fci"]] == 1:
                f = fci[b["fci"]]
                names += [f["en"], f["de"], f["origin_name"]]
            for name in names:
                n = norm(name)
                if self.names.get((b["species"], n), key) != key:
                    raise ValueError(f"breeds.tsv: {name!r} names both {self.names[(b['species'], n)]} and {key}")
                self.names[(b["species"], n)] = key
        self.used = set()

    def _alias(self, species, n, country):
        for c in (country, ""):
            if (species, n, c) in self.aliases:
                self.used.add((species, n, c))
                return self.aliases[(species, n, c)]
        return None

    def map(self, species, label, country):
        for candidate in dict.fromkeys((label, reverse_comma(label))):
            n = norm(candidate)
            if not n:
                return ("unknown", "", "", "")
            found = self._alias(species, n, country)
            if found:
                return found
            if (species, n) in self.names:
                return ("breed", self.names[(species, n)], "", "")
            m = CROSS.match(n)
            if m:
                base = self.map(species, m.group(1), country)
                if base and base[0] == "breed":
                    return ("cross", base[1], "mixed", "")
                if base and base[0] in ("mixed", "cross"):
                    return base
                if base and base[0] in ("domestic_shorthair", "domestic_longhair"):
                    return base
            # the variety rules after the cross rule: "Dachshund Crossbreed" is a cross
            key = variety(n) if species == "dog" else None
            if key:
                return ("breed", key, "", "")
        return None


def reverse_comma(label):
    """'Retriever, Labrador' -> 'Labrador Retriever'; 'Dachshund, Long Haired Miniature' ->
    'Long Haired Miniature Dachshund'."""
    if "," in label:
        head, _, tail = label.partition(",")
        return f"{tail.strip()} {head.strip()}"
    return label
