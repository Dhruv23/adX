// Pre-sorted per-channel events, and the cursor that walks them.
//
// This is the fix for FINAL_PLAN §3.3 items 2 and 3. Iteration one scanned every note
// in the project on every callback to find the few that started in the block, then
// rescanned the resulting vector once per *frame*. Here the events are flattened and
// sorted once, on the main thread, when the snapshot is built; the audio thread keeps
// a cursor per track and walks forward from it. The amortised cost of a block is the
// number of events that actually occur in it (phase_3.md §4.5).
//
// POD only: this header is read by realtime code and travels inside a render
// snapshot.
#pragma once

#include <bit>
#include <cstdint>
#include <span>
#include <string_view>
#include <type_traits>

namespace adx::project {

/// Ordered so that sorting by (tick, kind) dispatches offs before ons at the same
/// tick: a note that ends exactly where the next begins frees its voice first, so a
/// monophonic line at full polyphony does not steal from itself. A lyric precedes its
/// note-on, so the voice that starts can find it; a glide follows it, so the voice it
/// moves exists.
enum class EventKind : std::uint8_t {
    NoteOff,
    Param,
    /// `endTick` is an index into Snapshot::lyrics. Strings never ride in an event
    /// (phase_4.md §4.0).
    Lyric,
    NoteOn,
    /// Moves the voice (noteId, instance) linearly from wherever its pitch offset is
    /// now to `value` cents, arriving at `endTick`. A curved slide or pitch curve is
    /// subdivided into a chain of these when the snapshot is built, so the audio thread
    /// only ever interpolates a straight line - and does so identically offline and
    /// realtime.
    PitchGlide,
};

/// One event on the arrangement timeline, in ticks.
///
/// Ticks, not samples: the same track serves any sample rate and any time source,
/// and the conversion happens per block through the source's own tempo map - which is
/// what lets two sources at two tempos schedule from one scheduler.
struct ScheduledEvent {
    std::int64_t tick{0};
    /// NoteOn only: where the matching NoteOff sits. A voice remembers it, which is
    /// how a loop wrap knows which voices would otherwise never be released.
    std::int64_t endTick{0};
    /// NoteOn/NoteOff: the model's NoteId. Param: the snapshot's parameter index.
    std::uint32_t noteId{0};
    /// The playlist item this event came from. A pattern placed twice plays the same
    /// NoteId twice; without this the two placements' note-offs would release each
    /// other's voices - iteration one's §3.3.4 defect, in a different costume.
    std::uint32_t instance{0};
    /// Param and PitchGlide: the value. NoteOn: the voice's seed as bits (seedValue),
    /// from the note itself (noteSeed), never its placement or ids: a recorded
    /// performance places new items, splits shared patterns and is reloaded with new
    /// ids, and still starts its oscillators where the live one did (P11-10).
    float value{0.0F};
    EventKind kind{EventKind::NoteOn};
    std::uint8_t pitch{0};
    std::uint8_t velocity{0};
    /// NoteOn/NoteOff: the note's MIDI channel (Note::part), for a 16-part `gm`.
    std::uint8_t part{0};
};

static_assert(std::is_trivially_copyable_v<ScheduledEvent>);

/// A note's seed from what it is: its pattern-local start, pitch and length (a
/// mini-notation note: its index in the cycle and pitch). Two identical notes share
/// one, which is harmless: they are one sound.
[[nodiscard]] constexpr std::uint32_t noteSeed(std::int64_t start, std::uint8_t pitch,
                                               std::int64_t length) noexcept {
    std::uint32_t h = 2166136261U;
    const auto mix = [&h](std::uint64_t v) {
        for (int i = 0; i < 8; ++i) {
            h = (h ^ static_cast<std::uint32_t>(v & 0xFFU)) * 16777619U;
            v >>= 8U;
        }
    };
    mix(static_cast<std::uint64_t>(start));
    mix(pitch);
    mix(static_cast<std::uint64_t>(length));
    return h == 0 ? 1U : h;
}

/// A NoteOn's seed, carried in `value` so the event stays 32 bytes.
[[nodiscard]] constexpr float seedValue(std::uint32_t seed) noexcept {
    return std::bit_cast<float>(seed);
}
[[nodiscard]] constexpr std::uint32_t seedOf(float value) noexcept {
    return std::bit_cast<std::uint32_t>(value);
}

/// A note-on's velocity scaled by a clip's gain: a session cell's, a pad press's, or a
/// placement's (PatternRef::gain). One function for all three, so a performance and the
/// arrangement it records into land on the same velocity. 0 stays 0 (a note-off).
[[nodiscard]] constexpr std::uint8_t scaledVelocity(std::uint8_t velocity, float gain) noexcept {
    if (velocity == 0 || gain == 1.0F) {
        return velocity;
    }
    const float scaled = (static_cast<float>(velocity) * gain) + 0.5F;
    if (scaled < 1.0F) {
        return 1;
    }
    return scaled >= 127.0F ? std::uint8_t{127} : static_cast<std::uint8_t>(scaled);
}
// The per-block walk touches every event in a block; two to a cache line.
static_assert(sizeof(ScheduledEvent) == 32);

/// One channel's events on the arrangement, sorted by (tick, kind, noteId, instance).
/// Immutable once published.
struct EventTrack {
    std::span<const ScheduledEvent> events;
    /// What this track's Lyric events index (phase_4.md §4.0). Per track rather than
    /// per snapshot because a track's events are cached across snapshots, and an index
    /// into a table that is rebuilt every time would not be.
    std::span<const std::string_view> lyrics;
};

/// Where a track's walk is, for one time source.
///
/// Separate from EventTrack because the track is immutable snapshot data and this is
/// audio-thread state: the snapshot owns one per track, zero-initialised, which is
/// "never positioned" - generations start at 1, so a fresh cursor always searches
/// once before it trusts itself.
struct EventCursor {
    std::uint32_t index{0};
    /// The index of the first event at or after the loop start, cached so a wrap is
    /// an assignment rather than a search.
    std::uint32_t loopIndex{0};
    std::uint64_t seekGeneration{0};
    std::uint64_t loopGeneration{0};
};

static_assert(std::is_trivially_copyable_v<EventCursor>);

} // namespace adx::project
