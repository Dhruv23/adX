// adx-thread: main
#include "engine/format/audio/PortablePath.h"

#include <algorithm>

#include "engine/format/audio/LibraryPaths.h"

namespace adx::format {
namespace {

bool isAsciiLetter(char c) noexcept {
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z');
}

/// `X:/...` (and a bare `X:`, which Windows reads as that drive's current folder).
bool hasDrive(std::string_view text) noexcept {
    return text.size() >= 2 && isAsciiLetter(text[0]) && text[1] == ':' &&
           (text.size() == 2 || text[2] == '/');
}

} // namespace

std::string PortablePath::filename() const {
    const std::size_t slash = normalized.rfind('/');
    return slash == std::string::npos ? normalized : normalized.substr(slash + 1);
}

std::filesystem::path PortablePath::local() const {
    return pathFromUtf8(normalized);
}

PortablePath parsePortablePath(std::string_view written, PathHost host) {
    PortablePath out;
    out.normalized.assign(written);
    if (isLibraryPath(written)) {
        out.kind = PathKind::Library;
        return out;
    }
    std::ranges::replace(out.normalized, '\\', '/');
    const std::string_view text = out.normalized;
    const bool windowsAbsolute = hasDrive(text) || text.starts_with("//");
    const bool posixAbsolute = text.starts_with('/') && !text.starts_with("//");
    if (host == PathHost::Windows) {
        out.kind = windowsAbsolute ? PathKind::Absolute
                   : posixAbsolute ? PathKind::ForeignAbsolute
                                   : PathKind::Relative;
    } else {
        out.kind = posixAbsolute     ? PathKind::Absolute
                   : windowsAbsolute ? PathKind::ForeignAbsolute
                                     : PathKind::Relative;
    }
    return out;
}

std::filesystem::path pathFromUtf8(std::string_view text) {
    std::u8string u8;
    u8.reserve(text.size());
    for (const char c : text) {
        u8.push_back(static_cast<char8_t>(c));
    }
    return std::filesystem::path{u8};
}

std::string utf8FromPath(const std::filesystem::path& path) {
    const std::u8string u8 = path.generic_u8string();
    return {u8.begin(), u8.end()};
}

std::string storedPath(const std::filesystem::path& projectFolder,
                       const std::filesystem::path& chosen) {
    if (!projectFolder.empty() && chosen.is_absolute()) {
        std::error_code error;
        const std::filesystem::path base = std::filesystem::weakly_canonical(projectFolder, error);
        const std::filesystem::path file = std::filesystem::weakly_canonical(chosen, error);
        if (!error) {
            const std::filesystem::path relative = file.lexically_relative(base);
            if (!relative.empty() && *relative.begin() != "..") {
                return utf8FromPath(relative);
            }
        }
    }
    return utf8FromPath(chosen);
}

} // namespace adx::format
