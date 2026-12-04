// Golden hashes for the shipped racks (phase_13.md §5, pack_core_golden): each rack with
// layers inserted into an empty project and played a fixed phrase, rendered offline.
//
// The library store is pointed at an empty folder for the run, so a rack whose layers
// sample a library renders the same here as on a machine without it - its fallback -
// and the hash means the same thing on every machine. Effect-only racks (chains) have
// nothing to play and are checked by pack_core_racks_insert instead.
#include <catch2/catch_test_macros.hpp>

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "engine/core/Environment.h"
#include "engine/format/adx/Parser.h"
#include "engine/format/audio/LibraryPaths.h"
#include "engine/format/soundfont/SoundFont.h"
#include "engine/preset/PresetLibrary.h"
#include "engine/preset/Rack.h"
#include "engine/project/Project.h"
#include "engine/project/Rack.h"
#include "engine/project/commands/CommandStack.h"
#include "engine/project/commands/NoteCommands.h"
#include "engine/project/commands/PatternCommands.h"
#include "engine/project/commands/PlaylistCommands.h"
#include "engine/render/OfflineRender.h"
#include "engine/render/RenderHash.h"
#include "engine/rt/AllocGuard.h"
#include "tests/cpp/Corpus.h"
#include "tests/cpp/Env.h"
#include "tests/cpp/instruments/InstrumentHarness.h"
#include "tests/cpp/render/GoldenHashes.h"

namespace fs = std::filesystem;

namespace {

constexpr std::string_view kHeader =
    "# Golden hashes per shipped rack (tests/cpp/render/test_golden_racks.cpp): each rack\n"
    "# with layers in an empty project, a two-bar phrase over the kit's GM keys and a\n"
    "# melodic run, rendered offline with an empty library store (fallbacks play).\n"
    "# 48 kHz, 256-frame blocks, FNV-1a 128. Regenerate with ADX_UPDATE_GOLDEN=1.\n";

/// The phrase: kick, snare, clap, hats, crash and toms on their GM keys, then C2..C4.
const std::vector<std::uint8_t>& phraseKeys() {
    static const std::vector<std::uint8_t> kKeys{36, 42, 38, 42, 36, 46, 39, 44,
                                                 49, 45, 50, 56, 36, 48, 60, 72};
    return kKeys;
}

struct RackRender {
    std::string hash;
    std::uint64_t violations{0};
    double seconds{0.0}; // wall clock the render took
    std::vector<float> samples;
};

/// The rack at `path` playing the phrase, looped `bars` long at `bpm`, for `frames`.
RackRender render(const fs::path& path, const adx::preset::PresetLibrary& library,
                  std::uint64_t frames = std::uint64_t{48000} * 5, int bpm = 120,
                  std::int64_t step = 1920) {
    adx::project::Project project;
    adx::project::CommandStack stack;
    adx::format::DiagnosticList diagnostics;
    adx::format::load("[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 " + std::to_string(bpm) +
                          "\n\n[MIXER]\nINSERT 1 name=\"Master\"\n",
                      project, stack, diagnostics);
    adx::project::Rack rack;
    REQUIRE(adx::preset::loadRack(path, rack, diagnostics));
    adx::preset::resolveRackPresets(rack, library, diagnostics);
    adx::preset::anchorRackPaths(rack, path.parent_path());
    auto insert = std::make_unique<adx::project::InsertRack>(std::move(rack));
    const adx::project::InsertRack* raw = insert.get();
    stack.execute(std::move(insert), project);
    const std::vector<adx::core::ChannelId> channels = raw->channels();
    if (channels.empty()) {
        return {};
    }
    const auto steps = static_cast<std::int64_t>(frames * static_cast<std::uint64_t>(bpm) * 3840 /
                                                 (std::uint64_t{48000} * 60)) /
                       step;
    adx::project::Pattern prototype;
    prototype.name = "Phrase";
    prototype.length = adx::core::Ticks{std::max(std::int64_t{3840} * 8, (steps + 1) * step)};
    auto pattern = std::make_unique<adx::project::AddPattern>(prototype);
    const adx::project::AddPattern* patternRaw = pattern.get();
    stack.execute(std::move(pattern), project);
    for (const adx::core::ChannelId channel : channels) {
        std::vector<adx::project::Note> notes;
        const auto count = std::max<std::int64_t>(static_cast<std::int64_t>(phraseKeys().size()),
                                                  std::min<std::int64_t>(steps, 100000));
        for (std::int64_t n = 0; n < count; ++n) {
            const auto i = static_cast<std::size_t>(n) % phraseKeys().size();
            adx::project::Note note;
            note.start = adx::core::Ticks{n * step};
            note.length = adx::core::Ticks{step * 3 / 4};
            note.pitch = phraseKeys()[i];
            note.velocity = static_cast<std::uint8_t>(i % 4 == 0 ? 120 : 90);
            notes.push_back(note);
        }
        stack.execute(std::make_unique<adx::project::AddNotes>(
                          patternRaw->created(), channel, std::move(notes),
                          std::vector<adx::project::NoteExtrasAt>{}),
                      project);
    }
    adx::project::PlaylistTrack row;
    row.name = "Phrase";
    auto track = std::make_unique<adx::project::AddPlaylistTrack>(row);
    const adx::project::AddPlaylistTrack* trackRaw = track.get();
    stack.execute(std::move(track), project);
    adx::project::PlaylistItem item;
    item.content = adx::project::PatternRef{.pattern = patternRaw->created()};
    stack.execute(std::make_unique<adx::project::AddPlaylistItem>(trackRaw->created(), item),
                  project);

    adx::render::OfflineRenderOptions options;
    options.frames = frames;
    options.renderWorkers = 0; // one thread: what the cost test times
    adx::render::RenderStats stats;
    const auto began = std::chrono::steady_clock::now();
    const std::vector<float> out = adx::render::renderOffline(project, options, stats);
    const std::chrono::duration<double> took = std::chrono::steady_clock::now() - began;
    CHECK(std::ranges::any_of(out, [](float s) { return s != 0.0F; }));
    return RackRender{.hash = adx::render::hashSamples(out).hex(),
                      .violations = stats.violations,
                      .seconds = took.count(),
                      .samples = out};
}

/// Whether a rack has a layer of the `gm` instrument.
bool usesGmBank(const fs::path& rack) {
    std::ifstream in(rack, std::ios::binary);
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }
        if (line == "TYPE=gm") {
            return true;
        }
    }
    return false;
}

