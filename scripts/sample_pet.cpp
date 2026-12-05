// Draws pets and households per country and writes their margins, for
// scripts/validate_pet.py (design section 11).
//
// Usage: sample_pet <tier dir> <count> <out dir>
// Writes, in <out dir>:
//   pets.tsv    per country: species shares; for dogs the classes, the small
//               share, the mean age, the share over 10 and the female share;
//               the cats' female and pedigree shares; the chipped share
//   homes.tsv   per country: households with a dog, a cat, another pet; the
//               mean dogs and cats per owning household
//   breeds.tsv  per country and species: each breed's share of the drawn
//               dogs or cats (named breeds and the classes)
//   colours.tsv CH's dogs of each breed (forced) and mixed dogs: per breed and
//               colour, the drawn count
//   counts.tsv  BR and US: dogs and cats per owning household, over ten times
//               the count of households (the 4-or-more tail is long)
//   joint.tsv   BR and US: the drawn rate for each value of each household
//               dimension, given only that dimension
#include "dasmig/petgen.hpp"

#include <array>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <string>
#include <vector>

namespace
{

using dasmig::pet_species;

void sample_pets(const dasmig::ptg& g, std::uint64_t count, std::ofstream& pets, std::ofstream& breeds,
                 std::ofstream& colours)
{
    pets << "country\tdog\tcat\tbird\tsmall_mammal\tfish\treptile\tnamed\tcross\tmixed\tsmall_dogs\tdog_age\t"
            "dog_over_10\tdog_female\tcat_female\tpedigree_cats\tdog_chipped\n";
    breeds << "country\tspecies\tbreed_key\tshare\n";
    colours << "breed_key\tcolour\tcount\n";
    for (const auto& c : g.countries())
    {
        std::array<double, 6> species{};
        dasmig::pet_request any;
        any.country = c;
        for (std::uint64_t s = 0; s < count; ++s) species.at(static_cast<std::size_t>(g.get_pet(any, s).species)) += 1;

        std::map<std::string, double> dog_breeds;
        std::map<std::string, double> cat_breeds;
        double named = 0, cross = 0, mixed = 0, small = 0, age = 0, over = 0, dog_f = 0, chipped = 0;
        dasmig::pet_request dogs = any;
        dogs.species = pet_species::dog;
        for (std::uint64_t s = 0; s < count; ++s)
        {
            const auto p = g.get_pet(dogs, s);
            const std::string key = p.second_breed ? "cross" : p.breed_key;
            dog_breeds[key] += 1;
            if (p.second_breed) cross += 1;
            else if (p.breed_key == "mixed") mixed += 1;
            else named += 1;
            small += *p.size <= dasmig::dog_size::small ? 1 : 0;
            age += p.age;
            over += p.age > 10 ? 1 : 0;
            dog_f += p.sex == dasmig::sex::female ? 1 : 0;
            chipped += p.chip ? 1 : 0;
        }
        double cat_f = 0, pedigree = 0;
        dasmig::pet_request cats = any;
        cats.species = pet_species::cat;
        for (std::uint64_t s = 0; s < count; ++s)
        {
            const auto p = g.get_pet(cats, s);
            cat_breeds[p.breed_key] += 1;
            cat_f += p.sex == dasmig::sex::female ? 1 : 0;
            pedigree += p.breed_key.starts_with("domestic_") ? 0 : 1;
        }
        const double n = static_cast<double>(count);
        pets << c;
        for (const auto x : species) pets << '\t' << x / n;
        pets << '\t' << named / n << '\t' << cross / n << '\t' << mixed / n << '\t' << small / n << '\t' << age / n << '\t'
             << over / n << '\t' << dog_f / n << '\t' << cat_f / n << '\t' << pedigree / n << '\t' << chipped / n << '\n';
        for (const auto& [k, v] : dog_breeds) breeds << c << "\tdog\t" << k << '\t' << v / n << '\n';
        for (const auto& [k, v] : cat_breeds) breeds << c << "\tcat\t" << k << '\t' << v / n << '\n';
    }

    // Colours: each dog breed, and mixed dogs, forced in CH.
    dasmig::pet_request r;
    r.country = "CH";
    std::vector<std::string> keys{"mixed"};
    for (const auto& b : g.breeds(pet_species::dog)) keys.push_back(b.key);
    for (const auto& key : keys)
    {
        r.breed = key;
        std::map<std::string, double> col;
        for (std::uint64_t s = 0; s < count / 4; ++s) col[g.get_pet(r, s).colour] += 1;
        for (const auto& [k, v] : col) colours << key << '\t' << k << '\t' << v << '\n';
    }
}

struct home_counts
{
    double dog = 0, cat = 0, other = 0, dogs = 0, cats = 0;
};

home_counts count_homes(const dasmig::ptg& g, const dasmig::household_pets_request& r, std::uint64_t count)
{
    home_counts h;
    for (std::uint64_t s = 0; s < count; ++s)
    {
        const auto home = g.get_household_pets(r, s);
        double d = 0, c = 0, o = 0;
        for (const auto& p : home.pets)
        {
            if (p.species == pet_species::dog) d += 1;
            else if (p.species == pet_species::cat) c += 1;
            else o += 1;
        }
        h.dog += d > 0 ? 1 : 0;
        h.cat += c > 0 ? 1 : 0;
        h.other += o > 0 ? 1 : 0;
        h.dogs += d;
        h.cats += c;
    }
    return h;
}

void sample_homes(const dasmig::ptg& g, std::uint64_t count, std::ofstream& homes, std::ofstream& counts,
                  std::ofstream& joint)
{
    homes << "country\tdog_households\tcat_households\tother_households\tdogs_per_owner\tcats_per_owner\n";
    for (const auto& c : g.countries())
    {
        dasmig::household_pets_request r;
        r.country = c;
        const auto h = count_homes(g, r, count);
        const double n = static_cast<double>(count);
        homes << c << '\t' << h.dog / n << '\t' << h.cat / n << '\t' << h.other / n << '\t' << h.dogs / std::max(h.dog, 1.0)
              << '\t' << h.cats / std::max(h.cat, 1.0) << '\n';
    }

    counts << "country\tdogs_per_owner\tcats_per_owner\n";
    for (const char* c : {"BR", "US"})
    {
        dasmig::household_pets_request r;
        r.country = c;
        const auto h = count_homes(g, r, count * 10);
        counts << c << '\t' << h.dogs / std::max(h.dog, 1.0) << '\t' << h.cats / std::max(h.cat, 1.0) << '\n';
    }

    joint << "country\tdimension\tvalue\tdog\tcat\tother\n";
    for (const char* c : {"BR", "US"})
    {
        const auto row = [&](const char* dim, const std::string& value, const dasmig::household_pets_request& r) {
            const auto h = count_homes(g, r, count);
            const double n = static_cast<double>(count);
            joint << c << '\t' << dim << '\t' << value << '\t' << h.dog / n << '\t' << h.cat / n << '\t' << h.other / n << '\n';
        };
        for (const auto type : dasmig::pet_dwelling_types)
        {
            dasmig::household_pets_request r;
            r.country = c;
            r.dwelling_type = std::string{type};
            row("dwelling", std::string{type}, r);
        }
        for (const unsigned size : {1U, 2U, 3U, 4U, 5U, 6U})
        {
            dasmig::household_pets_request r;
            r.country = c;
            r.household_size = static_cast<std::uint8_t>(size);
            row("size", size == 6 ? "6+" : std::to_string(size), r);
        }
        for (const unsigned children : {0U, 1U, 2U})
        {
            dasmig::household_pets_request r;
            r.country = c;
            r.children = static_cast<std::uint8_t>(children);
            row("children", children == 2 ? "2+" : std::to_string(children), r);
        }
        for (const auto& [age, band] : std::array<std::pair<unsigned, const char*>, 5>{
                 {{22, "16-29"}, {37, "30-44"}, {52, "45-59"}, {67, "60-74"}, {80, "75+"}}})
        {
            dasmig::household_pets_request r;
            r.country = c;
            r.anchor_age = static_cast<std::uint8_t>(age);
            row("age", band, r);
        }
    }
}

} // namespace

