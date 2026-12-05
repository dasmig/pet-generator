// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Diego Dasso Migotto

#ifndef DASMIG_PETGEN_HPP
#define DASMIG_PETGEN_HPP

#include "core.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <format>
#include <map>
#include <optional>
#include <ostream>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <system_error>
#include <unordered_map>
#include <utility>
#include <vector>

#ifdef DASMIG_PET_EMBED
#include "petgen_data.hpp"
#endif

/// @file petgen.hpp
/// @brief Pet Generator library — household pets that fit their country and home: species, breed, sex, age, colour, name and microchip for C++23.
/// @author Diego Dasso Migotto (diegomigotto at hotmail dot com)
/// @see See doc/usage.md for the narrative tutorial.

DASMIG_CORE_REQUIRE(1, 4);

namespace dasmig
{

/// @brief The group a pet belongs to.
enum class pet_species : std::uint8_t
{
    dog,          ///< A dog.
    cat,          ///< A cat.
    bird,         ///< A cage bird (budgerigar, canary, ...).
    small_mammal, ///< A rabbit, guinea pig, hamster, ...
    fish,         ///< An aquarium, counted once.
    reptile       ///< A terrarium animal (tortoise, gecko, ...).
};

/// @brief A dog's size class, from its breed (FCI and VetCompass groupings).
enum class dog_size : std::uint8_t
{
    toy,    ///< Toy breeds (Chihuahua, Yorkshire Terrier).
    small,  ///< Small breeds (Dachshund, Jack Russell Terrier).
    medium, ///< Medium breeds (Border Collie, Cocker Spaniel).
    large,  ///< Large breeds (Labrador Retriever, German Shepherd).
    giant   ///< Giant breeds (Great Dane, Mastiff).
};

/// @brief The library's tables, for extend() and layers().
enum class pet_table : std::uint8_t
{
    countries,      ///< `countries.tsv`: households, area mix, animals by group, the names' language.
    areas,          ///< `areas.tsv`: household rates, species mix and breed classes per area.
    ownership_odds, ///< `ownership_odds.tsv`: the household odds by dwelling, size, children, age and dog.
    counts,         ///< `counts.tsv`: dogs and cats per owning household.
    breeds,         ///< `breeds.tsv`: the breed catalogue.
    breed_shares,   ///< `breed_shares.tsv`: breed shares per country.
    crosses,        ///< `crosses.tsv`: the pairs of crossed breeds.
    colours,        ///< `colours.tsv`: colours per breed, with the female share.
    life,           ///< `life.tsv`: survival by age.
    neuter,         ///< `neuter.tsv`: neutered share by country, species, sex and age band.
    names,          ///< `names.tsv`: names by language, species and sex; outside English the weights are shares of the animals and the rest take English names.
    chips,          ///< `chips.tsv`: microchip prefixes and compulsory birth years.
    kinds           ///< `kinds.tsv`: kinds within the smaller groups.
};

/// @brief The lower-case name of a species, as in the data and JSON.
/// @param s Species.
/// @return `"dog"`, `"cat"`, `"bird"`, `"small_mammal"`, `"fish"` or `"reptile"`.
[[nodiscard]] constexpr std::string_view to_string(pet_species s) noexcept
{
    constexpr std::array<std::string_view, 6> names{"dog", "cat", "bird", "small_mammal", "fish", "reptile"};
    return names.at(static_cast<std::size_t>(s));
}

/// @brief The lower-case name of a size class, as in the data and JSON.
/// @param s Size class.
/// @return `"toy"`, `"small"`, `"medium"`, `"large"` or `"giant"`.
[[nodiscard]] constexpr std::string_view to_string(dog_size s) noexcept
{
    constexpr std::array<std::string_view, 5> names{"toy", "small", "medium", "large", "giant"};
    return names.at(static_cast<std::size_t>(s));
}

/// @brief Reads a species name written by to_string().
/// @param text Text to read.
/// @return The species, or an empty optional for any other text.
[[nodiscard]] constexpr std::optional<pet_species> parse_pet_species(std::string_view text) noexcept
{
    for (std::size_t i = 0; i < 6; ++i)
    {
        if (to_string(static_cast<pet_species>(i)) == text) return static_cast<pet_species>(i);
    }
    return std::nullopt;
}

/// @brief The dwelling types a household request takes: property-generator's
///        names.
inline constexpr std::array<std::string_view, 6> pet_dwelling_types{"detached",   "semi_detached", "flat_small",
                                                                    "flat_large", "informal",      "other"};

/// @brief The household types a household request takes:
///        relationship-generator's names.
inline constexpr std::array<std::string_view, 7> pet_household_types{
    "one_person", "couple", "nuclear", "single_parent", "with_parents", "multi_generation", "other"};

// NOLINTBEGIN(readability-redundant-member-init)

/// @brief What a pet call asks for.
///
/// Every generation call takes one; `pet_request{}` asks for the defaults.
/// A given field is used as it is and the rest is drawn to fit it
/// (doc/usage.md).
struct pet_request
{
    /// @brief The default reference date, 2025-07-01 (as company-generator).
    static constexpr std::chrono::year_month_day default_reference_date{
        std::chrono::year{2025}, std::chrono::month{7}, std::chrono::day{1}};

    std::optional<std::string> country{};            ///< ISO alpha-2, any case; unset: drawn by the species' animals.
    std::optional<pet_species> species{};            ///< Unset: from the country's pets (or the kind or breed).
    std::optional<std::string> kind{};               ///< `"rabbit"`, `"budgerigar"`, `"dog"`; implies the species.
    std::optional<std::string> area{};               ///< `"city"`, `"town"` or `"rural"`; unset: from place_population, else drawn.
    std::optional<std::uint64_t> place_population{}; ///< The place's population (city-generator); sets `area`.
    std::optional<std::string> breed{};              ///< A breed key, `"mixed"` or `"cross"`; implies the species.
    std::optional<dasmig::sex> sex{};                ///< Unset: drawn.
    std::optional<std::uint8_t> age{};               ///< Whole years; must be within the species' life table.
    std::optional<std::string> language{};           ///< Names' language (`"en"`, `"de"`, `"fr"`, `"pt"`, `"es"`, `"ru"`, `"hi"`); unset: the country's, else English.
    std::chrono::year_month_day reference_date{default_reference_date}; ///< No pet is born or chipped after it.
    bool safe{false};     ///< The chip carries the test code 999, which no animal may hold.
    bool weighted{true};  ///< False: countries are drawn uniformly, the rest still by the data.
};

/// @brief What a household call asks for.
///
/// Every input is optional; one that is given moves the odds of keeping
/// each species (section 5.3 of the design), one that is not leaves the
/// area's rate as it is.
struct household_pets_request
{
    /// @brief The default reference date, 2025-07-01.
    static constexpr std::chrono::year_month_day default_reference_date{
        std::chrono::year{2025}, std::chrono::month{7}, std::chrono::day{1}};

    std::optional<std::string> country{};            ///< ISO alpha-2; unset: drawn by households.
    std::optional<std::string> dwelling_type{};      ///< One of pet_dwelling_types.
    std::optional<std::string> area{};               ///< `"city"`, `"town"` or `"rural"`.
    std::optional<std::uint64_t> place_population{}; ///< Sets `area`, and in a city moves the rates by its size.
    std::optional<std::uint8_t> household_size{};    ///< People in the household, 1 or more.
    std::optional<std::string> household_type{};     ///< One of pet_household_types.
    std::optional<std::uint8_t> children{};          ///< Members under 18.
    std::optional<std::uint8_t> anchor_age{};        ///< The reference person's age, 16 to 110.
    std::optional<std::string> language{};           ///< Names' language; unset: the country's.
    std::chrono::year_month_day reference_date{default_reference_date}; ///< As pet_request.
    bool safe{false};    ///< As pet_request.
    bool weighted{true}; ///< False: countries are drawn uniformly.
};

/// @brief An ISO 11784 microchip.
struct microchip
{
    std::string code;        ///< 15 digits: the 3-digit prefix and a 12-digit number.
    std::uint16_t prefix{0}; ///< ISO 3166-1 numeric (756), an ICAR manufacturer code (985) or 999 (test).
    std::string prefix_kind; ///< `"country"`, `"manufacturer"`, `"shared"` (900 and a sub-code) or `"test"`.
    std::chrono::year_month_day implanted{}; ///< After birth and not after the reference date.
    bool reserved{false};    ///< True in safe mode: the test code no animal may carry.
};

/// @brief The evidence behind each field of one country's data.
///
/// Each is `"measured"` (a source for the country), `"curated"` (typed
/// from a report or a standard, with no method behind it) or `"modelled"`
/// (predicted by the country model or borrowed from a measured country).
struct pet_evidence
{
    std::string population;  ///< Animals by group.
    std::string ownership;   ///< Households keeping a dog, a cat or another pet.
    std::string settlement;  ///< The rates by city, town and rural area.
    std::string species_mix; ///< The smaller groups.
    std::string breed;       ///< Breed shares.
    std::string age;         ///< Life tables (VetCompass, measured in the UK).
    std::string neuter;      ///< Neutered shares.
    std::string colour;      ///< Colours of the country's breeds.
    std::string name;        ///< Names.
    std::string chip;        ///< Chip prefixes and rules.

    /// @brief One line: `population=measured ownership=modelled ...`.
    /// @return The summary.
    [[nodiscard]] std::string to_string() const
    {
        return "population=" + population + " ownership=" + ownership + " settlement=" + settlement +
               " species_mix=" + species_mix + " breed=" + breed + " age=" + age + " neuter=" + neuter +
               " colour=" + colour + " name=" + name + " chip=" + chip;
    }
};

/// @brief A breed in the catalogue.
struct breed_info
{
    std::string key;                  ///< `"labrador_retriever"`.
    std::string name;                 ///< `"Labrador Retriever"`.
    pet_species species{pet_species::dog}; ///< Dog or cat.
    std::optional<std::uint16_t> fci; ///< FCI standard number, where FCI recognises the breed.
    std::optional<dog_size> size;     ///< Dogs only, where the breed has one.
    std::vector<std::string> colours; ///< The colours drawn for the breed.
};

/// @brief A pet: species, kind, breed, sex, age, colour, name and microchip.
///
/// Supports implicit conversion to std::string (the summary), streaming via
/// operator<< and JSON output via to_json().
class pet
{
  public:
    std::string country_code;                ///< ISO alpha-2.
    std::string area;                        ///< `"city"`, `"town"` or `"rural"`.
    pet_species species{pet_species::dog};   ///< The group.
    std::string kind;                        ///< `"dog"`, `"cat"`, `"rabbit"`, `"freshwater_aquarium"`.
    std::string breed;                       ///< `"Labrador Retriever"`, `"Labradoodle"`, `"Mixed breed"`; empty for other kinds.
    std::string breed_key;                   ///< `"labrador_retriever"`, `"mixed"`, `"domestic_shorthair"`; a cross's first parent.
    std::optional<std::string> second_breed; ///< A cross: the other parent's key, or `"mixed"`.
    std::optional<std::string> cross_name;   ///< `"Cockapoo"`, where the cross has a common name.
    std::optional<std::uint16_t> fci;        ///< FCI standard number of a named breed.
    std::optional<dog_size> size;            ///< Dogs only.
    dasmig::sex sex{dasmig::sex::female};    ///< Sex.
    bool neutered{false};                    ///< Dogs and cats; false for the other groups.
    std::chrono::year_month_day birth_date{}; ///< Never after the reference date.
    std::uint8_t age{0};                     ///< Whole years at the reference date.
    std::string colour;                      ///< The library's colour vocabulary; empty for other kinds.
    std::string name;                        ///< `"Luna"`.
    std::optional<microchip> chip;           ///< Present at the country's rate.
    std::string evidence;                    ///< The weakest evidence of the data drawn from.

    /// @brief Retrieve the random seed used to generate this pet.
    /// @return The call seed; pass it to get_pet(request, seed) with the
    ///         same request and data to replay this pet.
    [[nodiscard]] std::uint64_t seed() const { return _signature.seed; }

    /// @brief The seed and the data this pet was generated from.
    /// @return The replay signature; `data` is ptg::data_hash() at the time
    ///         of generation.
    [[nodiscard]] const core::seed_signature& signature() const { return _signature; }

    /// @brief Human-readable summary.
    /// @return For example `"CH, city, dog, Labrador Retriever, female,
    ///         neutered, 4 years (2021-03-17), yellow, Luna, chip
    ///         756098100123456"`.
    [[nodiscard]] std::string to_string() const
    {
        std::string out = country_code + ", " + area + ", " + species_label_();
        if (species == pet_species::dog || species == pet_species::cat)
        {
            out += ", " + breed;
        }
        else
        {
            out += ", " + kind_label_();
        }
        out += ", " + std::string{core::sex_name(sex)};
        if (neutered) out += ", neutered";
        out += ", " + std::to_string(age) + (age == 1 ? " year (" : " years (") + date_text(birth_date) + ")";
        if (!colour.empty()) out += ", " + colour;
        out += ", " + name;
        if (chip) out += ", chip " + chip->code;
        return out;
    }

    /// @brief Write this pet as a JSON object.
    /// @param w Writer positioned where a value is allowed.
    void to_json(core::json_writer& w) const
    {
        w.begin_object()
            .field("country_code", country_code)
            .field("area", area)
            .field("species", dasmig::to_string(species))
            .field("kind", kind)
            .field("breed", breed)
            .field("breed_key", breed_key)
            .key("second_breed");
        optional_string_(w, second_breed);
        w.key("cross_name");
        optional_string_(w, cross_name);
        w.key("fci");
        if (fci) w.value(static_cast<unsigned>(*fci));
        else w.value(nullptr);
        w.key("size");
        if (size) w.value(dasmig::to_string(*size));
        else w.value(nullptr);
        w.field("sex", core::sex_name(sex))
            .field("neutered", neutered)
            .field("birth_date", date_text(birth_date))
            .field("age", static_cast<unsigned>(age))
            .field("colour", colour)
            .field("name", name)
            .key("chip");
        if (chip)
        {
            w.begin_object()
                .field("code", chip->code)
                .field("prefix", static_cast<unsigned>(chip->prefix))
                .field("prefix_kind", chip->prefix_kind)
                .field("implanted", date_text(chip->implanted))
                .field("reserved", chip->reserved)
                .end_object();
        }
        else
        {
            w.value(nullptr);
        }
        w.field("evidence", evidence).key("signature");
        _signature.to_json(w);
        w.end_object();
    }

    /// @brief This pet as a JSON document.
    /// @return Compact JSON, for example `{"country_code":"CH","area":"city",...}`.
    [[nodiscard]] std::string to_json() const
    {
        core::json_writer w;
        to_json(w);
        return w.str();
    }

