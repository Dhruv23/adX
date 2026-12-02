// adx-thread: main
//
// A path as a project, rack or preset writes it, read the same way on Windows and on a
// Mac (phase_20.md 4.11).
//
// Files store what a user dropped in: `samples/kick.wav`, `D:\Samples\kick.wav`,
// `/Users/me/kick.wav`, `lib://core/kick.wav`. A project moved from the PC to the Mac
// still says `D:\...`, which on POSIX is one long filename - so it is never opened as
// written there. It is *foreign-absolute*: absolute on the other platform. Its
// filename goes to the fallbacks (`samples/`, SAMPLE_PATHS, the library folders, the
// project folder), which is where collect-and-save and a copied folder put it.
//
// Separators are normalised to '/', which both platforms accept.
#pragma once

#include <filesystem>
#include <string>
#include <string_view>

namespace adx::format {

enum class PathKind {
    Relative,        ///< against the project's folder
    Absolute,        ///< absolute here: open as written
    ForeignAbsolute, ///< absolute on the other platform: only its filename can be found
    Library,         ///< lib://<library>/<path>, resolved in the library store
};

enum class PathHost {
    Windows,
    Posix,
};

/// This build's host.
[[nodiscard]] constexpr PathHost hostPathKind() noexcept {
#if defined(_WIN32)
    return PathHost::Windows;
#else
    return PathHost::Posix;
#endif
}

struct PortablePath {
    PathKind kind{PathKind::Relative};
    /// As written, with every '\' turned to '/'.
    std::string normalized;

    /// The last component, which every fallback searches for.
    [[nodiscard]] std::string filename() const;
    /// `normalized` as a filesystem path, decoded as UTF-8.
    [[nodiscard]] std::filesystem::path local() const;
};

/// Classifies `written` for `host` (this build's by default).
[[nodiscard]] PortablePath parsePortablePath(std::string_view written,
                                             PathHost host = hostPathKind());

/// UTF-8 text to a filesystem path, on every platform (a std::string goes through the
/// ANSI code page on Windows).
[[nodiscard]] std::filesystem::path pathFromUtf8(std::string_view text);

/// A filesystem path to UTF-8 text with '/' separators.
[[nodiscard]] std::string utf8FromPath(const std::filesystem::path& path);

/// How a newly chosen file should be stored (phase_20.md 4.11, item 2): relative with
/// '/' when it is inside `projectFolder`, absolute with '/' otherwise. An empty
/// `projectFolder` (an unsaved project) stores it absolute.
[[nodiscard]] std::string storedPath(const std::filesystem::path& projectFolder,
                                     const std::filesystem::path& chosen);

} // namespace adx::format
