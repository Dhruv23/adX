// A channel's notes, also sent to a MIDI output (phase_20.5.md 4.2): the FM-1
// instrument plays on adX's dx7 engine, on the device, or both. Same rules as the
// midiout instrument: note-ons remembered until their note-off, a stop or a loop wrap
// releases what its time source started, and everything is released when the port or
// channel changes.
#pragma once

#include <array>
#include <cstdint>
#include <span>

#include "engine/graph/nodes/ChannelNode.h"

namespace adx::instruments {

class NoteForward {
public:
    /// Audio thread. Forward `events` (offsets from `block`) to output slot `port`
    /// (-1: off) on MIDI channel `channel` (0-15).
    void process(std::span<const graph::BlockEvent> events, std::uint64_t block, int port,
                 int channel, bool releaseAll) noexcept;

    [[nodiscard]] std::uint32_t held() const noexcept {
        return m_count;
    }

private:
    struct Held {
        std::uint32_t noteId{0};
        std::uint32_t instance{0};
        std::uint32_t source{0};
        std::int64_t endTick{0};
        std::uint8_t key{0};
    };
    static constexpr std::size_t kMaxHeld = 128;

    void send(std::uint64_t frame, std::uint8_t status, std::uint8_t data1,
              std::uint8_t data2) const noexcept;
    void release(std::size_t index, std::uint64_t frame) noexcept;
    void releaseEverything(std::uint64_t frame) noexcept;

    std::array<Held, kMaxHeld> m_held{};
    std::uint32_t m_count{0};
    int m_port{-1};
    int m_channel{0};
};

} // namespace adx::instruments
