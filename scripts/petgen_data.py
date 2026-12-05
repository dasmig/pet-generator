"""Shared helpers for pet-generator's data build (standard library only)."""
import csv
import math
from pathlib import Path

csv.field_size_limit(10**8)

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
CURATED = SCRIPTS / "curated"
RAW = ROOT / "raw_data"
DERIVED = RAW / "derived"
RESOURCES = ROOT / "resources"
SIBLINGS = ROOT.parent
TIERS = ("lite", "full")

SPECIES = ("dog", "cat", "bird", "small_mammal", "fish", "reptile")
AREAS = ("city", "town", "rural")
DOG_SIZES = ("toy", "small", "medium", "large", "giant")
EVIDENCE_ORDER = ("measured", "modelled", "curated")
# The colour vocabulary (design section 5.7): every source's colour label is mapped to one of
# these by curated/colour_aliases.tsv.
DOG_COLOURS = ("black", "white", "brown", "red", "fawn", "yellow", "golden", "cream", "apricot",
               "grey", "black_tan", "tricolour", "brindle", "merle", "sable", "black_white",
               "brown_white", "red_white", "grey_white")
CAT_COLOURS = ("black", "white", "grey", "ginger", "cream", "tabby", "silver_tabby", "black_white",
               "grey_white", "ginger_white", "tortoiseshell", "calico", "colourpoint", "brown")
COLOURS = {"dog": DOG_COLOURS, "cat": CAT_COLOURS}


def read_tsv(path):
    """Rows of a TSV as dicts; `#` lines are comments, short rows are padded."""
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f.read().split("\n") if line and not line.startswith("#")]
    header = lines[0].rstrip("\r").split("\t")
    rows = []
    for line in lines[1:]:
        cells = line.rstrip("\r").split("\t")
        cells += [""] * (len(header) - len(cells))
        rows.append(dict(zip(header, cells)))
    return rows


def comment_of(path):
    """The first `#` line of a TSV, without the marker."""
    with open(path, encoding="utf-8") as f:
        first = f.readline()
    return first[1:].strip() if first.startswith("#") else ""


def write_tsv(path, comment, columns, rows, digits=4):
    """A TSV with its source in the first line; floats as short text."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        if comment:
            f.write(f"# {comment}\n")
        f.write("\t".join(columns) + "\n")
        for row in rows:
            cells = [fmt(row.get(c, ""), digits) for c in columns]
            for cell in cells:
                if "\t" in cell or "\n" in cell:
                    raise ValueError(f"{path.name}: a control character in {cell!r}")
            f.write("\t".join(cells) + "\n")
    return path


def fmt(x, digits=4):
    """A share or ratio as short text: no trailing zeros, no exponent."""
    if x is None or x == "":
        return ""
    if isinstance(x, str):
        return x
    if isinstance(x, bool):
        return "1" if x else "0"
    if isinstance(x, int):
        return str(x)
    text = f"{x:.{digits}f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def write_table(tier, name, comment, columns, rows, digits=4):
    """resources/<tier>/<name>."""
    return write_tsv(RESOURCES / tier / name, comment, columns, rows, digits)


def write_all_tiers(name, comment, columns, rows, lite_rows=None, digits=None):
    """full keeps every column; lite, which is compiled in, leaves out the source texts (the
    evidence stays, the result reports it) and keeps three decimals. Readers normalise every row,
    so rounding does not bias a draw."""
    write_table("full", name, comment, columns, rows, digits or 4)
    lite = [c for c in columns if c != "source" and not c.endswith("_source")]
    write_table("lite", name, comment + ("; sources in the full tier" if lite != columns else ""),
                lite, rows if lite_rows is None else lite_rows, digits or 3)


def logit(p):
    return math.log(p / (1 - p))


def inv_logit(x):
    return 1 / (1 + math.exp(-x))


def mean(values):
    values = list(values)
    return sum(values) / len(values)


def normalise(shares):
    total = sum(shares)
    if total <= 0:
        raise ValueError(f"shares sum to {total}")
    return [s / total for s in shares]


def xlsx_sheets(source):
    """{sheet name: rows (lists of cell text)} of an .xlsx file or open binary file, standard
    library only. Cells keep their text; numbers stay as the file writes them."""
    import re
    import zipfile
    import xml.etree.ElementTree as ET

    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
          "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    rel_ns = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    with zipfile.ZipFile(source) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t")))
        rels = {r.get("Id"): r.get("Target")
                for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).iter(f"{rel_ns}Relationship")}
        out = {}
        for sheet in ET.fromstring(z.read("xl/workbook.xml")).iter(f"{{{ns['m']}}}sheet"):
            target = rels[sheet.get(f"{{{ns['r']}}}id")].lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            rows = []
            for row in ET.fromstring(z.read(target)).iter(f"{{{ns['m']}}}row"):
                cells = {}
                for c in row.findall("m:c", ns):
                    col = 0
                    for ch in re.match(r"[A-Z]+", c.get("r")).group():
                        col = col * 26 + ord(ch) - 64
                    kind, v = c.get("t"), c.find("m:v", ns)
                    if kind == "s":
                        text = shared[int(v.text)]
                    elif kind == "inlineStr":
                        text = "".join(t.text or "" for t in c.iter(f"{{{ns['m']}}}t"))
                    else:
                        text = v.text if v is not None else ""
                    cells[col - 1] = text or ""
                rows.append([cells.get(i, "") for i in range(max(cells) + 1)] if cells else [])
            out[sheet.get("name")] = rows
        return out


def sibling(repo, tier, name):
    """A sibling library's resource table (the repository's own data, read at build time)."""
    path = SIBLINGS / repo / "resources" / tier / name
    if not path.exists():
        raise SystemExit(f"missing {path}: check out {repo} next to pet-generator")
    return path