    /// @brief Implicit conversion to std::string.
    /// @return Summary string.
    operator std::string() const // NOLINT(hicpp-explicit-conversions)
    {
        return to_string();
    }

    /// @brief Stream the summary to an output stream.
    /// @param os Output stream.
    /// @param v The pet to stream.
    /// @return The stream.
    friend std::ostream& operator<<(std::ostream& os, const pet& v)
    {
        os << v.to_string();
        return os;
    }

    /// @brief A date as `YYYY-MM-DD`.
    /// @param d The date.
    /// @return The text.
    [[nodiscard]] static std::string date_text(const std::chrono::year_month_day& d)
    {
        return std::format("{:04}-{:02}-{:02}", static_cast<int>(d.year()), static_cast<unsigned>(d.month()),
                           static_cast<unsigned>(d.day()));
    }

  private:
    core::seed_signature _signature;
    friend class ptg;

    static void optional_string_(core::json_writer& w, const std::optional<std::string>& v)
    {
        if (v) w.value(*v);
        else w.value(nullptr);
    }

    [[nodiscard]] std::string species_label_() const
    {
        if (species == pet_species::small_mammal) return "small mammal";
        return std::string{dasmig::to_string(species)};
    }

    [[nodiscard]] std::string kind_label_() const
    {
        std::string out = kind;
        std::ranges::replace(out, '_', ' ');
        return out;
    }
};

/// @brief A household's pets: possibly none; dogs, then cats, then the rest.
///
/// Supports implicit conversion to std::string (the summary), streaming via
/// operator<< and JSON output via to_json().
class household_pets
{
  public:
    std::string country_code; ///< ISO alpha-2.
    std::string area;         ///< `"city"`, `"town"` or `"rural"`.
    std::vector<pet> pets;    ///< Empty when the household keeps none.
    std::string evidence;     ///< The weakest evidence of the data drawn from.

    /// @brief Retrieve the random seed used to generate this household's pets.
    /// @return The call seed.
    [[nodiscard]] std::uint64_t seed() const { return _signature.seed; }

    /// @brief The seed and the data the pets were generated from.
    /// @return The replay signature.
    [[nodiscard]] const core::seed_signature& signature() const { return _signature; }

    /// @brief Human-readable summary.
    /// @return For example `"BR, rural, 2 dogs and 1 cat: Luna (dog),
    ///         Thor (dog), Mia (cat)"`, or `"DE, city, no pets"`.
    [[nodiscard]] std::string to_string() const
    {
        std::string out = country_code + ", " + area + ", ";
        if (pets.empty()) return out + "no pets";
        std::array<std::size_t, 6> n{};
        for (const auto& p : pets) ++n.at(static_cast<std::size_t>(p.species));
        constexpr std::array<std::string_view, 6> one{"dog", "cat", "bird", "small mammal", "aquarium", "reptile"};
        constexpr std::array<std::string_view, 6> many{"dogs", "cats", "birds", "small mammals", "aquaria", "reptiles"};
        std::vector<std::string> parts;
        for (std::size_t s = 0; s < n.size(); ++s)
        {
            if (n.at(s) > 0) parts.push_back(std::to_string(n.at(s)) + " " + std::string{n.at(s) == 1 ? one.at(s) : many.at(s)});
        }
        for (std::size_t i = 0; i < parts.size(); ++i)
        {
            if (i > 0) out += i + 1 == parts.size() ? " and " : ", ";
            out += parts.at(i);
        }
        out += ":";
        for (std::size_t i = 0; i < pets.size(); ++i)
        {
            out += (i == 0 ? " " : ", ") + pets.at(i).name + " (" + pets.at(i).kind + ")";
        }
        return out;
    }

    /// @brief Write the household's pets as a JSON object.
    /// @param w Writer positioned where a value is allowed.
    void to_json(core::json_writer& w) const
    {
        w.begin_object().field("country_code", country_code).field("area", area).key("pets").begin_array();
        for (const auto& p : pets) p.to_json(w);
        w.end_array().field("evidence", evidence).key("signature");
        _signature.to_json(w);
        w.end_object();
    }

    /// @brief The household's pets as a JSON document.
    /// @return Compact JSON.
    [[nodiscard]] std::string to_json() const
    {
        core::json_writer w;
        to_json(w);
        return w.str();
    }

    /// @brief Implicit conversion to std::string.
    /// @return Summary string.
    operator std::string() const // NOLINT(hicpp-explicit-conversions)
    {
        return to_string();
    }

    /// @brief Stream the summary to an output stream.
    /// @param os Output stream.
    /// @param v The household's pets.
    /// @return The stream.
    friend std::ostream& operator<<(std::ostream& os, const household_pets& v)
    {
        os << v.to_string();
        return os;
    }

  private:
    core::seed_signature _signature;
    friend class ptg;
};

// NOLINTEND(readability-redundant-member-init)

/// @cond INTERNAL
namespace petgen_detail
{

inline constexpr std::size_t species_count = 6;
inline constexpr std::size_t area_count = 3;
inline constexpr std::size_t band_count = 4;   // neutering: under 6 months, 6 to 12 months, 1 to 2 years, 2 and over
inline constexpr std::size_t count_bands = 4;  // 1, 2, 3, 4 or more
inline constexpr std::size_t group_count = 4;  // bird, small_mammal, fish, reptile
inline constexpr std::size_t odds_species = 3; // dog, cat, other
inline constexpr std::size_t dimension_count = 5;
inline constexpr int max_life = 40;       // life tables: ages 0 to 40
inline constexpr double max_lifespan = 100; // a kind's mean life span (a tortoise's 50)

// The place-size slope is centred on a city of this many people: the city
// a city household lives in, at the median (doc/data.md).
inline constexpr double place_reference = 1'000'000.0;
// The 4-or-more class: 4 and a geometric number more, to the class's mean
// (counts.tsv's mean_4plus, else this), at most max_animals in all.
inline constexpr double four_plus_mean = 4.6;
inline constexpr int max_animals = 20;
// Ages in days: no neutering and no chip before eight weeks; a compulsory
// chip by sixteen.
inline constexpr int min_procedure_days = 56;
inline constexpr int compulsory_chip_days = 112;
// The ISO 11784 national number: 38 bits.
inline constexpr std::uint64_t max_national = 274'877'906'943ULL;
inline constexpr std::uint64_t shared_low = 100'000'000'000ULL; // 900: a 3-digit sub-code first
inline constexpr std::uint16_t test_prefix = 999;

inline constexpr std::array<std::string_view, species_count> species_keys{"dog", "cat", "bird",
                                                                          "small_mammal", "fish", "reptile"};
inline constexpr std::array<std::string_view, species_count> animal_columns{"dogs", "cats", "birds",
                                                                            "small_mammals", "fish", "reptiles"};
inline constexpr std::array<std::string_view, area_count> area_keys{"city", "town", "rural"};
inline constexpr std::array<std::string_view, 5> size_keys{"toy", "small", "medium", "large", "giant"};
inline constexpr std::array<std::string_view, band_count> band_keys{"0", "0.5", "1", "2"};
inline constexpr std::array<std::string_view, count_bands> count_columns{"n1", "n2", "n3", "n4plus"};
inline constexpr std::array<std::string_view, odds_species> odds_species_keys{"dog", "cat", "other"};
inline constexpr std::array<std::string_view, dimension_count> dimension_keys{"dwelling", "size", "children", "age",
                                                                              "dog"};
inline constexpr std::array<std::string_view, 6> size_values{"1", "2", "3", "4", "5", "6+"};
inline constexpr std::array<std::string_view, 3> children_values{"0", "1", "2+"};
inline constexpr std::array<std::string_view, 5> age_values{"16-29", "30-44", "45-59", "60-74", "75+"};
inline constexpr std::array<std::string_view, 2> dog_values{"0", "1"};
inline constexpr std::array<std::string_view, 3> prefix_kinds{"country", "manufacturer", "shared"};
// What a compulsory year covers: animals born from it, or every animal from it.
inline constexpr std::array<std::string_view, 2> rule_scopes{"born", "all"};

// Weakest last: a field typed from a report is weaker than a measured one
// and stronger than a prediction.
enum class evidence_level : std::uint8_t
{
    measured,
    curated,
    modelled
};

inline evidence_level parse_evidence(std::string_view text)
{
    if (text.empty() || text == "measured") return evidence_level::measured;
    if (text == "curated" || text == "standard") return evidence_level::curated;
    if (text == "modelled") return evidence_level::modelled;
    throw std::invalid_argument("unknown evidence '" + std::string{text} + "'");
}

inline std::string evidence_name(evidence_level e)
{
    constexpr std::array<std::string_view, 3> names{"measured", "curated", "modelled"};
    return std::string{names.at(static_cast<std::size_t>(e))};
}

inline evidence_level row_evidence(const core::tsv_row& row, std::string_view column)
{
    return parse_evidence(row.has(column) ? row[column] : std::string_view{});
}

inline void weaken(evidence_level& e, evidence_level by) { e = std::max(e, by); }

template <std::size_t N>
std::optional<std::size_t> index_of(const std::array<std::string_view, N>& keys, std::string_view text)
{
    for (std::size_t i = 0; i < N; ++i)
    {
        if (keys.at(i) == text) return i;
    }
    return std::nullopt;
}

inline std::string upper(std::string_view text)
{
    std::string out{text};
    for (auto& c : out)
    {
        if (c >= 'a' && c <= 'z') c = static_cast<char>(c - 'a' + 'A');
    }
    return out;
}

inline double logistic(double x) { return 1.0 / (1.0 + core::math::exp(-x)); }

inline double logit(double p)
{
    constexpr double eps = 1e-9;
    p = std::clamp(p, eps, 1.0 - eps);
    return core::math::log(p / (1.0 - p));
}

// Cumulative weights: a draw is the first index whose running sum exceeds
// uniform01 * total. One engine value.
struct cdf
{
    std::vector<double> cumulative;
    std::size_t last_positive{0};

    [[nodiscard]] bool empty() const { return cumulative.empty() || !(cumulative.back() > 0.0); }

    void add(double w)
    {
        const double total = (cumulative.empty() ? 0.0 : cumulative.back()) + std::max(w, 0.0);
        if (w > 0.0) last_positive = cumulative.size();
        cumulative.push_back(total);
    }

    [[nodiscard]] std::size_t draw(core::rng& r) const
    {
        const double target = core::uniform01(r) * cumulative.back();
        const auto it = std::ranges::upper_bound(cumulative, target);
        if (it == cumulative.end()) return last_positive;
        return static_cast<std::size_t>(it - cumulative.begin());
    }
};

// A weighted choice by linear scan, for short vectors built per call.
template <typename Weight>
std::size_t pick_by(core::rng& r, std::size_t n, Weight weight)
{
    double total = 0.0;
    for (std::size_t i = 0; i < n; ++i) total += weight(i);
    if (!(total > 0.0) || !std::isfinite(total)) throw std::invalid_argument("no positive weight to draw from");
    const double target = core::uniform01(r) * total;
    double acc = 0.0;
    std::size_t last = 0;
    for (std::size_t i = 0; i < n; ++i)
    {
        const double w = weight(i);
        if (!(w > 0.0)) continue;
        acc += w;
        last = i;
        if (target < acc) return i;
    }
    return last;
}

struct breed_entry
{
    std::string key;
    std::string name;
    std::size_t species{0};
    std::optional<std::uint16_t> fci;
    std::optional<std::size_t> size;
    std::vector<std::string> standard_colours;
    std::size_t colours{0}; // index into model::palettes
    bool domestic{false};   // a domestic cat
};

struct colour_entry
{
    std::string colour;
    double share{0.0};
    double female_share{0.5};
    evidence_level evidence{};
};

// The colours of one breed (or of mixed dogs, domestic cats), with a draw per sex.
struct palette
{
    std::vector<colour_entry> colours;
    std::array<cdf, 2> by_sex; // [male, female]
    evidence_level evidence{};
};

struct cross_entry
{
    std::size_t a{0};
    std::optional<std::size_t> b; // empty: the other parent is mixed
    double share{0.0};
    std::string cross_name;
};

struct name_entry
{
    std::string name;
    double female{0.0};
    double male{0.0};
};

struct name_pool
{
    std::vector<name_entry> names;
    std::array<cdf, 2> by_sex; // [male, female]
    // The share of each sex named from this pool; the rest takes English
    // names (a language's weights are shares of its animals, section 5.8).
    std::array<double, 2> own{1.0, 1.0};
};

struct language_names
{
    std::array<name_pool, 3> pools; // dog, cat, any
    bool any_rows{false};
};

struct kind_entry
{
    std::string key;
    double share{0.0};
    double lifespan{1.0};
    bool chipped{false};
};

struct chip_prefix
{
    std::uint16_t prefix{0};
    double share{0.0};
    std::size_t kind{0};
};

struct share_entry
{
    std::size_t breed{0};
    double share{0.0};
};

struct area_model
{
    std::array<double, odds_species> households{}; // dog, cat, other
    double pets_per_household{0.0};
    std::array<double, species_count> species{};
    double named{0.0};
    double cross{0.0};
    double mixed{0.0};
    double small_dogs{0.0};
    double pedigree_cats{0.0};
    std::array<double, 2> place_slope{}; // dog, cat
    std::array<std::array<double, count_bands>, 2> counts{}; // dog, cat
    std::array<double, 2> mean_4plus{four_plus_mean, four_plus_mean};
    evidence_level evidence{};
    evidence_level counts_evidence{};
    // Derived: named dogs tilted so the area's small share holds.
    cdf named_dogs;
};

struct country_model
{
    std::string code;
    double households{0.0};
    std::array<double, area_count> area_share{};
    std::array<double, species_count> animals{};
    std::string name_language;
    std::array<evidence_level, 3> animal_evidence{}; // dog, cat, other
    std::array<area_model, area_count> areas{};

    std::vector<share_entry> dog_named;
    std::vector<share_entry> cat_pedigree;
    std::vector<share_entry> cat_domestic;
    cdf cat_pedigree_draw;
    cdf cat_domestic_draw;
    std::array<evidence_level, 2> breed_evidence{}; // dog, cat
    double named_small{0.0};  // share of small and toy dogs among named breeds
    double mixed_small{0.0};  // among crosses and mixed dogs
    double mixed_medium{0.5}; // medium among the crosses and mixed dogs that are not small
    evidence_level colour_evidence{};

    std::array<std::array<std::array<double, band_count>, 2>, 2> neuter{}; // [species][sex][band]
    evidence_level neuter_evidence{};

