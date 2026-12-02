// Flush-to-zero and denormals-are-zero for the duration of the audio callback.
//
// A reverb or filter tail decaying into denormal range costs on the order of 100x
// per operation on some microarchitectures, and it shows up as a dropout under
// exactly the conditions where a dropout is least acceptable - a quiet passage after
// a loud one. Iteration one had no denormal handling at all.
//
// FTZ/DAZ change results, so this interacts with the bit-identical
// offline-vs-realtime guarantee (phase_0.md §4.1): it must be applied *identically*
// in both. That is why OfflineBackend installs it too, and why it is an RAII type
// installed at one place - AudioThread::render - rather than a process-wide setting
// somebody can forget to match.
#pragma once

#include <cstdint>

#include "engine/rt/RtConfig.h"

#if defined(_M_X64) || defined(__x86_64__) || defined(_M_IX86) || defined(__i386__)
#    define ADX_HAS_SSE_DENORMAL_CONTROL 1
#    include <xmmintrin.h>
#    if defined(_MSC_VER)
#        include <pmmintrin.h>
#    endif
#else
#    define ADX_HAS_SSE_DENORMAL_CONTROL 0
#endif

#if defined(__aarch64__) || defined(_M_ARM64)
#    define ADX_HAS_FPCR_DENORMAL_CONTROL 1
#else
#    define ADX_HAS_FPCR_DENORMAL_CONTROL 0
#endif

namespace adx::rt {

#if ADX_HAS_FPCR_DENORMAL_CONTROL
/// AArch64 FPCR.FZ (bit 24) flushes denormal inputs and outputs: FTZ and DAZ in one
/// (phase_20.md 4.5). FPCR is 64 bits wide but only the low 32 hold defined fields.
inline constexpr std::uint64_t kFpcrFlushToZero = std::uint64_t{1} << 24U;

[[nodiscard]] inline std::uint64_t readFpcr() noexcept {
    std::uint64_t value = 0;
    asm volatile("mrs %0, fpcr" : "=r"(value));
    return value;
}

inline void writeFpcr(std::uint64_t value) noexcept {
    asm volatile("msr fpcr, %0" : : "r"(value));
}
#endif

/// This thread's floating-point control word: MXCSR on x86, FPCR on arm64. Crew copies
/// it to its workers so a helper thread rounds and flushes as its starter does.
[[nodiscard]] inline std::uint64_t readFpControlWord() noexcept {
#if ADX_HAS_SSE_DENORMAL_CONTROL
    return _mm_getcsr();
#elif ADX_HAS_FPCR_DENORMAL_CONTROL
    return readFpcr();
#else
    return 0;
#endif
}

inline void writeFpControlWord(std::uint64_t word) noexcept {
#if ADX_HAS_SSE_DENORMAL_CONTROL
    _mm_setcsr(static_cast<unsigned int>(word));
#elif ADX_HAS_FPCR_DENORMAL_CONTROL
    writeFpcr(word);
#else
    static_cast<void>(word);
#endif
}

/// Sets FTZ and DAZ on construction and restores the previous MXCSR on destruction.
///
/// The whole control word is saved and restored rather than just the two bits: the
/// rounding mode and exception mask belong to whoever set them, and a host that
/// eventually loads adX as nothing (adX is never a plugin - FINAL_PLAN non-goals)
/// still shares the thread with RtAudio's own code.
class ScopedFlushDenormals {
public:
    ScopedFlushDenormals() noexcept {
#if ADX_HAS_SSE_DENORMAL_CONTROL
        m_savedCsr = _mm_getcsr();
        _mm_setcsr(static_cast<unsigned int>(m_savedCsr) | _MM_FLUSH_ZERO_ON |
                   _MM_DENORMALS_ZERO_ON);
#elif ADX_HAS_FPCR_DENORMAL_CONTROL
        m_savedCsr = readFpcr();
        writeFpcr(m_savedCsr | kFpcrFlushToZero);
#endif
    }

    ~ScopedFlushDenormals() noexcept {
#if ADX_HAS_SSE_DENORMAL_CONTROL
        _mm_setcsr(static_cast<unsigned int>(m_savedCsr));
#elif ADX_HAS_FPCR_DENORMAL_CONTROL
        writeFpcr(m_savedCsr);
#endif
    }

    ScopedFlushDenormals(const ScopedFlushDenormals&) = delete;
    ScopedFlushDenormals& operator=(const ScopedFlushDenormals&) = delete;
    ScopedFlushDenormals(ScopedFlushDenormals&&) = delete;
    ScopedFlushDenormals& operator=(ScopedFlushDenormals&&) = delete;

    /// The control word as it was before this guard. Exposed so a test can assert
    /// the bits were actually changed and actually restored.
    [[nodiscard]] std::uint64_t savedControlWord() const noexcept {
        return m_savedCsr;
    }

private:
    std::uint64_t m_savedCsr{0};
};

/// True when denormals are currently flushed on this thread. For tests.
[[nodiscard]] inline bool denormalsAreFlushed() noexcept {
#if ADX_HAS_SSE_DENORMAL_CONTROL
    const std::uint32_t csr = _mm_getcsr();
    return (csr & _MM_FLUSH_ZERO_MASK) == _MM_FLUSH_ZERO_ON &&
           (csr & _MM_DENORMALS_ZERO_MASK) == _MM_DENORMALS_ZERO_ON;
#elif ADX_HAS_FPCR_DENORMAL_CONTROL
    return (readFpcr() & kFpcrFlushToZero) != 0;
#else
    return false;
#endif
}

} // namespace adx::rt
