#include "engine/transport/TimeSource.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <utility>

namespace adx::transport {
namespace {

// The map a source uses before any snapshot has bound it: 120 bpm from tick 0, the
// same default a new TempoMap has. Constant, so borrowing it is always safe.
constexpr std::array<core::TempoEvent, 1> kDefaultTempoEvents{
    core::TempoEvent{.at = core::Ticks{0}, .bpm = 120.0, .ramp = false}};
constexpr std::array<double, 1> kDefaultCumSeconds{0.0};

constexpr std::int64_t kNoBoundary = std::numeric_limits<std::int64_t>::max();

[[nodiscard]] bool sameTempo(const core::TempoView& lhs, const core::TempoView& rhs) noexcept {
    if (lhs.events.size() != rhs.events.size()) {
        return false;
    }
    for (std::size_t i = 0; i < lhs.events.size(); ++i) {
        if (!(lhs.events[i] == rhs.events[i])) {
            return false;
        }
    }
    return std::ranges::equal(lhs.rates, rhs.rates);
}

} // namespace

TimeSource::TimeSource() noexcept
    : m_tempo{.events = kDefaultTempoEvents, .cumSeconds = kDefaultCumSeconds} {
    recomputeNextTempoChange();
}

void TimeSource::reset() noexcept {
    m_tempo = core::TempoView{.events = kDefaultTempoEvents, .cumSeconds = kDefaultCumSeconds};
    m_sampleRate = 48000;
    m_positionSamples = 0;
    m_fraction = 0;
    m_state = PlayState::Stopped;
    m_loop = LoopRegion{};
    m_step = core::kRateOne;
    m_nextRate = 0;
    m_loopStartSamples = 0;
    m_loopEndSamples = 0;
    ++m_seekGeneration;
    ++m_loopGeneration;
    m_hasPendingSeek = false;
    m_hasPendingState = false;
    m_hasPendingLoop = false;
    m_hasPendingRate = false;
    m_wasRolling = false;
    recomputeNextTempoChange();
    publish();
}

void TimeSource::bindTempo(core::TempoView tempo, std::uint32_t sampleRate) noexcept {
    if (!tempo.valid() || sampleRate == 0) {
        return;
    }
    const bool sameMap = sameTempo(m_tempo, tempo) && sampleRate == m_sampleRate;
    if (sameMap) {
        // Same content, different storage: a new snapshot that did not touch tempo.
        // Just follow the pointer - moving the position here would make every
        // unrelated edit nudge the playhead by a rounding error.
        m_tempo = tempo;
        return;
    }

    // Keep the musical position, not the sample count: after a tempo edit, "bar 17"
    // is what the user is listening to, and it must stay bar 17.
    const core::Ticks here = positionTicks();
    m_tempo = tempo;
    m_sampleRate = sampleRate;
    m_positionSamples = samplesAt(here);
    m_fraction = 0;
    ++m_seekGeneration;
    recomputeLoopSamples();
    recomputeNextTempoChange();
    seatRate();
}

void TimeSource::requestSeek(core::Ticks at) noexcept {
    m_hasPendingSeek = true;
    m_pendingSeekIsSamples = false;
    m_pendingSeekIsFixed = false;
    m_pendingSeek = at;
}

void TimeSource::requestSeekSamples(std::int64_t at) noexcept {
    m_hasPendingSeek = true;
    m_pendingSeekIsSamples = true;
    m_pendingSeekIsFixed = false;
    m_pendingSeekSamples = at;
}

void TimeSource::requestSeekFixed(std::int64_t at) noexcept {
    m_hasPendingSeek = true;
    m_pendingSeekIsSamples = false;
    m_pendingSeekIsFixed = true;
    m_pendingSeekFixed = at;
}

void TimeSource::requestState(PlayState state) noexcept {
    m_hasPendingState = true;
    m_pendingState = state;
}

void TimeSource::requestLoop(LoopRegion loop) noexcept {
    m_hasPendingLoop = true;
    m_pendingLoop = loop;
}

void TimeSource::requestRate(double rate) noexcept {
    // A rate of zero or below is a stop by another name, and a stop has its own
    // request. Clamped rather than rejected: this arrives from a UI knob.
    m_hasPendingRate = true;
    m_pendingStep = core::rateStep(rate > 0.0 ? rate : 1.0);
}

BlockTransition TimeSource::beginBlock() noexcept {
    BlockTransition transition;
    const bool rollingBefore = m_wasRolling;

    if (m_hasPendingRate) {
        m_hasPendingRate = false;
        m_step = m_pendingStep;
    }
    if (m_hasPendingLoop) {
        m_hasPendingLoop = false;
        m_loop = m_pendingLoop;
        recomputeLoopSamples();
    }
    if (m_hasPendingSeek) {
        m_hasPendingSeek = false;
        transition.seeked = true;
        transition.wasRollingBeforeSeek = isRolling(m_state);
        if (m_pendingSeekIsFixed) {
            // Floor and remainder, for a negative position too.
            m_positionSamples = m_pendingSeekFixed >> core::kRateFractionBits;
            m_fraction = m_pendingSeekFixed - (m_positionSamples * core::kRateOne);
        } else {
            m_positionSamples =
                m_pendingSeekIsSamples ? m_pendingSeekSamples : samplesAt(m_pendingSeek);
            m_fraction = 0;
        }
        ++m_seekGeneration;
        recomputeNextTempoChange();
        seatRate();
    }
    if (m_hasPendingState) {
        m_hasPendingState = false;
        m_state = m_pendingState;
    }

    const bool rollingNow = isRolling(m_state);
    transition.stopped = rollingBefore && !rollingNow;
    transition.started = !rollingBefore && rollingNow;
    m_wasRolling = rollingNow;
    return transition;
}

std::uint32_t TimeSource::framesToNextBoundary(std::uint32_t frames) const noexcept {
    if (!rolling() || frames == 0) {
        return frames;
    }

    std::int64_t boundary = kNoBoundary;
    if (m_loop.active() && m_positionSamples < m_loopEndSamples) {
        boundary = m_loopEndSamples;
    }
    if (m_nextTempoChangeSamples > m_positionSamples && m_nextTempoChangeSamples < boundary) {
        boundary = m_nextTempoChangeSamples;
    }
    std::int64_t needed = std::numeric_limits<std::int64_t>::max();
    if (boundary != kNoBoundary) {
        // Output frames until the source's own position reaches the boundary.
        needed = frameOfSample(boundary);
    }
    if (m_nextRate < m_tempo.rates.size()) {
        // A recorded rate change takes effect on the frame the position reaches its
        // anchor, exactly - the frame the live rate changed on.
        const std::int64_t distance = rateAnchor(m_nextRate) - positionFixed();
        needed = std::min(needed, distance > 0 ? (distance + m_step - 1) / m_step : 1);
    }
    if (needed == std::numeric_limits<std::int64_t>::max()) {
        return frames;
    }
    needed = std::max<std::int64_t>(needed, 1);
    return std::cmp_less(needed, frames) ? static_cast<std::uint32_t>(needed) : frames;
}

bool TimeSource::advance(std::uint32_t frames) noexcept {
    if (!rolling() || frames == 0) {
        return false;
    }

    const std::int64_t before = m_positionSamples;
    if (m_step == core::kRateOne) {
        m_positionSamples += frames;
    } else {
        const std::int64_t total = m_fraction + (static_cast<std::int64_t>(frames) * m_step);
        m_positionSamples += total >> core::kRateFractionBits;
        m_fraction = total & (core::kRateOne - 1);
    }

    bool wrapped = false;
    if (m_loop.active() && before < m_loopEndSamples && m_positionSamples >= m_loopEndSamples) {
        // Not a seek: the generation is untouched, so voices sustain and the cursors
        // jump to their cached loop-start position without searching (§4.11).
        m_positionSamples = m_loopStartSamples + (m_positionSamples - m_loopEndSamples);
        wrapped = true;
        recomputeNextTempoChange();
        seatRate();
    } else if (m_positionSamples >= m_nextTempoChangeSamples) {
        recomputeNextTempoChange();
    }
    while (!wrapped && m_nextRate < m_tempo.rates.size() &&
           positionFixed() >= rateAnchor(m_nextRate)) {
        m_step = m_tempo.rates[m_nextRate].step;
        ++m_nextRate;
    }
    return wrapped;
}

core::Ticks TimeSource::positionTicks() const noexcept {
    return m_tempo.toTicks(core::Samples{m_positionSamples}, m_sampleRate);
}

void TimeSource::publish() noexcept {
    m_publishedTicks.store(positionTicks().value, std::memory_order_release);
    m_publishedSamples.store(m_positionSamples, std::memory_order_release);
    m_publishedState.store(static_cast<std::uint8_t>(m_state), std::memory_order_release);
}

void TimeSource::recomputeLoopSamples() noexcept {
    if (m_loop.active()) {
        m_loopStartSamples = samplesAt(m_loop.start);
        m_loopEndSamples = samplesAt(m_loop.end);
    } else {
        m_loopStartSamples = 0;
        m_loopEndSamples = 0;
    }
    ++m_loopGeneration;
}

std::int64_t TimeSource::rateAnchor(std::size_t index) const noexcept {
    const core::RateEvent& event = m_tempo.rates[index];
    if (event.sampleRate == m_sampleRate || event.sampleRate == 0) {
        return event.anchor;
    }
    // Recorded at another rate: the same moment, to the nearest fixed-point unit.
    return static_cast<std::int64_t>(
        std::llround(static_cast<double>(event.anchor) * static_cast<double>(m_sampleRate) /
                     static_cast<double>(event.sampleRate)));
}

void TimeSource::seatRate() noexcept {
    const std::span<const core::RateEvent> rates = m_tempo.rates;
    if (rates.empty()) {
        m_nextRate = 0;
        return;
    }
    const std::int64_t here = positionFixed();
    std::size_t next = 0;
    while (next < rates.size() && rateAnchor(next) <= here) {
        ++next;
    }
    m_step = next == 0 ? core::kRateOne : rates[next - 1].step;
    m_nextRate = next;
}

void TimeSource::recomputeNextTempoChange() noexcept {
    const core::Ticks here = positionTicks();
    const core::Ticks sentinel{std::numeric_limits<std::int64_t>::max()};
    const core::Ticks next = m_tempo.nextChangeAfter(here, sentinel);
    m_nextTempoChangeSamples = next == sentinel ? kNoBoundary : samplesAt(next);
}

} // namespace adx::transport
