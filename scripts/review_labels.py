#!/usr/bin/env python3
"""The hand review of register breed labels (design section 14, Milestone 3's exit criterion).

For each register and species, maps the top 200 breed labels (by animals carrying the label,
as primary or secondary breed) with breed_labels.Mapper and writes
raw_data/derived/label_review.tsv (register, species, rank, label, animals, kind, breed_a,
breed_b, size), the list read by hand. Prints the labels no rule or alias places; exits
non-zero if there are any, so check_pet.py can rely on full coverage.

    python review_labels.py [--all]     --all: every label, not only the top 200
"""
import json
import sys
from collections import Counter

from breed_labels import Mapper
from petgen_data import DERIVED, write_tsv

TOP = 200


def main():
    every = "--all" in sys.argv
    registers = json.loads((DERIVED / "registers.json").read_text(encoding="utf-8"))
    fci = json.loads((DERIVED / "fci.json").read_text(encoding="utf-8"))
    mapper = Mapper(fci)
    rows, missing = [], []
    for reg, r in registers.items():
        for species, e in r["species"].items():
            labels = Counter()
            for pair, n in e.get("breeds", {}).items():
                for label in set(pair.split("|")) - {""}:
                    labels[label] += n
            total = sum(labels.values())
            ranked = labels.most_common() if every else labels.most_common(TOP)
            placed = 0
            for rank, (label, n) in enumerate(ranked, 1):
                m = mapper.map(species, label, r["country"])
                if m is None:
                    missing.append((reg, species, label, n))
                    m = ("", "", "", "")
                else:
                    placed += n
                rows.append({"register": reg, "species": species, "rank": rank, "label": label,
                             "animals": n, "kind": m[0], "breed_a": m[1], "breed_b": m[2],
                             "size": m[3]})
            if labels:
                print(f"{reg:10s} {species}: {len(labels):4d} labels, top {min(TOP, len(labels))} "
                      f"placed {100 * placed / total:.1f}% of animals")
    write_tsv(DERIVED / "label_review.tsv",
              "register breed labels and their mapping, for the hand review (review_labels.py)",
              ("register", "species", "rank", "label", "animals", "kind", "breed_a", "breed_b",
               "size"), rows)
    unused = sorted(set(mapper.aliases) - mapper.used)
    if unused:
        print(f"aliases not used by any register: {len(unused)}")
    if missing:
        print(f"\n{len(missing)} labels not placed:")
        for reg, species, label, n in sorted(missing, key=lambda m: -m[3]):
            print(f"  {reg:10s} {species} {n:6d}  {label}")
        sys.exit(1)


if __name__ == "__main__":
    main()