/// Points the library store at an empty folder for the test's length.
class EmptyStore {
public:
    EmptyStore() : m_folder(fs::temp_directory_path() / "adx-empty-library-store") {
        fs::create_directories(m_folder);
        REQUIRE(adx::core::setEnvironment("ADX_LIBRARY_STORE", m_folder.string().c_str()));
        adx::format::forgetLibraryFolders();
    }
    ~EmptyStore() {
        static_cast<void>(adx::core::setEnvironment("ADX_LIBRARY_STORE", ""));
        adx::format::forgetLibraryFolders();
    }
    EmptyStore(const EmptyStore&) = delete;
    EmptyStore& operator=(const EmptyStore&) = delete;
    EmptyStore(EmptyStore&&) = delete;
    EmptyStore& operator=(EmptyStore&&) = delete;

private:
    fs::path m_folder;
};

} // namespace

TEST_CASE("golden_pack_racks", "[render][golden][preset]") {
    const EmptyStore store;
    const fs::path packs = adx::preset::packsDirectory(adx::tests::repoRoot());
    adx::format::DiagnosticList diagnostics;
    adx::preset::PresetLibrary library;
    library.scan(packs, diagnostics);
    std::map<std::string, std::string> actual;
    const bool noSystemGmBank = adx::format::soundfont::systemGmBank().empty();
    const std::map<std::string, std::string> committed =
        adx::tests::readHashes(adx::tests::goldenDirectory() / "racks.txt");
    for (const auto& entry : fs::recursive_directory_iterator(packs)) {
        if (entry.path().extension() != ".adxrack") {
            continue;
        }
        // A voice stack renders silence without a voicebank (phase_19.md 7): its
        // goldens are the voicebank-tagged tests', never CI's.
        if (entry.path().parent_path().filename() == "stacks") {
            continue;
        }
        INFO(entry.path().string());
        std::string key = "rack/" + entry.path().parent_path().parent_path().filename().string() +
                          "/" + entry.path().stem().string();
        if (entry.path().parent_path().parent_path() == packs) {
            key = "rack/" + entry.path().parent_path().filename().string() + "/" +
                  entry.path().stem().string();
        }
        // A GM layer plays the Windows GS bank, and its golden is that bank's. Where
        // there is none (macOS, Linux) it renders silence; keep the committed hash.
        if (noSystemGmBank && usesGmBank(entry.path())) {
            if (const auto found = committed.find(key); found != committed.end()) {
                actual[key] = found->second;
            }
            continue;
        }
        const RackRender rendered = render(entry.path(), library);
        if (rendered.hash.empty()) {
            continue; // a chain: no layers to play
        }
        CHECK(rendered.violations == 0);
        adx::tests::noteBands(key, rendered.samples);
        actual[key] = rendered.hash;
    }
    CHECK(actual.size() >= 15);
    adx::tests::checkGolden(adx::tests::goldenDirectory() / "racks.txt", kHeader, actual);
}

