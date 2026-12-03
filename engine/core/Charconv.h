// adx-thread: any
//
// std::from_chars for every number type adX parses, on every standard library.
//
// MSVC's STL has had floating-point from_chars since 2019; LLVM's libc++ only from
// release 20, and Apple's toolchains lag that (phase_20.md 4.1). Where the library has
// it, this is std::from_chars. Where it does not, the floating overload is strtod_l in
// the C locale over a bounded copy, held to from_chars' own rules so a file parses the
// same everywhere: no leading whitespace, no '+', no "0x" (from_chars' general format
// reads decimal only), "inf"/"nan" accepted. strtod is correctly rounded on Darwin, so
// the value is the same bits as well.
#pragma once

#include <charconv>
#include <system_error>
#include <type_traits>

#if defined(_LIBCPP_VERSION) && _LIBCPP_VERSION < 200000
#    define ADX_FALLBACK_FLOAT_FROM_CHARS 1
#    include <array>
#    include <cerrno>
#    include <cstdlib>
#    include <cstring>
#    include <xlocale.h>
#else
#    define ADX_FALLBACK_FLOAT_FROM_CHARS 0
#endif

namespace adx::core {

#if ADX_FALLBACK_FLOAT_FROM_CHARS
namespace detail {

inline locale_t cLocale() noexcept {
    static const locale_t locale = newlocale(LC_ALL_MASK, "C", nullptr);
    return locale;
}

template<typename Float>
std::from_chars_result floatFromChars(const char* first, const char* last, Float& value) noexcept {
    const auto fail = [first] {
        return std::from_chars_result{first, std::errc::invalid_argument};
    };
    if (first == last) {
        return fail();
    }
    const char* digits = first + (*first == '-' ? 1 : 0);
    if (digits == last || *digits == '+' || *digits == '-' || *digits == ' ' ||
        (static_cast<unsigned char>(*digits) - '\t') < 5U) {
        return fail();
    }
    if (*digits == '0' && digits + 1 < last && (digits[1] == 'x' || digits[1] == 'X')) {
        // from_chars reads "0x1p3" as 0 followed by "x1p3"; strtod would read hex.
        value = (*first == '-') ? Float{-0.0} : Float{0.0};
        return {digits + 1, std::errc{}};
    }
    // Copy only the number itself: callers such as the JSON parser pass the end of the
    // whole document as `last`. A number longer than the buffer is not one adX writes
    // or reads; refuse rather than truncate it into a different value.
    const auto inNumber = [](char c) {
        return (c >= '0' && c <= '9') || c == '.' || c == '-' || c == '+' || c == 'e' || c == 'E' ||
               c == 'i' || c == 'I' || c == 'n' || c == 'N' || c == 'f' || c == 'F' || c == 'a' ||
               c == 'A' || c == 't' || c == 'T' || c == 'y' || c == 'Y' || c == '(' || c == ')' ||
               c == '_';
    };
    const char* span = first;
    while (span != last && inNumber(*span)) {
        ++span;
    }
    std::array<char, 128> copy{};
    const auto length = static_cast<std::size_t>(span - first);
    if (length >= copy.size()) {
        return fail();
    }
    std::memcpy(copy.data(), first, length);
    char* end = nullptr;
    errno = 0;
    const double parsed = strtod_l(copy.data(), &end, cLocale());
    if (end == copy.data()) {
        return fail();
    }
    const char* stop = first + (end - copy.data());
    if (errno == ERANGE) {
        return {stop, std::errc::result_out_of_range};
    }
    value = static_cast<Float>(parsed);
    return {stop, std::errc{}};
}

} // namespace detail
#endif

/// std::from_chars, for integers (with an optional base) and floating types alike.
template<typename T>
std::from_chars_result fromChars(const char* first, const char* last, T& value) noexcept {
#if ADX_FALLBACK_FLOAT_FROM_CHARS
    if constexpr (std::is_floating_point_v<T>) {
        return detail::floatFromChars(first, last, value);
    } else {
        return std::from_chars(first, last, value);
    }
#else
    return std::from_chars(first, last, value);
#endif
}

template<typename T>
    requires std::is_integral_v<T>
std::from_chars_result fromChars(const char* first, const char* last, T& value, int base) noexcept {
    return std::from_chars(first, last, value, base);
}

} // namespace adx::core