    std::vector<chip_prefix> prefixes;
    std::array<std::optional<int>, 2> compulsory{}; // dog, cat: the rule's year, 0: every animal
    bool rule_all{false};                           // the rule covers every animal from its year, not only those born from it
    double rate_before{0.0};
    std::optional<double> rate_after;

    // What the tables gave, checked when the model is built.
    unsigned area_rows{0};
    unsigned count_rows{0};  // a bit per (area, species)
    unsigned neuter_rows{0}; // a bit per (species, sex, band)
    bool chip_rules{false};
};

struct odds_dimension
{
    std::vector<double> log_odds; // by value index
    std::vector<double> share;    // by value index; empty: equal shares
    bool present{false};
};

struct model
{
    std::vector<country_model> countries; // sorted by code
    std::unordered_map<std::string, std::uint32_t> index;
    // Country draws: by the animals of each species, by dogs and cats, by households; and uniform.
    std::array<cdf, species_count> by_animals;
    cdf by_pets;
    cdf by_households;
    std::array<cdf, species_count> uniform_animals;
    cdf uniform_pets;
    cdf uniform_households;

    std::vector<breed_entry> breeds;
    std::unordered_map<std::string, std::size_t> breed_index;
    std::vector<palette> palettes;
    std::array<std::size_t, 2> mixed_palette{}; // dog: mixed, cat: domestic
    std::array<std::vector<cross_entry>, 2> crosses;
    std::array<cdf, 2> cross_draw;

    std::array<std::array<odds_dimension, dimension_count>, odds_species> odds;
    std::map<std::string, std::vector<double>, std::less<>> life; // "dog/all": survival by age
    std::map<std::string, language_names, std::less<>> names;
    std::map<std::string, std::array<std::vector<kind_entry>, group_count>, std::less<>> kinds; // "world" and countries
};

using country_map = std::map<std::string, country_model, std::less<>>;

// The values a dimension takes, in the order of model::odds.
inline std::span<const std::string_view> dimension_values(std::size_t dim)
{
    switch (dim)
    {
    case 0: return pet_dwelling_types;
    case 1: return size_values;
    case 2: return children_values;
    case 3: return age_values;
    default: return dog_values;
    }
}

// Within the year of age: the birth date `years` before the reference date,
// or the end of February where that day does not exist.
inline std::chrono::sys_days years_before(const std::chrono::year_month_day& d, int n)
{
    using std::chrono::year_month_day;
    year_month_day back{d.year() - std::chrono::years{n}, d.month(), d.day()};
    if (!back.ok())
    {
        back = year_month_day{std::chrono::year_month_day_last{back.year(), std::chrono::month_day_last{back.month()}}};
    }
    return std::chrono::sys_days{back};
}

} // namespace petgen_detail
/// @endcond

/// @brief Pet Generator: household pets by country.
///
/// A pet's call seed splits into the streams `"country"`, `"area"`,
/// `"species"`, `"kind"`, `"breed"`, `"cross"`, `"size"`, `"sex"`,
/// `"age"`, `"neuter"`, `"colour"`, `"name"` and `"chip"`; a household's
/// into `"country"`, `"area"`, `"own"`, `"count"`, `"other"` and `"pet"`,
/// and pet *i* of a household is a pet drawn from `split("pet").split(i)`.
/// A given field skips its draw and leaves every other stream's draws
/// unchanged. Output is identical on every compiler and platform
/// (dasmig-core).
///
/// Can be used as a singleton via instance() or constructed independently.
///
/// @par Thread safety
/// Each instance is independent. Concurrent calls to get_pet(request) on the
/// **same** instance require external synchronisation; the seeded
/// overloads are const and may run concurrently.
class ptg
{
  public:
    /// @brief Default constructor — creates an empty generator with no data.
    ptg() = default;

    ptg(const ptg&) = delete;                 ///< Not copyable.
    ptg& operator=(const ptg&) = delete;      ///< Not copyable.
    ptg(ptg&&) noexcept = default;            ///< Movable.
    ptg& operator=(ptg&&) noexcept = default; ///< Movable.
    ~ptg() = default;                         ///< Destructor.

    /// @brief Access the global singleton instance.
    ///
    /// Loads the `lite` tier (or `full` if `lite` is missing) on first
    /// access, from compiled-in data or an auto-probed `resources/`.
    /// @return The singleton.
    static ptg& instance()
    {
        static ptg inst{auto_probe_tag{}};
        return inst;
    }

    // -- Generation -------------------------------------------------------

    /// @brief Generate a random pet.
    /// @param request What to generate; pet_request{} for the defaults.
    /// @return The pet.
    /// @throws std::runtime_error If no data has been loaded.
    /// @throws std::invalid_argument If the request is invalid.
    [[nodiscard]] pet get_pet(const pet_request& request) { return get_pet(request, draw_seed_()); }

    /// @brief Generate a deterministic pet.
    /// @param request What to generate.
    /// @param call_seed Seed; the same request, seed and data give the same
    ///        result. Does not touch the instance engine.
    /// @return The pet.
    /// @throws std::runtime_error If no data has been loaded.
    /// @throws std::invalid_argument If the request is invalid: an unknown
    ///         country, species, kind, breed, area or language; a kind or
    ///         breed of another species; an age past the species' life
    ///         table; an invalid reference date.
    [[nodiscard]] pet get_pet(const pet_request& request, std::uint64_t call_seed) const
    {
        require_data_();
        check_date_(request.reference_date, "pet_request");
        const core::rng call{call_seed};
        const auto species = species_of_(request);
        const auto area = parse_area_(request.area, "pet_request");
        auto evidence = petgen_detail::evidence_level::measured;
        const country_model& c = request.country ? country_or_throw_(*request.country)
                                                 : draw_pet_country_(call, species, request.weighted, evidence);
        const std::size_t a = area ? *area
                                   : request.place_population ? area_of_population_(*request.place_population)
                                                              : draw_pet_area_(c, call, species, evidence);
        return draw_pet_(c, a, request, species, call, {}, evidence);
    }

    /// @brief Generate the pets of a random household.
    /// @param request What to generate; household_pets_request{} for the defaults.
    /// @return The household's pets, possibly none.
    /// @throws std::runtime_error If no data has been loaded.
    /// @throws std::invalid_argument If the request is invalid.
    [[nodiscard]] household_pets get_household_pets(const household_pets_request& request)
    {
        return get_household_pets(request, draw_seed_());
    }

    /// @brief Generate the pets of a household, deterministically.
    ///
    /// Pet *i* equals get_pet() with the household's country, area,
    /// language, reference date and safe flag, its species, and the seed
    /// `core::rng{call_seed}.split("pet").split(i).seed()`, except that a
    /// name already given to an earlier pet of the household is drawn again.
    ///
    /// @param request What to generate.
    /// @param call_seed Seed.
    /// @return The household's pets, possibly none.
    /// @throws std::runtime_error If no data has been loaded.
    /// @throws std::invalid_argument If the request is invalid: an unknown
    ///         country, area, dwelling type, household type or language;
    ///         household inputs that disagree; an anchor age outside 16 to
    ///         110; an invalid reference date.
    [[nodiscard]] household_pets get_household_pets(const household_pets_request& request,
                                                    std::uint64_t call_seed) const
    {
        namespace d = petgen_detail;
        require_data_();
        check_date_(request.reference_date, "household_pets_request");
        const auto inputs = household_inputs_(request);
        const auto area = parse_area_(request.area, "household_pets_request");
        const core::rng call{call_seed};
        auto evidence = d::evidence_level::measured;

        const country_model& c = request.country ? country_or_throw_(*request.country)
                                                 : draw_household_country_(call, request.weighted);
        std::size_t a = 0;
        if (area) a = *area;
        else if (request.place_population) a = area_of_population_(*request.place_population);
        else
        {
            auto r = call.split("area");
            a = d::pick_by(r, d::area_count, [&](std::size_t i) { return c.area_share.at(i); });
        }
        const auto& at = c.areas.at(a);
        d::weaken(evidence, at.evidence);

        // The area's rates, moved along the place-size slope in a city.
        std::array<double, d::odds_species> rate = at.households;
        if (a == 0 && request.place_population && *request.place_population > 0)
        {
            const double shift = core::math::log(static_cast<double>(*request.place_population) / d::place_reference);
            for (std::size_t s = 0; s < 2; ++s) rate.at(s) = d::logistic(d::logit(rate.at(s)) + (at.place_slope.at(s) * shift));
        }
        for (std::size_t s = 0; s < d::odds_species; ++s)
        {
            for (std::size_t dim = 0; dim + 1 < d::dimension_count; ++dim)
            {
                if (inputs.at(dim)) rate.at(s) = moved_rate_(s, dim, rate.at(s), *inputs.at(dim));
            }
        }

        // Ownership: a dog, then a cat and another pet given the dog.
        auto own = call.split("own");
        const bool dog = core::bernoulli(own, rate.at(0));
        const bool cat = core::bernoulli(own, given_dog_(1, rate.at(1), rate.at(0), dog));
        const bool other = core::bernoulli(own, given_dog_(2, rate.at(2), rate.at(0), dog));

        auto count = call.split("count");
        std::vector<pet_species> species;
        if (dog)
        {
            const auto n = draw_count_(at.counts.at(0), at.mean_4plus.at(0), count);
            species.insert(species.end(), n, pet_species::dog);
        }
        if (cat)
        {
            const auto n = draw_count_(at.counts.at(1), at.mean_4plus.at(1), count);
            species.insert(species.end(), n, pet_species::cat);
        }
        if (dog || cat) d::weaken(evidence, at.counts_evidence);
        if (other)
        {
            auto r = call.split("other");
            const auto g = d::pick_by(r, d::group_count, [&](std::size_t i) { return at.species.at(i + 2); });
            species.push_back(static_cast<pet_species>(g + 2));
        }

        household_pets out;
        out._signature = {.seed = call_seed, .data = data_hash()};
        out.country_code = c.code;
        out.area = std::string{d::area_keys.at(a)};
        const auto pet_root = call.split("pet");
        std::vector<std::string> used;
        for (std::size_t i = 0; i < species.size(); ++i)
        {
            pet_request one;
            one.species = species.at(i);
            one.language = request.language;
            one.reference_date = request.reference_date;
            one.safe = request.safe;
            auto pet_evidence = d::evidence_level::measured;
            const core::rng pet_call{pet_root.child_seed(i)};
            out.pets.push_back(draw_pet_(c, a, one, species.at(i), pet_call, used, pet_evidence));
            used.push_back(out.pets.back().name);
            d::weaken(evidence, pet_evidence);
        }
        out.evidence = d::evidence_name(evidence);
        return out;
    }

    // -- Batch generation -------------------------------------------------

    /// @brief Generate a batch of pets from a seed drawn like get_pet()
    ///        draws its own.
    /// @param request What every item is generated from.
    /// @param options Count, first index, threads and uniqueness.
    /// @return The results, in index order.
    [[nodiscard]] std::vector<pet> get_pet_batch(const pet_request& request, const core::batch_options& options)
    {
        return get_pet_batch(request, options, draw_seed_());
    }

    /// @brief Generate a batch of pets, deterministically.
    ///
    /// Item `i` is exactly `get_pet(request, core::item_seed(batch_seed,
    /// options.first + i))`, so an item replays on its own, a range can be
    /// generated directly, two batches that follow each other equal one, and
    /// the output does not depend on `options.threads`.
    ///
    /// @param request What every item is generated from.
    /// @param options Count, first index, threads and uniqueness (see
    ///        core::unique_rule; the rule must be made for `pet`).
    /// @param batch_seed Seed of the whole batch.
    /// @return The results, in index order.
    /// @throws std::invalid_argument If the request or options are invalid.
    /// @throws std::runtime_error If no data has been loaded, or a unique
    ///         batch runs out of attempts.
    [[nodiscard]] std::vector<pet> get_pet_batch(const pet_request& request, const core::batch_options& options,
                                                 std::uint64_t batch_seed) const
    {
        return core::run_batch(options, batch_seed, [&](std::uint64_t item_seed) { return get_pet(request, item_seed); });
    }

    /// @brief Stream a batch of pets to a sink without holding the whole
    ///        batch.
    ///
    /// Generates the same items as get_pet_batch() and calls
    /// `sink(index, item)` in index order on the calling thread; `index`
    /// includes `options.first`.
    ///
    /// @tparam Sink Callable taking `(std::uint64_t, pet&)`; for example
    ///         core::jsonl_writer or core::csv_writer.
    /// @param request What every item is generated from.
    /// @param options Count, first index, threads and uniqueness.
    /// @param batch_seed Seed of the whole batch.
    /// @param sink Receives the items.
    template <typename Sink>
    void for_each_pet(const pet_request& request, const core::batch_options& options, std::uint64_t batch_seed,
                      Sink&& sink) const
    {
        core::for_each_batch(options, batch_seed, [&](std::uint64_t item_seed) { return get_pet(request, item_seed); },
                             std::forward<Sink>(sink));
    }

    /// @brief Stream a batch of pets with a batch seed drawn like get_pet()
    ///        draws its own.
    /// @tparam Sink Callable taking `(std::uint64_t, pet&)`.
    /// @param request What every item is generated from.
    /// @param options Count, first index, threads and uniqueness.
    /// @param sink Receives the items.
    template <typename Sink>
    void for_each_pet(const pet_request& request, const core::batch_options& options, Sink&& sink)
    {
        for_each_pet(request, options, draw_seed_(), std::forward<Sink>(sink));
    }

    /// @brief Generate a batch of households' pets from a seed drawn like
    ///        get_household_pets() draws its own.
    /// @param request What every item is generated from.
    /// @param options Count, first index, threads and uniqueness.
    /// @return The results, in index order.
    [[nodiscard]] std::vector<household_pets> get_household_pets_batch(const household_pets_request& request,
                                                                       const core::batch_options& options)
    {
        return get_household_pets_batch(request, options, draw_seed_());
    }

    /// @brief Generate a batch of households' pets, deterministically.
    ///
    /// Item `i` is exactly `get_household_pets(request,
    /// core::item_seed(batch_seed, options.first + i))`.
    ///
    /// @param request What every item is generated from.
    /// @param options Count, first index, threads and uniqueness.
    /// @param batch_seed Seed of the whole batch.
    /// @return The results, in index order.
    [[nodiscard]] std::vector<household_pets> get_household_pets_batch(const household_pets_request& request,
                                                                       const core::batch_options& options,
                                                                       std::uint64_t batch_seed) const
    {
        return core::run_batch(options, batch_seed,
                               [&](std::uint64_t item_seed) { return get_household_pets(request, item_seed); });
    }