TEST_CASE("pack_core_no_alloc", "[preset][rt][.slow]") {
    // phase_13.md §5: every core rack and preset, 30 s under the allocator hook.
    if (!adx::rt::allocGuardCompiledIn()) {
        SUCCEED("allocator hook not compiled in (Release)");
        return;
    }
    const EmptyStore store;
    const fs::path packs = adx::preset::packsDirectory(adx::tests::repoRoot());
    adx::format::DiagnosticList diagnostics;
    adx::preset::PresetLibrary library;
    library.scan(packs, diagnostics);
    std::size_t racks = 0;
    for (const auto& entry : fs::recursive_directory_iterator(packs / "core")) {
        if (entry.path().extension() != ".adxrack") {
            continue;
        }
        INFO(entry.path().string());
        const RackRender rendered = render(entry.path(), library, std::uint64_t{48000} * 30);
        CHECK(rendered.violations == 0);
        racks += rendered.hash.empty() ? 0 : 1;
    }
    CHECK(racks >= 15);
    std::size_t presets = 0;
    for (const adx::preset::Preset* preset : library.inPack("core")) {
        if (preset->kind() != adx::project::TypeKind::Instrument) {
            continue;
        }
        INFO(preset->name);
        std::vector<float> params = adx::tests::instrumentParams(preset->type);
        for (const adx::project::ParamValue& param : preset->params) {
            const std::uint32_t index = adx::tests::instrumentParamIndex(preset->type, param.name);
            REQUIRE(index != adx::project::kNoParam);
            params[index] = static_cast<float>(param.value);
        }
        std::vector<adx::graph::BlockEvent> events;
        for (std::uint32_t n = 0; n < 120; ++n) {
            const auto key = static_cast<std::uint8_t>(36 + (n % 25));
            events.push_back(adx::tests::noteOn(n * 12000, n + 1, key, 100));
            events.push_back(adx::tests::noteOff((n * 12000) + 9000, n + 1, key));
        }
        const auto run = adx::tests::runInstrument(*adx::tests::preparedInstrument(preset->type),
                                                   events, 48000 * 30, params);
        CHECK(run.violations == 0);
        ++presets;
    }
    CHECK(presets >= 40);
}

TEST_CASE("pack_core_cpu", "[preset][perf]") {
    // phase_13.md §5: the heaviest kit, sixteenths at 174 BPM, under 10 % of a 256-frame
    // block on one thread. Timing means something only optimised.
#ifndef NDEBUG
    SUCCEED("timed in Release and RelWithDebInfo only");
#else
    const EmptyStore store;
    const fs::path packs = adx::preset::packsDirectory(adx::tests::repoRoot());
    adx::format::DiagnosticList diagnostics;
    adx::preset::PresetLibrary library;
    library.scan(packs, diagnostics);
    const std::uint64_t frames = std::uint64_t{48000} * 20;
    const RackRender rendered =
        render(packs / "core" / "kits" / "hyper-kit.adxrack", library, frames, 174, 960);
    const double perBlock = rendered.seconds / (static_cast<double>(frames) / 256.0);
    const double budget = 256.0 / 48000.0;
    INFO("per block " << perBlock * 1e3 << " ms of " << budget * 1e3 << " ms");
    // A shared CI runner times this beside other tests on a busy VM (run 43411253844:
    // 10.7 %); there it gets twice the room. The gate is the local run (STATE.md step 5).
    const double share = adx::tests::deadlineSlackAllowed() ? 0.20 : 0.10;
    CHECK(perBlock < share * budget);
#endif
}

// --- the packs of Phases 14-19 (phase_14.md 6 .. phase_19.md 7) --------------------------

