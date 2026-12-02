// phase_20.md 4.11: a project's paths read the same way on Windows and on a Mac, and a
// project moved from one to the other finds its samples by name.
#include <catch2/catch_test_macros.hpp>

#include <array>
#include <filesystem>
#include <fstream>
#include <string>

#include "engine/format/audio/PortablePath.h"
#include "engine/format/audio/SamplePool.h"
#include "engine/project/Resources.h"

namespace fs = std::filesystem;
using adx::format::parsePortablePath;
using adx::format::PathHost;
using adx::format::PathKind;

TEST_CASE("portable_path_parse", "[format][portable]") {
    struct Row {
        const char* written;
        PathKind onWindows;
        PathKind onPosix;
    };
    using enum PathKind;
    const std::array rows{
        Row{.written = R"(D:\a\b.wav)", .onWindows = Absolute, .onPosix = ForeignAbsolute},
        Row{.written = "D:/a/b.wav", .onWindows = Absolute, .onPosix = ForeignAbsolute},
        Row{.written = R"(\\srv\s\b.wav)", .onWindows = Absolute, .onPosix = ForeignAbsolute},
        Row{.written = "/Users/x/b.wav", .onWindows = ForeignAbsolute, .onPosix = Absolute},
        Row{.written = "samples/b.wav", .onWindows = Relative, .onPosix = Relative},
        Row{.written = R"(samples\b.wav)", .onWindows = Relative, .onPosix = Relative},
        Row{.written = "lib://core/b.wav", .onWindows = Library, .onPosix = Library},
    };
    for (const Row& row : rows) {
        INFO(row.written);
        const auto windows = parsePortablePath(row.written, PathHost::Windows);
        const auto posix = parsePortablePath(row.written, PathHost::Posix);
        CHECK(windows.kind == row.onWindows);
        CHECK(posix.kind == row.onPosix);
        if (row.onPosix != PathKind::Library) {
            CHECK(posix.normalized.find('\\') == std::string::npos);
            CHECK(posix.filename() == "b.wav");
        }
    }
}

namespace {

fs::path scratch(const char* name) {
    const fs::path dir = fs::temp_directory_path() / name;
    fs::remove_all(dir);
    fs::create_directories(dir / "samples");
    return dir;
}

void touch(const fs::path& path) {
    std::ofstream(path, std::ios::binary) << "x";
}

} // namespace

TEST_CASE("foreign_sample_path_found_by_name", "[format][portable]") {
    // The core of windows_project_on_mac, run on whichever platform this is: the other
    // platform's absolute path is never opened, and its file is found in samples/.
    const fs::path project = scratch("adx_portable_foreign");
    touch(project / "samples" / "kick.wav");
    adx::project::Resources resources;
    resources.baseDirectory = adx::format::utf8FromPath(project);
#if defined(_WIN32)
    const std::string foreign = "/Users/me/Music/kit/kick.wav";
#else
    const std::string foreign = R"(D:\Samples\kit\kick.wav)";
#endif
    const fs::path found = adx::format::resolveSamplePath(resources, {}, foreign);
    CHECK(adx::format::sampleExists(found));
    CHECK(found == project / "samples" / "kick.wav");

    // Missing everywhere: the fallback named is in this project, not the foreign path.
    const fs::path missing = adx::format::resolveSamplePath(resources, {}, foreign + "x");
    CHECK_FALSE(adx::format::sampleExists(missing));
    CHECK(adx::format::utf8FromPath(missing).find(adx::format::utf8FromPath(project)) == 0);
    fs::remove_all(project);
}

TEST_CASE("new_paths_portable", "[format][portable]") {
    const fs::path project = scratch("adx_portable_new");
    touch(project / "samples" / "snare.wav");
    const fs::path outside = fs::temp_directory_path() / "adx_portable_outside.wav";
    touch(outside);
    CHECK(adx::format::storedPath(project, project / "samples" / "snare.wav") ==
          "samples/snare.wav");
    const std::string absolute = adx::format::storedPath(project, outside);
    CHECK(absolute.find('\\') == std::string::npos);
    CHECK(parsePortablePath(absolute).kind == PathKind::Absolute);
    // An unsaved project has no folder: absolute, still with '/'.
    CHECK(adx::format::storedPath({}, project / "samples" / "snare.wav").find('\\') ==
          std::string::npos);
    fs::remove_all(project);
    fs::remove(outside);
}