    /// @brief Stream a batch of households' pets to a sink.
    /// @tparam Sink Callable taking `(std::uint64_t, household_pets&)`.
    /// @param request What every item is generated from.
    /// @param options Count, first index, threads and uniqueness.
    /// @param batch_seed Seed of the whole batch.
    /// @param sink Receives the items.
    template <typename Sink>
    void for_each_household_pets(const household_pets_request& request, const core::batch_options& options,
                                 std::uint64_t batch_seed, Sink&& sink) const
    {
        core::for_each_batch(options, batch_seed,
                             [&](std::uint64_t item_seed) { return get_household_pets(request, item_seed); },
                             std::forward<Sink>(sink));
    }

    /// @brief Stream a batch of households' pets with a batch seed drawn
    ///        like get_household_pets() draws its own.
    /// @tparam Sink Callable taking `(std::uint64_t, household_pets&)`.
    /// @param request What every item is generated from.
    /// @param options Count, first index, threads and uniqueness.
    /// @param sink Receives the items.
    template <typename Sink>
    void for_each_household_pets(const household_pets_request& request, const core::batch_options& options, Sink&& sink)
    {
        for_each_household_pets(request, options, draw_seed_(), std::forward<Sink>(sink));
    }

    // -- Queries ----------------------------------------------------------

    /// @brief The countries served.
    /// @return ISO alpha-2 codes, sorted.
    [[nodiscard]] std::vector<std::string> countries() const
    {
        std::vector<std::string> out;
        out.reserve(_model.countries.size());
        for (const auto& c : _model.countries) out.push_back(c.code);
        return out;
    }

    /// @brief The breeds of a species, in the catalogue's order.
    /// @param species Dog or cat; the other groups have no breeds.
    /// @return The breeds.
    [[nodiscard]] std::vector<breed_info> breeds(pet_species species) const
    {
        std::vector<breed_info> out;
        for (const auto& b : _model.breeds)
        {
            if (b.species != static_cast<std::size_t>(species)) continue;
            breed_info info{.key = b.key,
                            .name = b.name,
                            .species = species,
                            .fci = b.fci,
                            .size = b.size ? std::optional<dog_size>{static_cast<dog_size>(*b.size)} : std::nullopt,
                            .colours = {}};
            for (const auto& col : _model.palettes.at(b.colours).colours) info.colours.push_back(col.colour);
            out.push_back(std::move(info));
        }
        return out;
    }

    /// @brief The kinds within a group, as the world table has them.
    /// @param species One of the smaller groups; dog and cat give their own name.
    /// @return The kind keys.
    [[nodiscard]] std::vector<std::string> kinds(pet_species species) const
    {
        if (species == pet_species::dog || species == pet_species::cat) return {std::string{to_string(species)}};
        std::vector<std::string> out;
        const auto it = _model.kinds.find("world");
        if (it == _model.kinds.end()) return out;
        for (const auto& k : it->second.at(static_cast<std::size_t>(species) - 2)) out.push_back(k.key);
        return out;
    }

    /// @brief The evidence behind each field of a country's data.
    /// @param country ISO alpha-2, any case.
    /// @return Per field: measured, curated or modelled.
    /// @throws std::invalid_argument For an unknown country.
    [[nodiscard]] pet_evidence evidence(std::string_view country) const
    {
        namespace d = petgen_detail;
        const auto& c = country_or_throw_(country);
        auto areas = d::evidence_level::measured;
        for (const auto& a : c.areas) d::weaken(areas, a.evidence);
        const auto population = std::max(c.animal_evidence.at(0), c.animal_evidence.at(1));
        auto chip = d::evidence_level::curated;
        return {.population = d::evidence_name(population),
                .ownership = d::evidence_name(areas),
                .settlement = d::evidence_name(areas),
                .species_mix = d::evidence_name(c.animal_evidence.at(2)),
                .breed = d::evidence_name(std::max(c.breed_evidence.at(0), c.breed_evidence.at(1))),
                .age = d::evidence_name(c.code == "GB" ? d::evidence_level::measured : d::evidence_level::modelled),
                .neuter = d::evidence_name(c.neuter_evidence),
                .colour = d::evidence_name(c.colour_evidence),
                .name = d::evidence_name(_model.names.contains(c.name_language) ? d::evidence_level::measured
                                                                                 : d::evidence_level::modelled),
                .chip = d::evidence_name(chip)};
    }

    // -- Data management --------------------------------------------------

    /// @brief Check whether any data has been loaded.
    /// @return True when the tables are loaded.
    [[nodiscard]] bool has_data() const { return !_model.countries.empty(); }

    /// @brief Load data from a resource directory, replacing all data and
    ///        layers loaded before.
    ///
    /// The directory must contain `countries.tsv`; the other tables are read
    /// when present and must, together, fit every country. A path without
    /// `countries.tsv` is ignored.
    ///
    /// @param dir Directory such as `resources/lite`.
    /// @throws core::tsv_error If a file is malformed; the data is then
    ///         unchanged.
    /// @throws std::invalid_argument If the tables do not fit together.
    void load(const std::filesystem::path& dir)
    {
        std::error_code ec;
        if (!std::filesystem::is_directory(dir, ec) ||
            !std::filesystem::is_regular_file(dir / file_name_(table::countries), ec))
        {
            return;
        }
        apply_(read_directory_(dir), core::layer_mode::replace, true);
    }

    /// @brief Load a dataset tier, replacing all data and layers loaded
    ///        before.
    ///
    /// Uses the compiled-in copy when the library is built with
    /// `DASMIG_PET_EMBED`, otherwise searches `resources/`, `../resources`,
    /// `pet-generator/resources` and `../pet-generator/resources`.
    ///
    /// @param tier The tier.
    /// @return False when the tier was not found.
    /// @throws core::tsv_error If a file is malformed.
    [[nodiscard]] bool load(dataset tier)
    {
        const std::string tier_dir{core::tier_name(tier)};
        const auto marker = tier_dir + "/" + std::string{file_name_(table::countries)};
        const auto root = core::find_resources(library_name_, marker);
        documents docs;
        for (const auto t : all_tables_)
        {
            docs.at(index_(t)) = core::load_resource(tier_dir + "/" + std::string{file_name_(t)}, embedded_files_(), root);
        }
        if (!docs.at(index_(table::countries))) return false;
        apply_(std::move(docs), core::layer_mode::replace, true);
        return true;
    }

    /// @brief Add data layers from a directory or a file.
    ///
    /// A directory may hold any of the table files; all are applied together
    /// or, if any fails, none. A file must have one of those names.
    ///
    /// @param path Directory or file.
    /// @param mode How the layers combine with the data loaded before.
    /// @throws core::tsv_error If a file cannot be read or a row is invalid;
    ///         the data is then unchanged.
    /// @throws std::invalid_argument If @p path is a file with another name,
    ///         or the tables do not fit together.
    void extend(const std::filesystem::path& path, core::layer_mode mode = core::layer_mode::override)
    {
        std::error_code ec;
        if (std::filesystem::is_directory(path, ec))
        {
            apply_(read_directory_(path), mode, false);
            return;
        }
        for (const auto t : all_tables_)
        {
            if (path.filename() == file_name_(t))
            {
                (void)extend(t, core::tsv_document::load(path), mode);
                return;
            }
        }
        throw std::invalid_argument("extend: expected one of the pet tables (countries.tsv, breeds.tsv, ...), got " +
                                    path.filename().string());
    }

    /// @brief Add a data layer to one table.
    ///
    /// Rows are keyed by the table's key columns (see doc/data.md). In the
    /// default override mode a row replaces the loaded row with the same key
    /// and new keys are added; a row with `disabled` set to 1 removes its key.
    ///
    /// @param which The table.
    /// @param doc TSV with that table's columns.
    /// @param mode How the layer combines with the data loaded before.
    /// @return What the layer did (rows added, replaced, removed, warnings).
    /// @throws core::tsv_error If a row is invalid; the data is unchanged.
    /// @throws std::invalid_argument If the tables no longer fit together.
    const core::layer_info& extend(pet_table which, core::tsv_document doc,
                                   core::layer_mode mode = core::layer_mode::override)
    {
        documents docs;
        docs.at(index_(which)).emplace(std::move(doc));
        apply_(std::move(docs), mode, false);
        return _tables.at(index_(which)).layers().back();
    }

    /// @brief Add a data layer to one table from TSV text (for example from
    ///        a WebAssembly host).
    /// @param which The table.
    /// @param text TSV with that table's columns.
    /// @param source Name used in errors.
    /// @param mode How the layer combines with the data loaded before.
    /// @return What the layer did.
    /// @throws core::tsv_error If a row is invalid; the data is unchanged.
    const core::layer_info& extend_from_string(pet_table which, std::string_view text, std::string source,
                                               core::layer_mode mode = core::layer_mode::override)
    {
        return extend(which, core::tsv_document::parse(text, std::move(source)), mode);
    }

    /// @brief The layers in effect for one table, in order.
    /// @param which The table.
    /// @return The layer records.
    [[nodiscard]] const std::vector<core::layer_info>& layers(pet_table which) const
    {
        return _tables.at(index_(which)).layers();
    }

    /// @brief Hash of the loaded data, recorded in each result's signature().
    /// @return A hash that changes when any table does; 0 when nothing is
    ///         loaded.
    [[nodiscard]] std::uint64_t data_hash() const
    {
        std::uint64_t h = 0;
        bool any = false;
        for (const auto& t : _tables)
        {
            any = any || !t.layers().empty();
            h = core::hash_combine(h, t.data_hash());
        }
        return any ? h : 0;
    }

  private:
    using table = pet_table;
    using country_model = petgen_detail::country_model;
    using evidence_level = petgen_detail::evidence_level;

    // -- Tables -----------------------------------------------------------

    static constexpr std::string_view library_name_ = "pet-generator";
    static constexpr std::size_t table_count_ = 13;
    static constexpr std::array<table, table_count_> all_tables_{
        table::countries, table::areas,   table::ownership_odds, table::counts, table::breeds,
        table::breed_shares, table::crosses, table::colours,     table::life,   table::neuter,
        table::names,     table::chips,   table::kinds};

    using documents = std::array<std::optional<core::tsv_document>, table_count_>;
    using tables = std::array<core::layered_table, table_count_>;

    static constexpr std::size_t index_(table t) { return static_cast<std::size_t>(t); }

    static constexpr std::string_view file_name_(table t)
    {
        constexpr std::array<std::string_view, table_count_> names{
            "countries.tsv", "areas.tsv",   "ownership_odds.tsv", "counts.tsv", "breeds.tsv",
            "breed_shares.tsv", "crosses.tsv", "colours.tsv",     "life.tsv",   "neuter.tsv",
            "names.tsv",     "chips.tsv",   "kinds.tsv"};
        return names.at(index_(t));
    }

    template <std::size_t N>
    static std::vector<std::string> keys_(const std::array<std::string_view, N>& keys)
    {
        return {keys.begin(), keys.end()};
    }

    static core::table_schema schema_(table t)
    {
        namespace d = petgen_detail;
        switch (t)
        {
        case table::countries:
        {
            std::vector<std::string> required{"households", "city", "town", "rural"};
            for (const auto c : d::animal_columns) required.emplace_back(c);
            required.emplace_back("name_language");
            return {.key = {"country_code"},
                    .required = required,
                    .optional = {"name_culture", "subregion", "dog_evidence", "cat_evidence", "other_evidence", "source"}};
        }
        case table::areas:
        {
            std::vector<std::string> required{"dog_households", "cat_households", "other_households",
                                              "pets_per_household"};
            for (const auto s : d::species_keys) required.emplace_back(s);
            for (const auto* c : {"named", "cross", "mixed", "small_dogs", "pedigree_cats", "place_slope_dog",
                                  "place_slope_cat"})
            {
                required.emplace_back(c);
            }
            return {.key = {"country_code", "area"}, .required = required, .optional = {"evidence", "source"}};
        }
        case table::ownership_odds:
            return {.key = {"species", "dimension", "value"}, .required = {"log_odds"}, .optional = {"share"}};
        case table::counts:
            return {.key = {"country_code", "area", "species"},
                    .required = keys_(d::count_columns),
                    .optional = {"mean_4plus", "evidence"}};
        case table::breeds:
            return {.key = {"breed_key"},
                    .required = {"species", "name"},
                    .optional = {"fci", "size", "group", "colours", "origin", "aliases"}};
        case table::breed_shares:
            return {.key = {"country_code", "species", "breed_key"}, .required = {"share"}, .optional = {"evidence", "source"}};
        case table::crosses:
            return {.key = {"species", "breed_a", "breed_b"}, .required = {"share"}, .optional = {"cross_name"}};
        case table::colours:
            return {.key = {"species", "breed_key", "colour"},
                    .required = {"share"},
                    .optional = {"female_share", "evidence", "source"}};
        case table::life:
            return {.key = {"species", "size", "age"}, .required = {"survival"}, .optional = {"source"}};
        case table::neuter:
            return {.key = {"country_code", "species", "sex", "age_band"}, .required = {"share"}, .optional = {"evidence", "source"}};
        case table::names:
            return {.key = {"language", "species", "name"},
                    .required = {"weight_female", "weight_male"},
                    .optional = {"human", "source"}};
        case table::chips:
            return {.key = {"country_code", "prefix"},
                    .required = {"share", "kind"},
                    .optional = {"compulsory_dog", "compulsory_cat", "scope", "rate_before", "rate_after", "evidence", "source"}};
        case table::kinds:
            return {.key = {"country_code", "species", "kind"}, .required = {"share", "lifespan"}, .optional = {"chipped", "source"}};
        }
        return {};
    }

    static tables make_tables_()
    {
        return {core::layered_table{schema_(table::countries)},    core::layered_table{schema_(table::areas)},
                core::layered_table{schema_(table::ownership_odds)}, core::layered_table{schema_(table::counts)},
                core::layered_table{schema_(table::breeds)},       core::layered_table{schema_(table::breed_shares)},
                core::layered_table{schema_(table::crosses)},      core::layered_table{schema_(table::colours)},
                core::layered_table{schema_(table::life)},         core::layered_table{schema_(table::neuter)},
                core::layered_table{schema_(table::names)},        core::layered_table{schema_(table::chips)},
                core::layered_table{schema_(table::kinds)}};
    }

    static documents read_directory_(const std::filesystem::path& dir)
    {
        documents docs;
        for (const auto t : all_tables_)
        {
            const auto file = dir / file_name_(t);
            std::error_code ec;
            if (std::filesystem::is_regular_file(file, ec)) docs.at(index_(t)) = core::tsv_document::load(file);
        }
        return docs;
    }