// Names: per language other than English, species and sex, the drawn count of each name, over
// ten times the count of pets (forced language, species and sex).
void sample_names(const dasmig::ptg& g, std::uint64_t count, std::ofstream& names)
{
    names << "language\tspecies\tsex\tname\tcount\n";
    for (const char* lang : {"de", "es", "fr", "hi", "pt", "ru"})
    {
        for (const auto sp : {pet_species::dog, pet_species::cat})
        {
            for (const auto sx : {dasmig::sex::female, dasmig::sex::male})
            {
                dasmig::pet_request r;
                r.language = lang;
                r.species = sp;
                r.sex = sx;
                std::map<std::string, double> drawn;
                for (std::uint64_t s = 0; s < count * 10; ++s) drawn[g.get_pet(r, s).name] += 1;
                for (const auto& [name, n] : drawn)
                {
                    names << lang << '\t' << dasmig::to_string(sp) << '\t'
                          << (sx == dasmig::sex::female ? "female" : "male") << '\t' << name << '\t' << n << '\n';
                }
            }
        }
    }
}

int main(int argc, char** argv)
{
    if (argc != 4)
    {
        std::cerr << "usage: sample_pet <tier dir> <count> <out dir>\n";
        return 2;
    }
    dasmig::ptg g;
    g.load(std::filesystem::path{argv[1]});
    if (!g.has_data())
    {
        std::cerr << "no data in " << argv[1] << '\n';
        return 1;
    }
    const auto count = std::strtoull(argv[2], nullptr, 10);
    const std::filesystem::path out{argv[3]};
    std::filesystem::create_directories(out);
    std::ofstream pets{out / "pets.tsv"}, breeds{out / "breeds.tsv"}, colours{out / "colours.tsv"};
    sample_pets(g, count, pets, breeds, colours);
    std::ofstream homes{out / "homes.tsv"}, counts{out / "counts.tsv"}, joint{out / "joint.tsv"};
    sample_homes(g, count, homes, counts, joint);
    std::ofstream names{out / "names.tsv"};
    sample_names(g, count, names);
    return 0;
}
