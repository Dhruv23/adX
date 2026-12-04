// The tick <-> seconds <-> samples arithmetic, over borrowed arrays.
//
// Split out of TempoMap so that the main thread and the audio thread run *the same
// code* to place a note. TempoMap owns std::vectors and rebuilds its prefix sums on
// edit, which is right for the model and banned below the callback; a TempoView is
// two spans over data somebody else owns - the TempoMap on the main thread, the
// render snapshot's arena on the audio thread - and every conversion either side
// makes goes through the functions declared here.
//
// That is not tidiness. Phase 3's offline render has to match its realtime capture
// bit for bit (phase_3.md §4.10), and a second, "equivalent" implementation of
// toSamples on the audio side is exactly the kind of thing that agrees to within a
// sample on every test anyone thought to write and then disagrees on a tempo ramp.
//
// Includes nothing the realtime ban list forbids.
#pragma once

#include <cstddef>
#include <cstdint>
#include <span>

#include "engine/core/Time.h"

namespace adx::core {

/// A time source's position and rate are fixed point with this many fraction bits:
/// a position is samples * kRateOne plus a fraction, and a rate is the step a source
/// moves per output frame. Integer arithmetic, so where a source is after N frames does
/// not depend on how those frames were split into blocks (P11-11).
inline constexpr int kRateFractionBits = 20;
inline constexpr std::int64_t kRateOne = std::int64_t{1} << kRateFractionBits;

/// The step for a rate, as a source takes it. 1.0 is exactly kRateOne.
[[nodiscard]] constexpr std::int64_t rateStep(double rate) noexcept {
    const double scaled = rate * static_cast<double>(kRateOne);
    const auto step = static_cast<std::int64_t>(scaled + (scaled >= 0.0 ? 0.5 : -0.5));
    return step > 0 ? step : kRateOne;
}

/// A rate change a recorded performance played (P11-11). From the exact position
/// `anchor` (fixed point, at `sampleRate`) the arrangement moves `step` per output
/// frame, until the next one. Sample-anchored rather than tick-anchored, because the
/// live rate changed at a block's first frame, which is a sample, not a tick.
struct RateEvent {
    std::int64_t anchor{0};
    std::int64_t step{kRateOne};
    std::uint32_t sampleRate{48000};

    [[nodiscard]] friend bool operator==(const RateEvent&, const RateEvent&) noexcept = default;
};

/// A tempo change. `ramp` means the tempo travels linearly in the tick domain from
/// here to the next event's bpm; without a next event a ramp is held constant,
/// because there is nothing to ramp toward.
struct TempoEvent {
    Ticks at;
    double bpm{120.0};
    bool ramp{false};

    [[nodiscard]] friend bool operator==(const TempoEvent&, const TempoEvent&) noexcept = default;
};

struct MeterEvent {
    Ticks at;
    std::uint16_t numerator{4};
    std::uint16_t denominator{4};

    [[nodiscard]] friend bool operator==(const MeterEvent&, const MeterEvent&) noexcept = default;
};

/// One bar of a meter, in ticks. A zero numerator counts as one beat.
[[nodiscard]] constexpr std::int64_t barTicks(const MeterEvent& meter) noexcept {
    return ticksPerBeat(meter.denominator) *
           (meter.numerator > 0 ? static_cast<std::int64_t>(meter.numerator) : 1);
}

/// The start of the bar containing `at`, counting bars from the meter change `meter`.
/// Bars restart at every meter change, so a change part-way through a bar starts a
/// fresh bar there. The piano roll's bar lines and its Cut tool both read this.
[[nodiscard]] constexpr std::int64_t barStartIn(const MeterEvent& meter, std::int64_t at) noexcept {
    const std::int64_t bar = barTicks(meter);
    const std::int64_t offset = at - meter.at.value;
    const std::int64_t bars = offset >= 0 ? offset / bar : -(((-offset) + bar - 1) / bar);
    return meter.at.value + (bars * bar);
}

/// Tempo bounds. Not taste - arithmetic: below kMinBpm a segment's length overflows
/// anything useful, and above kMaxBpm a tick is shorter than a sample at 48 kHz, at
/// which point toTicks(toSamples(t)) stops being an identity.
inline constexpr double kMinBpm = 1.0;
inline constexpr double kMaxBpm = 999.0;

/// The highest tempo at which tick-to-sample conversion still round-trips exactly,
/// for a given rate: one tick has to be at least one sample long.
[[nodiscard]] constexpr double maxExactBpm(std::uint32_t sampleRate) noexcept {
    return (static_cast<double>(sampleRate) * 60.0) / static_cast<double>(kPpq);
}

/// A read-only tempo map: the events and the seconds elapsed at the start of each.
///
/// `cumSeconds[i]` is the wall-clock time at `events[i].at`. Both spans have the same
/// length and at least one element, at tick 0 - which is what TempoMap guarantees
/// and what every function below assumes rather than re-checks.
///
/// Every member is noexcept and allocation-free: binary search over `events`, then
/// closed-form arithmetic.
struct TempoView {
    std::span<const TempoEvent> events;
    std::span<const double> cumSeconds;
    /// Sorted by anchor. Empty for anything but an arrangement that recorded rates.
    std::span<const RateEvent> rates{};

    [[nodiscard]] bool valid() const noexcept {
        return !events.empty() && events.size() == cumSeconds.size();
    }

    /// The index of the segment containing `at`.
    [[nodiscard]] std::size_t segmentAt(Ticks at) const noexcept;

    [[nodiscard]] double bpmAt(Ticks at) const noexcept;

    /// Wall-clock seconds elapsed from tick 0 to `at`. Negative ticks extrapolate
    /// backwards through the first segment's tempo, which is what a count-in needs.
    [[nodiscard]] double secondsAt(Ticks at) const noexcept;
    [[nodiscard]] Ticks ticksAtSeconds(double seconds) const noexcept;

    /// Rounds to the nearest frame, once, at the end - so where a note lands is a
    /// function of its tick and the rate and nothing else.
    [[nodiscard]] Samples toSamples(Ticks at, std::uint32_t sampleRate) const noexcept;
    [[nodiscard]] Ticks toTicks(Samples at, std::uint32_t sampleRate) const noexcept;

    /// The tick of the first tempo event strictly after `at`, or `fallback` when there
    /// is none. The scheduler splits a block here.
    [[nodiscard]] Ticks nextChangeAfter(Ticks at, Ticks fallback) const noexcept;
};

/// Fills `cumSeconds` for `events`. `cumSeconds.size()` must equal `events.size()`.
/// The one place a segment's duration is integrated.
void computeCumulativeSeconds(std::span<const TempoEvent> events,
                              std::span<double> cumSeconds) noexcept;

} // namespace adx::core