    void apply_(documents docs, core::layer_mode mode, bool reset)
    {
        tables next = _tables;
        for (const auto t : all_tables_)
        {
            auto& doc = docs.at(index_(t));
            auto& tbl = next.at(index_(t));
            if (!doc)
            {
                if (reset) tbl.clear();
                continue;
            }
            (void)tbl.extend(std::move(*doc), mode, [t](const core::tsv_row& row) { validate_(t, row); });
        }
        auto built = build_model_(next);
        _tables = std::move(next);
        _model = std::move(built);
    }

    // -- Row checks -------------------------------------------------------

    static double share_(const core::tsv_row& row, std::string_view column)
    {
        const auto v = row.get<double>(column);
        if (!std::isfinite(v) || v < 0.0) throw row.error(column, "must be a non-negative number");
        return v;
    }

    static double probability_(const core::tsv_row& row, std::string_view column)
    {
        const auto v = share_(row, column);
        if (v > 1.0) throw row.error(column, "must be 0 to 1");
        return v;
    }

    template <std::size_t N>
    static std::size_t key_index_(const core::tsv_row& row, std::string_view column,
                                  const std::array<std::string_view, N>& keys)
    {
        const auto i = petgen_detail::index_of(keys, row[column]);
        if (!i) throw row.error(column, "unknown value '" + std::string{row[column]} + "'");
        return *i;
    }

    static void check_evidence_(const core::tsv_row& row, std::string_view column)
    {
        if (!row.has(column)) return;
        try
        {
            (void)petgen_detail::parse_evidence(row[column]);
        }
        catch (const std::invalid_argument& e)
        {
            throw row.error(column, e.what());
        }
    }

    static void finite_(const core::tsv_row& row, std::string_view column)
    {
        if (!std::isfinite(row.get<double>(column))) throw row.error(column, "must be finite");
    }

    // Dog or cat: the species with breeds, neutering and life tables.
    static std::size_t dog_or_cat_(const core::tsv_row& row)
    {
        const auto s = row["species"];
        if (s == "dog") return 0;
        if (s == "cat") return 1;
        throw row.error("species", "must be dog or cat");
    }

    static std::size_t group_(const core::tsv_row& row)
    {
        const auto s = key_index_(row, "species", petgen_detail::species_keys);
        if (s < 2) throw row.error("species", "must be one of the smaller groups");
        return s - 2;
    }

    static void validate_odds_(const core::tsv_row& row)
    {
        namespace d = petgen_detail;
        const auto species = key_index_(row, "species", d::odds_species_keys);
        const auto dim = key_index_(row, "dimension", d::dimension_keys);
        if (dim == 4 && species == 0) throw row.error("dimension", "dog odds cannot depend on a dog");
        const auto values = d::dimension_values(dim);
        if (std::ranges::find(values, row["value"]) == values.end())
        {
            throw row.error("value", "unknown value '" + std::string{row["value"]} + "'");
        }
        finite_(row, "log_odds");
        if (row.has("share")) (void)probability_(row, "share");
    }

    static void validate_chip_(const core::tsv_row& row)
    {
        const auto prefix = row.get<int>("prefix");
        if (prefix < 0 || prefix > 998) throw row.error("prefix", "must be 0 to 998 (999 is for tests)");
        (void)share_(row, "share");
        (void)key_index_(row, "kind", petgen_detail::prefix_kinds);
        for (const auto* c : {"compulsory_dog", "compulsory_cat"})
        {
            if (row.has(c) && row.get<int>(c) < 0) throw row.error(c, "must be 0 or a year");
        }
        if (row.has("scope")) (void)key_index_(row, "scope", petgen_detail::rule_scopes);
        if (row.has("rate_before")) (void)probability_(row, "rate_before");
        if (row.has("rate_after")) (void)probability_(row, "rate_after");
        check_evidence_(row, "evidence");
    }

    static void validate_(table t, const core::tsv_row& row)
    {
        namespace d = petgen_detail;
        switch (t)
        {
        case table::countries:
            (void)share_(row, "households");
            for (const auto a : d::area_keys) (void)share_(row, a);
            for (const auto c : d::animal_columns) (void)share_(row, c);
            if (row["name_language"].empty()) throw row.error("name_language", "must not be empty");
            for (const auto* c : {"dog_evidence", "cat_evidence", "other_evidence"}) check_evidence_(row, c);
            return;
        case table::areas:
            (void)key_index_(row, "area", d::area_keys);
            for (const auto* c : {"dog_households", "cat_households", "other_households"}) (void)probability_(row, c);
            (void)share_(row, "pets_per_household");
            for (const auto s : d::species_keys) (void)share_(row, s);
            for (const auto* c : {"named", "cross", "mixed", "small_dogs", "pedigree_cats"}) (void)probability_(row, c);
            finite_(row, "place_slope_dog");
            finite_(row, "place_slope_cat");
            check_evidence_(row, "evidence");
            return;
        case table::ownership_odds: validate_odds_(row); return;
        case table::counts:
            (void)key_index_(row, "area", d::area_keys);
            (void)dog_or_cat_(row);
            for (const auto c : d::count_columns) (void)share_(row, c);
            if (row.has("mean_4plus") && !(row.get<double>("mean_4plus") >= 4.0 && row.get<double>("mean_4plus") < 20.0))
            {
                throw row.error("mean_4plus", "must be 4 to 20");
            }
            check_evidence_(row, "evidence");
            return;
        case table::breeds:
            (void)dog_or_cat_(row);
            if (row["name"].empty()) throw row.error("name", "must not be empty");
            if (row.has("fci") && (row.get<int>("fci") < 1 || row.get<int>("fci") > 9999)) throw row.error("fci", "must be 1 to 9999");
            if (row.has("size")) (void)key_index_(row, "size", d::size_keys);
            if (row.has("size") && row["species"] != "dog") throw row.error("size", "only dogs have a size class");
            return;
        case table::breed_shares:
            (void)dog_or_cat_(row);
            (void)share_(row, "share");
            check_evidence_(row, "evidence");
            return;
        case table::crosses:
            (void)dog_or_cat_(row);
            (void)share_(row, "share");
            if (row["breed_a"] == row["breed_b"]) throw row.error("breed_b", "a cross needs two breeds");
            return;
        case table::colours:
            (void)dog_or_cat_(row);
            if (row["colour"].empty()) throw row.error("colour", "must not be empty");
            (void)share_(row, "share");
            if (row.has("female_share")) (void)probability_(row, "female_share");
            check_evidence_(row, "evidence");
            return;
        case table::life:
        {
            (void)dog_or_cat_(row);
            if (row["size"] != "all") (void)key_index_(row, "size", d::size_keys);
            const auto age = row.get<int>("age");
            if (age < 0 || age > d::max_life) throw row.error("age", "must be 0 to " + std::to_string(d::max_life));
            (void)probability_(row, "survival");
            return;
        }
        case table::neuter:
            (void)dog_or_cat_(row);
            if (!core::parse_sex(row["sex"])) throw row.error("sex", "must be female or male");
            (void)key_index_(row, "age_band", d::band_keys);
            (void)probability_(row, "share");
            check_evidence_(row, "evidence");
            return;
        case table::names:
            if (row["language"].empty()) throw row.error("language", "must not be empty");
            if (row["species"] != "any") (void)dog_or_cat_(row);
            (void)share_(row, "weight_female");
            (void)share_(row, "weight_male");
            return;
        case table::chips: validate_chip_(row); return;
        case table::kinds:
            (void)group_(row);
            (void)share_(row, "share");
            if (!(row.get<double>("lifespan") > 0.0 && row.get<double>("lifespan") <= d::max_lifespan))
            {
                throw row.error("lifespan", "must be above 0 and at most 100");
            }
            if (row.has("chipped")) (void)row.get<bool>("chipped");
            return;
        }
    }

    // -- The model built from the tables -----------------------------------

    static petgen_detail::model build_model_(const tables& tbl)
    {
        namespace d = petgen_detail;
        d::model m;
        const auto& at = [&](table t) -> const core::layered_table& { return tbl.at(index_(t)); };
        if (at(table::countries).empty()) return m;

        read_breeds_(at(table::breeds), m);
        read_colours_(at(table::colours), m);
        read_crosses_(at(table::crosses), m);
        read_odds_(at(table::ownership_odds), m);
        read_life_(at(table::life), m);
        read_names_(at(table::names), m);
        read_kinds_(at(table::kinds), m);

        auto by_code = read_countries_(at(table::countries));
        read_areas_(at(table::areas), by_code);
        read_counts_(at(table::counts), by_code);
        read_breed_shares_(at(table::breed_shares), by_code, m);
        read_neuter_(at(table::neuter), by_code);
        read_chips_(at(table::chips), by_code);

        for (auto& [code, c] : by_code)
        {
            check_country_(c, m);
            derive_country_(c, m);
            m.index.emplace(code, static_cast<std::uint32_t>(m.countries.size()));
            m.countries.push_back(std::move(c));
        }
        for (const auto& c : m.countries)
        {
            for (std::size_t s = 0; s < d::species_count; ++s)
            {
                m.by_animals.at(s).add(c.animals.at(s));
                m.uniform_animals.at(s).add(c.animals.at(s) > 0.0 ? 1.0 : 0.0);
            }
            m.by_pets.add(c.animals.at(0) + c.animals.at(1));
            m.uniform_pets.add(c.animals.at(0) + c.animals.at(1) > 0.0 ? 1.0 : 0.0);
            m.by_households.add(c.households);
            m.uniform_households.add(c.households > 0.0 ? 1.0 : 0.0);
        }
        if (m.by_households.empty()) throw std::invalid_argument("countries.tsv: no country with households");
        if (m.by_pets.empty()) throw std::invalid_argument("countries.tsv: no country with dogs or cats");
        return m;
    }

    static std::string species_name_(std::size_t s) { return std::string{petgen_detail::species_keys.at(s)}; }

    static void read_breeds_(const core::layered_table& t, petgen_detail::model& m)
    {
        for (const auto& row : t.rows())
        {
            petgen_detail::breed_entry b;
            b.key = std::string{row["breed_key"]};
            b.name = std::string{row["name"]};
            b.species = dog_or_cat_(row);
            if (row.has("fci")) b.fci = static_cast<std::uint16_t>(row.get<int>("fci"));
            if (row.has("size")) b.size = key_index_(row, "size", petgen_detail::size_keys);
            if (row.has("colours"))
            {
                for (const auto col : row.list("colours")) b.standard_colours.emplace_back(col);
            }
            b.domestic = b.species == 1 && b.key.starts_with("domestic_");
            if (b.key == "mixed" || b.key == "cross" || b.key == "domestic")
            {
                throw row.error("breed_key", "'" + b.key + "' is a class, not a breed");
            }
            m.breed_index.emplace(b.key, m.breeds.size());
            m.breeds.push_back(std::move(b));
        }
    }

    static void finish_palette_(petgen_detail::palette& p)
    {
        for (std::size_t sx = 0; sx < 2; ++sx)
        {
            // [male, female]: share times the sex's share of the colour.
            petgen_detail::cdf c;
            for (const auto& col : p.colours) c.add(col.share * (sx == 1 ? col.female_share : 1.0 - col.female_share));
            if (c.empty())
            {
                c = {};
                for (const auto& col : p.colours) c.add(col.share);
            }
            p.by_sex.at(sx) = std::move(c);
        }
    }

    static void read_colours_(const core::layered_table& t, petgen_detail::model& m)
    {
        namespace d = petgen_detail;
        std::map<std::string, d::palette, std::less<>> by_key; // "dog/labrador_retriever"
        for (const auto& row : t.rows())
        {
            const auto species = dog_or_cat_(row);
            const auto key = row["breed_key"];
            const bool cls = (species == 0 && key == "mixed") || (species == 1 && key == "domestic");
            if (!cls)
            {
                const auto it = m.breed_index.find(std::string{key});
                if (it == m.breed_index.end() || m.breeds.at(it->second).species != species)
                {
                    throw row.error("breed_key", "unknown " + species_name_(species) + " breed '" + std::string{key} + "'");
                }
            }
            auto& p = by_key[species_name_(species) + "/" + std::string{key}];
            d::colour_entry col{.colour = std::string{row["colour"]},
                                .share = row.get<double>("share"),
                                .female_share = row.has("female_share") ? row.get<double>("female_share") : 0.5,
                                .evidence = d::row_evidence(row, "evidence")};
            d::weaken(p.evidence, col.evidence);
            p.colours.push_back(std::move(col));
        }
        for (std::size_t s = 0; s < 2; ++s)
        {
            const auto key = species_name_(s) + (s == 0 ? "/mixed" : "/domestic");
            auto it = by_key.find(key);
            if (it == by_key.end() || std::ranges::none_of(it->second.colours, [](const auto& c) { return c.share > 0.0; }))
            {
                if (m.breeds.empty()) continue; // no breeds: checked with the countries
                throw std::invalid_argument("colours.tsv: no colours for " + key);
            }
            finish_palette_(it->second);
            m.mixed_palette.at(s) = m.palettes.size();
            m.palettes.push_back(std::move(it->second));
        }
        for (auto& b : m.breeds)
        {
            auto it = by_key.find(species_name_(b.species) + "/" + b.key);
            if (it != by_key.end() && std::ranges::any_of(it->second.colours, [](const auto& c) { return c.share > 0.0; }))
            {
                finish_palette_(it->second);
                b.colours = m.palettes.size();
                m.palettes.push_back(it->second);
                continue;
            }
            if (b.domestic)
            {
                b.colours = m.mixed_palette.at(1);
                continue;
            }
            if (!b.standard_colours.empty())
            {
                // The colours the standard allows, uniform, each with the sex tie the
                // mixed or domestic palette gives it (tortoiseshell is female).
                const auto& tie = m.palettes.at(m.mixed_palette.at(b.species)).colours;
                d::palette p;
                p.evidence = d::evidence_level::curated;
                for (const auto& col : b.standard_colours)
                {
                    const auto it = std::ranges::find(tie, col, &d::colour_entry::colour);
                    p.colours.push_back({.colour = col,
                                         .share = 1.0,
                                         .female_share = it != tie.end() ? it->female_share : 0.5,
                                         .evidence = p.evidence});
                }
                finish_palette_(p);
                b.colours = m.palettes.size();
                m.palettes.push_back(std::move(p));
                continue;
            }
            b.colours = m.mixed_palette.at(b.species);
        }
    }

