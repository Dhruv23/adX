// The render snapshot: an immutable, flattened projection of a Project that the audio
// thread renders from and never looks past.
//
// FINAL_PLAN §4's commit protocol: a command mutates the main-thread project, the
// builder flattens it into one of these, the engine publishes the pointer through a
// lock-free queue, and the audio thread swaps it in *between blocks* and hands the
// old one to the reaper. The audio thread never dereferences the Project.
//
// Every member is a span or a value. There is no std::string, std::vector or
// shared_ptr here - this header is compiled into realtime code - and the storage the
// spans point into is owned elsewhere, by whatever `lifetime` destroys.
//
// Two members are written by the audio thread after publication, and both are
// documented as such: the event cursors, which are where each track's walk has got
// to, and the parameter values, which knob turns update in place without a rebuild.
// Neither is ever touched by the main thread once the snapshot is published.
#pragma once

#include <cstdint>
#include <span>

#include "engine/core/Curve.h"
#include "engine/core/TempoMath.h"
#include "engine/format/audio/SampleView.h"
#include "engine/graph/RenderGraph.h"
#include "engine/midi/MidiLearn.h"
#include "engine/midi/MidiRouter.h"
#include "engine/project/EventTrack.h"
#include "engine/project/Knot.h"
#include "engine/project/ParamRef.h"
#include "engine/rt/Reaper.h"

namespace adx::project {

/// Where a ParamRef's value lives in Snapshot::params. Sorted by ref, so the audio
/// thread finds a knob turn's target by binary search rather than by comparing paths.
struct ParamSlot {
    ParamRef ref;
    std::uint32_t index{0};
};

struct AutomationPoint {
    std::int64_t tick{0};
    float value{0.0F};
    core::Curve curve;
};

/// One automation clip or clip envelope as placed on the arrangement: absolute ticks,
/// a target already resolved to a parameter index, its breakpoints, and the straight-
/// line chain they compile to. The lane applies in [startTick, endTick); outside it
/// the parameter has its base value.
struct AutomationLane {
    std::uint32_t paramIndex{graph::kNone};
    std::int64_t startTick{0};
    std::int64_t endTick{0};
    std::span<const AutomationPoint> points;
    /// What the audio thread evaluates: `points` with every curved segment subdivided
    /// into lines (CurveCompile.h), absolute ticks.
    std::span<const Knot> knots;

    /// The lane's value at `tick`, held flat outside its first and last points. The
    /// same rule AutomationClip::valueAt uses on the main thread.
    [[nodiscard]] float valueAt(std::int64_t tick) const noexcept;
};

/// One filled session cell as the audio thread plays it (phase_11.md §4.4): the
/// pattern's notes for the track's channel, in the pattern's own ticks from 0.
struct SessionClip {
    std::uint32_t track{0};
    std::uint32_t row{0};
    std::uint32_t channel{0};
    EventTrack events;
    /// The loop length in ticks.
    std::int64_t length{0};
    bool loop{true};
    bool legato{false};
    /// session::LaunchQuantize, already resolved (never Global).
    std::uint8_t quantize{0};
    /// session::FollowAction.
    std::uint8_t follow{0};
    std::uint8_t followRepeats{1};
    float gain{1.0F};
    /// An audio cell's sample (P11-9), pinned by the snapshot; null for a pattern cell.
    /// It plays from its start on the clip's own time source, silent until decoded.
    const format::SampleHandle* audio{nullptr};
};

struct Snapshot {
    /// The CommandStack revision this was built from.
    std::uint64_t revision{0};
    std::uint32_t sampleRate{48000};
    /// The project's TUNING as an offset from A4 = 440 Hz, in cents: what every channel
    /// adds to its pitch (P4-3).
    float tuningCents{0.0F};

    core::TempoView tempo;