namespace {

/// A rack and what it plays: each step's chord (empty is a rest), one step long.
struct Part {
    fs::path rack;
    std::vector<std::vector<std::uint8_t>> steps;
    std::int64_t step{960};
};

/// Several racks in one project, each looping its steps, rendered on one thread.
RackRender renderParts(const std::vector<Part>& parts, const adx::preset::PresetLibrary& library,
                       std::uint64_t frames, int bpm) {
    adx::project::Project project;
    adx::project::CommandStack stack;
    adx::format::DiagnosticList diagnostics;
    adx::format::load("[PROJECT]\nADX_VERSION=2\n\n[TEMPO]\n0:0:0 " + std::to_string(bpm) +
                          "\n\n[MIXER]\nINSERT 1 name=\"Master\"\n",
                      project, stack, diagnostics);
    const auto ticks = static_cast<std::int64_t>(frames * static_cast<std::uint64_t>(bpm) * 3840 /
                                                 (std::uint64_t{48000} * 60));
    adx::project::Pattern prototype;
    prototype.name = "Parts";
    prototype.length = adx::core::Ticks{ticks + 3840};
    auto pattern = std::make_unique<adx::project::AddPattern>(prototype);
    const adx::project::AddPattern* patternRaw = pattern.get();
    stack.execute(std::move(pattern), project);
    for (const Part& part : parts) {
        adx::project::Rack rack;
        REQUIRE(adx::preset::loadRack(part.rack, rack, diagnostics));
        adx::preset::resolveRackPresets(rack, library, diagnostics);
        adx::preset::anchorRackPaths(rack, part.rack.parent_path());
        auto insert = std::make_unique<adx::project::InsertRack>(std::move(rack));
        const adx::project::InsertRack* raw = insert.get();
        stack.execute(std::move(insert), project);
        for (const adx::core::ChannelId channel : raw->channels()) {
            std::vector<adx::project::Note> notes;
            for (std::int64_t n = 0; n * part.step < ticks; ++n) {
                const auto& chord = part.steps[static_cast<std::size_t>(n) % part.steps.size()];
                for (const std::uint8_t key : chord) {
                    adx::project::Note note;
                    note.start = adx::core::Ticks{n * part.step};
                    note.length = adx::core::Ticks{part.step * 7 / 8};
                    note.pitch = key;
                    note.velocity = 110;
                    notes.push_back(note);
                }
            }
            stack.execute(std::make_unique<adx::project::AddNotes>(
                              patternRaw->created(), channel, std::move(notes),
                              std::vector<adx::project::NoteExtrasAt>{}),
                          project);
        }
    }
    adx::project::PlaylistTrack row;
    row.name = "Parts";
    auto track = std::make_unique<adx::project::AddPlaylistTrack>(row);
    const adx::project::AddPlaylistTrack* trackRaw = track.get();
    stack.execute(std::move(track), project);
    adx::project::PlaylistItem item;
    item.content = adx::project::PatternRef{.pattern = patternRaw->created()};
    stack.execute(std::make_unique<adx::project::AddPlaylistItem>(trackRaw->created(), item),
                  project);
    adx::render::OfflineRenderOptions options;
    options.frames = frames;
    options.renderWorkers = 0;
    adx::render::RenderStats stats;
    const auto began = std::chrono::steady_clock::now();
    const std::vector<float> out = adx::render::renderOffline(project, options, stats);
    const std::chrono::duration<double> took = std::chrono::steady_clock::now() - began;
    CHECK(std::ranges::any_of(out, [](float s) { return s != 0.0F; }));
    return RackRender{.hash = adx::render::hashSamples(out).hex(),
                      .violations = stats.violations,
                      .seconds = took.count(),
                      .samples = out};
}

/// The share of a 256-frame block `parts` take, rendered `seconds` on one thread.
[[maybe_unused]] double blockShare(const std::vector<Part>& parts, int bpm, double seconds = 20.0) {
    const EmptyStore store;
    const fs::path packs = adx::preset::packsDirectory(adx::tests::repoRoot());
    adx::format::DiagnosticList diagnostics;
    adx::preset::PresetLibrary library;
    library.scan(packs, diagnostics);
    const auto frames = static_cast<std::uint64_t>(48000.0 * seconds);
    const RackRender rendered = renderParts(parts, library, frames, bpm);
    CHECK(rendered.violations == 0);
    const double perBlock = rendered.seconds / (static_cast<double>(frames) / 256.0);
    return perBlock / (256.0 / 48000.0);
}

[[maybe_unused]] fs::path packRack(const char* relative) {
    return adx::preset::packsDirectory(adx::tests::repoRoot()) / relative;
}

[[maybe_unused]] double ciRoom(double share) {
    // A shared CI runner gets twice the room (pack_core_cpu's reasoning).
    return adx::tests::deadlineSlackAllowed() ? share * 2.0 : share;
}

} // namespace

// NOLINTBEGIN(modernize-use-designated-initializers) - each part reads as a row.
TEST_CASE("pack_hyperpop_cpu", "[preset][perf]") {
    // phase_14.md 6: Hyper Saw, an 8-note chord: 8 unison x 2 oscillators x 8 notes, 128
    // oscillators, under 20 % of a 256-frame block.
#ifndef NDEBUG
    SUCCEED("timed in Release and RelWithDebInfo only");
#else
    const double share = blockShare(
        {{packRack("hyperpop/leads/hyper-saw.adxrack"), {{48, 52, 55, 59, 60, 64, 67, 71}}, 3840}},
        160);
    INFO("share " << share);
    CHECK(share < ciRoom(0.20));
#endif
}

