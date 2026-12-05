#!/usr/bin/env python3
"""Download the raw sources into raw_data/ (git-ignored). Existing files are kept, so delete a
file to refresh it. `fetch_raw.py NAME...` fetches only the files whose path contains a NAME.
Exits non-zero if anything could not be fetched.

Sources (design section 4):
- Registers: Stadt Zürich's dog register and dog names (CKAN, CC0); NYC dog licences and
  Seattle pet licences (Socrata); Toronto's licensed dog and cat names (CKAN, Open Government
  Licence - Toronto); the City of Adelaide's and Townsville City
  Council's registrations and South Australia's Dogs and Cats Online extracts (data.gov.au,
  CC BY).
- Brazil, PNS 2019 microdata and its input dictionary (IBGE FTP).
- US, American Housing Survey 2021 national PUF (Census Bureau), which asks about pets.
- FCI nomenclature: the breed list by initial and each breed's page (group, section, country of
  origin); English names come from the pages' addresses.
- World Bank PA.NUS.PRVT.PP (private consumption PPP factors) and the IMF's PPPEX (Taiwan),
  for the income characteristic of the country model.
"""
import re
import sys
import time
import urllib.request

from petgen_data import RAW

HEADERS = {"User-Agent": "Mozilla/5.0 (dasmig-data-build/1.0)"}
# The IMF's API refuses browser-like agents without a browser's other headers.
PLAIN = {"User-Agent": "curl/8.5.0"}
PLAIN_HOSTS = ("www.imf.org",)
ZURICH = "https://data.stadt-zuerich.ch/dataset/{}/download/{}"
GOV_AU = "https://data.gov.au/data/dataset/6d43565d-51a9-4e66-aef4-6bdb7b2abb9d/resource/{}/download/{}"
TORONTO = "https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/37b2915c-f291-4b0e-bdd4-d6ccb070119a/resource/{}/download/{}"

FILES = {
    # Zürich: the yearly dog stock since 2014 (one row per dog and year) and the names
    "registers/zurich/KUL100OD1001.csv": ZURICH.format("sid_stapo_hundebestand_od1001", "KUL100OD1001.csv"),
    "registers/zurich/KUL100OD1002.csv": ZURICH.format("sid_stapo_hundenamen_od1002", "KUL100OD1002.csv"),
    # New York: every extract year (rows repeat across years for a dog still licensed)
    "registers/nyc/dog_licences.csv": "https://data.cityofnewyork.us/api/views/nu7n-tubp/rows.csv?accessType=DOWNLOAD",
    # Seattle: active licences, dogs, cats and a few others
    "registers/seattle/pet_licences.csv": "https://data.seattle.gov/api/views/jguv-t9rb/rows.csv?accessType=DOWNLOAD",
    # Toronto: name counts per year and species since 2020
    "registers/toronto/names_since_2020.csv": TORONTO.format(
        "cad71142-964a-4b2d-a86c-d34b5d2a5369", "licensed-dog-and-cat-names-since-2020.csv"),
    # Adelaide, 2015: one row per registered dog (Prospect's 2016 file is on data.sa.gov.au,
    # which refuses automated downloads)
    "registers/laval/permis-animaux.csv": "https://www.donneesquebec.ca/recherche/dataset/e302c3f1-f562-449f-975f-40eb7c9d3b01/resource/53c2d9b3-1f87-41f1-b2c6-656b12e6f631/download/permis-animaux.csv",
    "registers/adelaide/DogRegistration2015.csv": "https://s3.ap-southeast-2.amazonaws.com/dmzweb.adelaidecitycouncil.com/OpenData/Dog_Registrations/DogRegistration2015.csv",
    # Townsville: the latest extract, dogs and cats
    "registers/townsville/animal-registrations-october-2026.xlsx": GOV_AU.format(
        "7417864a-20d9-4fdc-a8be-33d7deb46e68", "animal-registrations-october-2026.xlsx"),
    # South Australia, Dogs and Cats Online (the state register), 2021-22 extracts
    "registers/sa_daco/DACO_SA_Animals.zip": "https://www.waterconnect.sa.gov.au/Content/Downloads/DEW/DACO_SA_Animals.zip",
    "registers/sa_daco/DACO_SA_MostPopular.zip": "https://www.waterconnect.sa.gov.au/Content/Downloads/DEW/DACO_SA_MostPopular.zip",
    # Brazil, PNS 2019
    "surveys/br/PNS_2019_20220525.zip": "https://ftp.ibge.gov.br/PNS/2019/Microdados/Dados/PNS_2019_20220525.zip",
    "surveys/br/Dicionario_e_input_20220530.zip": "https://ftp.ibge.gov.br/PNS/2019/Microdados/Documentacao/Dicionario_e_input_20220530.zip",
    # US, AHS 2021
    "surveys/us/ahs2021.zip": "https://www2.census.gov/programs-surveys/ahs/2021/AHS%202021%20National%20PUF%20v1.0%20CSV.zip",
    # Life tables: VetCompass dogs (Teng et al. 2022, Sci Rep 12:6415, Table 2, CC BY) and cats
    # (Teng et al. 2024, JFMS, the open-access ages at death on figshare, CC BY)
    "life/teng2022_dogs.xml": "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC9050668/fullTextXML",
    "life/vetcompass_cat_lifetable.xlsx": "https://ndownloader.figshare.com/files/44070455",
    # Covariates
    "covariates/wb_ppp.json": "https://api.worldbank.org/v2/country/all/indicator/PA.NUS.PRVT.PP?format=json&per_page=20000",
    "covariates/imf_pppex.json": "https://www.imf.org/external/datamapper/api/v1/PPPEX/TWN",
}

