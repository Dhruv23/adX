// The audio node interface.
//
// Implementing an instrument or an effect is one class: prepare, process,
// latencySamples, reset (phase_3.md §9). Everything a node needs during process()
// arrives in the ProcessContext - its buffers, its events already filtered to this
// node and this block, its parameters already resolved to floats - so a node never
// parses, never looks anything up by string, never allocates, and never reads a
// clock it was not handed.
#pragma once

#include <atomic>
#include <cstdint>
#include <span>
#include <string_view>

#include "engine/graph/AudioRegion.h"
#include "engine/graph/PortSpec.h"
#include "engine/rt/BlockArena.h"
#include "engine/transport/TimeSource.h"

namespace adx::graph {

struct PrepareInfo {
    std::uint32_t sampleRate{48000};
    /// The largest `frames` process() will ever see. Size history buffers from this.
    std::uint32_t maxBlockFrames{2048};
    /// An offline render: no device is waiting, so a node that waits on something
    /// outside the process (a sandboxed plugin) may wait as long as it takes.
    bool offline{false};
};

/// What an instrument is told to do, at a sample offset within this call.
enum class BlockEventKind : std::uint8_t {
    NoteOff,
    NoteOn,
    /// Release every voice driven by `timeSource` - a stop, or a seek while playing.
    /// A release, never a cut (phase_3.md §4.11).
    ReleaseAll,
    /// The source wrapped its loop. Release the voices whose note-off lies at or
    /// beyond `endTick`, the loop end: they would otherwise never see it.
    LoopWrap,
    /// Glide the voice's pitch offset to `value` cents over `duration` samples.
    PitchGlide,
    /// `endTick` is the lyric's index in the snapshot's table, for the note that
    /// follows with the same (noteId, instance).
    Lyric,
    /// A live MIDI controller or program change on MIDI channel `part`: `pitch` is the
    /// controller number (kProgramChange for a program change), `velocity` its value.
    /// Only `gm` reads it (phase_12.md §4.7.5); MIDI learn handles the rest.
    Controller,
};

/// BlockEvent::pitch of a Controller event that is a program change.
inline constexpr std::uint8_t kProgramChange = 0xFF;

/// One event, positioned in the block. Built on the audio thread from the snapshot's
/// ScheduledEvents; the conversion from ticks to an offset has already happened.
///
/// No member initialisers: this comes from the per-callback arena, which hands out
/// only trivially constructible types. Every site that builds one value-initialises it.
struct BlockEvent {
    /// Frames from the start of this process() call.
    std::uint32_t offset;
    std::uint32_t noteId;
    std::uint32_t instance;
    std::uint32_t timeSource;
    /// NoteOn: the matching note-off's tick. LoopWrap: the loop end's tick.
    std::int64_t endTick;
    /// PitchGlide: the target, in cents from the note's pitch.
    float value;
    /// PitchGlide: samples until the target is reached; 0 is a jump.
    std::uint32_t duration;
    BlockEventKind kind;
    std::uint8_t pitch;
    std::uint8_t velocity;
    /// NoteOn: the MIDI channel, 0-15 - a note's `ch=`, or a live message's channel.
    /// Only a 16-part `gm` reads it.
    std::uint8_t part;
};

/// Sorted by offset. Dispatch is one advancing index over this, never a rescan.
using EventView = std::span<const BlockEvent>;

struct ProcessContext {
    /// THE CHECKPOINT (phase_3.md §4.3). The source driving this node, passed in.
    /// There is no global position to read instead, because there is not one.
    const transport::TimeSource& time;
    /// Planar, port-major: outputs[port * kPortChannels + channel]. Each is `frames`
    /// long. A node overwrites every output sample; nothing is pre-cleared for it.
    std::span<const std::span<float>> outputs;
    /// Same layout. An input port nothing is routed to is silence, not absent.
    std::span<const std::span<const float>> inputs;
    std::uint32_t frames{0};
    std::uint32_t sampleRate{48000};
    EventView events;
    /// This node's own parameters, in the order its kind defines. A slice of the
    /// snapshot's parameter storage, so a knob turn that arrived this block is already
    /// in it. An automated parameter holds its value at the first frame of this call.
    std::span<const float> params;
    /// Per-frame values of the automated parameters, indexed like `params`: `frames`
    /// values for a parameter automation moves in this call, null for one it does not.
    /// Empty altogether when no parameter of this node is automated, which is the
    /// common case and costs one size check. Use paramAt(). (Pointers rather than
    /// spans because the per-callback arena hands out only trivially constructible
    /// types, and std::span is not one.)
    ///
    /// Automation is a pure function of the arrangement's sample position, so a node
    /// that reads it per frame produces the same output whatever the block size
    /// (phase_4.md §4.0).
    std::span<const float* const> automation;
    /// Per-callback scratch. Reset before the first node runs; anything taken from it
    /// is gone next block.
    rt::BlockArena& arena;
    /// The project's tuning as an offset from A4 = 440 Hz, in cents. Instruments get it
    /// through ChannelNode's per-voice pitch; nothing else needs to read it.
    float tuningCents{0.0F};
    /// An audio track's clips, sorted by start (AudioRegion.h). Empty for every other
    /// node.
    std::span<const AudioRegion> regions{};
    /// A channel's launched audio cells (P11-9). Empty for every other node.
    std::span<const LaneAudio> laneAudio{};
    /// The device input, interleaved `inputChannels` wide, for the one audio track being
    /// monitored through its insert (phase_8.md §3.1, software monitoring). Empty for
    /// every other node.
    std::span<const float> input{};
    std::uint32_t inputChannels{0};
    /// One flag per time source (transport::kMaxTimeSources): a channel sets its voices'
    /// sources' flags after rendering them, so the session knows when a stopped clip's
    /// releases are over (phase_11.md §4.5). Null outside the scheduler.
    std::atomic<std::uint8_t>* sounding{nullptr};
};

/// Parameter `index` at frame `frame` of this call: the automated value when there is
/// one, the block value otherwise.
[[nodiscard]] inline float paramAt(const ProcessContext& context, std::uint32_t index,
                                   std::uint32_t frame) noexcept {
    if (index < context.automation.size() && context.automation[index] != nullptr) {
        return context.automation[index][frame];
    }
    return index < context.params.size() ? context.params[index] : 0.0F;
}

/// True when parameter `index` moves within this call.
[[nodiscard]] inline bool paramMoves(const ProcessContext& context, std::uint32_t index) noexcept {
    return index < context.automation.size() && context.automation[index] != nullptr;
}

class Node {
public:
    Node() = default;
    virtual ~Node() = default;

