// adx-thread: realtime
#include "engine/graph/Crew.h"

#include <algorithm>
#include <chrono>

#include "engine/rt/Denormal.h"
#include "engine/rt/RtSection.h"

#if defined(_M_X64) || defined(__x86_64__) || defined(_M_IX86) || defined(__i386__)
#    define ADX_CREW_SSE 1
#    include <emmintrin.h>
#else
#    define ADX_CREW_SSE 0
#endif

namespace adx::graph {
namespace {

/// How long a helper keeps checking for the next job before it sleeps. A block's
/// pieces run back to back, so a helper that just finished one usually sees the next
/// within microseconds; between blocks (5 ms at 256 frames) it sleeps rather than burn
/// a core.
constexpr std::chrono::microseconds kSpin{50};

} // namespace

void cpuRelax() noexcept {
#if ADX_CREW_SSE
    _mm_pause();
#elif defined(__aarch64__)
    __builtin_arm_yield();
#endif
}

std::uint64_t readControlWord() noexcept {
    return rt::readFpControlWord();
}

void writeControlWord(std::uint64_t word) noexcept {
    rt::writeFpControlWord(word);
}

void Crew::configure(std::uint32_t lanes, std::span<float> scratch,
                     std::span<rt::BlockArena> arenas) noexcept {
    const auto fit = static_cast<std::uint32_t>(
        std::min<std::size_t>({kMaxLanes, scratch.size() / kScratchFloats, arenas.size() + 1}));
    m_lanes = std::clamp(lanes, 1U, std::max(fit, 1U));
    m_scratch = scratch;
    m_arenas = arenas;
}

void Crew::run(Task task, void* user, std::uint32_t width) noexcept {
    const std::uint32_t lanes = std::min(m_lanes, std::max(width, 1U));
    if (lanes <= 1) {
        task(user, 0);
        return;
    }
    // Every helper is out of the last job (run() waited for it), so nothing reads these
    // while they are written. A helper reads them only after it has seen m_open true,
    // which is stored after them.
    m_task = task;
    m_user = user;
    m_csr = readControlWord();
    m_width.store(lanes, std::memory_order_seq_cst);
    m_open.store(true, std::memory_order_seq_cst);
    m_generation.fetch_add(1, std::memory_order_seq_cst);
    // A helper marks itself asleep before its last look at the generation, so either it
    // sees the new one or this sees it asleep (seq_cst on both sides). Only the lanes the
    // job can use are rung; the rest sleep on.
    for (std::uint32_t lane = 1; lane < lanes; ++lane) {
        Bell& bell = m_bells.at(lane);
        if (bell.asleep.load(std::memory_order_seq_cst)) {
            bell.rung.fetch_add(1, std::memory_order_seq_cst);
            bell.rung.notify_one();
            m_wakes.fetch_add(1, std::memory_order_relaxed);
        }
    }

    task(user, 0);

    // Closed: a helper that gets in now leaves without touching the job. Then wait out
    // the ones already inside - they are finishing the last nodes, or finding none.
    m_open.store(false, std::memory_order_seq_cst);
    while (m_inFlight.load(std::memory_order_seq_cst) != 0) {
        cpuRelax();
    }
}

std::uint64_t Crew::helpOnce(std::uint32_t lane, std::uint64_t seen,
                             const std::atomic<bool>& stopping) noexcept {
    Bell& bell = m_bells.at(std::min(lane, kMaxLanes - 1));
    // A job this lane is in: one newer than `seen` that is wide enough to use it.
    const auto mine = [&](std::uint64_t now) {
        return now != seen && lane < m_width.load(std::memory_order_seq_cst);
    };
    std::uint64_t now = m_generation.load(std::memory_order_acquire);
    // Spin only between pieces this lane works in: a lane a narrow job leaves out goes
    // straight back to sleep instead of burning 50 us (P11-15).
    if (now == seen) {
        const auto until = std::chrono::steady_clock::now() + kSpin;
        std::uint32_t spins = 0;
        while (now == seen) {
            cpuRelax();
            now = m_generation.load(std::memory_order_acquire);
            if ((++spins & 63U) == 0 && std::chrono::steady_clock::now() >= until) {
                break;
            }
        }
    }
    while (!mine(now)) {
        // A newer generation that is not for this lane - a job too narrow for it, or
        // wakeAll's bump - is passed over.
        seen = now;
        if (stopping.load(std::memory_order_acquire)) {
            return seen;
        }
        const std::uint32_t rung = bell.rung.load(std::memory_order_seq_cst);
        bell.asleep.store(true, std::memory_order_seq_cst);
        now = m_generation.load(std::memory_order_seq_cst);
        if (!mine(now) && !stopping.load(std::memory_order_seq_cst)) {
            bell.rung.wait(rung, std::memory_order_seq_cst);
        }
        bell.asleep.store(false, std::memory_order_seq_cst);
        now = m_generation.load(std::memory_order_acquire);
        if (stopping.load(std::memory_order_acquire)) {
            return now;
        }
    }

    m_inFlight.fetch_add(1, std::memory_order_seq_cst);
    if (m_open.load(std::memory_order_seq_cst) && lane < m_width.load(std::memory_order_seq_cst)) {
        m_joins.fetch_add(1, std::memory_order_relaxed);
        if (readControlWord() != m_csr) {
            writeControlWord(m_csr);
        }
        const rt::ScopedRtSection realtime;
        m_task(m_user, lane);
    }
    m_inFlight.fetch_sub(1, std::memory_order_seq_cst);
    return now;
}

void Crew::wakeAll() noexcept {
    // A new generation with the job closed, and every bell rung: a sleeper wakes, finds
    // nothing to join, and reads its stop flag. Ringing (bumping) rather than only
    // notifying means a helper that was about to sleep cannot miss it.
    m_generation.fetch_add(1, std::memory_order_seq_cst);
    for (Bell& bell : m_bells) {
        bell.rung.fetch_add(1, std::memory_order_seq_cst);
        bell.rung.notify_all();
    }
}

} // namespace adx::graph
