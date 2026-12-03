// fmx, free FM (phase_20.5.md 4.5, 5). The shared instrument contract (lifecycle, no
// allocation, silence when idle, the golden hash) comes from the catalog-wide tests;
// these are what fmx is for: it matches fm where fm can go, its non-sine waves do not
// alias, any loop is stable, and the output does not depend on the block size.
#include <catch2/catch_test_macros.hpp>
#include <catch2/matchers/catch_matchers_floating_point.hpp>

#include <chrono>
#include <cmath>
#include <numbers>
#include <string>
#include <vector>

#include "engine/instruments/fm/FmInstrument.h"
#include "engine/instruments/fmx/FmxParams.h"
#include "engine/project/TypeCatalog.h"
#include "tests/cpp/dsp/DspTestUtil.h"
#include "tests/cpp/instruments/InstrumentHarness.h"

using adx::tests::instrumentParamIndex;
using adx::tests::instrumentParams;
using adx::tests::InstrumentRun;
using adx::tests::noteOn;
using adx::tests::preparedInstrument;
using adx::tests::runInstrument;
using Catch::Matchers::WithinRel;

namespace {

void set(std::vector<float>& params, std::string_view type, std::string_view name, float value) {
    const std::uint32_t index = instrumentParamIndex(type, name);
    REQUIRE(index != adx::project::kNoParam);
    params[index] = value;
}

std::string op(int n, const char* field) {
    return "op" + std::to_string(n) + "." + field;
}

/// Every operator flat (no attack, full sustain, no velocity), only op 1 heard.
std::vector<float> fmxFlat() {
    std::vector<float> params = instrumentParams("fmx");
    set(params, "fmx", "level", 0.0F);
    for (int n = 1; n <= 8; ++n) {
        set(params, "fmx", op(n, "attack"), 0.0F);
        set(params, "fmx", op(n, "sustain"), 1.0F);
        set(params, "fmx", op(n, "velocity"), 0.0F);
        set(params, "fmx", op(n, "level"), n == 1 ? 1.0F : 0.0F);
        set(params, "fmx", op(n, "out"), n == 1 ? 1.0F : 0.0F);
    }
    return params;
}

std::vector<float> fmFlat() {
    std::vector<float> params = instrumentParams("fm");
    set(params, "fm", "level", 0.0F);
    for (int n = 1; n <= 6; ++n) {
        set(params, "fm", op(n, "attack"), 0.0F);
        set(params, "fm", op(n, "sustain"), 1.0F);
        set(params, "fm", op(n, "level"), 0.0F);
        set(params, "fm", op(n, "velocity"), 0.0F);
    }
    return params;
}

std::vector<float> window(const InstrumentRun& run, std::size_t from, std::size_t length) {
    return {run.left.begin() + static_cast<std::ptrdiff_t>(from),
            run.left.begin() + static_cast<std::ptrdiff_t>(from + length)};
}

double correlation(const std::vector<float>& a, const std::vector<float>& b) {
    double ab = 0.0;
    double aa = 0.0;
    double bb = 0.0;
    for (std::size_t i = 0; i < a.size() && i < b.size(); ++i) {
        ab += static_cast<double>(a[i]) * b[i];
        aa += static_cast<double>(a[i]) * a[i];
        bb += static_cast<double>(b[i]) * b[i];
    }
    return ab / std::sqrt((aa * bb) + 1e-30);
}

} // namespace

TEST_CASE("fmx_in_the_catalog", "[instruments][fmx]") {
    using adx::instruments::kFmxParamCount;
    CHECK(kFmxParamCount == 2 + (8 * 21) + 64);
    CHECK(instrumentParamIndex("fmx", "mod.8.1") != adx::project::kNoParam);
    CHECK(instrumentParamIndex("fmx", "op8.h8") != adx::project::kNoParam);
}

