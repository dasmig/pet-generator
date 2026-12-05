#!/usr/bin/env python3
"""The municipal and state pet registers, as counts (design sections 4 and 5.4 to 5.9).

Writes raw_data/derived/registers.json: per register, its country, place and year, and per
species the counts of
- breeds: "primary|secondary" label pairs, as the register writes them (secondary empty
  when one breed is given); the alias tables map them to the library's keys;
- colours (Zürich only): colour label counts, overall and per primary breed label;
- sex, birth years and, where given, neutering and chipping (by sex);
- names, by sex where the register gives it ("female", "male", else "any").

Only counts leave this script; no register row is copied. Animals that appear in several
yearly extracts are counted once:
- Zürich: the stock at the latest year-end; names over all years, each (name, birth year,
  sex) counted at its largest yearly count;
- New York: breeds, sex and birth years from the latest extract; names over all extracts,
  each (name, sex, birth year, breed, ZIP code) counted once;
- Toronto: each name at its largest yearly count;
- the rest are single extracts.
"""
import csv
import io
import json
import zipfile
from collections import Counter, defaultdict

from petgen_data import DERIVED, RAW, xlsx_sheets

REG = RAW / "registers"


def rows(path, encoding="utf-8-sig"):
    with open(path, encoding=encoding, newline="") as f:
        yield from csv.DictReader(f)


def species_entry():
    return {"total": 0, "breeds": Counter(), "sex": Counter(), "birth_years": Counter(),
            "names": defaultdict(Counter), "neuter": defaultdict(lambda: [0, 0]),
            "chip": defaultdict(lambda: [0, 0])}


def plain(d):
    """Counters and defaultdicts to sorted plain dicts for JSON."""
    if isinstance(d, dict):
        return {k: plain(v) for k, v in sorted(d.items()) if v not in ({}, [0, 0], Counter())}
    return d


def zurich():
    out = {"country": "CH", "place": "Zürich", "setting": "city", "licence": "CC0",
           "source": "Stadt Zürich, Hundebestände (KUL100OD1001) and Hundenamen (KUL100OD1002)"}
    stock = list(rows(REG / "zurich" / "KUL100OD1001.csv"))
    year = max(r["StichtagDatJahr"] for r in stock)
    out["year"] = int(year)
    dog = species_entry()
    colours, by_breed, size_type, owner_age = Counter(), defaultdict(Counter), Counter(), Counter()
    ages = Counter()
    for r in stock:
        if r["StichtagDatJahr"] != year:
            continue
        n = int(r["AnzHunde"])
        dog["total"] += n
        dog["breeds"][f"{r['Rasse1Text']}|{r['Rasse2Text']}"] += n
        dog["sex"][{"1": "male", "2": "female"}.get(r["SexHundCd"], "unknown")] += n
        dog["birth_years"][r["GebHundDatJahr"]] += n
        colours[r["HundefarbeText"]] += n
        by_breed[r["Rasse1Text"]][r["HundefarbeText"]] += n
        size_type[r["Rassetyp1Lang"]] += n
        owner_age[r["AlterV10Lang"]] += n
        ages[r["AlterVHundNum"]] += n
    # every year's age structure, for the life table check (section 5.6)
    age_by_year = defaultdict(Counter)
    for r in stock:
        age_by_year[r["StichtagDatJahr"]][r["AlterVHundNum"]] += int(r["AnzHunde"])
    best = {}
    for r in rows(REG / "zurich" / "KUL100OD1002.csv"):
        sex = {"1": "male", "2": "female"}.get(r["SexHundCd"], "any")
        key = (r["HundenameText"].strip(), r["GebHundDatJahr"], sex)
        best[key] = max(best.get(key, 0), int(r["AnzHunde"]))
    for (name, _, sex), n in best.items():
        dog["names"][sex][name] += n
    out["species"] = {"dog": dog}
    out["colours"] = {"dog": {"all": colours, "by_breed": by_breed}}
    out["size_type"] = size_type
    out["owner_age"] = owner_age
    out["ages"] = ages
    out["ages_by_year"] = age_by_year
    return out


