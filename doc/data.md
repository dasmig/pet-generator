# Data and Method

The data in `resources/`, where it comes from and how pet-generator uses it (rule 6 of the dasmig standard). The sources and their terms are in [`LICENSE_DATA.txt`](../LICENSE_DATA.txt); the full tier names a source on each row. The design, with every decision and the reasons for it, is `designs/pet-generator.md` in the dasmig-generators repository.

Every figure carries an evidence level. **Measured**: a source for the country (a national survey, microdata, a register). **Curated**: typed from a report or a standard with no method behind it (chip prefixes and rules, a breed standard's colours, the kinds of small pets). **Modelled**: predicted by the country model, or borrowed from a measured country. `ptg::evidence(country)` gives them per field, and every result carries the weakest it drew.

## Tiers

| Tier | What it holds |
| --- | --- |
| `lite` | The 120 commonest dog breeds and 30 cat breeds per country (the rest folded into the class's remainder); names held by at least 20 animals. 1.7 MB, and the compiled-in header |
| `full` | Every breed; names held by at least 3 animals; a `source` column on every table; `model.tsv` |

Both tiers draw the same countries, rates and classes; the validation below passes the same on each.

## Tables

All TSV with a first-line `#` comment naming the source, keyed and layerable.

| Table | Key | Columns | Source |
| --- | --- | --- | --- |
| `countries.tsv` | `country_code` | households, the city, town and rural shares, animals by group, the names' language and culture, evidence per group | FEDIAF, national surveys, property-generator's households and areas, the country model |
| `areas.tsv` | `country_code`, `area` | dog, cat and other-pet household rates; pets per household; species shares; dog classes (named, cross, mixed); small-dog and pedigree-cat shares; place slopes | the country model's two layers, centred on the national figures |
| `ownership_odds.tsv` | `species`, `dimension`, `value` | `log_odds`, `share` | IBGE PNS 2019 and US AHS 2021 microdata, averaged and damped by 0.5; `share` is the surveys' household mix the odds are centred on |
| `counts.tsv` | `country_code`, `area`, `species` | `n1`, `n2`, `n3`, `n4plus`, `mean_4plus` | the PNS and AHS distributions of animals per owning household, tilted to each country's mean |
| `breeds.tsv` | `breed_key` | name, FCI number, size class, group, colours, origin, aliases | the FCI nomenclature, curated |
| `breed_shares.tsv` | `country_code`, `species`, `breed_key` | `share` | registers, the Japan Kennel Club's registrations aged by survival, or borrowed |
| `crosses.tsv` | `species`, `breed_a`, `breed_b` | `share`, `cross_name` | the registers' two-breed rows and "X cross" labels |
| `colours.tsv` | `species`, `breed_key`, `colour` | `share`, `female_share` | Zürich's register for breeds with at least 50 dogs, else the standard's colours |
| `life.tsv` | `species`, `size`, `age` | `survival` | VetCompass (Teng et al. 2022 for dogs, 2024 for cats) |
| `neuter.tsv` | `country_code`, `species`, `sex`, `age_band` | `share` | ten measured countries, else logit-linear in log income |
| `names.tsv` | `language`, `species`, `name` | `weight_female`, `weight_male`, `human` | registers (English: New York, Seattle, Toronto, Adelaide, South Australia; German: Zürich; French: Laval); published lists for Portuguese, Spanish, Russian and Hindi (`scripts/curated/name_lists.tsv`); `human` where the name is in name-generator's given names. Outside English the weights are shares of each sex's animals and the rest is named in English |
| `chips.tsv` | `country_code`, `prefix` | share, kind, compulsory years, `scope` (`born`: animals born from the year; `all`: every animal from it), compliance before and after | curated from the national rules and EU Regulation 2026/1818 |
| `kinds.tsv` | `country_code` (or `world`), `species`, `kind` | share, lifespan, chipped | curated |
| `model.tsv` (`full` only) | `target`, `term` | coefficient, standard error, leave-one-out error | the country model's fit; the runtime does not read it |

## Generation Model

**Country and area.** A pet's country is drawn by its number of pets of the species (or of all pets), a household's by households; the area by the country's city, town and rural shares, or from `place_population` (50,000 and over a city, 5,000 a town). The household rates are a two-layer model: each country's rate is measured where a household survey exists and otherwise predicted from its subregion and region (partial pooling), with the Muslim share for dogs; each area's is the country's plus a rural offset, centred so that the country's mix of areas gives back its national rate. Within cities a slope in log population (dogs −0.12, cats −0.19 logits) moves the rates.

**Species.** Each area's shares of the six groups, scaled at load so that the country's pets come out in `countries.tsv`'s proportions. Within the smaller groups a kind from `kinds.tsv`.

**Households.** Whether a household keeps a dog is logistic in its area's rate plus the log-odds of its dwelling type, size, children and reference person's age. The base is solved at load, dimension by dimension, so that over the surveys' household mix the rate is the area's. A cat or other pet takes in addition the odds of a dog in the household, with its base solved given the dog draw so its overall rate holds. The number of animals is drawn from `counts.tsv`; the 4-or-more class is 4 plus a geometric number of extras with mean `mean_4plus − 4` (Brazil's measured 5.2 for dogs and 6.2 for cats, else 4.6), at most 20.

**Breed.** A dog is a named breed, a cross or a mixed dog by the area's classes. Named breeds are drawn from the country's shares, tilted per area by size so the area's small-dog share holds; a cross takes its pair from `crosses.tsv`; a mixed dog or a cross draws its size so the country's small share holds. A cat is a pedigree breed by the area's share, else domestic short- or longhair.

**Sex, age and neutering.** Sex is 50/50. A dog's or cat's age is weighted by the mean survival over the year from `life.tsv` (the living population is past acquisitions times survival, with acquisitions flat); the smaller groups' by S(x) = 1 − (x / 1.5L)² with L the kind's lifespan. The birth date is uniform within the year of age and never after the reference date. Neutering by country, species, sex and age band (under six months, under one year, under two, older); never under eight weeks, and not for the smaller groups.

**Colour.** By breed from `colours.tsv`, weighted by the share and the sex's part of it (`female_share`), so a tortoiseshell cat is almost always female. Mixed dogs and domestic cats use the registers' mixed rows; a breed's standard colours take the sex tie from them.

**Name.** By language, species and sex. English names come from the English-speaking registers. Another language's names are shares of its animals: a register's names held by enough animals (Zürich for German, Laval for French), or a published top list's, each name taking the share the same rank holds in the registers. The rest of the language's animals are named from the English rows, since most animals in Zürich and Laval (69% to 78% of dogs) carry names the English registers also hold. A country uses its main language where names exist for it, else English. Register entries that are not names are dropped: placeholders ("Unknown", "None") and breed labels entered as names ("Shihtzu", "Poodle", "Yorkie", "Maltipoo": in New York's licences at least half the dogs carrying each are of the breed it names), while breed-like names given across breeds stay (Kai, Savannah, Napoleon, Boxer). A household's pets get distinct names.

**Microchip.** Whether a pet is chipped follows the country's rule, once in force at the reference date: a rule for animals born from its year (Japan's of 2022, for animals sold by breeders and shops), or for every animal from its year (England's of 2016 for dogs and 2024 for cats, Turkey's of 2022, Switzerland's of 2007). A covered animal is chipped at the rule's compliance rate, at 8 to 16 weeks of age, or by the end of the rule's first year if it was born before a rule for every animal; the rest at the earlier rate, any time up to the reference date. The prefix is drawn from the country's shares (an ISO 3166 numeric code, a manufacturer code, or 900 and a three-digit sub-code), the 12 digits uniformly, up to the ISO 11784 maximum of 274,877,906,943.

## Validation

`scripts/validate_pet.py` builds `scripts/sample_pet.cpp`, draws 20,000 pets of each kind and 20,000 households per country, and compares them with the tables and sources. Results on 2026-12-05, the same on both tiers:

| Check | Tolerance | Result |
| --- | --- | --- |
| Species shares against `countries.tsv` | 0.01 | 1,194 compared, largest gap 0.006 |
| Household rates against `areas.tsv` | 0.015 | 597 compared, largest gap 0.005 |
| Household rates against the surveys (information: the fit pools them) | | 85 compared, mean gap 0.006 |
| Dog classes against the measured breed shares | 0.01 | 8 compared, largest 0.007 |
| Top 20 breeds per measured country | 0.01 | 120 compared, largest 0.005 |
| Zürich's mean dog age | 0.5 years | 5.77 against 6.13 |
| Zürich's dogs over 10 | 0.02 | **0.147 against 0.168: fails** |
| Female share against eight registers | 0.03, a third may miss | one beyond: Laval's dogs, 0.455 against 0.494 |
| Colours of Zürich's 20 commonest breeds and mixed dogs | 0.03 | 233 compared, none beyond |
| Dogs and cats per owning household, BR and US microdata | 0.05 | largest 0.043 (US cats 1.79 against 1.74) |
| Brazil's and the US's joint structure: slope of the drawn log-odds on the measured | 0.5 ± 0.2 | 0.37 to 0.47 |
| Names: each language's 20 commonest per species and sex against its share plus English for the rest | 0.005 | 480 compared, largest gap 0.001 |

## Known Limitations

- **Most of the world is modelled.** Household rates are measured in 64 countries, populations in fewer; Africa has one household survey. Where a country has no figure the model predicts one, and the subregion mean replaces the model where it did better (dogs in Central and South America, cats in Western and Eastern Asia).
- **Dog ages are young against Zürich.** The UK life table gives 14.7% of dogs over 10, Zürich's register 16.8%, New York's licences 21%; a register keeps dogs that have died, and the life table may not fit Switzerland. No life table by country exists.
- **Mexico's joint check is not run.** ENBIARE's microdata were not read, so the household odds rest on Brazil and the US only.
- **The breed mix is borrowed for 195 countries.** Brazil comes out 87% mixed dogs. Crosses are pooled over the world.
- **Sex is 50/50.** The registers range from 46.6% to 52.4% female and disagree on the direction.
- **Names come from seven languages.** English, German and French from registers; Portuguese, Spanish, Russian and Hindi from published top lists (Petlove, Rover, mos.ru, Supertails, whose method is not stated), with the rest of their animals named in English. Chinese, Arabic, Indonesian, Swahili and the other languages have no register or list found, and use English names. French comes from Québec, so it lacks France's custom of naming pedigree dogs by the letter of their birth year.
- **Human names are not drawn as such.** The registers show pets rarely carry the commonest human names (Marie, Michael and Thomas hold 0 to 1 animals each in Laval and Zürich), so name-generator's given names, weighted by how many people hold them, would give the wrong names; the `human` column only marks the overlap.
- **A chip number may belong to a real animal** in a real country's or manufacturer's range. Use `safe` for anything shown to people.

## Rebuilding the Data

`python scripts/build_data.py` rebuilds every table from the downloads (`scripts/fetch_raw.py` gets them into `raw_data/`, which is not in the repository); `--twice` runs it twice and checks the output is byte-identical. `python scripts/check_pet.py` checks the tables and `python scripts/validate_pet.py [--tier full]` runs the validation above. `make embed` regenerates the compiled-in header.