TEST_CASE("fmx_sine_into_sine_matches_fm", "[instruments][fmx]") {
    // fm algorithm 1 with only op 2 -> op 1 sounding, and the same graph on fmx: the
    // same phase modulation, so the same signal up to fm's 1/sqrt(2) carrier scaling.
    std::vector<float> fm = fmFlat();
    set(fm, "fm", "op1.level", 1.0F);
    set(fm, "fm", "op2.level", 0.3F);
    set(fm, "fm", "op2.ratio", 2.0F);
    std::vector<float> fmx = fmxFlat();
    set(fmx, "fmx", "op2.level", 0.3F);
    set(fmx, "fmx", "op2.ratio", 2.0F);
    set(fmx, "fmx", "mod.2.1", 1.0F);
    const InstrumentRun a =
        runInstrument(*preparedInstrument("fm"), {noteOn(0, 1, 57, 127)}, 24000, fm);
    const InstrumentRun b =
        runInstrument(*preparedInstrument("fmx"), {noteOn(0, 1, 57, 127)}, 24000, fmx);
    CHECK(correlation(window(a, 4800, 16384), window(b, 4800, 16384)) > 0.95);
}

TEST_CASE("fmx_single_sine", "[instruments][fmx]") {
    const InstrumentRun run =
        runInstrument(*preparedInstrument("fmx"), {noteOn(0, 1, 69, 127)}, 48000, fmxFlat());
    const std::vector<float> steady = window(run, 4800, 32768);
    CHECK_THAT(adx::tests::toneAmplitude(steady, 440.0, 48000.0), WithinRel(1.0, 0.01));
    CHECK(adx::tests::toneAmplitude(steady, 880.0, 48000.0) < 1e-4);
    CHECK(run.violations == 0);
}

TEST_CASE("fmx_saw_does_not_alias", "[instruments][fmx]") {
    // A band-limited saw near 5 kHz: every component that is not a harmonic is at least
    // 60 dB under the fundamental.
    std::vector<float> params = fmxFlat();
    set(params, "fmx", "op1.wave", 1.0F);
    const InstrumentRun run =
        runInstrument(*preparedInstrument("fmx"), {noteOn(0, 1, 111, 127)}, 24000, params);
    const std::vector<float> steady = window(run, 4800, 8192);
    const double f0 = 440.0 * std::pow(2.0, (111 - 69) / 12.0);
    const double fundamental = adx::tests::toneAmplitude(steady, f0, 48000.0);
    REQUIRE(fundamental > 0.1);
    double worst = 0.0;
    for (double hz = 200.0; hz < 23800.0; hz += 37.0) {
        bool harmonic = false;
        for (int k = 1; k * f0 < 24000.0; ++k) {
            harmonic = harmonic || std::abs(hz - (k * f0)) < 150.0;
        }
        if (!harmonic) {
            worst = std::max(worst, adx::tests::toneAmplitude(steady, hz, 48000.0));
        }
    }
    CHECK(20.0 * std::log10(worst / fundamental) < -60.0);
}

TEST_CASE("fmx_waves_sound", "[instruments][fmx]") {
    for (int wave = 0; wave <= 6; ++wave) {
        INFO("wave " << wave);
        std::vector<float> params = fmxFlat();
        set(params, "fmx", "op1.wave", static_cast<float>(wave));
        set(params, "fmx", "op1.h2", 0.5F);
        const InstrumentRun run =
            runInstrument(*preparedInstrument("fmx"), {noteOn(0, 1, 60, 127)}, 9600, params);
        double energy = 0.0;
        for (const float s : run.left) {
            REQUIRE(std::isfinite(s));
            energy += static_cast<double>(s) * s;
        }
        CHECK(energy > 1.0);
        CHECK(run.violations == 0);
    }
}

TEST_CASE("fmx_loops_are_stable", "[instruments][fmx]") {
    // Every operator modulating every other, and itself, at full depth and level.
    std::vector<float> params = fmxFlat();
    for (int s = 1; s <= 8; ++s) {
        set(params, "fmx", op(s, "level"), 1.0F);
        set(params, "fmx", op(s, "wave"), static_cast<float>((s - 1) % 5));
        for (int d = 1; d <= 8; ++d) {
            set(params, "fmx", "mod." + std::to_string(s) + "." + std::to_string(d), 1.0F);
        }
    }
    const InstrumentRun run =
        runInstrument(*preparedInstrument("fmx"), {noteOn(0, 1, 60, 127)}, 48000, params);
    for (const float s : run.left) {
        REQUIRE(std::isfinite(s));
        REQUIRE(std::abs(s) <= 4.0F);
    }
    CHECK(run.violations == 0);
}