TEST_CASE("pack_hardcore_cpu", "[preset][perf]") {
    // phase_15.md 6: the live Euphoric Lead (3 layers x 8 unison x 2 oscillators) and the
    // Raw Kick rack together, under 30 % of a block.
#ifndef NDEBUG
    SUCCEED("timed in Release and RelWithDebInfo only");
#else
    const double share = blockShare(
        {{packRack("hardcore/leads/euphoric-lead.adxrack"), {{65}, {68}, {70}, {72}}, 960},
         {packRack("hardcore/kicks/raw-kick.adxrack"), {{29}}, 960}},
        157);
    INFO("share " << share);
    CHECK(share < ciRoom(0.30));
#endif
}

TEST_CASE("pack_ambient_cpu", "[preset][perf]") {
    // phase_17.md 6: the pan echo's four-note chords over the granular cloud, under 25 %
    // of a block (the long halls are sized once; the cloud's density is capped).
#ifndef NDEBUG
    SUCCEED("timed in Release and RelWithDebInfo only");
#else
    const double share =
        blockShare({{packRack("ambient/keys/aria-pan-echo.adxrack"), {{62, 66, 69, 73}}, 1920},
                    {packRack("ambient/fx/granular-cloud.adxrack"), {{50, 57}}, 15360}},
                   96);
    INFO("share " << share);
    CHECK(share < ciRoom(0.25));
#endif
}

TEST_CASE("pack_breakcore_cpu", "[preset][perf]") {
    // phase_18.md 6: a break chopped in 32nds at 180 BPM with the reese under it, under
    // 15 % of a block.
#ifndef NDEBUG
    SUCCEED("timed in Release and RelWithDebInfo only");
#else
    std::vector<std::vector<std::uint8_t>> chops;
    chops.reserve(16);
    for (int i = 0; i < 16; ++i) {
        chops.push_back({static_cast<std::uint8_t>(48 + ((i * 5) % 16))});
    }
    const double share =
        blockShare({{packRack("breakcore/breaks/think-funky.adxrack"), chops, 480},
                    {packRack("breakcore/bass/reese-classic.adxrack"), {{36}}, 3840}},
                   180);
    INFO("share " << share);
    CHECK(share < ciRoom(0.15));
#endif
}

TEST_CASE("pack_phonk_cpu", "[preset][perf]") {
    // phase_19.md 7: the wide cowbell melody over the growl 808 and the kit, under 15 %.
#ifndef NDEBUG
    SUCCEED("timed in Release and RelWithDebInfo only");
#else
    const double share = blockShare(
        {{packRack("phonk/drums/drift-cowbell-wide.adxrack"), {{72}, {75}, {79}, {75}}, 960},
         {packRack("phonk/bass/phonk-808-growl.adxrack"), {{36}, {}, {39}, {}}, 1920},
         {packRack("phonk/kits/phonk-kit.adxrack"), {{36}, {42}, {38}, {42}}, 960}},
        150);
    INFO("share " << share);
    CHECK(share < ciRoom(0.15));
#endif
}
// NOLINTEND(modernize-use-designated-initializers)

TEST_CASE("packs_no_alloc", "[preset][rt][.slow]") {
    // Each Phase 14-19 pack's racks, 10 s each under the allocator hook (each phase's
    // pack_<id>_no_alloc). Voice stacks render silence without a bank and are left to the
    // voicebank-tagged tests.
    if (!adx::rt::allocGuardCompiledIn()) {
        SUCCEED("allocator hook not compiled in (Release)");
        return;
    }
    const EmptyStore store;
    const fs::path packs = adx::preset::packsDirectory(adx::tests::repoRoot());
    adx::format::DiagnosticList diagnostics;
    adx::preset::PresetLibrary library;
    library.scan(packs, diagnostics);
    std::size_t racks = 0;
    for (const char* pack :
         {"hyperpop", "hardcore", "classical", "ambient", "breakcore", "phonk"}) {
        if (!fs::is_directory(packs / pack)) {
            continue;
        }
        for (const auto& entry : fs::recursive_directory_iterator(packs / pack)) {
            if (entry.path().extension() != ".adxrack") {
                continue;
            }
            INFO(entry.path().string());
            const RackRender rendered = render(entry.path(), library, std::uint64_t{48000} * 10);
            CHECK(rendered.violations == 0);
            racks += rendered.hash.empty() ? 0 : 1;
        }
    }
    CHECK(racks >= 150);
}
