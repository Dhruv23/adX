// adx-thread: main
#include "engine/plugin/Scanner.h"

#include "engine/core/Environment.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <mutex>
#include <thread>

#include "engine/plugin/Bridge/Platform.h"
#include "engine/plugin/PeFile.h"

namespace adx::plugin {

namespace {

std::string environment(const char* name) {
    return core::environment(name);
}

std::filesystem::path fromUtf8(const std::string& text) {
    return {std::u8string(text.begin(), text.end())};
}

std::string toUtf8(const std::filesystem::path& path) {
    const std::u8string text = path.u8string();
    return {text.begin(), text.end()};
}

ScanResult failed(const Candidate& candidate, std::string reason) {
    ScanResult result;
    result.path = candidate.path;
    result.format = candidate.format;
    static_cast<void>(bridge::fileStamp(candidate.path, result.mtime, result.size));
    result.ok = false;
    result.error = std::move(reason);
    return result;
}

} // namespace

std::string childFor(const std::string& path, const std::string& executable,
                     const std::string& executableX86) {
    if (pluginMachine(path) != PeMachine::X86) {
        return executable;
    }
    if (!executableX86.empty()) {
        return executableX86;
    }
    std::filesystem::path exe = fromUtf8(executable);
    const std::string extension = exe.extension().string();
    exe.replace_filename(exe.stem().string() + "_x86" + extension);
    return toUtf8(exe);
}

ScanResult scanFile(const Candidate& candidate, const ScanOptions& options) {
    bridge::ChildProcess child;
    std::string error;
    const std::string exe = childFor(candidate.path, options.executable, options.executableX86);
    if (!child.spawn(exe, {"--scan", toString(candidate.format), candidate.path},
                     error)) {
        return failed(candidate, error);
    }
    std::string output;
    if (!child.readAll(output, options.deadlineMillis)) {
        child.kill();
        return failed(candidate, "timed out after " +
                                     std::to_string(options.deadlineMillis / 1000) +
                                     " s (the plugin hung, or opened a dialog)");
    }
    if (!child.waitExit(options.deadlineMillis)) {
        child.kill();
    }
    ScanResult result;
    std::string parseError;
    if (output.empty() || !fromJson(output, result, parseError)) {
        const std::uint32_t code = child.exitCode();
        std::string reason = output.empty() ? "the scanner crashed" : "malformed scan output";
        if (code != 0) {
            std::array<char, 16> hex{};
            std::snprintf(hex.data(), hex.size(), "0x%08X", code);
            reason += " (exit code " + std::string(hex.data()) + ")";
        }
        return failed(candidate, reason);
    }
    // The child stamped the file as it found it; keep the request's own path spelling.
    result.path = candidate.path;
    result.format = candidate.format;
    return result;
}

std::size_t scanAll(const std::vector<Candidate>& candidates, PluginCache& cache,
                    const ScanOptions& options, const ScanProgress& progress) {
    std::vector<const Candidate*> todo;
    for (const Candidate& candidate : candidates) {
        std::int64_t mtime = 0;
        std::uint64_t size = 0;
        if (!bridge::fileStamp(candidate.path, mtime, size)) {
            continue;
        }
        if (!options.force && cache.fresh(candidate.path, mtime, size)) {
            continue;
        }
        todo.push_back(&candidate);
    }
    std::atomic<std::size_t> next{0};
    std::atomic<std::size_t> done{0};
    std::mutex resultMutex;
    const auto worker = [&] {
        while (true) {
            const std::size_t index = next.fetch_add(1);
            if (index >= todo.size()) {
                return;
            }
            ScanResult result = scanFile(*todo[index], options);
            const std::string path = result.path;
            {
                const std::scoped_lock lock(resultMutex);
                cache.put(std::move(result));
                const std::size_t finished = done.fetch_add(1) + 1;
                if (progress) {
                    progress(finished, todo.size(), path);
                }
            }
        }
    };
    const std::size_t threads =
        std::clamp<std::size_t>(options.parallel, 1, std::max<std::size_t>(1, todo.size()));
    std::vector<std::thread> pool;
    pool.reserve(threads);
    for (std::size_t i = 0; i < threads; ++i) {
        pool.emplace_back(worker);
    }
    for (std::thread& thread : pool) {
        thread.join();
    }
    return todo.size();
}

std::vector<Candidate> findPlugins(const std::vector<std::string>& directories) {
    namespace fs = std::filesystem;
    std::vector<Candidate> out;
    for (const std::string& directory : directories) {
        std::error_code ec;
        const fs::path root = fromUtf8(directory);
        if (!fs::is_directory(root, ec)) {
            continue;
        }
        fs::recursive_directory_iterator it(root, fs::directory_options::skip_permission_denied,
                                            ec);
        for (; !ec && it != fs::recursive_directory_iterator(); it.increment(ec)) {
            const fs::path& path = it->path();
            std::string extension = path.extension().string();
            std::ranges::transform(extension, extension.begin(), [](char c) {
                return static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
            });
            if (extension == ".clap" && it->is_regular_file(ec)) {
                out.push_back(Candidate{.format = PluginFormat::Clap, .path = toUtf8(path)});
#if defined(__APPLE__)
            } else if (extension == ".clap" && it->is_directory(ec)) {
                // On a Mac a .clap is a bundle, as a .vst3 is (phase_20.md 4.3).
                out.push_back(Candidate{.format = PluginFormat::Clap, .path = toUtf8(path)});
                it.disable_recursion_pending();
#endif
            } else if (extension == ".dll" && it->is_regular_file(ec)) {
                // VST2: any DLL, so only one that exports the entry point.
                if (readPe(toUtf8(path)).vst2Entry) {
                    out.push_back(Candidate{.format = PluginFormat::Vst2, .path = toUtf8(path)});
                }
            } else if (extension == ".vst3") {
                // A bundle is a directory; its insides are the loader's business.
                out.push_back(Candidate{.format = PluginFormat::Vst3, .path = toUtf8(path)});
                if (it->is_directory(ec)) {
                    it.disable_recursion_pending();
                }
            }
        }
    }
    std::ranges::sort(out, {}, &Candidate::path);
    // The same folder can be reached twice (Common Files\VST2 under both roots).
    const auto [first, last] = std::ranges::unique(out, {}, &Candidate::path);
    out.erase(first, last);
    return out;
}

std::vector<std::string> defaultSearchPaths() {
    std::vector<std::string> out;
#if defined(__APPLE__)
    // The system folders, then the user's (phase_20.md 4.3). Audio Units are not hosted.
    for (const char* format : {"CLAP", "VST3"}) {
        out.push_back(std::string("/Library/Audio/Plug-Ins/") + format);
    }
    if (const std::string home = environment("HOME"); !home.empty()) {
        for (const char* format : {"CLAP", "VST3"}) {
            out.push_back(home + "/Library/Audio/Plug-Ins/" + format);
        }
    }
#endif
    const std::string common = environment("COMMONPROGRAMFILES");
    const std::string local = environment("LOCALAPPDATA");
    if (!common.empty()) {
        out.push_back(toUtf8(fromUtf8(common) / "CLAP"));
        out.push_back(toUtf8(fromUtf8(common) / "VST3"));
    }
    if (!local.empty()) {
        out.push_back(toUtf8(fromUtf8(local) / "Programs" / "Common" / "CLAP"));
        out.push_back(toUtf8(fromUtf8(local) / "Programs" / "Common" / "VST3"));
    }
#if defined(_WIN32)
    // The VST2 folders FL Studio scans, and their 32-bit twins.
    for (const char* variable : {"ProgramFiles", "ProgramFiles(x86)"}) {
        const std::string root = environment(variable);
        if (root.empty()) {
            continue;
        }
        out.push_back(toUtf8(fromUtf8(root) / "VstPlugins"));
        out.push_back(toUtf8(fromUtf8(root) / "Steinberg" / "VstPlugins"));
        out.push_back(toUtf8(fromUtf8(root) / "Common Files" / "VST2"));
    }
    if (const std::string common86 = environment("CommonProgramFiles(x86)"); !common86.empty()) {
        out.push_back(toUtf8(fromUtf8(common86) / "VST3"));
        out.push_back(toUtf8(fromUtf8(common86) / "CLAP"));
    }
    if (!local.empty()) {
        for (const char* format : {"VST2", "VST3", "CLAP"}) {
            out.push_back(toUtf8(fromUtf8(local) / "adX" / "Plugins" / format));
        }
    }
#endif
    const std::string extra = environment("ADX_PLUGIN_PATH");
    std::size_t start = 0;
    while (start < extra.size()) {
        const std::size_t end = extra.find(';', start);
        const std::string part =
            extra.substr(start, end == std::string::npos ? std::string::npos : end - start);
        if (!part.empty()) {
            out.push_back(part);
        }
        if (end == std::string::npos) {
            break;
        }
        start = end + 1;
    }
    return out;
}

} // namespace adx::plugin