def nyc():
    out = {"country": "US", "place": "New York City", "setting": "city",
           "licence": "NYC Open Data terms of use",
           "source": "NYC Department of Health, NYC Dog Licensing Dataset (nu7n-tubp)"}
    dog = species_entry()
    seen = set()
    latest = max(int(r["Extract Year"]) for r in rows(REG / "nyc" / "dog_licences.csv"))
    out["year"] = latest
    for r in rows(REG / "nyc" / "dog_licences.csv"):
        name = r["AnimalName"].strip().title()
        sex = {"F": "female", "M": "male"}.get(r["AnimalGender"].strip(), "unknown")
        if int(r["Extract Year"]) == latest:
            dog["total"] += 1
            dog["breeds"][f"{r['BreedName'].strip()}|"] += 1
            dog["sex"][sex] += 1
            dog["birth_years"][r["AnimalBirthYear"].strip()] += 1
        key = (name, sex, r["AnimalBirthYear"].strip(), r["BreedName"].strip(), r["ZipCode"].strip())
        if key not in seen:
            seen.add(key)
            dog["names"][sex if sex != "unknown" else "any"][name] += 1
    out["species"] = {"dog": dog}
    return out


def seattle():
    out = {"country": "US", "place": "Seattle", "setting": "city", "licence": "Public Domain",
           "source": "City of Seattle, Seattle Pet Licenses (jguv-t9rb)"}
    species = defaultdict(species_entry)
    years = Counter()
    for r in rows(REG / "seattle" / "pet_licences.csv"):
        sp = {"Dog": "dog", "Cat": "cat"}.get(r["Species"].strip())
        if sp is None:
            continue
        e = species[sp]
        e["total"] += 1
        e["breeds"][f"{r['Primary Breed'].strip()}|{r['Secondary Breed'].strip()}"] += 1
        e["names"]["any"][r["Animal's Name"].strip().title()] += 1
        years[r["License Issue Date"][-4:]] += 1
    out["year"] = int(years.most_common(1)[0][0])
    out["species"] = dict(species)
    return out


def toronto():
    out = {"country": "CA", "place": "Toronto", "setting": "city",
           "licence": "Open Government Licence - Toronto",
           "source": "City of Toronto, Licensed Dog and Cat Names (since 2020)"}
    best = defaultdict(dict)
    years = set()
    for r in rows(REG / "toronto" / "names_since_2020.csv"):
        sp = {"DOG": "dog", "CAT": "cat"}.get(r["ANIMAL_TYPE"].strip())
        if sp is None:
            continue
        years.add(int(r["Year"]))
        name = r["ANIMAL_NAME"].strip().title()
        best[sp][name] = max(best[sp].get(name, 0), int(r["AnimalCnt"]))
    out["year"] = max(years)
    out["species"] = {}
    for sp, names in best.items():
        e = species_entry()
        e["names"]["any"].update(names)
        out["species"][sp] = e
    return out


def adelaide():
    out = {"country": "AU", "place": "City of Adelaide", "setting": "city", "licence": "CC BY",
           "source": "City of Adelaide, Dog Registrations 2015", "year": 2015}
    dog = species_entry()
    for r in rows(REG / "adelaide" / "DogRegistration2015.csv"):
        if r["Status_Description"].strip() in ("DECEASED", "LEFT COUNCIL AREA"):
            continue
        sex = {"female": "female", "male": "male"}.get(r["Gender"].strip().lower(), "unknown")
        dog["total"] += 1
        dog["breeds"][f"{r['Breed_Description'].strip()}|"] += 1
        dog["sex"][sex] += 1
        dog["names"][sex if sex != "unknown" else "any"][r["Animal_Name"].strip().title()] += 1
    out["species"] = {"dog": dog}
    return out


def townsville():
    path = REG / "townsville" / "animal-registrations-october-2026.xlsx"
    out = {"country": "AU", "place": "Townsville", "setting": "city", "licence": "CC BY 4.0",
           "source": "Townsville City Council, Animal Registrations October 2026", "year": 2026}
    out["species"] = {}
    for sheet, table in xlsx_sheets(path).items():
        sp = "cat" if sheet.startswith("Cat") else "dog" if sheet.startswith("Dog") else None
        if sp is None:
            continue
        e = species_entry()
        head = [h.strip() for h in table[0]]
        ix = {h: i for i, h in enumerate(head)}
        for row in table[1:]:
            if not row or len(row) <= ix["Desexed"]:
                continue
            sex = {"female": "female", "male": "male"}.get(row[ix["Gender"]].strip().lower(), "unknown")
            e["total"] += 1
            e["breeds"][f"{row[ix['Breed']].strip()}|"] += 1
            e["sex"][sex] += 1
            desexed = row[ix["Desexed"]].strip().lower()
            if desexed in ("yes", "no") and sex != "unknown":
                e["neuter"][sex][0] += desexed == "yes"
                e["neuter"][sex][1] += 1
        out["species"][sp] = e
    return out


