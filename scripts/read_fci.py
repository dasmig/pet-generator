#!/usr/bin/env python3
"""The FCI breed nomenclature (design section 4), from the breed pages fetch_raw.py saved.

Writes raw_data/derived/fci.json: per FCI number, the breed's names (in the language of
origin, English, German, French and Spanish), group number and name, section, country of
origin, recognition status and varieties. Facts only; no standard's text is kept.
"""
import html
import json
import re

from petgen_data import DERIVED, RAW


def field(text, ident):
    m = re.search(r'id="ContentPlaceHolder1_' + ident + r'"[^>]*>([^<]*)<', text)
    return html.unescape(m.group(1)).strip() if m else ""


def main():
    out = {}
    for path in sorted((RAW / "fci" / "breeds").glob("*.html")):
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
        number = field(text, "NumeroLabel")
        if not number.isdigit():
            raise SystemExit(f"{path.name}: no FCI number")
        group = field(text, "GroupeHyperLink")
        m = re.match(r"n\W*(\d+)\s*-\s*(.*)", group)
        varieties = [html.unescape(v).strip() for v in re.findall(
            r'id="ContentPlaceHolder1_VarietesRepeater_[A-Za-z]+_\d+"[^>]*>([^<]+)<', text)]
        out[int(number)] = {
            "origin_name": field(text, "NomOrigineLabel"),
            "en": field(text, "NomEnLabel") or field(text, "NomOrigineLabel"),
            "de": field(text, "NomDELabel"), "fr": field(text, "NomFRLabel"),
            "es": field(text, "NomESLabel"),
            "group": int(m.group(1)) if m else None,
            "group_name": re.sub(r"\s+", " ", m.group(2)).strip() if m else group,
            "section": field(text, "SectionLabel"),
            "country": field(text, "PaysOrigineLabel"),
            "status": field(text, "StatutLabel"),
            "varieties": varieties,
        }
    DERIVED.mkdir(parents=True, exist_ok=True)
    (DERIVED / "fci.json").write_text(json.dumps(dict(sorted(out.items())), ensure_ascii=False,
                                                 indent=1) + "\n", encoding="utf-8", newline="\n")
    groups = {}
    for b in out.values():
        groups[b["group"]] = groups.get(b["group"], 0) + 1
    print(f"fci.json: {len(out)} breeds; by group {dict(sorted(groups.items()))}")


if __name__ == "__main__":
    main()
