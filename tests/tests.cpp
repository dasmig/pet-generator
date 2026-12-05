#include "catch_amalgamated.hpp"
#include "../dasmig/petgen.hpp"

#include <algorithm>
#include <chrono>
#include <filesystem>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

using dasmig::household_pets_request;
using dasmig::pet_request;
using dasmig::pet_species;

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

static dasmig::ptg make_loaded_generator()
{
    dasmig::ptg gen;
    if (!gen.load(dasmig::dataset::lite))
    {
        for (const auto* candidate : {"resources/lite", "../resources/lite"})
        {
            if (std::filesystem::is_directory(candidate))
            {
                gen.load(std::filesystem::path{candidate});
                break;
            }
        }
    }
    REQUIRE(gen.has_data());
    return gen;
}

static pet_request pet_in(std::string country)
{
    pet_request r;
    r.country = std::move(country);
    return r;
}

static household_pets_request home_in(std::string country)
{
    household_pets_request r;
    r.country = std::move(country);
    return r;
}

static std::chrono::sys_days days_of(const std::chrono::year_month_day& d) { return std::chrono::sys_days{d}; }

static const dasmig::ptg& shared_generator()
{
    static const dasmig::ptg gen = make_loaded_generator();
    return gen;
}

// The colours a dog or cat may have: its breed's, else the mixed or domestic ones.
static std::set<std::string> colours_of(const dasmig::pet& p)
{
    const auto& gen = shared_generator();
    std::set<std::string> out;
    for (const auto& b : gen.breeds(p.species))
    {
        if (b.key == p.breed_key && !p.second_breed) out.insert(b.colours.begin(), b.colours.end());
    }
    if (out.empty() || p.breed_key == "mixed" || p.second_breed)
    {
        // Crosses and mixed dogs take the mixed palette: every colour of the vocabulary seen there.
        static std::set<std::string> mixed;
        if (mixed.empty())
        {
            pet_request r = pet_in("CH");
            r.breed = "mixed";
            for (std::uint64_t s = 0; s < 3000; ++s) mixed.insert(gen.get_pet(r, s).colour);
        }
        out.insert(mixed.begin(), mixed.end());
    }
    return out;
}

// ---------------------------------------------------------------------------
// Loading
// ---------------------------------------------------------------------------

TEST_CASE("load(dataset::lite) loads every table", "[loading]")
{
    const auto gen = make_loaded_generator();
    REQUIRE(gen.countries().size() == 199);
    for (const auto t : {dasmig::pet_table::countries, dasmig::pet_table::areas, dasmig::pet_table::ownership_odds,
                         dasmig::pet_table::counts, dasmig::pet_table::breeds, dasmig::pet_table::breed_shares,
                         dasmig::pet_table::crosses, dasmig::pet_table::colours, dasmig::pet_table::life,
                         dasmig::pet_table::neuter, dasmig::pet_table::names, dasmig::pet_table::chips,
                         dasmig::pet_table::kinds})
    {
        REQUIRE(gen.layers(t).size() == 1);
    }
    REQUIRE(gen.breeds(pet_species::dog).size() > 200);
    REQUIRE(gen.breeds(pet_species::cat).size() > 30);
    REQUIRE(gen.breeds(pet_species::bird).empty());
    REQUIRE(gen.kinds(pet_species::small_mammal).size() == 6);
    REQUIRE(gen.kinds(pet_species::dog) == std::vector<std::string>{"dog"});
}

TEST_CASE("load - non-existent path is a no-op", "[loading]")
{
    dasmig::ptg gen;
    gen.load(std::filesystem::path{"no/such/directory"});
    REQUIRE_FALSE(gen.has_data());
    REQUIRE(gen.data_hash() == 0);
}

#ifndef DASMIG_PET_EMBED // compiled-in data is never missing
TEST_CASE("load(dataset) returns false for a missing tier", "[loading]")
{
    const auto old_cwd = std::filesystem::current_path();
    const auto tmp = std::filesystem::temp_directory_path() / "ptg_empty_dir";
    std::filesystem::create_directories(tmp);
    std::filesystem::current_path(tmp);
    dasmig::ptg gen;
    const bool loaded = gen.load(dasmig::dataset::full);
    std::filesystem::current_path(old_cwd);
    std::filesystem::remove_all(tmp);
    REQUIRE_FALSE(loaded);
    REQUIRE_FALSE(gen.has_data());
}

TEST_CASE("the full tier loads and gives the same countries", "[loading]")
{
    dasmig::ptg full;
    if (!full.load(dasmig::dataset::full)) SKIP("full tier not found");
    REQUIRE(full.countries() == shared_generator().countries());
    REQUIRE(full.data_hash() != shared_generator().data_hash());
    REQUIRE(full.breeds(pet_species::dog).size() == shared_generator().breeds(pet_species::dog).size());
    (void)full.get_household_pets(household_pets_request{}, 1);
}
#endif

TEST_CASE("the singleton loads data on first use", "[loading]")
{
    REQUIRE(dasmig::ptg::instance().has_data());
}

// ---------------------------------------------------------------------------
// Generation
// ---------------------------------------------------------------------------

TEST_CASE("get_pet and get_household_pets throw when no data is loaded", "[generation]")
{
    dasmig::ptg gen;
    REQUIRE_THROWS_AS(gen.get_pet(pet_request{}), std::runtime_error);
    REQUIRE_THROWS_AS(gen.get_pet(pet_request{}, std::uint64_t{1}), std::runtime_error);
    REQUIRE_THROWS_AS(gen.get_household_pets(household_pets_request{}, std::uint64_t{1}), std::runtime_error);
}