def sa_daco():
    out = {"country": "AU", "place": "South Australia", "setting": "state", "licence": "CC BY",
           "source": "Dog and Cat Management Board, Dogs and Cats Online data 2021-22 "
                     "(extracted 2022-05-30)", "year": 2022}
    species = defaultdict(species_entry)
    with zipfile.ZipFile(REG / "sa_daco" / "DACO_SA_Animals.zip") as z:
        sheets = xlsx_sheets(io.BytesIO(z.read("DACO_SA_Animals.xlsx")))
    table = next(t for name, t in sheets.items() if name.startswith("DATA"))
    head = table[0]
    ix = {h: i for i, h in enumerate(head)}
    for row in table[1:]:
        if len(row) <= ix["Count"] or not row[ix["Count"]]:
            continue
        sp = {"Dog": "dog", "Cat": "cat"}.get(row[ix["AnimalSpecies"]].strip())
        if sp is None:
            continue
        n = int(float(row[ix["Count"]]))
        sex = {"female": "female", "male": "male"}.get(row[ix["Gender"]].strip().lower(), "unknown")
        e = species[sp]
        e["total"] += n
        e["sex"][sex] += n
        if sex != "unknown":
            e["neuter"][sex][0] += n * (row[ix["Desexed"]].strip() == "Y")
            e["neuter"][sex][1] += n
            e["chip"][sex][0] += n * (row[ix["Microchipped"]].strip() == "Y")
            e["chip"][sex][1] += n
    with zipfile.ZipFile(REG / "sa_daco" / "DACO_SA_MostPopular.zip") as z:
        sheets = xlsx_sheets(io.BytesIO(z.read("Most popular in SA.xlsx")))
    for name, table in sheets.items():
        sp = "dog" if name.lower().startswith(("dog", "top 100 dog")) else \
             "cat" if name.lower().startswith(("cat", "top 100 cat")) else None
        if sp is None:
            continue
        for row in table[1:]:
            if len(row) < 2 or not row[-1].strip().replace(".", "").isdigit():
                continue
            if "breed" in name.lower():
                primary, secondary, n = row[0].strip(), row[1].strip(), int(float(row[2]))
                # one breed is written twice (primary and secondary the same)
                species[sp]["breeds"][f"{primary}|{'' if secondary == primary else secondary}"] += n
            else:
                species[sp]["names"]["any"][row[0].strip().title()] += int(float(row[1]))
    out["species"] = dict(species)
    out["names_top_only"] = 100
    return out


def laval():
    """Laval's active licences (Québec). Breeds are left out: the labels are French and not
    yet in the alias table, so the register gives names, sex, birth years, neutering and chips."""
    out = {"country": "CA", "place": "Laval", "setting": "city", "licence": "CC BY 4.0",
           "source": "Ville de Laval, Permis pour animaux (Données Québec)"}
    species = defaultdict(species_entry)
    years = Counter()
    for r in rows(REG / "laval" / "permis-animaux.csv"):
        sp = {"Chien": "dog", "Chat": "cat"}.get(r["Animal_Type_de_permis"].strip())
        if sp is None:
            continue
        sex = {"femelle": "female", "mâle": "male", "male": "male"}.get(r["Animal_Sexe"].strip().lower(), "unknown")
        e = species[sp]
        e["total"] += 1
        e["sex"][sex] += 1
        born = r["Animal_Date_de_naissance"][:4]
        if born != "0000":
            e["birth_years"][born] += 1
        if sex != "unknown":
            e["neuter"][sex][0] += r["Animal_Stérilisation"].strip() == "1"
            e["neuter"][sex][1] += 1
            e["chip"][sex][0] += r["Animal_Micropuce"].strip() == "1"
            e["chip"][sex][1] += 1
        name = r["Animal_Nom"].strip()
        if name:
            e["names"][sex if sex != "unknown" else "any"][name[:1].upper() + name[1:].lower()] += 1
        years[r["Permis_Date_de_début"][:4]] += 1
    out["year"] = int(max(years))
    out["species"] = dict(species)
    return out


READERS = {"zurich": zurich, "nyc": nyc, "seattle": seattle, "toronto": toronto, "laval": laval,
           "adelaide": adelaide, "townsville": townsville, "sa_daco": sa_daco}


def main():
    result = {}
    for key, reader in READERS.items():
        reg = reader()
        result[key] = plain(reg)
        summary = ", ".join(
            f"{sp} {e.get('total', 0):,} ({len(e.get('breeds', {}))} breed labels, "
            f"{sum(len(v) for v in e.get('names', {}).values()):,} names)"
            for sp, e in reg["species"].items())
        print(f"{key} ({reg['country']}, {reg['year']}): {summary}")
    DERIVED.mkdir(parents=True, exist_ok=True)
    (DERIVED / "registers.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n",
                                            encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
