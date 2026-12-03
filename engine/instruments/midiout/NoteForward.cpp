#include "engine/instruments/midiout/NoteForward.h"

#include <algorithm>
#include <utility>

#include "engine/midi/LiveOutputs.h"
#include "engine/midi/MidiOutput.h"

namespace adx::instruments {

void NoteForward::send(std::uint64_t frame, std::uint8_t status, std::uint8_t data1,
                       std::uint8_t data2) const noexcept {
    if (m_port < 0 || std::cmp_greater_equal(m_port, midi::kLiveOutputSlots)) {
        return;
    }
    midi::MidiOutput* output = midi::liveOutputs()
                                   .outputs.at(static_cast<std::size_t>(m_port))
                                   .load(std::memory_order_acquire);
    if (output == nullptr) {
        return;
    }
    midi::OutMessage message{.streamFrame = frame, .bytes = {}, .size = 3};
    message.bytes[0] = status;
    message.bytes[1] = data1;
    message.bytes[2] = data2;
    static_cast<void>(output->push(message));
}

void NoteForward::release(std::size_t index, std::uint64_t frame) noexcept {
    send(frame, static_cast<std::uint8_t>(0x80U | static_cast<unsigned>(m_channel)),
         m_held.at(index).key, 0);
    m_held.at(index) = m_held.at(m_count - 1);
    --m_count;
}

void NoteForward::releaseEverything(std::uint64_t frame) noexcept {
    while (m_count > 0) {
        release(m_count - 1, frame);
    }
}

void NoteForward::process(std::span<const graph::BlockEvent> events, std::uint64_t block, int port,
                          int channel, bool releaseAll) noexcept {
    const int clampedPort = std::clamp(port, -1, static_cast<int>(midi::kLiveOutputSlots) - 1);
    const int clampedChannel = std::clamp(channel, 0, 15);
    if (releaseAll || clampedPort != m_port || clampedChannel != m_channel) {
        releaseEverything(block);
        m_port = clampedPort;
        m_channel = clampedChannel;
    }
    if (m_port < 0) {
        return;
    }
    const auto on = static_cast<std::uint8_t>(0x90U | static_cast<unsigned>(m_channel));
    for (const graph::BlockEvent& e : events) {
        const std::uint64_t at = block + e.offset;
        switch (e.kind) {
        case graph::BlockEventKind::NoteOn:
            if (m_count < kMaxHeld) {
                m_held.at(m_count++) = Held{.noteId = e.noteId,
                                            .instance = e.instance,
                                            .source = e.timeSource,
                                            .endTick = e.endTick,
                                            .key = e.pitch};
                send(at, on, e.pitch, std::max<std::uint8_t>(e.velocity, 1));
            }
            break;
        case graph::BlockEventKind::NoteOff:
            for (std::size_t i = 0; i < m_count; ++i) {
                if (m_held.at(i).noteId == e.noteId && m_held.at(i).instance == e.instance) {
                    release(i, at);
                    break;
                }
            }
            break;
        case graph::BlockEventKind::ReleaseAll:
            for (std::size_t i = m_count; i-- > 0;) {
                if (m_held.at(i).source == e.timeSource) {
                    release(i, at);
                }
            }
            break;
        case graph::BlockEventKind::LoopWrap:
            for (std::size_t i = m_count; i-- > 0;) {
                if (m_held.at(i).source == e.timeSource && m_held.at(i).endTick >= e.endTick) {
                    release(i, at);
                }
            }
            break;
        case graph::BlockEventKind::PitchGlide:
        case graph::BlockEventKind::Lyric:
        case graph::BlockEventKind::Controller:
            break;
        }
    }
}

} // namespace adx::instruments