TEST_CASE("get_pet with a seed is deterministic", "[generation][seed]")
{
    const auto& gen = shared_generator();
    for (std::uint64_t s = 0; s < 100; ++s)
    {
        REQUIRE(gen.get_pet(pet_request{}, s).to_json() == gen.get_pet(pet_request{}, s).to_json());
        REQUIRE(gen.get_household_pets(household_pets_request{}, s).to_json() ==
                gen.get_household_pets(household_pets_request{}, s).to_json());
    }
}

TEST_CASE("a result replays from its seed", "[generation][seed]")
{
    auto gen = make_loaded_generator();
    const auto v = gen.get_pet(pet_request{});
    REQUIRE(gen.get_pet(pet_request{}, v.seed()).to_json() == v.to_json());
    const auto h = gen.get_household_pets(household_pets_request{});
    REQUIRE(gen.get_household_pets(household_pets_request{}, h.seed()).to_json() == h.to_json());
}

TEST_CASE("explicit per-call seeds replay across generator instances", "[seed]")
{
    const auto first = make_loaded_generator();
    const auto second = make_loaded_generator();
    REQUIRE(first.get_pet(pet_request{}, 42).to_json() == second.get_pet(pet_request{}, 42).to_json());
}

TEST_CASE("every pet is coherent", "[generation][coherence]")
{
    const auto& gen = shared_generator();
    const auto ref = pet_request::default_reference_date;
    std::size_t males = 0;
    std::size_t tortoiseshell_males = 0;
    std::size_t chips = 0;
    for (const auto& country : gen.countries())
    {
        for (std::uint64_t s = 0; s < 300; ++s)
        {
            const auto p = gen.get_pet(pet_in(country), s);
            INFO(p.to_json());
            REQUIRE(p.country_code == country);
            REQUIRE((p.area == "city" || p.area == "town" || p.area == "rural"));
            REQUIRE(days_of(p.birth_date) <= days_of(ref));
            // The age is the whole years from birth to the reference date.
            const auto md = [](const std::chrono::year_month_day& d) {
                return (static_cast<unsigned>(d.month()) * 100U) + static_cast<unsigned>(d.day());
            };
            const int whole = static_cast<int>(ref.year()) - static_cast<int>(p.birth_date.year()) -
                              (md(ref) < md(p.birth_date) ? 1 : 0);
            REQUIRE(whole == p.age);
            REQUIRE(!p.name.empty());
            const bool dog_or_cat = p.species == pet_species::dog || p.species == pet_species::cat;
            if (dog_or_cat)
            {
                REQUIRE(!p.breed.empty());
                REQUIRE(!p.breed_key.empty());
                REQUIRE(colours_of(p).contains(p.colour));
                REQUIRE(p.kind == std::string{dasmig::to_string(p.species)});
            }
            else
            {
                REQUIRE(p.breed.empty());
                REQUIRE(p.colour.empty());
                REQUIRE_FALSE(p.neutered);
                REQUIRE_FALSE(p.size);
            }
            REQUIRE(p.size.has_value() == (p.species == pet_species::dog));
            if (p.second_breed)
            {
                REQUIRE(p.species == pet_species::dog);
                REQUIRE(*p.second_breed != p.breed_key);
                REQUIRE_FALSE(p.fci);
            }
            if (p.neutered) REQUIRE(days_of(ref) - days_of(p.birth_date) >= std::chrono::days{56});
            if (p.chip)
            {
                ++chips;
                REQUIRE(p.chip->code.size() == 15);
                REQUIRE(std::ranges::all_of(p.chip->code, [](char c) { return c >= '0' && c <= '9'; }));
                REQUIRE(std::stoi(p.chip->code.substr(0, 3)) == p.chip->prefix);
                REQUIRE(p.chip->prefix != 999);
                REQUIRE_FALSE(p.chip->reserved);
                REQUIRE(std::stoull(p.chip->code.substr(3)) <= 274'877'906'943ULL);
                REQUIRE(days_of(p.chip->implanted) >= days_of(p.birth_date) + std::chrono::days{56});
                REQUIRE(days_of(p.chip->implanted) <= days_of(ref));
            }
            if (p.species == pet_species::cat && p.sex == dasmig::sex::male)
            {
                ++males;
                if (p.colour == "tortoiseshell" || p.colour == "calico") ++tortoiseshell_males;
            }
        }
    }
    REQUIRE(chips > 0);
    REQUIRE(males > 1000);
    REQUIRE(tortoiseshell_males * 500 < males); // the tables give about 1 in 3,000
}

TEST_CASE("a household's pets are ordered, distinct by name and replay as pets", "[generation][household]")
{
    const auto& gen = shared_generator();
    std::size_t empty = 0;
    std::size_t several = 0;
    for (std::uint64_t s = 0; s < 3000; ++s)
    {
        const auto h = gen.get_household_pets(home_in("US"), s);
        INFO(h.to_json());
        REQUIRE(h.country_code == "US");
        if (h.pets.empty()) ++empty;
        if (h.pets.size() > 1) ++several;
        std::set<std::string> names;
        for (std::size_t i = 0; i < h.pets.size(); ++i)
        {
            const auto& p = h.pets.at(i);
            REQUIRE(p.country_code == "US");
            REQUIRE(p.area == h.area);
            REQUIRE(names.insert(p.name).second);
            if (i > 0) REQUIRE(static_cast<int>(h.pets.at(i - 1).species) <= static_cast<int>(p.species));
            // Pet i is get_pet with the household's country, area and the pet's species and seed.
            pet_request r = pet_in("US");
            r.area = h.area;
            r.species = p.species;
            const auto again = gen.get_pet(r, p.seed());
            REQUIRE(again.seed() == dasmig::core::rng{s}.split("pet").child_seed(i));
            if (i == 0) REQUIRE(again.to_json() == p.to_json());
            else REQUIRE(again.breed == p.breed);
        }
    }
    REQUIRE(empty > 1000); // an empty household is possible, and common
    REQUIRE(several > 100);
}

// ---------------------------------------------------------------------------
// Requests
// ---------------------------------------------------------------------------

TEST_CASE("a given country is used, in any case; an unknown one is an error", "[request]")
{
    const auto& gen = shared_generator();
    REQUIRE(gen.get_pet(pet_in("ch"), 1).country_code == "CH");
    REQUIRE(gen.get_household_pets(home_in("jp"), 1).country_code == "JP");
    REQUIRE_THROWS_WITH(gen.get_pet(pet_in("ZZ"), 1), "Unknown country code: ZZ");
    REQUIRE_THROWS_AS(gen.get_household_pets(home_in("XX"), 1), std::invalid_argument);
    REQUIRE_THROWS_AS(gen.evidence("XX"), std::invalid_argument);
}

TEST_CASE("species, kind and breed imply each other and must agree", "[request]")
{
    const auto& gen = shared_generator();
    pet_request r = pet_in("GB");
    r.kind = "rabbit";
    for (std::uint64_t s = 0; s < 20; ++s)
    {
        const auto p = gen.get_pet(r, s);
        REQUIRE(p.species == pet_species::small_mammal);
        REQUIRE(p.kind == "rabbit");
    }
    r = pet_in("GB");
    r.breed = "labrador_retriever";
    const auto lab = gen.get_pet(r, 3);
    REQUIRE(lab.species == pet_species::dog);
    REQUIRE(lab.breed == "Labrador Retriever");
    REQUIRE(lab.fci);
    REQUIRE(lab.size == dasmig::dog_size::large);
    r.breed = "maine_coon";
    REQUIRE(gen.get_pet(r, 3).species == pet_species::cat);
    r.breed = "cross";
    const auto cross = gen.get_pet(r, 3);
    REQUIRE(cross.second_breed);
    r.breed = "mixed";
    REQUIRE(gen.get_pet(r, 3).breed == "Mixed breed");

    r.species = pet_species::cat;
    REQUIRE_THROWS_AS(gen.get_pet(r, 1), std::invalid_argument); // mixed is a dog class
    r.breed = "labrador_retriever";
    REQUIRE_THROWS_AS(gen.get_pet(r, 1), std::invalid_argument);
    r = pet_in("GB");
    r.kind = "budgerigar";
    r.species = pet_species::fish;
    REQUIRE_THROWS_AS(gen.get_pet(r, 1), std::invalid_argument);
    r = pet_in("GB");
    r.kind = "dragon";
    REQUIRE_THROWS_AS(gen.get_pet(r, 1), std::invalid_argument);
    r = pet_in("GB");
    r.breed = "no_such_breed";
    REQUIRE_THROWS_AS(gen.get_pet(r, 1), std::invalid_argument);
}

TEST_CASE("the area follows the request, then the place's population", "[request]")
{
    const auto& gen = shared_generator();
    pet_request r = pet_in("FR");
    r.area = "rural";
    REQUIRE(gen.get_pet(r, 1).area == "rural");
    r.area.reset();
    r.place_population = 2'000'000;
    REQUIRE(gen.get_pet(r, 1).area == "city");
    r.place_population = 9'000;
    REQUIRE(gen.get_pet(r, 1).area == "town");
    r.place_population = 900;
    REQUIRE(gen.get_pet(r, 1).area == "rural");
    r.area = "suburb";
    REQUIRE_THROWS_AS(gen.get_pet(r, 1), std::invalid_argument);
    auto h = home_in("FR");
    h.place_population = 120'000;
    REQUIRE(gen.get_household_pets(h, 1).area == "city");
}

TEST_CASE("a forced field is kept and the other streams do not move", "[request][seed]")
{
    const auto& gen = shared_generator();
    pet_request base = pet_in("CH");
    base.species = pet_species::dog;
    for (std::uint64_t s = 0; s < 50; ++s)
    {
        const auto p = gen.get_pet(base, s);
        pet_request r = base;
        r.sex = p.sex == dasmig::sex::female ? dasmig::sex::male : dasmig::sex::female;
        const auto q = gen.get_pet(r, s);
        REQUIRE(q.sex == *r.sex);
        REQUIRE(q.breed == p.breed);
        REQUIRE(q.birth_date == p.birth_date);
        REQUIRE(q.chip.has_value() == p.chip.has_value());

        r = base;
        r.age = 7;
        const auto a = gen.get_pet(r, s);
        REQUIRE(a.age == 7);
        REQUIRE(a.breed == p.breed);
        REQUIRE(a.sex == p.sex);
        REQUIRE(a.name == p.name);

        r = base;
        r.breed = "border_collie";
        const auto b = gen.get_pet(r, s);
        REQUIRE(b.breed_key == "border_collie");
        REQUIRE(b.sex == p.sex);
        REQUIRE(b.birth_date == p.birth_date);
    }
}

TEST_CASE("age, language and reference date are checked", "[request][errors]")
{
    const auto& gen = shared_generator();
    pet_request r = pet_in("DE");
    r.species = pet_species::dog;
    r.age = 30;
    REQUIRE_THROWS_AS(gen.get_pet(r, 1), std::invalid_argument);
    r.age = 0;
    REQUIRE(gen.get_pet(r, 1).age == 0);
    r.age.reset();
    r.language = "xx";
    REQUIRE_THROWS_AS(gen.get_pet(r, 1), std::invalid_argument);
    r.language = "de";
    std::set<std::string> german;
    for (std::uint64_t s = 0; s < 200; ++s) german.insert(gen.get_pet(r, s).name);
    REQUIRE(german.size() > 20);
    r.language.reset();
    r.reference_date = std::chrono::year{2023} / 2 / 30;
    REQUIRE_THROWS_AS(gen.get_pet(r, 1), std::invalid_argument);
    r.reference_date = std::chrono::year{2024} / 2 / 29;
    for (std::uint64_t s = 0; s < 200; ++s) REQUIRE(days_of(gen.get_pet(r, s).birth_date) <= days_of(r.reference_date));
}

TEST_CASE("household inputs must agree", "[request][household][errors]")
{
    const auto& gen = shared_generator();
    auto h = home_in("BR");
    h.household_type = "one_person";
    h.household_size = 2;
    REQUIRE_THROWS_AS(gen.get_household_pets(h, 1), std::invalid_argument);
    h.household_size = 1;
    REQUIRE_NOTHROW(gen.get_household_pets(h, 1));
    h.children = 1;
    REQUIRE_THROWS_AS(gen.get_household_pets(h, 1), std::invalid_argument);
    h = home_in("BR");
    h.household_size = 2;
    h.children = 2;
    REQUIRE_THROWS_AS(gen.get_household_pets(h, 1), std::invalid_argument);
    h = home_in("BR");
    h.household_size = 0;
    REQUIRE_THROWS_AS(gen.get_household_pets(h, 1), std::invalid_argument);
    h = home_in("BR");
    h.dwelling_type = "castle";
    REQUIRE_THROWS_AS(gen.get_household_pets(h, 1), std::invalid_argument);
    h = home_in("BR");
    h.household_type = "commune";
    REQUIRE_THROWS_AS(gen.get_household_pets(h, 1), std::invalid_argument);
    h = home_in("BR");
    h.anchor_age = 15;
    REQUIRE_THROWS_AS(gen.get_household_pets(h, 1), std::invalid_argument);
    h.anchor_age = 111;
    REQUIRE_THROWS_AS(gen.get_household_pets(h, 1), std::invalid_argument);
    h.anchor_age = 40;
    REQUIRE_NOTHROW(gen.get_household_pets(h, 1));
}

TEST_CASE("safe mode gives the test code and changes nothing else", "[request][safe]")
{
    const auto& gen = shared_generator();
    pet_request r = pet_in("GB");
    r.species = pet_species::dog;
    std::size_t chipped = 0;
    for (std::uint64_t s = 0; s < 300; ++s)
    {
        const auto p = gen.get_pet(r, s);
        pet_request safe = r;
        safe.safe = true;
        const auto q = gen.get_pet(safe, s);
        REQUIRE(q.chip.has_value() == p.chip.has_value());
        REQUIRE(q.name == p.name);
        REQUIRE(q.breed == p.breed);
        if (!q.chip) continue;
        ++chipped;
        REQUIRE(q.chip->prefix == 999);
        REQUIRE(q.chip->code.starts_with("999"));
        REQUIRE(q.chip->prefix_kind == "test");
        REQUIRE(q.chip->reserved);
        REQUIRE(q.chip->implanted == p.chip->implanted);
    }
    REQUIRE(chipped > 100);
}

// ---------------------------------------------------------------------------
// Statistics
// ---------------------------------------------------------------------------

TEST_CASE("household rates recover the national rates", "[stats][household]")
{
    const auto& gen = shared_generator();
    constexpr int n = 20000;
    // US: the refit's 0.410 (dogs) and 0.253 (cats), over its areas.
    int dogs = 0;
    int cats = 0;
    for (std::uint64_t s = 0; s < n; ++s)
    {
        const auto h = gen.get_household_pets(home_in("US"), s);
        dogs += std::ranges::any_of(h.pets, [](const auto& p) { return p.species == pet_species::dog; }) ? 1 : 0;
        cats += std::ranges::any_of(h.pets, [](const auto& p) { return p.species == pet_species::cat; }) ? 1 : 0;
    }
    REQUIRE(dogs / double{n} == Catch::Approx(0.410).margin(0.015));
    REQUIRE(cats / double{n} == Catch::Approx(0.253).margin(0.015));
}

TEST_CASE("household inputs move the rates the measured way", "[stats][household]")
{
    const auto& gen = shared_generator();
    constexpr int n = 8000;
    const auto dog_rate = [&](const household_pets_request& r) {
        int d = 0;
        for (std::uint64_t s = 0; s < n; ++s)
        {
            const auto h = gen.get_household_pets(r, s);
            d += !h.pets.empty() && h.pets.front().species == pet_species::dog ? 1 : 0;
        }
        return d / double{n};
    };
    auto flat = home_in("BR");
    flat.dwelling_type = "flat_large";
    auto house = home_in("BR");
    house.dwelling_type = "detached";
    REQUIRE(dog_rate(flat) + 0.08 < dog_rate(house));

    auto alone = home_in("BR");
    alone.household_size = 1;
    auto family = home_in("BR");
    family.household_size = 5;
    REQUIRE(dog_rate(alone) + 0.08 < dog_rate(family));

    // The largest cities keep fewer dogs than smaller ones.
    auto metropolis = home_in("BR");
    metropolis.place_population = 12'000'000;
    auto small_city = home_in("BR");
    small_city.place_population = 60'000;
    REQUIRE(dog_rate(metropolis) + 0.03 < dog_rate(small_city));
}

TEST_CASE("dog classes and sizes follow the country", "[stats]")
{
    const auto& gen = shared_generator();
    constexpr int n = 10000;
    const auto shares = [&](const char* country) {
        pet_request r = pet_in(country);
        r.species = pet_species::dog;
        int mixed = 0;
        int small = 0;
        for (std::uint64_t s = 0; s < n; ++s)
        {
            const auto p = gen.get_pet(r, s);
            mixed += p.breed_key == "mixed" ? 1 : 0;
            small += *p.size <= dasmig::dog_size::small ? 1 : 0;
        }
        return std::pair{mixed / double{n}, small / double{n}};
    };
    const auto [us_mixed, us_small] = shares("US");
    const auto [in_mixed, in_small] = shares("IN");
    const auto [jp_mixed, jp_small] = shares("JP");
    REQUIRE(us_mixed == Catch::Approx(0.062).margin(0.01));
    REQUIRE(us_small == Catch::Approx(0.592).margin(0.015));
    REQUIRE(jp_small == Catch::Approx(0.733).margin(0.015));
    REQUIRE(in_mixed > 0.85);
    REQUIRE(in_small < us_small);
    (void)jp_mixed;
}

// ---------------------------------------------------------------------------
// Evidence, conversion and JSON
// ---------------------------------------------------------------------------

TEST_CASE("a chip rule covers every animal or those born from its year", "[stats][chip]")
{
    const auto& gen = shared_generator();
    using namespace std::chrono;
    constexpr int draws = 3000;

    // England's 2016 rule covers every dog: a dog born in 2014 is chipped at the
    // rule's rate, by the end of 2016 at the latest.
    pet_request gb = pet_in("GB");
    gb.species = pet_species::dog;
    gb.age = 11; // born 2013 or 2014 at the default reference date
    int chipped = 0;
    for (std::uint64_t s = 0; s < draws; ++s)
    {
        const auto p = gen.get_pet(gb, s);
        if (!p.chip) continue;
        ++chipped;
        if (p.birth_date.year() < year{2016}) REQUIRE(days_of(p.chip->implanted) <= sys_days{year{2016} / 12 / 31});
    }
    REQUIRE(std::abs(chipped / double{draws} - 0.9) < 0.03);

    // Japan's 2022 rule covers animals born from 2022: an older dog takes the
    // earlier rate, any time in its life.
    pet_request jp = pet_in("JP");
    jp.species = pet_species::dog;
    jp.age = 8;
    chipped = 0;
    for (std::uint64_t s = 0; s < draws; ++s) chipped += gen.get_pet(jp, s).chip ? 1 : 0;
    REQUIRE(std::abs(chipped / double{draws} - 0.245) < 0.03);
    jp.age = 1;
    chipped = 0;
    for (std::uint64_t s = 0; s < draws; ++s) chipped += gen.get_pet(jp, s).chip ? 1 : 0;
    REQUIRE(std::abs(chipped / double{draws} - 0.5) < 0.03);
}

TEST_CASE("evidence per field and per result", "[evidence]")
{
    const auto& gen = shared_generator();
    const auto us = gen.evidence("us");
    REQUIRE(us.population == "measured");
    REQUIRE(us.breed == "measured");
    REQUIRE(us.chip == "curated");
    REQUIRE(us.to_string().starts_with("population=measured "));
    REQUIRE(gen.evidence("AD").population == "modelled");
    std::set<std::string> seen;
    for (std::uint64_t s = 0; s < 500; ++s)
    {
        seen.insert(gen.get_pet(pet_request{}, s).evidence);
        seen.insert(gen.get_household_pets(household_pets_request{}, s).evidence);
    }
    for (const auto& e : seen) REQUIRE((e == "measured" || e == "curated" || e == "modelled"));
    REQUIRE(seen.contains("modelled"));
}

TEST_CASE("string conversion and streaming give the summary", "[conversion]")
{
    const auto& gen = shared_generator();
    pet_request r = pet_in("CH");
    r.breed = "labrador_retriever";
    const auto v = gen.get_pet(r, std::uint64_t{5});
    const std::string s = v;
    std::ostringstream os;
    os << v;
    REQUIRE(s == v.to_string());
    REQUIRE(os.str() == s);
    REQUIRE(s.starts_with("CH, "));
    REQUIRE(s.find(", dog, Labrador Retriever, ") != std::string::npos);
    REQUIRE(s.find(dasmig::pet::date_text(v.birth_date)) != std::string::npos);

    auto h = home_in("DE");
    for (std::uint64_t seed = 0; seed < 50; ++seed)
    {
        const auto home = gen.get_household_pets(h, seed);
        const std::string text = home;
        if (home.pets.empty()) REQUIRE(text.ends_with("no pets"));
        else REQUIRE(text.find(home.pets.front().name) != std::string::npos);
    }
}

TEST_CASE("to_json and signature", "[json]")
{
    const auto& gen = shared_generator();
    const auto v = gen.get_pet(pet_request{}, std::uint64_t{99});
    REQUIRE(v.signature().seed == 99);
    REQUIRE(v.seed() == 99);
    REQUIRE(v.signature().data == gen.data_hash());
    const auto json = v.to_json();
    REQUIRE(json.starts_with(R"({"country_code":")"));
    REQUIRE(json.find(R"("signature":{"seed":"0000000000000063")") != std::string::npos);

    dasmig::core::json_writer w;
    w.begin_array();
    v.to_json(w);
    w.end_array();
    REQUIRE(w.str() == "[" + json + "]");

    pet_request r = pet_in("GB");
    r.species = pet_species::dog;
    r.age = 5;
    for (std::uint64_t s = 0; s < 100; ++s)
    {
        const auto p = gen.get_pet(r, s);
        if (!p.chip) continue;
        REQUIRE(p.to_json().find(R"("chip":{"code":")" + p.chip->code + R"(")") != std::string::npos);
        break;
    }
    const auto h = gen.get_household_pets(home_in("US"), 7);
    REQUIRE(h.to_json().starts_with(R"({"country_code":"US","area":")"));
    REQUIRE(h.to_json().find(R"("pets":[)") != std::string::npos);
}

// ---------------------------------------------------------------------------
// Known answers (rule 2): the same seed and data give these exact results on
// every compiler and platform. A change here is a change of output and needs
// a major version.
// ---------------------------------------------------------------------------

static constexpr std::uint64_t lite_hash = 0x81b3429863d13a1bULL;
static constexpr const char* kat_pet_1 =
    R"({"country_code":"ES","area":"rural","species":"small_mammal","kind":"rabbit","breed":"","breed_key":"","second_breed":null,"cross_name":null,"fci":null,"size":null,"sex":"male","neutered":false,"birth_date":"2023-04-12","age":2,"colour":"","name":"Buddy","chip":null,"evidence":"modelled","signature":{"seed":"0000000000000001","data":"81b3429863d13a1b"}})";
static constexpr const char* kat_pet_ch_3 =
    R"({"country_code":"CH","area":"town","species":"dog","kind":"dog","breed":"Beagle","breed_key":"beagle","second_breed":null,"cross_name":null,"fci":161,"size":"small","sex":"male","neutered":true,"birth_date":"2023-12-02","age":1,"colour":"black_tan","name":"Simba","chip":{"code":"756161077475317","prefix":756,"prefix_kind":"country","implanted":"2024-02-18","reserved":false},"evidence":"modelled","signature":{"seed":"0000000000000003","data":"81b3429863d13a1b"}})";
static constexpr const char* kat_home_br_1 =
    R"({"country_code":"BR","area":"town","pets":[{"country_code":"BR","area":"town","species":"dog","kind":"dog","breed":"Mixed breed","breed_key":"mixed","second_breed":null,"cross_name":null,"fci":null,"size":"large","sex":"male","neutered":false,"birth_date":"2013-11-14","age":11,"colour":"brown","name":"Lucas","chip":{"code":"900221138117352","prefix":900,"prefix_kind":"shared","implanted":"2015-07-13","reserved":false},"evidence":"modelled","signature":{"seed":"980ec29c74c6e691","data":"81b3429863d13a1b"}}],"evidence":"modelled","signature":{"seed":"0000000000000001","data":"81b3429863d13a1b"}})";
static constexpr std::uint64_t kat_pets_10000 = 0x8eecf9c33ce08c70ULL;
static constexpr std::uint64_t kat_homes_10000 = 0x8ee0931222dfea1cULL;

static std::uint64_t fnv(std::uint64_t h, const std::string& text)
{
    for (const char c : text)
    {
        h ^= static_cast<unsigned char>(c);
        h *= 0x100000001b3ULL;
    }
    return h;
}

TEST_CASE("known answers for fixed seeds", "[kat]")
{
    dasmig::ptg gen;
    gen.load(std::filesystem::path{"resources/lite"});
    if (!gen.has_data()) gen.load(std::filesystem::path{"../resources/lite"});
    REQUIRE(gen.has_data());
    REQUIRE(gen.data_hash() == lite_hash);

    REQUIRE(gen.get_pet(pet_request{}, std::uint64_t{1}).to_json() == kat_pet_1);
    pet_request ch = pet_in("CH");
    ch.species = pet_species::dog;
    REQUIRE(gen.get_pet(ch, std::uint64_t{3}).to_json() == kat_pet_ch_3);
    REQUIRE(gen.get_household_pets(home_in("BR"), std::uint64_t{1}).to_json() == kat_home_br_1);

    std::uint64_t pets = 0xcbf29ce484222325ULL;
    std::uint64_t homes = 0xcbf29ce484222325ULL;
    for (std::uint64_t s = 0; s < 10000; ++s)
    {
        pets = fnv(pets, gen.get_pet(pet_request{}, s).to_json());
        homes = fnv(homes, gen.get_household_pets(household_pets_request{}, s).to_json());
    }
    REQUIRE(pets == kat_pets_10000);
    REQUIRE(homes == kat_homes_10000);
}

// ---------------------------------------------------------------------------
// Extending data (rule 8)
// ---------------------------------------------------------------------------

TEST_CASE("extend overrides rows and reloading drops the layers", "[extend]")
{
    auto gen = make_loaded_generator();
    const auto base_hash = gen.data_hash();
    pet_request dogs = pet_in("DE");
    dogs.species = pet_species::dog;
    const auto before = gen.get_pet(dogs, std::uint64_t{7});

    // Every German dog a Labrador Retriever.
    const auto& info = gen.extend_from_string(dasmig::pet_table::areas,
                                              "country_code\tarea\tdog_households\tcat_households\tother_households\t"
                                              "pets_per_household\tdog\tcat\tbird\tsmall_mammal\tfish\treptile\tnamed\t"
                                              "cross\tmixed\tsmall_dogs\tpedigree_cats\tplace_slope_dog\tplace_slope_cat\n"
                                              "DE\tcity\t0.2\t0.2\t0.2\t1\t1\t0\t0\t0\t0\t0\t1\t0\t0\t0\t0\t0\t0\n"
                                              "DE\ttown\t0.2\t0.2\t0.2\t1\t1\t0\t0\t0\t0\t0\t1\t0\t0\t0\t0\t0\t0\n"
                                              "DE\trural\t0.2\t0.2\t0.2\t1\t1\t0\t0\t0\t0\t0\t1\t0\t0\t0\t0\t0\t0\n",
                                              "areas.tsv");
    REQUIRE(info.replaced == 3);
    gen.extend_from_string(dasmig::pet_table::breed_shares,
                           "country_code\tspecies\tbreed_key\tshare\nDE\tdog\tlabrador_retriever\t1000\n", "labs.tsv");
    REQUIRE(gen.data_hash() != base_hash);
    REQUIRE(gen.layers(dasmig::pet_table::areas).size() == 2);
    std::size_t labs = 0;
    for (std::uint64_t s = 0; s < 200; ++s)
    {
        const auto p = gen.get_pet(pet_in("DE"), s);
        REQUIRE(p.species == pet_species::dog);
        labs += p.breed_key == "labrador_retriever" ? 1 : 0;
    }
    REQUIRE(labs > 150);
    REQUIRE(gen.get_pet(dogs, 7).signature().data == gen.data_hash());

    // A new language of names whose weights name every animal.
    gen.extend_from_string(dasmig::pet_table::names,
                           "language\tspecies\tname\tweight_female\tweight_male\nit\tdog\tRex\t0\t1\nit\tdog\tBelle\t1\t0\n",
                           "it.tsv");
    pet_request it = pet_in("IT");
    it.species = pet_species::dog;
    it.language = "it";
    for (std::uint64_t s = 0; s < 20; ++s)
    {
        const auto p = gen.get_pet(it, s);
        REQUIRE(p.name == (p.sex == dasmig::sex::male ? "Rex" : "Belle"));
    }

    // Outside English, weights are shares of the animals: what they leave is English.
    gen.extend_from_string(dasmig::pet_table::names,
                           "language\tspecies\tname\tweight_female\tweight_male\nnl\tdog\tBobbie\t0.3\t0.3\n",
                           "nl.tsv");
    pet_request nl = pet_in("NL");
    nl.species = pet_species::dog;
    nl.language = "nl";
    int bobbie = 0;
    constexpr int draws = 4000;
    for (std::uint64_t s = 0; s < draws; ++s) bobbie += gen.get_pet(nl, s).name == "Bobbie" ? 1 : 0;
    REQUIRE(std::abs(bobbie / double{draws} - 0.3) < 0.03);
    // A language with dog names only names its cats in English.
    nl.species = pet_species::cat;
    for (std::uint64_t s = 0; s < 50; ++s) REQUIRE(gen.get_pet(nl, s).name != "Bobbie");

    // Reloading the base drops every layer.
    REQUIRE(gen.load(dasmig::dataset::lite));
    REQUIRE(gen.data_hash() == base_hash);
    REQUIRE(gen.get_pet(dogs, std::uint64_t{7}).to_json() == before.to_json());
}

TEST_CASE("a bad layer is rejected and leaves the data unchanged", "[extend][errors]")
{
    auto gen = make_loaded_generator();
    const auto hash = gen.data_hash();
    using dasmig::pet_table;

    REQUIRE_THROWS_WITH(gen.extend_from_string(pet_table::neuter,
                                               "country_code\tspecies\tsex\tage_band\tshare\nDE\tdog\tfemale\t2\tmost\n",
                                               "bad.tsv"),
                        "bad.tsv:2: column 'share': expected a number, got 'most'");
    REQUIRE_THROWS_AS(gen.extend_from_string(pet_table::neuter,
                                             "country_code\tspecies\tsex\tage_band\tshare\nDE\tdog\tfemale\t2\t1.5\n",
                                             "range.tsv"),
                      dasmig::core::tsv_error);
    REQUIRE_THROWS_AS(gen.extend_from_string(pet_table::chips,
                                             "country_code\tprefix\tshare\tkind\nDE\t999\t1\tmanufacturer\n", "test.tsv"),
                      dasmig::core::tsv_error); // 999 is for tests
    REQUIRE_THROWS_AS(gen.extend_from_string(pet_table::breed_shares,
                                             "country_code\tspecies\tbreed_key\tshare\nDE\tdog\tmaine_coon\t1\n", "cat.tsv"),
                      dasmig::core::tsv_error); // a cat breed among dogs
    REQUIRE_THROWS_AS(gen.extend_from_string(pet_table::crosses,
                                             "species\tbreed_a\tbreed_b\tshare\ndog\tpug\tpug\t1\n", "self.tsv"),
                      dasmig::core::tsv_error);
    REQUIRE_THROWS_AS(gen.extend_from_string(pet_table::ownership_odds,
                                             "species\tdimension\tvalue\tlog_odds\ndog\tdwelling\tcastle\t1\n", "odds.tsv"),
                      dasmig::core::tsv_error);
    REQUIRE_THROWS_AS(gen.extend_from_string(pet_table::kinds,
                                             "country_code\tspecies\tkind\tshare\tlifespan\nworld\tdog\tpuppy\t1\t10\n", "kind.tsv"),
                      dasmig::core::tsv_error);
    // A country with no other table does not fit.
    REQUIRE_THROWS_AS(gen.extend_from_string(pet_table::countries,
                                             "country_code\thouseholds\tcity\ttown\trural\tdogs\tcats\tbirds\t"
                                             "small_mammals\tfish\treptiles\tname_language\n"
                                             "ZZ\t1000\t0.5\t0.3\t0.2\t10\t10\t1\t1\t1\t1\ten\n",
                                             "new.tsv"),
                      std::invalid_argument);
    REQUIRE_THROWS_AS(gen.extend(std::filesystem::path{"pets.tsv"}), std::invalid_argument);

    REQUIRE(gen.data_hash() == hash);
    REQUIRE(gen.layers(pet_table::countries).size() == 1);
    REQUIRE(gen.countries().size() == 199);
}

#ifdef DASMIG_PET_EMBED
TEST_CASE("compiled-in data needs no files and matches them", "[embed]")
{
    const auto old_cwd = std::filesystem::current_path();
    const auto tmp = std::filesystem::temp_directory_path() / "ptg_embed_dir";
    std::filesystem::create_directories(tmp);
    std::filesystem::current_path(tmp);
    dasmig::ptg gen;
    const bool loaded = gen.load(dasmig::dataset::lite);
    std::filesystem::current_path(old_cwd);
    std::filesystem::remove_all(tmp);

    REQUIRE(loaded);
    REQUIRE(gen.layers(dasmig::pet_table::countries).front().source == "embedded:lite/countries.tsv");
    REQUIRE(gen.data_hash() == lite_hash); // same as the files
    REQUIRE(gen.get_pet(pet_request{}, std::uint64_t{1}).to_json() == kat_pet_1);
}
#endif

// ---------------------------------------------------------------------------
// Batch generation
// ---------------------------------------------------------------------------

TEST_CASE("pet batch: items equal the single calls for any thread count", "[batch]")
{
    auto gen = make_loaded_generator();
    const auto request = pet_request{};
    const auto batch = gen.get_pet_batch(request, {.count = 200, .threads = 1}, 77);
    REQUIRE(batch.size() == 200);
    for (std::uint64_t i = 0; i < batch.size(); ++i)
    {
        REQUIRE(batch[i].to_json() == gen.get_pet(request, dasmig::core::item_seed(77, i)).to_json());
    }

    // A range is computed directly, on any number of threads.
    const auto tail = gen.get_pet_batch(request, {.count = 100, .first = 100, .threads = 4}, 77);
    REQUIRE(tail.size() == 100);
    for (std::size_t i = 0; i < tail.size(); ++i)
    {
        REQUIRE(tail[i].to_json() == batch[100 + i].to_json());
    }
    for (const std::size_t threads : {2U, 7U, 0U})
    {
        const auto other = gen.get_pet_batch(request, {.count = 200, .threads = threads}, 77);
        REQUIRE(other.size() == batch.size());
        for (std::size_t i = 0; i < other.size(); ++i)
        {
            REQUIRE(other[i].to_json() == batch[i].to_json());
        }
    }

    // Without a seed the batch still has the requested size.
    REQUIRE(gen.get_pet_batch(request, {.count = 5}).size() == 5);
}

TEST_CASE("pet batch: streaming gives the same items in order", "[batch]")
{
    auto gen = make_loaded_generator();
    const auto request = pet_request{};
    const auto batch = gen.get_pet_batch(request, {.count = 300, .first = 10, .threads = 3}, 5);
    std::uint64_t next = 10;
    std::size_t seen = 0;
    gen.for_each_pet(request, {.count = 300, .first = 10, .threads = 3}, 5,
                     [&](std::uint64_t index, const dasmig::pet& item)
                     {
                         REQUIRE(index == next);
                         REQUIRE(item.to_json() == batch[seen].to_json());
                         ++next;
                         ++seen;
                     });
    REQUIRE(seen == batch.size());
}

TEST_CASE("household batch: items equal the single calls and stream in order", "[batch][household]")
{
    auto gen = make_loaded_generator();
    const auto request = household_pets_request{};
    const auto batch = gen.get_household_pets_batch(request, {.count = 150, .threads = 3}, 9);
    REQUIRE(batch.size() == 150);
    for (std::uint64_t i = 0; i < batch.size(); ++i)
    {
        REQUIRE(batch[i].to_json() == gen.get_household_pets(request, dasmig::core::item_seed(9, i)).to_json());
    }
    std::size_t seen = 0;
    gen.for_each_household_pets(request, {.count = 150, .threads = 2}, 9,
                                [&](std::uint64_t index, const dasmig::household_pets& item)
                                {
                                    REQUIRE(index == seen);
                                    REQUIRE(item.to_json() == batch[seen].to_json());
                                    ++seen;
                                });
    REQUIRE(seen == batch.size());
    REQUIRE(gen.get_household_pets_batch(request, {.count = 4}).size() == 4);
}

TEST_CASE("pet batch: known answer of 10,000 items", "[batch][kat]")
{
    auto gen = make_loaded_generator();
    const auto request = pet_request{};
    std::uint64_t hash = 0xcbf29ce484222325ULL;
    gen.for_each_pet(request, {.count = 10000, .threads = 4}, 1,
                     [&](std::uint64_t, const dasmig::pet& item)
                     { hash = dasmig::core::hash_combine(hash, dasmig::core::fnv1a64(item.to_json())); });
    REQUIRE(hash == 0x7133ce2579f88320ULL);
}
