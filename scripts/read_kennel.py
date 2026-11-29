#!/usr/bin/env python3
"""Kennel club registrations by breed and year (design sections 5.4 and 8).

Reads the Japan Kennel Club's yearly tables (raw_data/kennel/jkc/*.html; index.html is the
latest year) and maps their labels with curated/kennel_labels.tsv; poodle and dachshund rows are
split into their varieties from the counts in brackets. Writes raw_data/derived/kennel.json:
{club: {"country", "source", "years": {year: {breed_key: registrations}}, "unmapped": {label: n}}}.
prepare_tables.py ages the flow into a living stock with the dog life table.
"""
import html
import json
import re
import sys
import unicodedata
from collections import Counter

from petgen_data import CURATED, DERIVED, RAW, read_tsv

VARIETIES = {
    "プードル": (("トイ", "poodle_toy"), ("ミニチュア", "poodle_miniature"), ("ミディアム", "poodle_medium"),
              ("スタンダード", "poodle_standard")),
    "ダックスフンド": (("カニーンヘン", "dachshund_rabbit"), ("カニーヘン", "dachshund_rabbit"),
                 ("ミニチュア", "dachshund_miniature"), ("スタンダード", "dachshund_standard")),
}


def key(label):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", label)).replace("･", "・").replace("―", "ー")


def year_of(page, text):
    if page.stem.isdigit():
        return int(page.stem)
    m = re.search(r"(\d{4})年[^<]{0,20}犬種別", text) or re.search(r"(\d{4})年1月", text)
    if not m:
        raise SystemExit(f"{page.name}: no year found")
    return int(m.group(1))


def rows_of(text):
    i = text.find("<table")
    j = text.find("</table>", i)
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text[i:j], re.S):
        cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip()
                 for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)]
        if len(cells) >= 3 and cells[2].replace(",", "").isdigit():
            yield cells[1], int(cells[2].replace(",", ""))


def split_varieties(label, n):
    """{breed_key: n} for a bracketed variety row, else None."""
    k = key(label)
    for base, varieties in VARIETIES.items():
        if k.startswith(base) and "(" in k:
            inner = k[k.index("(") + 1:].rstrip(")")
            out = Counter()
            for part in re.split(r"[・、,](?=\D)", inner):
                for word, breed in varieties:
                    if part.startswith(word):
                        out[breed] += int(re.sub(r"\D", "", part[len(word):]) or 0)
                        break
            if sum(out.values()) != n:
                raise SystemExit(f"jkc: {label!r} varieties sum to {sum(out.values())}, not {n}")
            return out
    return None


def main():
    labels = {key(r["label"]): r["breed_key"] for r in read_tsv(CURATED / "kennel_labels.tsv") if r["club"] == "jkc"}
    years, unmapped = {}, Counter()
    pages = sorted((RAW / "kennel" / "jkc").glob("*.html"))
    if not pages:
        sys.exit("raw_data/kennel/jkc is empty: run fetch_raw.py jkc")
    for page in pages:
        text = page.read_text(encoding="utf-8")
        year = year_of(page, text)
        if str(year) in years:
            raise SystemExit(f"jkc: year {year} twice ({page.name})")
        counts = Counter()
        for label, n in rows_of(text):
            split = split_varieties(label, n)
            if split:
                counts.update(split)
            elif key(label) in labels:
                counts[labels[key(label)]] += n
            else:
                unmapped[label] += n
        years[str(year)] = dict(sorted(counts.items()))
    out = {"jkc": {"country": "JP", "source": "Japan Kennel Club, registrations by breed (jkc.or.jp/registr-statistics)",
                   "years": dict(sorted(years.items())), "unmapped": dict(unmapped.most_common())}}
    (DERIVED / "kennel.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                         encoding="utf-8", newline="\n")
    total = sum(sum(v.values()) for v in years.values())
    print(f"kennel.json: jkc {min(years)}-{max(years)}, {total:,} registrations mapped, "
          f"{sum(unmapped.values()):,} in {len(unmapped)} labels left out")


if __name__ == "__main__":
    main()