    Node(const Node&) = delete;
    Node& operator=(const Node&) = delete;
    Node(Node&&) = delete;
    Node& operator=(Node&&) = delete;

    /// Main thread. Called once, when the node first enters a graph. Allocate here.
    virtual void prepare(const PrepareInfo& info) = 0;

    /// AUDIO THREAD. No allocation, no locks, no exceptions, no unbounded work.
    virtual void process(ProcessContext& context) noexcept = 0;

    /// Main thread. Samples of latency this node introduces. PDC reads it when the
    /// graph is built; the audio thread never asks.
    [[nodiscard]] virtual std::uint32_t latencySamples() const noexcept {
        return 0;
    }

    /// Clears DSP state. Called only for nodes whose output depends on the timeline
    /// position; a reverb tail survives a seek (phase_3.md §4.11).
    virtual void reset() noexcept = 0;

    [[nodiscard]] virtual PortSpec ports() const noexcept = 0;

    /// AUDIO THREAD. A controller node's output for the parameter it drives
    /// (NodeStep::modulates), read right after process(). False for every other node.
    [[nodiscard]] virtual bool modulation(float& out) const noexcept {
        static_cast<void>(out);
        return false;
    }

    /// What the node profiler files this node's time under (bench/profile_nodes.py): an
    /// effect or instrument type, else the graph's plumbing. A static string.
    [[nodiscard]] virtual std::string_view profileName() const noexcept {
        return "graph";
    }
};

} // namespace adx::graph