    static void read_crosses_(const core::layered_table& t, petgen_detail::model& m)
    {
        namespace d = petgen_detail;
        for (const auto& row : t.rows())
        {
            const auto species = dog_or_cat_(row);
            const auto breed = [&](std::string_view column) -> std::size_t {
                const auto it = m.breed_index.find(std::string{row[column]});
                if (it == m.breed_index.end() || m.breeds.at(it->second).species != species)
                {
                    throw row.error(column, "unknown " + species_name_(species) + " breed '" + std::string{row[column]} + "'");
                }
                return it->second;
            };
            d::cross_entry e;
            e.a = breed("breed_a");
            if (row["breed_b"] != "mixed") e.b = breed("breed_b");
            e.share = row.get<double>("share");
            e.cross_name = row.has("cross_name") ? std::string{row["cross_name"]} : std::string{};
            m.crosses.at(species).push_back(std::move(e));
        }
        for (std::size_t s = 0; s < 2; ++s)
        {
            for (const auto& e : m.crosses.at(s)) m.cross_draw.at(s).add(e.share);
        }
    }

    static void read_odds_(const core::layered_table& t, petgen_detail::model& m)
    {
        namespace d = petgen_detail;
        for (auto& sp : m.odds)
        {
            for (std::size_t dim = 0; dim < d::dimension_count; ++dim)
            {
                sp.at(dim).log_odds.assign(d::dimension_values(dim).size(), 0.0);
            }
        }
        std::array<std::array<bool, d::dimension_count>, d::odds_species> all_shares{};
        for (auto& a : all_shares) a.fill(true);
        std::array<std::array<std::vector<double>, d::dimension_count>, d::odds_species> shares;
        for (std::size_t s = 0; s < d::odds_species; ++s)
        {
            for (std::size_t dim = 0; dim < d::dimension_count; ++dim) shares.at(s).at(dim).assign(d::dimension_values(dim).size(), 0.0);
        }
        std::array<std::array<std::size_t, d::dimension_count>, d::odds_species> seen{};
        for (const auto& row : t.rows())
        {
            const auto s = key_index_(row, "species", d::odds_species_keys);
            const auto dim = key_index_(row, "dimension", d::dimension_keys);
            const auto values = d::dimension_values(dim);
            const auto v = static_cast<std::size_t>(std::ranges::find(values, row["value"]) - values.begin());
            auto& od = m.odds.at(s).at(dim);
            od.present = true;
            od.log_odds.at(v) = row.get<double>("log_odds");
            ++seen.at(s).at(dim);
            if (row.has("share")) shares.at(s).at(dim).at(v) = row.get<double>("share");
            else all_shares.at(s).at(dim) = false;
        }
        for (std::size_t s = 0; s < d::odds_species; ++s)
        {
            for (std::size_t dim = 0; dim < d::dimension_count; ++dim)
            {
                auto& od = m.odds.at(s).at(dim);
                if (!od.present || dim == 4) continue;
                const auto n = d::dimension_values(dim).size();
                if (seen.at(s).at(dim) != n)
                {
                    throw std::invalid_argument("ownership_odds.tsv: " + std::string{d::odds_species_keys.at(s)} + " " +
                                                std::string{d::dimension_keys.at(dim)} + " needs a row for every value");
                }
                double total = 0.0;
                for (const auto x : shares.at(s).at(dim)) total += x;
                if (all_shares.at(s).at(dim) && total > 0.0)
                {
                    od.share = shares.at(s).at(dim);
                    for (auto& x : od.share) x /= total;
                }
                else
                {
                    od.share.assign(n, 1.0 / static_cast<double>(n));
                }
            }
        }
    }

    static void read_life_(const core::layered_table& t, petgen_detail::model& m)
    {
        for (const auto& row : t.rows())
        {
            const auto key = species_name_(dog_or_cat_(row)) + "/" + std::string{row["size"]};
            auto& v = m.life[key];
            const auto age = static_cast<std::size_t>(row.get<int>("age"));
            if (v.size() <= age) v.resize(age + 1, -1.0);
            v.at(age) = row.get<double>("survival");
        }
        for (auto& [key, v] : m.life)
        {
            for (std::size_t i = 0; i < v.size(); ++i)
            {
                if (v.at(i) < 0.0) throw std::invalid_argument("life.tsv: " + key + " has no row for age " + std::to_string(i));
                if (i > 0 && v.at(i) > v.at(i - 1)) throw std::invalid_argument("life.tsv: " + key + " rises at age " + std::to_string(i));
            }
            while (!v.empty() && !(v.back() > 0.0)) v.pop_back();
        }
    }

    static void read_names_(const core::layered_table& t, petgen_detail::model& m)
    {
        namespace d = petgen_detail;
        for (const auto& row : t.rows())
        {
            auto& lang = m.names[std::string{row["language"]}];
            const auto sp = row["species"];
            const std::size_t pool = sp == "dog" ? 0 : sp == "cat" ? 1 : 2;
            if (pool == 2) lang.any_rows = true;
            lang.pools.at(pool).names.push_back({.name = std::string{row["name"]},
                                                 .female = row.get<double>("weight_female"),
                                                 .male = row.get<double>("weight_male")});
        }
        for (auto& [code, lang] : m.names)
        {
            // Without rows of its own, `any` (the smaller groups) takes the dogs' and
            // cats' names, each at half its weight: shares of dogs and cats together.
            if (!lang.any_rows)
            {
                for (std::size_t p = 0; p < 2; ++p)
                {
                    for (const auto& n : lang.pools.at(p).names)
                    {
                        lang.pools.at(2).names.push_back({.name = n.name, .female = n.female / 2, .male = n.male / 2});
                    }
                }
            }
            for (auto& pool : lang.pools)
            {
                for (const auto& n : pool.names)
                {
                    pool.by_sex.at(0).add(n.male);
                    pool.by_sex.at(1).add(n.female);
                }
                // English is the fallback and always names every animal; another
                // language's weights are shares, and what they leave is English.
                for (std::size_t sx = 0; sx < 2; ++sx)
                {
                    const auto& c = pool.by_sex.at(sx);
                    pool.own.at(sx) = code == "en" ? 1.0 : std::min(1.0, c.cumulative.empty() ? 0.0 : c.cumulative.back());
                }
            }
        }
        const auto en = m.names.find("en");
        if (!m.names.empty() && (en == m.names.end() || en->second.pools.at(2).by_sex.at(0).empty() ||
                                 en->second.pools.at(2).by_sex.at(1).empty()))
        {
            throw std::invalid_argument("names.tsv: English (en) needs names of both sexes, the fallback language");
        }
    }

    static void read_kinds_(const core::layered_table& t, petgen_detail::model& m)
    {
        for (const auto& row : t.rows())
        {
            auto& groups = m.kinds[std::string{row["country_code"]}];
            groups.at(group_(row)).push_back({.key = std::string{row["kind"]},
                                              .share = row.get<double>("share"),
                                              .lifespan = row.get<double>("lifespan"),
                                              .chipped = row.get_or<bool>("chipped", false)});
        }
    }

    static petgen_detail::country_map read_countries_(const core::layered_table& t)
    {
        namespace d = petgen_detail;
        d::country_map out;
        for (const auto& row : t.rows())
        {
            country_model c;
            c.code = std::string{row["country_code"]};
            if (!core::is_alpha2(c.code)) throw row.error("country_code", "must be two capital letters");
            c.households = row.get<double>("households");
            for (std::size_t a = 0; a < d::area_count; ++a) c.area_share.at(a) = row.get<double>(d::area_keys.at(a));
            if (std::ranges::none_of(c.area_share, [](double x) { return x > 0.0; }))
            {
                throw row.error("city", "a country needs a city, town or rural share");
            }
            for (std::size_t s = 0; s < d::species_count; ++s) c.animals.at(s) = row.get<double>(d::animal_columns.at(s));
            c.name_language = std::string{row["name_language"]};
            c.animal_evidence = {d::row_evidence(row, "dog_evidence"), d::row_evidence(row, "cat_evidence"),
                                 d::row_evidence(row, "other_evidence")};
            out.emplace(c.code, std::move(c));
        }
        return out;
    }

    static country_model& country_of_(petgen_detail::country_map& by_code, const core::tsv_row& row, std::string_view file)
    {
        const auto it = by_code.find(row["country_code"]);
        if (it == by_code.end())
        {
            throw std::invalid_argument(std::string{file} + ": country " + std::string{row["country_code"]} +
                                        " is not in countries.tsv");
        }
        return it->second;
    }

    static void read_areas_(const core::layered_table& t, petgen_detail::country_map& by_code)
    {
        namespace d = petgen_detail;
        for (const auto& row : t.rows())
        {
            auto& c = country_of_(by_code, row, "areas.tsv");
            const auto a = key_index_(row, "area", d::area_keys);
            auto& ar = c.areas.at(a);
            ar.households = {row.get<double>("dog_households"), row.get<double>("cat_households"),
                             row.get<double>("other_households")};
            ar.pets_per_household = row.get<double>("pets_per_household");
            for (std::size_t s = 0; s < d::species_count; ++s) ar.species.at(s) = row.get<double>(d::species_keys.at(s));
            ar.named = row.get<double>("named");
            ar.cross = row.get<double>("cross");
            ar.mixed = row.get<double>("mixed");
            ar.small_dogs = row.get<double>("small_dogs");
            ar.pedigree_cats = row.get<double>("pedigree_cats");
            ar.place_slope = {row.get<double>("place_slope_dog"), row.get<double>("place_slope_cat")};
            ar.evidence = d::row_evidence(row, "evidence");
            c.area_rows |= 1U << a;
        }
    }

    static void read_counts_(const core::layered_table& t, petgen_detail::country_map& by_code)
    {
        namespace d = petgen_detail;
        for (const auto& row : t.rows())
        {
            auto& c = country_of_(by_code, row, "counts.tsv");
            const auto a = key_index_(row, "area", d::area_keys);
            const auto s = dog_or_cat_(row);
            auto& ar = c.areas.at(a);
            for (std::size_t k = 0; k < d::count_bands; ++k) ar.counts.at(s).at(k) = row.get<double>(d::count_columns.at(k));
            ar.mean_4plus.at(s) = row.get_or<double>("mean_4plus", d::four_plus_mean);
            d::weaken(ar.counts_evidence, d::row_evidence(row, "evidence"));
            c.count_rows |= 1U << ((a * 2) + s);
        }
    }

    static void read_breed_shares_(const core::layered_table& t, petgen_detail::country_map& by_code,
                                   const petgen_detail::model& m)
    {
        namespace d = petgen_detail;
        for (const auto& row : t.rows())
        {
            auto& c = country_of_(by_code, row, "breed_shares.tsv");
            const auto s = dog_or_cat_(row);
            const auto key = row["breed_key"];
            const auto share = row.get<double>("share");
            d::weaken(c.breed_evidence.at(s), d::row_evidence(row, "evidence"));
            if (s == 0 && (key == "mixed" || key == "cross")) continue; // the classes come from areas.tsv
            const auto it = m.breed_index.find(std::string{key});
            if (it == m.breed_index.end() || m.breeds.at(it->second).species != s)
            {
                throw row.error("breed_key", "unknown " + species_name_(s) + " breed '" + std::string{key} + "'");
            }
            const d::share_entry e{.breed = it->second, .share = share};
            if (s == 0) c.dog_named.push_back(e);
            else if (m.breeds.at(it->second).domestic) c.cat_domestic.push_back(e);
            else c.cat_pedigree.push_back(e);
        }
    }

    static void read_neuter_(const core::layered_table& t, petgen_detail::country_map& by_code)
    {
        namespace d = petgen_detail;
        for (const auto& row : t.rows())
        {
            auto& c = country_of_(by_code, row, "neuter.tsv");
            const auto s = dog_or_cat_(row);
            const auto sx = *core::parse_sex(row["sex"]) == sex::female ? 1U : 0U;
            const auto band = key_index_(row, "age_band", d::band_keys);
            c.neuter.at(s).at(sx).at(band) = row.get<double>("share");
            d::weaken(c.neuter_evidence, d::row_evidence(row, "evidence"));
            c.neuter_rows |= 1U << ((((s * 2) + sx) * d::band_count) + band);
        }
    }

    static void read_chips_(const core::layered_table& t, petgen_detail::country_map& by_code)
    {
        namespace d = petgen_detail;
        for (const auto& row : t.rows())
        {
            auto& c = country_of_(by_code, row, "chips.tsv");
            c.prefixes.push_back({.prefix = static_cast<std::uint16_t>(row.get<int>("prefix")),
                                  .share = row.get<double>("share"),
                                  .kind = key_index_(row, "kind", d::prefix_kinds)});
            // The rule columns repeat on every prefix row; the last row read wins.
            c.compulsory = {row.has("compulsory_dog") ? std::optional<int>{row.get<int>("compulsory_dog")} : std::nullopt,
                            row.has("compulsory_cat") ? std::optional<int>{row.get<int>("compulsory_cat")} : std::nullopt};
            c.rule_all = row.has("scope") && key_index_(row, "scope", d::rule_scopes) == 1;
            c.rate_before = row.get_or<double>("rate_before", 0.0);
            c.rate_after = row.has("rate_after") ? std::optional<double>{row.get<double>("rate_after")} : std::nullopt;
            c.chip_rules = true;
        }
    }

    static void check_country_(const country_model& c, const petgen_detail::model& m)
    {
        namespace d = petgen_detail;
        const auto fail = [&](const std::string& what) { throw std::invalid_argument("pet data: " + c.code + " " + what); };
        if (c.area_rows != 0b111U) fail("needs a row per area in areas.tsv");
        if (c.count_rows != 0b111111U) fail("needs dog and cat rows per area in counts.tsv");
        if (c.neuter_rows != 0xFFFFU) fail("needs neuter.tsv rows for dogs and cats of each sex and age band");
        if (!c.chip_rules || std::ranges::none_of(c.prefixes, [](const auto& p) { return p.share > 0.0; }))
        {
            fail("needs a chip prefix with a positive share in chips.tsv");
        }
        if (std::ranges::none_of(c.dog_named, [](const auto& e) { return e.share > 0.0; }) &&
            std::ranges::any_of(c.areas, [](const auto& a) { return a.named > 0.0; }))
        {
            fail("has named dogs but no dog breed in breed_shares.tsv");
        }
        if (std::ranges::none_of(c.cat_domestic, [](const auto& e) { return e.share > 0.0; }))
        {
            fail("needs a domestic cat in breed_shares.tsv");
        }
        for (const auto& a : c.areas)
        {
            if (!(a.named + a.cross + a.mixed > 0.0)) fail("needs dog classes in areas.tsv");
            if (a.cross > 0.0 && m.cross_draw.at(0).empty()) fail("has crosses but crosses.tsv has no dog pair");
            for (std::size_t s = 0; s < 2; ++s)
            {
                if (std::ranges::none_of(a.counts.at(s), [](double x) { return x > 0.0; })) fail("needs counts per area");
            }
        }
        if (!m.life.contains("dog/all") || !m.life.contains("cat/all")) throw std::invalid_argument("life.tsv: dog/all and cat/all are needed");
        if (m.names.empty()) throw std::invalid_argument("names.tsv: no names");
        const auto world = m.kinds.find("world");
        for (std::size_t g = 0; g < d::group_count; ++g)
        {
            if (world == m.kinds.end() || std::ranges::none_of(world->second.at(g), [](const auto& k) { return k.share > 0.0; }))
            {
                throw std::invalid_argument("kinds.tsv: the world needs a kind of " + species_name_(g + 2));
            }
        }
    }