TEST_CASE("fmx_block_size_does_not_matter", "[instruments][fmx]") {
    std::vector<float> params = fmxFlat();
    set(params, "fmx", "op2.level", 0.5F);
    set(params, "fmx", "op2.wave", 1.0F);
    set(params, "fmx", "mod.2.1", 0.7F);
    set(params, "fmx", "mod.1.1", 0.3F);
    set(params, "fmx", "op3.wave", 5.0F);
    set(params, "fmx", "op3.out", 0.1F);
    const InstrumentRun small =
        runInstrument(*preparedInstrument("fmx"), {noteOn(0, 1, 60, 100)}, 9600, params, 64);
    const InstrumentRun large =
        runInstrument(*preparedInstrument("fmx"), {noteOn(0, 1, 60, 100)}, 9600, params, 480);
    REQUIRE(small.left.size() == large.left.size());
    for (std::size_t i = 0; i < small.left.size(); ++i) {
        REQUIRE(small.left[i] == large.left[i]);
    }
}

// The cost gate (phase_20.5.md 4.5): 32 voices of eight operators - each one heard and
// each modulating the next, three waveforms - render faster than real time on one core
// at 48 kHz in 64-frame blocks. Hidden: run it on purpose, in Release.
//
//   adx_tests "fmx_cost_gate"
TEST_CASE("fmx_cost_gate", "[.perf][fmx]") {
    constexpr std::uint32_t kVoices = 32;
    constexpr std::uint32_t kFrames = 48000 * 5;
    std::vector<float> params = fmxFlat();
    for (int n = 1; n <= 8; ++n) {
        set(params, "fmx", op(n, "level"), 0.6F);
        set(params, "fmx", op(n, "out"), 0.2F);
        set(params, "fmx", op(n, "wave"), static_cast<float>((n - 1) % 4));
        if (n < 8) {
            set(params, "fmx", "mod." + std::to_string(n + 1) + "." + std::to_string(n), 0.5F);
        }
    }
    std::vector<adx::graph::BlockEvent> events;
    events.reserve(kVoices);
    for (std::uint32_t v = 0; v < kVoices; ++v) {
        events.push_back(noteOn(0, v + 1, static_cast<std::uint8_t>(36 + v)));
    }
    const auto node = preparedInstrument("fmx", kVoices);
    const auto start = std::chrono::steady_clock::now();
    const InstrumentRun run = runInstrument(*node, events, kFrames, params, 64);
    const double seconds =
        std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    const double audio = static_cast<double>(kFrames) / 48000.0;
    WARN("fmx 32 voices x 8 operators: " << (100.0 * seconds / audio) << " % of a core ("
                                         << run.sounding.back() << " sounding)");
    CHECK(run.sounding.back() == kVoices);
    CHECK(seconds < audio);
}

// The FM-1 instrument's "Play on" (phase_20.5.md 4.2): out.local 0 silences adX's own
// dx7 engine; out.port pointing at a slot with no output open forwards nothing and
// costs nothing.
TEST_CASE("dx7_play_on_device_only_is_silent", "[instruments][dx7][fmx]") {
    std::vector<float> params = instrumentParams("dx7");
    const InstrumentRun heard =
        runInstrument(*preparedInstrument("dx7"), {noteOn(0, 1, 60, 100)}, 9600, params);
    double energy = 0.0;
    for (const float s : heard.left) {
        energy += static_cast<double>(s) * s;
    }
    REQUIRE(energy > 0.0);
    set(params, "dx7", "out.local", 0.0F);
    set(params, "dx7", "out.port", 3.0F);
    const InstrumentRun silent =
        runInstrument(*preparedInstrument("dx7"), {noteOn(0, 1, 60, 100)}, 9600, params);
    for (const float s : silent.left) {
        REQUIRE(s == 0.0F);
    }
    CHECK(silent.violations == 0);
}