    /// One track per channel that plays notes, in the order the render graph's steps
    /// name them.
    std::span<const EventTrack> eventTracks;
    /// Audio thread state: one cursor per track, for the source that drives it.
    std::span<EventCursor> cursors;
    /// The ChannelId of each event track: where an audition note goes (Audition.h).
    std::span<const std::uint32_t> trackChannels;

    std::span<const AutomationLane> automation;

    /// One table per audio track the graph plays (AudioRegion.h), indexed by
    /// NodeStep::audioTrack. Rebuilt with every snapshot: it is small, and its sample
    /// positions depend on the tempo map.
    std::span<const graph::AudioTrackTable> audioTracks;
    /// The audio table whose node hears the device input: the track armed with
    /// software monitoring (SnapshotBuilder::setMonitor), or kNone.
    std::uint32_t monitorTable{graph::kNone};

    graph::RenderGraph graph;

    /// Audio thread state after publication: every resolved parameter value. A knob
    /// turn writes here through the message queue; structural edits rebuild. An
    /// automated parameter's entry is rewritten at the top of every piece with its
    /// value at that frame.
    std::span<float> params;
    /// The values automation returns a parameter to when no lane covers it: the model's
    /// value, plus knob turns. Same layout as `params`; written only by knob turns.
    std::span<float> paramBase;
    std::span<const ParamSlot> paramIndex;

    /// Which lanes drive each parameter, compressed: the lanes of parameter p are
    /// paramLanes[paramLaneStart[p] .. paramLaneStart[p + 1]), in priority order - a
    /// later lane wins where two overlap. paramLaneStart has params.size() + 1 entries,
    /// or none when nothing is automated.
    std::span<const std::uint32_t> paramLaneStart;
    std::span<const std::uint32_t> paramLanes;

    /// The project's MIDI input routes, compiled; empty means "every input plays the
    /// selected channel" (EngineCore's own route).
    std::span<const midi::MidiRoute> midiRoutes;
    /// Learned controls, compiled: device names resolved to slots.
    std::span<const midi::CompiledBinding> midiBindings;

    /// The session (phase_11.md §4.4): its filled cells sorted by (track, row), the
    /// grid's size, each row's scene tempo (0: none), each track's stop-on-empty, and
    /// the bar the launch grid counts in (the meter at tick 0).
    std::span<const SessionClip> sessionClips;
    std::uint32_t sessionTracks{0};
    std::uint32_t sessionRows{0};
    std::span<const double> sceneTempo;
    std::span<const std::uint8_t> trackStopOnEmpty;
    std::span<const std::uint32_t> sessionChannels;
    std::int64_t sessionBarTicks{3840 * 4};
    /// The project seed's share in a Random follow action.
    std::uint32_t sessionSeed{0};
    /// The global launch quantize (session::LaunchQuantize, never Global): where a
    /// scene's tempo takes over.
    std::uint8_t sessionQuantize{4};

    /// The cell at (track, row), or null. Binary search: a handful of cells per track.
    [[nodiscard]] const SessionClip* sessionClip(std::uint32_t track,
                                                 std::uint32_t row) const noexcept;

    /// What the reaper destroys when this snapshot retires: the storage that owns
    /// every span above, on the main thread. The audio thread copies it into the
    /// reaper and never calls it.
    rt::Retired lifetime;

    /// The index of `ref` in `params`, or graph::kNone when the snapshot has no such
    /// parameter - the entity was deleted after the knob was grabbed.
    [[nodiscard]] std::uint32_t findParam(ParamRef ref) const noexcept;

    /// True when any of params [first, first + count) has a lane. O(1).
    [[nodiscard]] bool anyAutomated(std::uint32_t first, std::uint32_t count) const noexcept {
        if (paramLaneStart.empty() || first + count >= paramLaneStart.size()) {
            return false;
        }
        return paramLaneStart[first + count] != paramLaneStart[first];
    }
};

/// The order ParamSlot is sorted in.
[[nodiscard]] bool paramRefLess(const ParamRef& lhs, const ParamRef& rhs) noexcept;

} // namespace adx::project
