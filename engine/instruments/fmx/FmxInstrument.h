// fmx: free FM (phase_20.5.md 4.5). The patch builder's free mode plays here.
//
// Eight operators, each with its own waveform (sine, band-limited saw, square,
// triangle and pulse from the shared mip-mapped tables, white noise, or a drawn wave of
// eight harmonics), ratio or fixed frequency, detune, level, ADSR and velocity. Any
// operator may modulate any other, itself included: an 8x8 matrix of depths.
//
// Operators run from 8 down to 1 each sample. A modulator with a higher number than
// its target is read as it is this sample; one with a lower or equal number (a loop,
// or self-feedback) is read one sample late, as the average of its last two outputs -
// the DX7's feedback rule, which keeps every loop stable. Phase modulation, as fm's:
// a source at full level and depth 1 moves its target by kFmModIndex turns.
//
// Each operator's "out" says how much of it is heard. The voice ends when every heard
// operator's envelope has.
#pragma once

#include <array>
#include <cstdint>

#include "engine/dsp/Envelope.h"
#include "engine/instruments/Instrument.h"
#include "engine/instruments/fmx/FmxParams.h"

namespace adx::instruments {

struct FmxVoice {
    std::array<float, kFmxOperators> phase;
    std::array<float, kFmxOperators> output;
    std::array<float, kFmxOperators> previous;
    std::array<float, kFmxOperators> level;
    std::array<dsp::Envelope, kFmxOperators> env;
    std::array<dsp::EnvelopeShape, kFmxOperators> shape;
    std::uint32_t noise;
    bool released;
    ModVoice mod;
};

class FmxInstrument final : public Instrument<FmxVoice> {
public:
    using Instrument::Instrument;

    [[nodiscard]] std::string_view typeName() const noexcept override {
        return "fmx";
    }

protected:
    void prepareInstrument(const graph::PrepareInfo& info) override;
    void startVoice(graph::Voice& voice, const graph::BlockEvent& event,
                    const graph::VoiceRender& render) noexcept override;
    bool renderVoice(graph::Voice& voice, std::span<float> left, std::span<float> right,
                     const graph::VoiceRender& render) noexcept override;
    [[nodiscard]] float portamentoSeconds(std::span<const float> params) const noexcept override;
    [[nodiscard]] std::uint8_t voiceMode(std::span<const float> params) const noexcept override;
    [[nodiscard]] bool glideAlways(std::span<const float> params) const noexcept override;
    void retriggerVoice(graph::Voice& voice, const graph::BlockEvent& event,
                        const graph::VoiceRender& render) noexcept override;
};

} // namespace adx::instruments
