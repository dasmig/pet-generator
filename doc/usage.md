# Usage Guide

This guide covers every feature of the pet-generator library. For a quick overview, see the [README](../README.md); for where the figures come from and how well they match their sources, see [Data and Method](data.md). For the full API reference, run `doxygen Doxyfile` from the repository root and open `doc/api/html/index.html`.

[TOC]

<!-- GitHub-rendered TOC (Doxygen uses [TOC] above instead) -->
<ul>
<li><a href="#quick-start">Quick Start</a></li>
<li><a href="#installation">Installation</a></li>
<li><a href="#loading-resources">Loading Resources</a></li>
<li><a href="#one-pet">One Pet</a></li>
<li><a href="#a-households-pets">A Household's Pets</a></li>
<li><a href="#the-result">The Result</a></li>
<li><a href="#safe-mode">Safe Mode</a></li>
<li><a href="#evidence">Evidence</a></li>
<li><a href="#seeding-and-deterministic-generation">Seeding and Deterministic Generation</a></li>
<li><a href="#extending-data">Extending Data</a></li>
<li><a href="#replay-and-json">Replay and JSON</a></li>
<li><a href="#compiled-in-data">Compiled-in Data</a></li>
<li><a href="#thread-safety">Thread Safety</a></li>
<li><a href="#batch-generation">Batch Generation</a></li>
<li><a href="#error-reference">Error Reference</a></li>
</ul>

## Quick Start

```cpp
#include <dasmig/petgen.hpp>
#include <iostream>

int main()
{
    auto& gen = dasmig::ptg::instance();
    std::cout << gen.get_pet(dasmig::pet_request{}, 7) << '\n';
    // RU, city, dog, Mixed breed, male, neutered, 11 years (2014-06-28), white, George

    dasmig::household_pets_request home;
    home.country = "BR";
    home.dwelling_type = "detached";
    std::cout << gen.get_household_pets(home, 3) << '\n';
    // BR, city, 3 dogs: Buddy (dog), Max (dog), Tito (dog)
}
```

## Installation

Copy `dasmig/petgen.hpp`, `dasmig/core.hpp` and the `dasmig/core/` directory into your include path, keeping them together. Supply `resources/` next to the program, or define `DASMIG_PET_EMBED` to compile the `lite` tier in.

## Loading Resources

`instance()` loads the `lite` tier on first use (or `full` if there is no `lite`), from the compiled-in copy or from the first of `resources/`, `../resources`, `pet-generator/resources` and `../pet-generator/resources` that has it.

```cpp
dasmig::ptg gen;                                          // an empty, independent instance
bool ok = gen.load(dasmig::dataset::lite);                // false when the tier is not found
gen.load(std::filesystem::path{"path/to/resources/full"}); // a directory with countries.tsv
gen.has_data();
gen.countries();                                          // the 199 ISO alpha-2 codes
gen.breeds(dasmig::pet_species::dog);                     // key, name, FCI number, size, colours
gen.kinds(dasmig::pet_species::small_mammal);             // rabbit, guinea_pig, hamster, ...
```

Each `load` replaces the data and every layer loaded before. `lite` keeps the 120 commonest dog breeds and 30 cat breeds of each country and names held by at least 20 animals; `full` keeps every breed and names held by at least 3.

## One Pet

`get_pet` draws one pet, weighted by where pets are: a random pet is more often in a country, and an area, with many pets.

```cpp
dasmig::pet_request r;
r.country = "JP";                         // ISO alpha-2, any case; unset: drawn by the species' animals
r.species = dasmig::pet_species::dog;     // dog, cat, bird, small_mammal, fish, reptile
r.kind = "rabbit";                        // within a group; implies the species ("dog" and "cat" too)
r.breed = "shiba";                        // a breed key, "mixed" or "cross"; implies the species
r.area = "city";                          // "city", "town" or "rural"
r.place_population = 2'700'000;           // from city-generator: sets the area (50,000 and 5,000)
r.sex = dasmig::sex::female;
r.age = 3;                                // whole years; must be within the species' life table
r.language = "en";                        // the names' language; unset: the country's, else English
r.reference_date = std::chrono::year{2024} / 1 / 1; // default 2025-07-01
r.safe = true;                            // the chip carries the test code 999
r.weighted = false;                       // countries drawn uniformly
```

Every field is optional. A given field is used as it is, and the rest is drawn to fit it: a forced breed gives the dog its size and colours, a forced sex conditions the colour (a tortoiseshell cat is almost always female) and the name, a forced age conditions neutering and the chip. A species, kind and breed that disagree are an error.

## A Household's Pets

`get_household_pets` decides whether a household keeps a dog, a cat or another pet, and how many, and draws each pet. A household can have none, and most do in many countries.

