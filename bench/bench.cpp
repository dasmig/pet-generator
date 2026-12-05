// Benchmarks for pet-generator; see bench.hpp for the options.

#include "../dasmig/petgen.hpp"
#include "bench.hpp"

int main(int argc, char** argv)
{
    dasmig::bench::runner run{"pet-generator", argc, argv};

    run.load("load", [&] {
        dasmig::ptg gen;
        return gen.load(run.tier());
    });

    dasmig::ptg gen;
    if (!gen.load(run.tier())) return run.missing_tier();

    run.calls("get_pet", [&](std::uint64_t seed) { return gen.get_pet({}, seed); });
    run.calls("get_pet to_json", [&](std::uint64_t seed) { return gen.get_pet({}, seed).to_json(); });
    run.calls("get_household_pets", [&](std::uint64_t seed) { return gen.get_household_pets({}, seed); });
    dasmig::household_pets_request home;
    home.country = "BR";
    home.dwelling_type = "flat_large";
    home.household_size = 3;
    home.children = 1;
    home.anchor_age = 40;
    run.calls("get_household_pets with a household", [&](std::uint64_t seed) { return gen.get_household_pets(home, seed); });

    run.batches("get_pet_batch", [&](std::size_t count, std::size_t threads, std::uint64_t seed) {
        return gen.get_pet_batch({}, {.count = count, .threads = threads}, seed);
    });

    return run.finish();
}