    // The size mix of crosses and mixed dogs, and the named dogs tilted in each
    // area so the area's small share holds (section 5.4).
    static void derive_country_(country_model& c, const petgen_detail::model& m)
    {
        namespace d = petgen_detail;
        double named_total = 0.0;
        double named_small = 0.0;
        double named_medium = 0.0;
        double named_large = 0.0;
        for (const auto& e : c.dog_named)
        {
            named_total += e.share;
            const auto& size = m.breeds.at(e.breed).size;
            if (!size) continue;
            if (*size <= 1) named_small += e.share;
            else if (*size == 2) named_medium += e.share;
            else named_large += e.share;
        }
        c.named_small = named_total > 0.0 ? named_small / named_total : 0.0;
        c.mixed_medium = named_medium + named_large > 0.0 ? named_medium / (named_medium + named_large) : 0.5;

        // The national small share, the areas weighted by their dogs.
        double w_total = 0.0;
        double small = 0.0;
        double named = 0.0;
        for (std::size_t a = 0; a < d::area_count; ++a)
        {
            const auto& ar = c.areas.at(a);
            const double w = c.area_share.at(a) * ar.households.at(0);
            w_total += w;
            small += w * ar.small_dogs;
            named += w * (ar.named / std::max(ar.named + ar.cross + ar.mixed, 1e-12));
        }
        if (w_total > 0.0)
        {
            small /= w_total;
            named /= w_total;
        }
        c.mixed_small = named < 1.0 ? std::clamp((small - (named * c.named_small)) / (1.0 - named), 0.0, 1.0) : c.named_small;

        for (auto& ar : c.areas)
        {
            const double cls = ar.named + ar.cross + ar.mixed;
            const double named_a = cls > 0.0 ? ar.named / cls : 0.0;
            double tilt_small = 1.0;
            double tilt_other = 1.0;
            if (named_a > 0.0 && c.named_small > 0.0 && c.named_small < 1.0)
            {
                const double target = std::clamp((ar.small_dogs - ((1.0 - named_a) * c.mixed_small)) / named_a, 0.01, 0.99);
                tilt_small = target / c.named_small;
                tilt_other = (1.0 - target) / (1.0 - c.named_small);
            }
            for (const auto& e : c.dog_named)
            {
                const auto& size = m.breeds.at(e.breed).size;
                ar.named_dogs.add(e.share * (size && *size <= 1 ? tilt_small : tilt_other));
            }
        }
        rake_species_(c);
        for (const auto& e : c.cat_pedigree) c.cat_pedigree_draw.add(e.share);
        for (const auto& e : c.cat_domestic) c.cat_domestic_draw.add(e.share);

        // The colour evidence: the weakest palette of the country's breeds and classes.
        c.colour_evidence = std::max(m.palettes.at(m.mixed_palette.at(0)).evidence, m.palettes.at(m.mixed_palette.at(1)).evidence);
        for (const auto* list : {&c.dog_named, &c.cat_pedigree, &c.cat_domestic})
        {
            for (const auto& e : *list)
            {
                if (e.share > 0.0) d::weaken(c.colour_evidence, m.palettes.at(m.breeds.at(e.breed).colours).evidence);
            }
        }
    }

    // Each area's species shares scaled per species, so that over the areas
    // (weighted by their pets) they give countries.tsv's animals: iterative
    // proportional fitting, a fixed number of rounds.
    static void rake_species_(country_model& c)
    {
        namespace d = petgen_detail;
        double animals = 0.0;
        for (const auto x : c.animals) animals += x;
        if (!(animals > 0.0)) return;
        std::array<double, d::area_count> weight{};
        for (std::size_t a = 0; a < d::area_count; ++a) weight.at(a) = c.area_share.at(a) * c.areas.at(a).pets_per_household;
        std::array<double, d::species_count> factor{};
        factor.fill(1.0);
        constexpr int rounds = 30;
        for (int round = 0; round < rounds; ++round)
        {
            std::array<double, d::species_count> drawn{};
            double total_weight = 0.0;
            for (std::size_t a = 0; a < d::area_count; ++a)
            {
                const auto& sh = c.areas.at(a).species;
                double norm = 0.0;
                for (std::size_t s = 0; s < d::species_count; ++s) norm += factor.at(s) * sh.at(s);
                if (!(norm > 0.0)) continue;
                total_weight += weight.at(a);
                for (std::size_t s = 0; s < d::species_count; ++s) drawn.at(s) += weight.at(a) * factor.at(s) * sh.at(s) / norm;
            }
            if (!(total_weight > 0.0)) return;
            for (std::size_t s = 0; s < d::species_count; ++s)
            {
                const double target = c.animals.at(s) / animals;
                const double got = drawn.at(s) / total_weight;
                if (got > 0.0) factor.at(s) *= target / got;
            }
        }
        for (auto& ar : c.areas)
        {
            for (std::size_t s = 0; s < d::species_count; ++s) ar.species.at(s) *= factor.at(s);
        }
    }

    // -- Draws ------------------------------------------------------------

    static void check_date_(const std::chrono::year_month_day& date, std::string_view what)
    {
        if (!date.ok()) throw std::invalid_argument(std::string{what} + ": invalid reference_date");
    }

    static std::optional<std::size_t> parse_area_(const std::optional<std::string>& area, std::string_view what)
    {
        if (!area) return std::nullopt;
        const auto i = petgen_detail::index_of(petgen_detail::area_keys, *area);
        if (!i) throw std::invalid_argument(std::string{what} + ": unknown area '" + *area + "' (city, town or rural)");
        return i;
    }

    // Eurostat's thresholds for cities and towns, as property-generator.
    static std::size_t area_of_population_(std::uint64_t people)
    {
        constexpr std::uint64_t city = 50'000;
        constexpr std::uint64_t town = 5'000;
        if (people >= city) return 0;
        if (people >= town) return 1;
        return 2;
    }

    // The species a request fixes, through its species, kind or breed; they must agree.
    [[nodiscard]] std::optional<pet_species> species_of_(const pet_request& request) const
    {
        std::optional<pet_species> out = request.species;
        const auto agree = [&](pet_species s, const std::string& what) {
            if (out && *out != s)
            {
                throw std::invalid_argument("pet_request: " + what + " is not a " + std::string{to_string(*out)});
            }
            out = s;
        };
        if (request.kind)
        {
            const auto s = species_of_kind_(*request.kind);
            if (!s) throw std::invalid_argument("pet_request: unknown kind '" + *request.kind + "'");
            agree(*s, "kind '" + *request.kind + "'");
        }
        if (request.breed)
        {
            const auto& key = *request.breed;
            if (key == "mixed" || key == "cross") agree(pet_species::dog, "breed '" + key + "'");
            else
            {
                const auto it = _model.breed_index.find(key);
                if (it == _model.breed_index.end()) throw std::invalid_argument("pet_request: unknown breed '" + key + "'");
                agree(static_cast<pet_species>(_model.breeds.at(it->second).species), "breed '" + key + "'");
            }
        }
        return out;
    }

    [[nodiscard]] std::optional<pet_species> species_of_kind_(std::string_view kind) const
    {
        if (kind == "dog") return pet_species::dog;
        if (kind == "cat") return pet_species::cat;
        for (const auto& [code, groups] : _model.kinds)
        {
            for (std::size_t g = 0; g < petgen_detail::group_count; ++g)
            {
                for (const auto& k : groups.at(g))
                {
                    if (k.key == kind) return static_cast<pet_species>(g + 2);
                }
            }
        }
        return std::nullopt;
    }

    [[nodiscard]] const country_model& country_or_throw_(std::string_view code) const
    {
        const auto it = _model.index.find(petgen_detail::upper(code));
        if (it == _model.index.end()) throw core::unknown_country_error(code);
        return _model.countries.at(it->second);
    }

    [[nodiscard]] const country_model& draw_pet_country_(const core::rng& call, std::optional<pet_species> species,
                                                        bool weighted, evidence_level& evidence) const
    {
        auto r = call.split("country");
        const auto& draw = species ? (weighted ? _model.by_animals : _model.uniform_animals).at(static_cast<std::size_t>(*species))
                                   : (weighted ? _model.by_pets : _model.uniform_pets);
        if (draw.empty()) throw std::invalid_argument("pet_request: no country has the species asked");
        const auto& c = _model.countries.at(draw.draw(r));
        if (species) petgen_detail::weaken(evidence, c.animal_evidence.at(std::min<std::size_t>(static_cast<std::size_t>(*species), 2)));
        else petgen_detail::weaken(evidence, std::max(c.animal_evidence.at(0), c.animal_evidence.at(1)));
        return c;
    }

    [[nodiscard]] const country_model& draw_household_country_(const core::rng& call, bool weighted) const
    {
        auto r = call.split("country");
        return _model.countries.at((weighted ? _model.by_households : _model.uniform_households).draw(r));
    }

    // A pet's area: the households' areas weighted by their pets (of the species, if fixed).
    static std::size_t draw_pet_area_(const country_model& c, const core::rng& call, std::optional<pet_species> species,
                                      evidence_level& evidence)
    {
        namespace d = petgen_detail;
        auto r = call.split("area");
        const auto a = d::pick_by(r, d::area_count, [&](std::size_t i) {
            const auto& ar = c.areas.at(i);
            double w = c.area_share.at(i) * ar.pets_per_household;
            if (species)
            {
                double total = 0.0;
                for (const auto x : ar.species) total += x;
                w *= total > 0.0 ? ar.species.at(static_cast<std::size_t>(*species)) / total : 0.0;
            }
            return w;
        });
        d::weaken(evidence, c.areas.at(a).evidence);
        return a;
    }

    // The household inputs as value indices per dimension (dwelling, size,
    // children, age), checked against each other.
    static std::array<std::optional<std::size_t>, 4> household_inputs_(const household_pets_request& request)
    {
        namespace d = petgen_detail;
        std::array<std::optional<std::size_t>, 4> out{};
        if (request.dwelling_type)
        {
            out.at(0) = d::index_of(pet_dwelling_types, *request.dwelling_type);
            if (!out.at(0)) throw std::invalid_argument("household_pets_request: unknown dwelling_type '" + *request.dwelling_type + "'");
        }
        std::optional<std::size_t> type;
        if (request.household_type)
        {
            type = d::index_of(pet_household_types, *request.household_type);
            if (!type) throw std::invalid_argument("household_pets_request: unknown household_type '" + *request.household_type + "'");
        }
        std::optional<unsigned> size = request.household_size;
        if (size && *size == 0) throw std::invalid_argument("household_pets_request: household_size must be 1 or more");
        const unsigned children = request.children.value_or(0);
        if (type)
        {
            // one_person holds one adult, couple two; neither holds children.
            if (*type <= 1)
            {
                const unsigned expected = *type == 0 ? 1U : 2U;
                if ((size && *size != expected) || children > 0)
                {
                    throw std::invalid_argument("household_pets_request: a " + *request.household_type + " household of " +
                                                std::to_string(size.value_or(expected)) + " with " +
                                                std::to_string(children) + " children does not fit");
                }
                size = expected;
            }
            else if (size && *size < 2)
            {
                throw std::invalid_argument("household_pets_request: a " + *request.household_type + " household has two or more members");
            }
        }
        if (size && children >= *size) throw std::invalid_argument("household_pets_request: children must be fewer than household_size");
        if (size) out.at(1) = std::min<std::size_t>(*size, 6) - 1;
        if (request.children) out.at(2) = std::min<std::size_t>(children, 2);
        if (request.anchor_age)
        {
            const int age = *request.anchor_age;
            if (age < 16 || age > 110) throw std::invalid_argument("household_pets_request: anchor_age must be 16 to 110");
            out.at(3) = age < 30 ? 0 : age < 45 ? 1 : age < 60 ? 2 : age < 75 ? 3 : 4;
        }
        return out;
    }

    // The base b with sum_v share(v) * logistic(b + odds(v)) = rate: Newton's
    // method from the log-odds less the mean odds, until a step moves b by
    // less than 1e-12 (three or four steps; at most eight). The arithmetic is
    // core::math's, so the stopping step is the same on every platform.
    static double centred_base_(double rate, std::span<const double> share, std::span<const double> odds)
    {
        namespace d = petgen_detail;
        double b = d::logit(rate);
        for (std::size_t v = 0; v < share.size(); ++v) b -= share[v] * odds[v];
        constexpr int max_steps = 8;
        constexpr double tolerance = 1e-12;
        for (int i = 0; i < max_steps; ++i)
        {
            double f = -rate;
            double df = 0.0;
            for (std::size_t v = 0; v < share.size(); ++v)
            {
                const double p = d::logistic(b + odds[v]);
                f += share[v] * p;
                df += share[v] * p * (1.0 - p);
            }
            if (!(df > 1e-12)) break;
            const double step = f / df;
            b -= step;
            if (std::abs(step) < tolerance) break;
        }
        return b;
    }

    // A rate moved by one given dimension, centred on the sources' household mix.
    [[nodiscard]] double moved_rate_(std::size_t species, std::size_t dim, double rate, std::size_t value) const
    {
        const auto& od = _model.odds.at(species).at(dim);
        if (!od.present) return rate;
        const double b = centred_base_(rate, od.share, od.log_odds);
        return petgen_detail::logistic(b + od.log_odds.at(value));
    }

    // A cat's or another pet's rate given whether the household keeps a dog,
    // so its rate over households with and without dogs stays `rate`.
    [[nodiscard]] double given_dog_(std::size_t species, double rate, double dog_rate, bool dog) const
    {
        const auto& od = _model.odds.at(species).at(4);
        if (!od.present) return rate;
        const std::array<double, 2> share{1.0 - dog_rate, dog_rate};
        const double b = centred_base_(rate, share, od.log_odds);
        return petgen_detail::logistic(b + od.log_odds.at(dog ? 1 : 0));
    }

    static std::size_t draw_count_(const std::array<double, petgen_detail::count_bands>& bands, double mean_4plus,
                                   core::rng& r)
    {
        namespace d = petgen_detail;
        const auto band = d::pick_by(r, d::count_bands, [&](std::size_t i) { return bands.at(i); });
        if (band < 3) return band + 1;
        // Each one more with the chance q whose geometric mean of extras is mean_4plus - 4.
        const double extra = mean_4plus - 4.0;
        const double q = extra / (extra + 1.0);
        int n = 4;
        while (n < d::max_animals && core::bernoulli(r, q)) ++n;
        return static_cast<std::size_t>(n);
    }

