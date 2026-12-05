// adx-thread: main
//
// Just enough of a Windows PE file to sort plugins without loading them
// (phase_21.md G1, G2): the machine it was built for, and whether it exports a VST2
// entry point. Plain file reading, no OS calls, so it works anywhere and on any
// bitness.
#pragma once

#include <cstdint>
#include <string>

namespace adx::plugin {

enum class PeMachine : std::uint8_t { Unknown, X86, X64, Arm64 };

struct PeInfo {
    bool valid{false};
    PeMachine machine{PeMachine::Unknown};
    /// Exports VSTPluginMain, or the older `main`.
    bool vst2Entry{false};
};

/// Reads `path` (UTF-8). Not a PE file, or unreadable: valid is false.
[[nodiscard]] PeInfo readPe(const std::string& path);

/// The machine of the module a .vst3 or .clap file (or bundle) loads, or a .dll. On
/// anything that is not PE, Unknown.
[[nodiscard]] PeMachine pluginMachine(const std::string& path);

[[nodiscard]] const char* toString(PeMachine machine) noexcept;

} // namespace adx::plugin
