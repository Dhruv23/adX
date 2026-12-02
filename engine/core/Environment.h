// adx-thread: any
//
// Environment variables on every platform. MSVC deprecates getenv/setenv in favour of
// its own _dupenv_s/_putenv_s, which POSIX does not have (phase_20.md 4.1).
#pragma once

#include <cstdlib>
#include <string>

namespace adx::core {

/// The variable's value, or empty when it is unset.
[[nodiscard]] inline std::string environment(const char* name) {
#if defined(_WIN32)
    char* value = nullptr;
    std::size_t size = 0;
    if (_dupenv_s(&value, &size, name) != 0 || value == nullptr) {
        return {};
    }
    std::string out(value);
    std::free(value); // NOLINT(cppcoreguidelines-no-malloc): _dupenv_s allocates with malloc
    return out;
#else
    const char* value = std::getenv(name); // NOLINT(concurrency-mt-unsafe)
    return value != nullptr ? std::string(value) : std::string{};
#endif
}

/// Sets the variable for this process; an empty value unsets it. True on success.
inline bool setEnvironment(const char* name, const char* value) {
#if defined(_WIN32)
    return _putenv_s(name, value) == 0;
#else
    if (value == nullptr || *value == '\0') {
        return unsetenv(name) == 0; // NOLINT(concurrency-mt-unsafe)
    }
    return setenv(name, value, 1) == 0; // NOLINT(concurrency-mt-unsafe)
#endif
}

} // namespace adx::core