    [[nodiscard]] const std::vector<petgen_detail::kind_entry>& kinds_of_(const country_model& c, std::size_t group) const
    {
        const auto own = _model.kinds.find(c.code);
        if (own != _model.kinds.end() && std::ranges::any_of(own->second.at(group), [](const auto& k) { return k.share > 0.0; }))
        {
            return own->second.at(group);
        }
        return _model.kinds.find("world")->second.at(group);
    }

    // One pet of a country and area; the rest follows the request.
    [[nodiscard]] pet draw_pet_(const country_model& c, std::size_t a, const pet_request& request,
                                std::optional<pet_species> species, const core::rng& call,
                                std::span<const std::string> used_names, evidence_level& evidence) const
    {
        namespace d = petgen_detail;
        const auto& ar = c.areas.at(a);
        pet out;
        out._signature = {.seed = call.seed(), .data = data_hash()};
        out.country_code = c.code;
        out.area = std::string{d::area_keys.at(a)};

        if (species) out.species = *species;
        else
        {
            auto r = call.split("species");
            out.species = static_cast<pet_species>(d::pick_by(r, d::species_count, [&](std::size_t i) { return ar.species.at(i); }));
            d::weaken(evidence, c.animal_evidence.at(2));
        }
        const auto s = static_cast<std::size_t>(out.species);

        // Kind, and for the smaller groups the life span the age is drawn from.
        double lifespan = 0.0;
        bool chippable = s < 2;
        if (s < 2) out.kind = std::string{to_string(out.species)};
        else
        {
            const auto& kinds = kinds_of_(c, s - 2);
            std::size_t k = 0;
            if (request.kind && *request.kind != out.kind)
            {
                const auto it = std::ranges::find(kinds, *request.kind, &d::kind_entry::key);
                if (it == kinds.end())
                {
                    const auto& world = _model.kinds.find("world")->second.at(s - 2);
                    const auto w = std::ranges::find(world, *request.kind, &d::kind_entry::key);
                    if (w == world.end()) throw std::invalid_argument("pet_request: no kind '" + *request.kind + "' in " + c.code);
                    out.kind = w->key;
                    lifespan = w->lifespan;
                    chippable = w->chipped;
                }
                else k = static_cast<std::size_t>(it - kinds.begin());
            }
            else
            {
                auto r = call.split("kind");
                k = d::pick_by(r, kinds.size(), [&](std::size_t i) { return kinds.at(i).share; });
            }
            if (out.kind.empty())
            {
                out.kind = kinds.at(k).key;
                lifespan = kinds.at(k).lifespan;
                chippable = kinds.at(k).chipped;
            }
        }

        std::size_t palette = 0;
        if (s < 2) palette = draw_breed_(c, ar, s, request, call, out, evidence);

        // Sex.
        if (request.sex) out.sex = *request.sex;
        else
        {
            auto r = call.split("sex");
            out.sex = core::bernoulli(r, 0.5) ? sex::female : sex::male;
        }
        const std::size_t sx = out.sex == sex::female ? 1 : 0;

        // Age and birth date: the living population is acquisitions times survival.
        draw_age_(s, out, lifespan, request, call);
        const auto ref = std::chrono::sys_days{request.reference_date};
        const auto days_old = static_cast<int>((ref - std::chrono::sys_days{out.birth_date}).count());

        // Neutered: dogs and cats, by the country's share for the sex and age band.
        if (s < 2)
        {
            auto r = call.split("neuter");
            const std::size_t band = days_old < 183 ? 0 : days_old < 365 ? 1 : days_old < 730 ? 2 : 3;
            const double p = days_old < d::min_procedure_days ? 0.0 : c.neuter.at(s).at(sx).at(band);
            out.neutered = core::bernoulli(r, p);
            d::weaken(evidence, c.neuter_evidence);

            auto rc = call.split("colour");
            const auto& p_colours = _model.palettes.at(palette);
            const auto& draw = p_colours.by_sex.at(sx);
            const auto i = draw.draw(rc);
            out.colour = p_colours.colours.at(i).colour;
            d::weaken(evidence, p_colours.colours.at(i).evidence);
        }

        out.name = draw_name_(c, s, sx, request.language, call, used_names);
        draw_chip_(c, s, chippable, request, call, days_old, out, evidence);
        out.evidence = d::evidence_name(evidence);
        return out;
    }

    // Breed, cross and size of a dog or cat; returns the palette its colour is drawn from.
    std::size_t draw_breed_(const country_model& c, const petgen_detail::area_model& ar, std::size_t s,
                            const pet_request& request, const core::rng& call, pet& out, evidence_level& evidence) const
    {
        namespace d = petgen_detail;
        enum class cls : std::uint8_t { named, cross, mixed };
        cls klass = cls::named;
        std::optional<std::size_t> breed;
        auto r = call.split("breed");
        if (request.breed)
        {
            if (*request.breed == "mixed") klass = cls::mixed;
            else if (*request.breed == "cross") klass = cls::cross;
            else breed = _model.breed_index.at(*request.breed);
        }
        else if (s == 0)
        {
            const std::array<double, 3> w{ar.named_dogs.empty() ? 0.0 : ar.named, ar.cross, ar.mixed};
            klass = static_cast<cls>(d::pick_by(r, 3, [&](std::size_t i) { return w.at(i); }));
            if (klass == cls::named) breed = c.dog_named.at(ar.named_dogs.draw(r)).breed;
            d::weaken(evidence, c.breed_evidence.at(0));
        }
        else
        {
            const double pedigree = c.cat_pedigree_draw.empty() ? 0.0 : ar.pedigree_cats;
            if (core::bernoulli(r, pedigree)) breed = c.cat_pedigree.at(c.cat_pedigree_draw.draw(r)).breed;
            else breed = c.cat_domestic.at(c.cat_domestic_draw.draw(r)).breed;
            d::weaken(evidence, c.breed_evidence.at(1));
        }

        if (breed)
        {
            const auto& b = _model.breeds.at(*breed);
            out.breed = b.name;
            out.breed_key = b.key;
            out.fci = b.fci;
            if (s == 0) out.size = b.size ? std::optional<dog_size>{static_cast<dog_size>(*b.size)} : mixed_size_(c, call);
            return b.colours;
        }
        if (klass == cls::cross)
        {
            auto rc = call.split("cross");
            const auto& draw = _model.cross_draw.at(s);
            if (draw.empty()) throw std::invalid_argument("pet_request: crosses.tsv has no pair to draw a cross from");
            const auto& x = _model.crosses.at(s).at(draw.draw(rc));
            const auto& a = _model.breeds.at(x.a);
            out.breed_key = a.key;
            out.second_breed = x.b ? _model.breeds.at(*x.b).key : std::string{"mixed"};
            if (!x.cross_name.empty()) out.cross_name = x.cross_name;
            out.breed = !x.cross_name.empty() ? x.cross_name
                        : x.b                 ? a.name + " × " + _model.breeds.at(*x.b).name
                                              : a.name + " cross";
        }
        else
        {
            out.breed = "Mixed breed";
            out.breed_key = "mixed";
        }
        out.size = mixed_size_(c, call);
        return _model.mixed_palette.at(0);
    }

    // A cross's or mixed dog's size: small at the country's share, else
    // medium or large as the named breeds that are not small.
    static dog_size mixed_size_(const country_model& c, const core::rng& call)
    {
        auto r = call.split("size");
        if (core::bernoulli(r, c.mixed_small)) return dog_size::small;
        return core::bernoulli(r, c.mixed_medium) ? dog_size::medium : dog_size::large;
    }

    void draw_age_(std::size_t s, pet& out, double lifespan, const pet_request& request, const core::rng& call) const
    {
        namespace d = petgen_detail;
        std::vector<double> survival;
        if (s < 2)
        {
            const std::string base = species_name_(s);
            auto it = out.size ? _model.life.find(base + "/" + std::string{to_string(*out.size)}) : _model.life.end();
            if (it == _model.life.end()) it = _model.life.find(base + "/all");
            survival = it->second;
        }
        else
        {
            // S(x) = 1 - (x / M)^2 with M = 1.5 times the kind's life span: its mean is the
            // life span, and none lives past M.
            const double most = 1.5 * lifespan;
            const auto top = static_cast<std::size_t>(std::ceil(most));
            for (std::size_t x = 0; x < top; ++x)
            {
                const double t = static_cast<double>(x) / most;
                survival.push_back(1.0 - (t * t));
            }
        }
        const std::size_t max_age = survival.size() - 1;
        auto r = call.split("age");
        std::size_t age = 0;
        if (request.age)
        {
            age = *request.age;
            if (age > max_age)
            {
                throw std::invalid_argument("pet_request: age " + std::to_string(age) + " is past the " + out.kind +
                                            " life table (" + std::to_string(max_age) + ")");
            }
        }
        else
        {
            age = d::pick_by(r, survival.size(), [&](std::size_t x) {
                const double next = x + 1 < survival.size() ? survival.at(x + 1) : 0.0;
                return (survival.at(x) + next) / 2.0;
            });
        }
        // Uniform within the year of age, never after the reference date.
        const auto hi = d::years_before(request.reference_date, static_cast<int>(age));
        const auto lo = d::years_before(request.reference_date, static_cast<int>(age) + 1) + std::chrono::days{1};
        const auto span = static_cast<int>((hi - lo).count());
        const auto day = lo + std::chrono::days{core::uniform_int(r, 0, span)};
        out.birth_date = std::chrono::year_month_day{day};
        out.age = static_cast<std::uint8_t>(age);
    }

    [[nodiscard]] std::string draw_name_(const country_model& c, std::size_t s, std::size_t sx,
                                         const std::optional<std::string>& language, const core::rng& call,
                                         std::span<const std::string> used) const
    {
        namespace d = petgen_detail;
        const d::language_names* lang = nullptr;
        if (language)
        {
            const auto it = _model.names.find(*language);
            if (it == _model.names.end()) throw std::invalid_argument("pet_request: no names in language '" + *language + "'");
            lang = &it->second;
        }
        else
        {
            const auto it = _model.names.find(c.name_language);
            lang = &(it != _model.names.end() ? it : _model.names.find("en"))->second;
        }
        // The species' names (or the language's names of any species, where it has
        // rows for them and none for the species); the share of animals they leave,
        // and a species without names, take English names.
        const auto& english = _model.names.find("en")->second;
        const auto group = std::min<std::size_t>(s, 2);
        const d::name_pool* pool = &lang->pools.at(group);
        if (pool->by_sex.at(sx).empty() && lang->any_rows) pool = &lang->pools.at(2);
        const d::name_pool* fallback = &english.pools.at(group);
        if (fallback->by_sex.at(sx).empty()) fallback = &english.pools.at(2);

        const auto stream = call.split("name");
        for (std::uint64_t attempt = 0;; ++attempt)
        {
            auto r = attempt == 0 ? stream : stream.split(attempt);
            const double own = pool->by_sex.at(sx).empty() ? 0.0 : pool->own.at(sx);
            const d::name_pool* from = own < 1.0 && core::uniform01(r) >= own ? fallback : pool;
            const auto& name = from->names.at(from->by_sex.at(sx).draw(r)).name;
            constexpr std::uint64_t attempts = 64;
            if (std::ranges::find(used, name) == used.end() || attempt + 1 >= attempts) return name;
        }
    }

    void draw_chip_(const country_model& c, std::size_t s, bool chippable, const pet_request& request,
                    const core::rng& call, int days_old, pet& out, evidence_level& evidence) const
    {
        namespace d = petgen_detail;
        using std::chrono::days;
        if (!chippable) return;
        auto r = call.split("chip");
        const int birth_year = static_cast<int>(out.birth_date.year());
        const int ref_year = static_cast<int>(request.reference_date.year());
        const auto rule = s < 2 ? c.compulsory.at(s) : std::nullopt;
        // In force at the reference date, and covering the animal: every animal, or
        // those born from the rule's year.
        const bool covered = rule && c.rate_after &&
                             (*rule == 0 || (*rule <= ref_year && (c.rule_all || *rule <= birth_year)));
        const double p = covered ? *c.rate_after : c.rate_before;
        if (!core::bernoulli(r, p) || days_old < d::min_procedure_days) return;

        const auto birth = std::chrono::sys_days{out.birth_date};
        // Covered: as a puppy or kitten (8 to 16 weeks); an animal born before a rule
        // for every animal, by the end of the rule's first year.
        int latest = days_old;
        if (covered && c.rule_all && *rule > birth_year)
        {
            const auto rule_end = std::chrono::sys_days{std::chrono::year{*rule} / 12 / 31};
            latest = std::min(days_old, static_cast<int>((rule_end - birth).count()));
        }
        else if (covered)
        {
            latest = std::min(d::compulsory_chip_days, days_old);
        }
        const auto implanted = birth + days{core::uniform_int(r, d::min_procedure_days, latest)};
        const auto& prefix = c.prefixes.at(d::pick_by(r, c.prefixes.size(), [&](std::size_t i) { return c.prefixes.at(i).share; }));
        const bool shared = !request.safe && prefix.kind == 2;
        const auto number = core::uniform_int<std::uint64_t>(r, shared ? d::shared_low : 0, d::max_national);

        microchip chip;
        chip.prefix = request.safe ? d::test_prefix : prefix.prefix;
        chip.prefix_kind = request.safe ? "test" : std::string{d::prefix_kinds.at(prefix.kind)};
        chip.reserved = request.safe;
        chip.code = std::format("{:03}{:012}", chip.prefix, number);
        chip.implanted = std::chrono::year_month_day{implanted};
        out.chip = std::move(chip);
        d::weaken(evidence, d::evidence_level::curated);
    }

    tables _tables{make_tables_()};
    petgen_detail::model _model;
    core::rng _engine{core::rng::from_entropy()};

    struct auto_probe_tag {};

    explicit ptg(auto_probe_tag /*tag*/)
    {
        if (!load(dataset::lite)) (void)load(dataset::full);
    }

    static std::span<const core::embedded_file> embedded_files_()
    {
#ifdef DASMIG_PET_EMBED
        return embedded::petgen::files;
#else
        return {};
#endif
    }

    std::uint64_t draw_seed_() { return _engine(); }

    void require_data_() const
    {
        if (!has_data()) throw std::runtime_error("No pet data loaded. Call load() first.");
    }
};

} // namespace dasmig

#endif // DASMIG_PETGEN_HPP
