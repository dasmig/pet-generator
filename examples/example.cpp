#include "../dasmig/petgen.hpp"
#include <cstdint>
#include <iostream>

int main()
{
    // The singleton loads the lite tier (compiled in, or from resources/).
    auto& gen = dasmig::ptg::instance();
    if (!gen.has_data())
    {
        std::cerr << "Could not load the pet data.\n";
        return 1;
    }
    std::cout << "Loaded " << gen.countries().size() << " countries.\n\n";

    std::cout << "Random pets, weighted by where pets are:\n";
    for (int i = 0; i < 5; ++i)
    {
        std::cout << "  " << gen.get_pet(dasmig::pet_request{}) << '\n';
    }

    std::cout << "\nA dog in Zurich (a city of 420,000), seed 42, twice:\n";
    dasmig::pet_request dog;
    dog.country = "CH";
    dog.species = dasmig::pet_species::dog;
    dog.place_population = 420'000;
    const auto a = gen.get_pet(dog, std::uint64_t{42});
    const auto b = gen.get_pet(dog, std::uint64_t{42});
    std::cout << "  " << a << '\n' << "  " << b.to_json() << '\n';

    std::cout << "\nBrazilian households of four in a house, with two children:\n";
    dasmig::household_pets_request home;
    home.country = "BR";
    home.dwelling_type = "detached";
    home.household_size = 4;
    home.children = 2;
    home.anchor_age = 38;
    for (std::uint64_t s = 0; s < 5; ++s)
    {
        std::cout << "  " << gen.get_household_pets(home, s) << '\n';
    }

    std::cout << "\nSafe mode: the chip carries the test code 999:\n";
    dasmig::pet_request safe;
    safe.country = "GB";
    safe.species = dasmig::pet_species::dog;
    safe.safe = true;
    for (std::uint64_t s = 0; s < 40; ++s)
    {
        const auto p = gen.get_pet(safe, s);
        if (!p.chip) continue;
        std::cout << "  " << p << '\n';
        break;
    }

    std::cout << "\nEvidence for Japan: " << gen.evidence("JP").to_string() << '\n';
    return 0;
}