```cpp
dasmig::household_pets_request h;
h.country = "BR";                  // unset: drawn by households
h.dwelling_type = "flat_large";    // property-generator's names: detached, semi_detached, flat_small, flat_large, informal, other
h.area = "city";                   // or place_population, which in a city also moves the rates by its size
h.place_population = 12'000'000;
h.household_size = 3;
h.household_type = "nuclear";      // relationship-generator's seven names
h.children = 1;                    // members under 18
h.anchor_age = 41;                 // the reference person, 16 to 110
auto home = gen.get_household_pets(h);
home.pets;                         // dogs, then cats, then the rest; distinct names
```

Every input is optional. Without one, the household keeps the area's rate. With one, the rate moves by the odds measured in Brazil's PNS 2019 and the US's AHS 2021 microdata (damped by half, so one country's structure is not copied), centred on those surveys' household mix: a flat lowers the chance of a dog, a larger household raises it. A cat or another pet is more likely in a household that keeps a dog, as measured, and the cat's overall rate is kept. Household inputs must agree: a `one_person` household has one member and no children, a `couple` two.

Pet *i* of a household is a pet drawn from the household seed's `split("pet").split(i)` with the household's country, area, language, reference date and safe flag, and its species. `get_pet` with those and the pet's `seed()` replays it, except that a name already given to an earlier pet of the household is drawn again.

## The Result

`pet` holds:

| Field | Meaning |
| --- | --- |
| `country_code`, `area` | Given or drawn |
| `species`, `kind` | `pet_species`; `"dog"`, `"cat"`, `"rabbit"`, `"freshwater_aquarium"` |
| `breed`, `breed_key` | Dogs and cats: `"Labrador Retriever"` / `"labrador_retriever"`, `"Mixed breed"` / `"mixed"`, `"Domestic Shorthair"`; a cross's display name and first parent |
| `second_breed`, `cross_name` | A cross: the other parent's key (or `"mixed"`), and `"Cockapoo"` where the pair has a name |
| `fci`, `size` | A named breed's FCI number; a dog's size class (`toy` to `giant`), a cross's or mixed dog's drawn |
| `sex`, `neutered` | Neutered: dogs and cats, by country, sex and age band; never before eight weeks |
| `birth_date`, `age` | Never after the reference date; uniform within the year of age |
| `colour` | Dogs and cats, from the library's vocabulary (`black_tan`, `tabby`, `tortoiseshell`) |
| `name` | By language, species and sex: English, German, French, Portuguese, Spanish, Russian and Hindi; other languages use English |
| `chip` | `microchip`: the 15-digit ISO 11784 `code`, its `prefix` and `prefix_kind` (`country`, `manufacturer`, `shared`, `test`), the `implanted` date and `reserved` |
| `evidence` | The weakest evidence of the data drawn from |

The smaller groups (birds, small mammals, fish, reptiles) have a kind, sex, age, name and, for kinds a country chips (rabbits, ferrets), a chip; no breed, colour or neutering. An aquarium is counted once, as FEDIAF counts it.

`household_pets` holds `country_code`, `area`, `pets` and `evidence`.

## Safe Mode

`safe = true` gives a chip no animal holds: the prefix 999, which ICAR reserves for test transponders and forbids for identifying an animal, with `prefix_kind` `"test"` and `reserved` true. Every other field, the chip's presence and its implant date included, is the same as without it. Without `safe`, a chip number in a real country's or manufacturer's range may belong to a real animal.

## Evidence

```cpp
gen.evidence("JP").to_string();
// population=measured ownership=modelled settlement=modelled species_mix=modelled breed=modelled
// age=modelled neuter=measured colour=curated name=measured chip=curated
```

Each field is `"measured"` (a source for the country), `"curated"` (typed from a report or a standard, with no method behind it: chip prefixes and rules, standard breed colours) or `"modelled"` (predicted by the country model, or borrowed from a measured country). A result's `evidence` is the weakest of the fields it drew, in that order.

## Seeding and Deterministic Generation