FCI = "https://www.fci.be/en/nomenclature/"
# Japan Kennel Club, registrations by breed per year: the index page is the latest year, the
# earlier years have their own pages (2024's is "2024-3").
JKC = "https://www.jkc.or.jp/registr-statistics/"
JKC_FIRST = 2011
FCI_INITIALS = list("ABCDEFGHIJKLMNOPRSTVWXYZ") + ["%c3%8d", "%c3%96"]

failures = []


def get(url, retries=4, wait=10):
    plain = any(f"//{h}/" in url for h in PLAIN_HOSTS)
    request = urllib.request.Request(url, headers=PLAIN if plain else HEADERS)
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=900) as response:
                return response.read()
        except OSError as e:
            print(f"  retry {attempt}: {url[:100]}: {e}")
            time.sleep(wait * (attempt + 1))
    return None


def fetch_fci():
    """The breed list by initial, then every breed page it links (a pause between pages)."""
    pages = set()
    for initial in FCI_INITIALS:
        path = RAW / "fci" / f"races_{initial}.html"
        if not path.exists():
            data = get(f"{FCI}races.aspx?init={initial}")
            if data is None:
                failures.append(path.name)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        pages |= set(re.findall(r'href="/en/nomenclature/([A-Z0-9-]+-\d+\.html)"', path.read_text(encoding="utf-8", errors="replace")))
    fetched = 0
    for page in sorted(pages):
        path = RAW / "fci" / "breeds" / page
        if path.exists():
            continue
        data = get(FCI + page)
        if data is None:
            failures.append(page)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        fetched += 1
        time.sleep(0.3)
    print(f"fci: {len(pages)} breeds, {fetched} pages fetched")


def fetch_jkc():
    """The index (the latest year) and every year page it links from JKC_FIRST on."""
    index = RAW / "kennel" / "jkc" / "index.html"
    if not index.exists():
        data = get(JKC)
        if data is None:
            failures.append("jkc index")
            return
        index.parent.mkdir(parents=True, exist_ok=True)
        index.write_bytes(data)
    links = sorted(set(re.findall(r'href="https://www\.jkc\.or\.jp/registr-statistics/((\d{4})(?:-\d+)?)/"',
                                  index.read_text(encoding="utf-8"))))
    for slug, year in links:
        path = RAW / "kennel" / "jkc" / f"{year}.html"
        if int(year) < JKC_FIRST or path.exists():
            continue
        data = get(f"{JKC}{slug}/")
        if data is None:
            failures.append(f"jkc {year}")
            continue
        path.write_bytes(data)
        time.sleep(1)
    print(f"jkc: {len(links)} year pages linked")


def main():
    only = sys.argv[1:]
    if not only or any("fci" in o for o in only):
        fetch_fci()
    if not only or any("jkc" in o for o in only):
        fetch_jkc()
    for name, url in FILES.items():
        if only and not any(o in name for o in only):
            continue
        path = RAW / name
        if path.exists():
            continue
        data = get(url)
        if data is None:
            failures.append(name)
            print(f"FAILED {name}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        print(f"{name}: {len(data):,} bytes")
    if failures:
        raise SystemExit(f"failed: {', '.join(failures)}")


if __name__ == "__main__":
    main()
