// VST2 hosting (phase_21.md G1, G2, G7): the VST2 fixtures through the sandbox - a note
// gives the expected sine, state round-trips, parameter automation lands on its own
// sample, a crash stays in the child - and the scanner's VST2 pieces: the DLL filter,
// the PE machine pick and FL Studio's folder list.
#include <catch2/catch_test_macros.hpp>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <thread>
#include <vector>

#include "engine/format/adx/Writer.h"
#include "engine/plugin/Bridge/AudioLink.h"
#include "engine/plugin/PeFile.h"
#include "engine/plugin/PluginHost.h"
#include "engine/plugin/Scanner.h"
#include "engine/plugin/StateBlob.h"
#include "tests/cpp/plugin/PluginFixtures.h"
#include "tests/cpp/render/RenderFixtures.h"

#if defined(_WIN32)

namespace {

using namespace adx;
using namespace adx::plugin;
namespace fx = adx::tests::plugins;
namespace fs = std::filesystem;

template<class Predicate> bool waitFor(Predicate predicate, double seconds) {
    const auto until = std::chrono::steady_clock::now() + std::chrono::duration<double>(seconds);
    while (std::chrono::steady_clock::now() < until) {
        if (predicate()) {
            return true;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    return predicate();
}

struct Block {
    std::vector<float> left;
    std::vector<float> right;
    std::vector<float> outLeft;
    std::vector<float> outRight;
    explicit Block(std::size_t frames, float value)
        : left(frames, value), right(frames, value), outLeft(frames, 7.0F), outRight(frames, 7.0F) {
    }
};

bridge::BlockResult send(bridge::RemoteInstance& instance, Block& block,
                         std::span<const bridge::WireParam> params = {},
                         std::uint32_t deadlineMicros = 2'000'000) {
    const std::array<const float*, 2> inputs{block.left.data(), block.right.data()};
    const std::array<float*, 2> outputs{block.outLeft.data(), block.outRight.data()};
    std::vector<bridge::WireParam> echoes(bridge::kMaxOutParams);
    bridge::BlockRequest request;
    request.inputs = inputs;
    request.frames = static_cast<std::uint32_t>(block.left.size());
    request.params = params;
    request.transport.tempo = 120.0;
    request.deadlineMicros = deadlineMicros;
    std::uint32_t count = 0;
    return bridge::runBlock(instance.link(), request, outputs, echoes, count);
}

bridge::WireParam param(std::uint32_t offset, std::uint32_t index, double value) {
    return bridge::WireParam{.offset = offset, .id = index, .value = value, .flags = 0, .reserved = 0};
}

double frequency(const std::vector<float>& stereo, std::size_t from, std::size_t frames) {
    std::size_t crossings = 0;
    std::size_t first = 0;
    std::size_t last = 0;
    for (std::size_t i = from + 1; i < from + frames; ++i) {
        if (stereo[(i - 1) * 2] < 0.0F && stereo[i * 2] >= 0.0F) {
            first = crossings == 0 ? i : first;
            last = i;
            ++crossings;
        }
    }
    return crossings < 2
               ? 0.0
               : static_cast<double>(crossings - 1) * 48000.0 / static_cast<double>(last - first);
}

} // namespace

TEST_CASE("vst2_fixture_scans", "[plugin][vst2][scanner]") {
    ScanOptions options;
    options.executable = fx::hostExe();
    const ScanResult synth =
        scanFile({.format = PluginFormat::Vst2, .path = fx::vst2SynthPath()}, options);
    REQUIRE(synth.ok);
    REQUIRE(synth.plugins.size() == 1);
    const PluginDescriptor& d = synth.plugins.front();
    CHECK(d.id.uid == "41445853");
    CHECK(d.id.name == "adX Test Synth");
    CHECK(d.vendor == "adX");
    CHECK(d.instrument);
    CHECK(d.audioInputs == 0);
    CHECK(d.audioOutputs == 2);
    REQUIRE(d.params.size() == 4);
    CHECK(d.params[0].key == "gain");
    CHECK(d.params[0].defaultValue == 0.5);
    const ScanResult effect =
        scanFile({.format = PluginFormat::Vst2, .path = fx::vst2EffectPath()}, options);
    REQUIRE(effect.ok);
    CHECK_FALSE(effect.plugins.front().instrument);
}

TEST_CASE("vst2_fixture_instrument", "[plugin][vst2][instrument]") {
    fx::useTestHost();
    const project::Project project = fx::synthProject(PluginFormat::Vst2);
    const std::vector<float> first = fx::renderPlugin(project, std::uint64_t{48000} * 2);
    const std::vector<float> second = fx::renderPlugin(project, std::uint64_t{48000} * 2, 64);
    REQUIRE(fx::peakOf(first) > 0.05F);
    // The first note is A4.
    CHECK(std::abs(frequency(first, 600, 4800) - 440.0) < 2.0);
    // Notes reach the plugin at their offsets, not at block starts.
    CHECK(first == second);
    // The second note starts after the first has died away.
    float before = 0.0F;
    for (std::size_t f = 12000 - 2400; f < 12000 - 100; ++f) {
        before = std::max(before, std::abs(first[f * 2]));
    }
    CHECK(before < 0.001F);
}

TEST_CASE("vst2_state_roundtrip", "[plugin][vst2][state]") {
    fx::useTestHost();
    // In a project, written as text and read back: renders identically.
    project::Project project = tests::toneProject({{.start = 0, .length = 1920, .pitch = 64}});
    static_cast<void>(fx::addFixtureEffect(
        project, fx::EffectSetup{.format = PluginFormat::Vst2,
                                 .state = fx::fixtureState(0.375, 32, 0.625, PluginFormat::Vst2),
                                 .params = {},
                                 .mix = 1.0F}));
    static_cast<void>(PluginHost::instance().takeNotices());
    const std::vector<float> first = fx::renderPlugin(project, 24000);
    const auto notices = PluginHost::instance().takeNotices();
    CHECK(std::ranges::count(notices, bridge::Notice::Kind::StateRejected,
                             &bridge::Notice::kind) == 0);
    const auto reloaded = tests::loadText(format::write(project));
    CHECK(fx::peakOf(first) > 0.01F);
    const std::vector<float> second = fx::renderPlugin(reloaded->project, 24000);
    // CI's Debug job once rendered silence here and it never reproduced locally: name
    // whatever the host reported, so a recurrence says why.
    for (const auto& notice : PluginHost::instance().takeNotices()) {
        UNSCOPED_INFO("notice " << static_cast<int>(notice.kind) << ": " << notice.message);
    }
    CHECK(fx::peakOf(second) > 0.01F);
    CHECK(second == first);

    // A live instance's state into a fresh one: the same values, bit for bit.
    std::string error;
    PluginHost& host = PluginHost::instance();
    auto live = host.create(fx::effectId(PluginFormat::Vst2), nullptr, 48000, 256, false, error);
    REQUIRE(live);
    Block block(256, 0.0F);
    const std::array<bridge::WireParam, 2> set{param(0, 0, 0.75), param(0, 3, 0.5)};
    REQUIRE(send(*live, block, set) == bridge::BlockResult::Done);
    StateBlob state;
    REQUIRE(live->saveState(state));
    auto copy = host.create(fx::effectId(PluginFormat::Vst2), &state, 48000, 256, false, error);
    REQUIRE(copy);
    std::vector<std::pair<std::uint32_t, double>> a;
    std::vector<std::pair<std::uint32_t, double>> b;
    REQUIRE(live->paramValues(a));
    REQUIRE(copy->paramValues(b));
    CHECK(a == b);
    StateBlob again;
    REQUIRE(copy->saveState(again));
    CHECK(again == state);
}

TEST_CASE("vst2_automation_is_sample_accurate", "[plugin][vst2][automation]") {
    fx::useTestHost();
    std::string error;
    auto effect = PluginHost::instance().create(fx::effectId(PluginFormat::Vst2), nullptr, 48000,
                                                256, false, error);
    REQUIRE(effect);
    Block block(256, 0.5F);
    // Gain 1.0 from the block's start, 0.5 from sample 100, 1.5 from sample 201.
    const std::array<bridge::WireParam, 3> ramp{param(0, 0, 0.5), param(100, 0, 0.25),
                                                param(201, 0, 0.75)};
    REQUIRE(send(*effect, block, ramp) == bridge::BlockResult::Done);
    CHECK(block.outLeft[0] == 0.5F);
    CHECK(block.outLeft[99] == 0.5F);
    CHECK(block.outLeft[100] == 0.25F);
    CHECK(block.outLeft[200] == 0.25F);
    CHECK(block.outLeft[201] == 0.75F);
    CHECK(block.outRight[255] == 0.75F);
}

TEST_CASE("vst2_crash_is_isolated", "[plugin][vst2][watchdog]") {
    fx::useTestHost();
    PluginHost& plugins = PluginHost::instance();
    std::string error;
    auto crashing =
        plugins.create(fx::effectId(PluginFormat::Vst2), nullptr, 48000, 256, true, error);
    auto other = plugins.create(fx::effectId(PluginFormat::Clap), nullptr, 48000, 256, true, error);
    REQUIRE(crashing);
    REQUIRE(other);
    Block block(256, 0.25F);
    // Mode 1 (crash on process): 1/8 normalised.
    const std::array<bridge::WireParam, 1> crash{param(0, 1, 1.0 / 8.0)};
    static_cast<void>(send(*crashing, block, crash));
    REQUIRE(waitFor(
        [&] { return crashing->health().state.load() == bridge::LinkState::Crashed; }, 3.0));
    // This process and the other plugin carry on.
    CHECK(send(*other, block) == bridge::BlockResult::Done);
    CHECK(block.outLeft.front() == 0.25F);
    // And it comes back.
    CHECK(plugins.restart(crashing->id(), error) >= 1);
    REQUIRE(crashing->health().state.load() == bridge::LinkState::Running);
    Block after(256, 0.25F);
    const std::array<bridge::WireParam, 1> normal{param(0, 1, 0.0)};
    CHECK(send(*crashing, after, normal) == bridge::BlockResult::Done);
    static_cast<void>(plugins.takeNotices());
}

TEST_CASE("vst2_fixture_x86", "[plugin][vst2][x86]") {
    // The 32-bit child and fixture come from tools/build_host_x86.py, which puts the
    // child beside adx_plugin_host.exe; without them there is nothing to run.
    const fs::path child = fs::path(fx::hostExe()).replace_filename("adx_plugin_host_x86.exe");
    const fs::path synth86 = fs::path(ADX_HOST_X86_DIR) / "adx_test_plugin_vst2_synth_x86.dll";
    if (!fs::exists(child) || !fs::exists(synth86)) {
        SKIP("no 32-bit child: run tools/build_host_x86.py");
    }
    REQUIRE(pluginMachine(synth86.string()) == PeMachine::X86);
    const fs::path dir = fx::freshDirectory("vst2-x86");
    const fs::path copy = dir / "adx_test_plugin_vst2_synth_x86.dll";
    fs::copy_file(synth86, copy);

    ScanOptions options;
    options.executable = fx::hostExe();
    const ScanResult scanned = scanFile({.format = PluginFormat::Vst2, .path = copy.string()}, options);
    REQUIRE(scanned.ok);
    CHECK(scanned.plugins.front().id.uid == "41445853");

    fx::useTestHost();
    project::Project project = fx::synthProject(PluginFormat::Vst2);
    project.channels.front().instrument.plugin.path = copy.string();
    const std::vector<float> x86 = fx::renderPlugin(project, 48000);
    const std::vector<float> x64 = fx::renderPlugin(fx::synthProject(PluginFormat::Vst2), 48000);
    REQUIRE(fx::peakOf(x86) > 0.05F);
    CHECK(std::abs(frequency(x86, 600, 4800) - 440.0) < 2.0);
    // The same synth in either child: the same sound, to the last bits two CRTs' sin()
    // may round differently.
    REQUIRE(x86.size() == x64.size());
    float worst = 0.0F;
    for (std::size_t i = 0; i < x86.size(); ++i) {
        worst = std::max(worst, std::abs(x86[i] - x64[i]));
    }
    CHECK(worst < 1e-5F);
}

TEST_CASE("vst2_scan_filters_dlls_and_picks_the_machine", "[plugin][vst2][scanner]") {
    const fs::path dir = fx::freshDirectory("scanner-vst2");
    fs::create_directories(dir / "sub");
    fs::copy_file(fx::vst2SynthPath(), dir / "sub" / "Synth.dll");
    // A DLL that is not a VST2 plugin (the CLAP fixture, renamed): not a candidate.
    fs::copy_file(fx::clapPath(), dir / "NotVst2.dll");
    const std::vector<Candidate> found = findPlugins({dir.string()});
    REQUIRE(found.size() == 1);
    CHECK(found.front().format == PluginFormat::Vst2);

    const PeInfo pe = readPe(fx::vst2SynthPath());
    CHECK(pe.valid);
    CHECK(pe.vst2Entry);
    CHECK(pe.machine == PeMachine::X64);
    CHECK_FALSE(readPe(fx::clapPath()).vst2Entry);
    CHECK_FALSE(readPe(fx::freshDirectory("nothing")).valid);
    // A 64-bit plugin goes to the 64-bit child; a 32-bit one to its _x86 twin.
    CHECK(childFor(fx::vst2SynthPath(), "C:/adX/adx_plugin_host.exe") ==
          "C:/adX/adx_plugin_host.exe");
    const fs::path fake86 = dir / "x86.dll";
    {
        // The smallest PE header that says i386.
        std::vector<char> bytes(512, 0);
        bytes[0] = 'M';
        bytes[1] = 'Z';
        bytes[0x3C] = static_cast<char>(0x80);
        std::memcpy(&bytes[0x80], "PE\0\0", 4);
        bytes[0x84] = static_cast<char>(0x4C);
        bytes[0x85] = static_cast<char>(0x01);
        std::ofstream file(fake86, std::ios::binary);
        file.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    }
    CHECK(pluginMachine(fake86.string()) == PeMachine::X86);
    CHECK(fs::path(childFor(fake86.string(), "C:/adX/adx_plugin_host.exe")).filename() ==
          "adx_plugin_host_x86.exe");
}

TEST_CASE("vst2_search_paths_cover_fl_studio_folders", "[plugin][vst2][scanner]") {
    const std::vector<std::string> paths = defaultSearchPaths();
    const auto has = [&paths](const std::string& tail) {
        return std::ranges::any_of(paths, [&tail](const std::string& p) {
            const std::string norm = fs::path(p).generic_string();
            return norm.size() >= tail.size() &&
                   norm.compare(norm.size() - tail.size(), tail.size(), tail) == 0;
        });
    };
    CHECK(has("Program Files/VstPlugins"));
    CHECK(has("Program Files/Steinberg/VstPlugins"));
    CHECK(has("Program Files/Common Files/VST2"));
    CHECK(has("Program Files (x86)/VstPlugins"));
    CHECK(has("Program Files (x86)/Steinberg/VstPlugins"));
    CHECK(has("adX/Plugins/VST2"));
    CHECK(has("adX/Plugins/VST3"));
    CHECK(has("adX/Plugins/CLAP"));
}

#endif