- `get_pet(request, seed)` and `get_household_pets(request, seed)` give the same result for the same request, seed and data, on every platform, without advancing the instance engine.
- The unseeded forms draw a fresh seed from the instance engine, seeded from system entropy. For deterministic sequences, keep a `dasmig::core::rng` in the caller and pass its next value as the seed.
- `v.seed()` is the seed a result was generated from: the same call with that seed replays it.
- The call seed splits into a stream per field (`"country"`, `"area"`, `"species"`, `"kind"`, `"breed"`, `"cross"`, `"size"`, `"sex"`, `"age"`, `"neuter"`, `"colour"`, `"name"`, `"chip"`; a household's `"country"`, `"area"`, `"own"`, `"count"`, `"other"`, `"pet"`). A given field skips its draw and leaves every other stream's draws unchanged; a later field may still move, since it is conditioned on the earlier ones.

## Extending Data

The shipped tables are a base layer. Files with a table's columns can be loaded on top of it to add rows, change them or remove them, without editing the shipped files. Rows are keyed by the table's key columns ([Data and Method](data.md#tables)).

```cpp
// A directory of table files, applied together or not at all.
gen.extend("mods/");

// One table from a file named as the table.
gen.extend("mods/names.tsv");

// One table from text, for example from a WebAssembly host: Italian dog names,
// a fifth of each sex named Bella or Rocky; the rest take English names.
gen.extend_from_string(dasmig::pet_table::names,
                       "language\tspecies\tname\tweight_female\tweight_male\n"
                       "it\tdog\tRocky\t0\t0.2\nit\tdog\tBella\t0.2\t0\n",
                       "italian-names");

// Remove rows: a layer needs only the key and a disabled column.
gen.extend_from_string(dasmig::pet_table::crosses, "species\tbreed_a\tbreed_b\tdisabled\ndog\tbeagle\tpug\t1\n", "cleanup");
```

- Every value in a layer is checked before anything changes, and so is the fit of the tables together (every country with its areas, counts, neutering, chips and breed shares; every breed share a known breed of its species). A bad row throws `dasmig::core::tsv_error` with the file, line and column; tables that no longer fit throw `std::invalid_argument`. Either way the data stays as it was.
- In `names.tsv`, English weights are relative. Another language's are shares of each sex's animals: a sex whose weights sum to 0.2 takes English names for the other 80% of its animals, and weights summing to 1 or more name every animal from the language's own rows. A language without names for a species names that species in English.
- `layers(table)` lists what is loaded per table.
- `load(...)` replaces the base and drops every layer.

## Replay and JSON

Every result records the seed and the data it came from:

```cpp
auto v = gen.get_pet(dasmig::pet_request{});
v.signature().seed; // the call seed
v.signature().data; // gen.data_hash() when it was generated
```

`to_json()` gives the result as JSON, the form the WebAssembly layer and the game consume. Seeds are strings because JavaScript numbers cannot hold every 64-bit value. `to_json(writer)` writes into an existing `dasmig::core::json_writer`, for composing larger documents. Absent values (`second_breed`, `fci`, `size`, `chip`) are `null`.

## Compiled-in Data

Define `DASMIG_PET_EMBED` before including the header to compile the `lite` tier into the program. `load(dataset::lite)` and `instance()` then use it and need no files. The compiled-in data has the same `data_hash()` as the files, so seeds replay the same either way.

`dasmig/petgen_data.hpp` is generated from `resources/lite` by `make embed`; CI checks it is up to date.

## Thread Safety

Each `ptg` instance is independent. Concurrent calls to the unseeded getters on the **same** instance require external synchronisation (e.g. a `std::mutex`); the seeded getters are const and may run concurrently.

## Batch Generation

Every seeded getter has batch forms: `get_pet_batch` and `get_household_pets_batch` return a `std::vector`, and `for_each_pet` and `for_each_household_pets` stream the items to a sink in index order without holding the batch.

```cpp
auto& gen = dasmig::ptg::instance();
const auto request = dasmig::pet_request{};

// 1,000 pets from one batch seed, on four threads.
auto items = gen.get_pet_batch(request, {.count = 1000, .threads = 4}, 42);

// Item 1 replays on its own: the batch seed and the index give its seed.
auto again = gen.get_pet(request, dasmig::core::item_seed(42, 1));

// A million households to a file as JSON Lines, never all in memory.
std::ofstream out{"homes.jsonl"};
dasmig::core::jsonl_writer lines{out};
gen.for_each_household_pets(dasmig::household_pets_request{}, {.count = 1'000'000, .threads = 0}, 42, lines);
```

- **Item seeds.** Item `i` is exactly the single call with `core::item_seed(batch_seed, first + i)`. A range can be generated directly (`first = 1000` starts at item 1000), two batches that follow each other equal one, and the output is the same for any `threads` (0 means the hardware count). Without a `batch_seed` one is drawn like the single getter draws its own.
- **Options.** `core::batch_options` has `count`, `first`, `threads` and `unique`. The request describes one item; the options describe the batch.
- **Uniqueness.** `.unique = core::unique_rule::by<pet>(key)`, for example by chip code, regenerates an item whose key already appeared in the batch, with a deterministic retry seed, and throws `std::runtime_error` naming the item when the attempts run out.
- **Sinks.** `core::jsonl_writer` writes one `to_json()` per line, `core::csv_writer` flattens each result's JSON into dotted columns. Any callable `(std::uint64_t index, item&)` works.

## Error Reference

| Exception | When |
|-----------|------|
| `std::runtime_error` | Any generation call before data is loaded |
| `std::invalid_argument` | An unknown country, species, kind, breed, area, language, dwelling type or household type; a kind or breed of another species; household inputs that disagree; an anchor age outside 16 to 110; an age past the species' life table; an invalid reference date; tables that no longer fit together after a layer |
| `dasmig::core::tsv_error` | A malformed table or layer (message gives file, line and column); the data is unchanged |
