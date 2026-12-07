# Pet Generator for C++

> **Requires C++23** (e.g., `-std=c++23` for GCC/Clang, `/std:c++latest` for MSVC).

[![GitHub license](https://img.shields.io/badge/license-MIT-blue.svg)](https://raw.githubusercontent.com/dasmig/pet-generator/main/LICENSE.MIT)
[![CI](https://github.com/dasmig/pet-generator/actions/workflows/ci.yml/badge.svg)](https://github.com/dasmig/pet-generator/actions/workflows/ci.yml)
[![GitHub Releases](https://img.shields.io/github/release/dasmig/pet-generator.svg)](https://github.com/dasmig/pet-generator/releases)
[![C++23](https://img.shields.io/badge/standard-C%2B%2B23-blue.svg)](https://en.cppreference.com/w/cpp/23)
[![Header-only](https://img.shields.io/badge/type-header--only-green.svg)](https://github.com/dasmig/pet-generator#integration)
[![Documentation](https://img.shields.io/badge/docs-GitHub%20Pages-blue.svg)](https://dasmig.github.io/pet-generator/)

**[API Reference](https://dasmig.github.io/pet-generator/)** · **[Usage Guide](doc/usage.md)** · **[Data and Method](doc/data.md)** · **[Releases](https://github.com/dasmig/pet-generator/releases)**

Household pets that fit their country and home: species, breed, sex, age, colour, name and microchip.

## Features

- **Pets That Fit Their Country**. Species, breed, sex, age and birth date, colour, name, neutering and a microchip, from 199 countries' figures: household surveys and microdata where they exist, a country model where they do not, each field marked `measured`, `curated` or `modelled`.

- **Households**. `get_household_pets` decides whether a household keeps a dog, a cat or another pet, and how many, from its country, area, city size, dwelling type, size, children and age, with the odds measured in Brazil's and the US's household microdata.

- **Breeds and Crosses**. Dogs are named breeds, crosses (with names such as Cockapoo) or mixed, by country and area; colours by breed from Zürich's register; sizes from the FCI standards.

- **Real-Format Microchips**. 15-digit ISO 11784 codes with the country's prefixes and its compulsory-chipping years; `safe` mode uses the test code 999, which no animal holds.

- **Deterministic Seeding**. `get_pet(request, seed)` gives the same pet everywhere, and a forced field leaves every other field's draw alone.

- **Batch Generation**. Thousands of results from one seed, on several threads with the same output for any thread count, streamed as JSON Lines or CSV.

- **Identical Everywhere**. A seed gives the same result on every compiler, standard library and CPU, checked by known-answer tests.

- **Extensible Data**. TSV layers on top of the shipped tables to add, change or remove rows (`extend()`), checked before they are applied.

- **Compiled-in Data**. Define `DASMIG_PET_EMBED` to build the `lite` tier into the program, for WebAssembly and other builds without files.

## Integration

[`petgen.hpp`](https://github.com/dasmig/pet-generator/blob/main/dasmig/petgen.hpp) is the library [released here](https://github.com/dasmig/pet-generator/releases). Keep [`core.hpp`](https://github.com/dasmig/pet-generator/blob/main/dasmig/core.hpp) and the [`core/`](https://github.com/dasmig/pet-generator/tree/main/dasmig/core) directory ([dasmig-core](https://github.com/dasmig/dasmig-core)) in the same directory. Add

```cpp
#include <dasmig/petgen.hpp>
```

to the files you want to use it in, and supply the [`resources`](https://github.com/dasmig/pet-generator/tree/main/resources) folder (or define `DASMIG_PET_EMBED`).

## Usage

```cpp
#include <dasmig/petgen.hpp>
#include <iostream>

auto& gen = dasmig::ptg::instance(); // loads the lite tier

auto p = gen.get_pet(dasmig::pet_request{});
std::cout << p << '\n';           // RU, city, dog, Mixed breed, male, neutered, 11 years (2014-06-28), white, George
std::cout << p.to_json() << '\n'; // {"country_code":"RU","area":"city","species":"dog",...}

dasmig::pet_request r;
r.country = "JP";
r.species = dasmig::pet_species::cat;
r.safe = true;                     // the chip uses the test code 999
auto cat = gen.get_pet(r, 42);     // the same cat everywhere

dasmig::household_pets_request h;
h.country = "BR";
h.dwelling_type = "flat_small";
h.household_size = 2;
auto home = gen.get_household_pets(h); // often no pets; else dogs, cats and others with distinct names
```

See the [usage guide](doc/usage.md) for everything else, and [Data and Method](doc/data.md) for the sources, the model and how well it matches them.

## Building

```bash
make            # example
make test       # tests
make bench      # benchmarks, results in build/bench.tsv
make test-embed # tests with the lite tier compiled in
make coverage   # code coverage
make lint       # clang-tidy
make docs       # API docs
make embed      # regenerate dasmig/petgen_data.hpp from resources/lite
```

## Compiler Support

Tested with:
- Clang 18+ (`-std=c++23`)
- GCC 14+ (`-std=c++23`)
- MSVC 19.38+ (`/std:c++latest`)
- Emscripten 3.1.74

## Dependencies

| Dependency | Version | Bundled | Purpose |
|-----------|---------|---------|---------|
| [dasmig-core](https://github.com/dasmig/dasmig-core) | 1.4 | Yes (`core.hpp`, `core/`) | Platform-independent random engine and distributions, data layers, JSON |
| [Catch2](https://github.com/catchorg/Catch2) | 3.x | Yes (amalgamated) | Unit testing |

## Related Libraries

| Library | Description |
|---------|-------------|
| [address-generator](https://github.com/dasmig/address-generator) | Postal addresses with real streets by place |
| [biodata-generator](https://github.com/dasmig/biodata-generator) | Procedural human physical characteristics |
| [birth-generator](https://github.com/dasmig/birth-generator) | Demographically plausible birthdays |
| [city-generator](https://github.com/dasmig/city-generator) | Weighted city selection by population |
| [company-generator](https://github.com/dasmig/company-generator) | Companies by country: industry, size, legal form, name, registration numbers and domain |
| [country-generator](https://github.com/dasmig/country-generator) | Weighted country selection by population |
| [device-generator](https://github.com/dasmig/device-generator) | Devices, browsers, user agents and IP addresses that fit together |
| [email-generator](https://github.com/dasmig/email-generator) | Email addresses in each country's style |
| [entity-generator](https://github.com/dasmig/entity-generator) | ECS-based entity generation |
| [esports-team-name-generator](https://github.com/dasmig/esports-team-name-generator) | Fictional esports team names, tags and leagues, never a real team's |
| [finance-generator](https://github.com/dasmig/finance-generator) | Bank accounts and payment cards in each country's form |
| [id-generator](https://github.com/dasmig/id-generator) | National identity numbers, passports and identity cards that fit a person and a date |
| [interest-generator](https://github.com/dasmig/interest-generator) | Religion, hobbies and favourite media by country, age and sex |
| [name-generator](https://github.com/dasmig/name-generator) | Culturally appropriate full names |
| [nickname-generator](https://github.com/dasmig/nickname-generator) | Gamer-style nicknames |
| [occupation-generator](https://github.com/dasmig/occupation-generator) | Employment status, education and occupation by country, age and sex |
| [persona-generator](https://github.com/dasmig/persona-generator) | Complete characters composed from the other generators |
| [phone-generator](https://github.com/dasmig/phone-generator) | Phone numbers valid in each country's numbering plan |
| [property-generator](https://github.com/dasmig/property-generator) | Homes that fit a household: dwelling type, tenure, rooms, size, age and cost |
| [relationship-generator](https://github.com/dasmig/relationship-generator) | Families around a person: parents, siblings, partners and children |
| [trait-generator](https://github.com/dasmig/trait-generator) | Personality traits with conflicts, synergies and Big Five axes |
| [user-generator](https://github.com/dasmig/user-generator) | Complete user records: account, username, email, phone and address |
| [vehicle-generator](https://github.com/dasmig/vehicle-generator) | Cars and motorcycles with plates and VINs that fit their country and date |
| [weather-generator](https://github.com/dasmig/weather-generator) | Daily weather for any place on land and any date |

## License

This library is released under the [MIT License](https://opensource.org/licenses/MIT).

```
MIT License

Copyright (c) 2026 Diego Dasso Migotto
```
