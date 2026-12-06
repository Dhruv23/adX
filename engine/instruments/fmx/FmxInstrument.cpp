#include "engine/instruments/fmx/FmxInstrument.h"

#include <algorithm>
#include <cmath>

#include "engine/dsp/Math.h"
#include "engine/dsp/WaveTable.h"
#include "engine/instruments/fm/FmInstrument.h"

namespace adx::instruments {
namespace {

using O = FmxOpParam;

[[nodiscard]] float opParam(const graph::VoiceRender& render, std::uint32_t o, O field) noexcept {
    return render.param(fmxOpParam(o, field));
}

[[nodiscard]] FmxWave waveOf(const graph::VoiceRender& render, std::uint32_t o) noexcept {
    const int w = static_cast<int>(dsp::floorExact(opParam(render, o, O::Wave) + 0.5F));
    return static_cast<FmxWave>(std::clamp(w, 0, static_cast<int>(FmxWave::Drawn)));
}

/// White noise in -1..1 (xorshift32).
[[nodiscard]] float nextNoise(std::uint32_t& state) noexcept {
    state ^= state << 13U;
    state ^= state >> 17U;
    state ^= state << 5U;
    return (static_cast<float>(state >> 8U) * (2.0F / 16777216.0F)) - 1.0F;
}

/// Everything about one operator that holds for a whole render call.
struct OpSetup {
    FmxWave wave{FmxWave::Sine};
    float ratio{1.0F};
    float fixedHz{0.0F};
    float out{0.0F};
    float width{0.5F};
    std::array<float, kFmxHarmonics> harmonics{};
    std::array<float, kFmxOperators> depth{};
    bool runs{false};
};

} // namespace

void FmxInstrument::prepareInstrument(const graph::PrepareInfo& /*info*/) {
    // The shared tables are built on the main thread, before any audio-thread read.
    static_cast<void>(dsp::builtinWaveTable(dsp::Waveform::Saw));
    static_cast<void>(dsp::builtinWaveTable(dsp::Waveform::Square));
    static_cast<void>(dsp::builtinWaveTable(dsp::Waveform::Triangle));
}

float FmxInstrument::portamentoSeconds(std::span<const float> params) const noexcept {
    const auto at = static_cast<std::uint32_t>(FmxParam::Glide);
    return at < params.size() ? std::max(0.0F, params[at]) : 0.0F;
}

std::uint8_t FmxInstrument::voiceMode(std::span<const float> params) const noexcept {
    return static_cast<std::uint8_t>(modVoiceMode(params, kFmxMod));
}

bool FmxInstrument::glideAlways(std::span<const float> params) const noexcept {
    return modGlideAlways(params, kFmxMod);
}

void FmxInstrument::retriggerVoice(graph::Voice& voice, const graph::BlockEvent& /*event*/,
                                   const graph::VoiceRender& render) noexcept {
    FmxVoice& state = stateOf(voice);
    state.released = false;
    for (std::uint32_t o = 0; o < kFmxOperators; ++o) {
        state.env[o].trigger(state.shape[o], sampleRate());
    }
    modRetrigger(state.mod, render, kFmxMod);
}

void FmxInstrument::startVoice(graph::Voice& voice, const graph::BlockEvent& /*event*/,
                               const graph::VoiceRender& render) noexcept {
    FmxVoice& state = stateOf(voice);
    const std::uint32_t seed = modVoiceSeed(voice);
    modStart(state.mod, voice, render, kFmxMod, seed,
             static_cast<double>(voice.startedAt) / static_cast<double>(sampleRate()));
    const float velocity = static_cast<float>(voice.velocity) / 127.0F;
    for (std::uint32_t o = 0; o < kFmxOperators; ++o) {
        state.phase[o] = 0.0F;
        state.output[o] = 0.0F;
        state.previous[o] = 0.0F;
        const float sensitivity = std::clamp(opParam(render, o, O::Velocity), 0.0F, 1.0F);
        state.level[o] = std::clamp(opParam(render, o, O::Level), 0.0F, 1.0F) *
                         (1.0F - sensitivity + (sensitivity * velocity));
        dsp::EnvelopeShape& shape = state.shape[o];
        shape.attackSeconds = opParam(render, o, O::Attack);
        shape.decaySeconds = opParam(render, o, O::Decay);
        shape.sustain = opParam(render, o, O::Sustain);
        shape.releaseSeconds = opParam(render, o, O::Release);
        state.env[o].reset();
        state.env[o].trigger(shape, sampleRate());
    }
    state.noise = seed | 1U;
    state.released = false;
    voice.level = 0.0F;
}

// NOLINTNEXTLINE(readability-function-size) - one voice: eight operators through a matrix.
bool FmxInstrument::renderVoice(graph::Voice& voice, std::span<float> left, std::span<float> right,
                                const graph::VoiceRender& render) noexcept {
    FmxVoice& state = stateOf(voice);
    if (voice.phase == graph::VoicePhase::Released && !state.released) {
        state.released = true;
        for (std::uint32_t o = 0; o < kFmxOperators; ++o) {
            state.env[o].release(state.shape[o], sampleRate());
        }
    }
    modBegin(state.mod, voice, render, kFmxMod);
    dsp::ModFrame scratch;
    const float inverseRate = 1.0F / static_cast<float>(sampleRate());

    std::array<OpSetup, kFmxOperators> ops{};
    int heard = 0;
    for (std::uint32_t o = 0; o < kFmxOperators; ++o) {
        OpSetup& op = ops[o];
        op.wave = waveOf(render, o);
        const float detune = dsp::centsToRatio(opParam(render, o, O::Detune));
        if (opParam(render, o, O::Fixed) >= 0.5F) {
            op.fixedHz = opParam(render, o, O::Freq) * detune;
        } else {
            op.ratio = opParam(render, o, O::Ratio) * detune;
        }
        op.out = std::clamp(opParam(render, o, O::Out), 0.0F, 1.0F);
        op.width = std::clamp(opParam(render, o, O::Width), 0.05F, 0.95F);
        for (std::uint32_t h = 0; h < kFmxHarmonics; ++h) {
            op.harmonics[h] = std::clamp(render.param(fmxHarmonic(o, h)), 0.0F, 1.0F);
        }
        for (std::uint32_t s = 0; s < kFmxOperators; ++s) {
            op.depth[s] = std::clamp(render.param(fmxModParam(s, o)), 0.0F, 1.0F) * kFmModIndex;
        }
        heard += op.out > 0.0F ? 1 : 0;
    }
    // An operator runs when it is heard or modulates one that runs (a fixed point).
    for (std::uint32_t o = 0; o < kFmxOperators; ++o) {
        ops[o].runs = ops[o].out > 0.0F;
    }
    for (std::uint32_t pass = 0; pass < kFmxOperators; ++pass) {
        for (std::uint32_t t = 0; t < kFmxOperators; ++t) {
            if (!ops[t].runs) {
                continue;
            }
            for (std::uint32_t s = 0; s < kFmxOperators; ++s) {
                if (ops[t].depth[s] > 0.0F && state.level[s] > 0.0F) {
                    ops[s].runs = true;
                }
            }
        }
    }
    const float norm = 1.0F / std::sqrt(static_cast<float>(std::max(heard, 1)));
    const auto levelIndex = static_cast<std::uint32_t>(FmxParam::Level);
    const bool levelAutomated =
        levelIndex < render.automation.size() && render.automation[levelIndex] != nullptr;
    const float level = dsp::dbToGainF(render.param(levelIndex));
    const auto pitch = static_cast<float>(voice.pitch);
    const dsp::WaveTable& saw = dsp::builtinWaveTable(dsp::Waveform::Saw);
    const dsp::WaveTable& square = dsp::builtinWaveTable(dsp::Waveform::Square);
    const dsp::WaveTable& triangle = dsp::builtinWaveTable(dsp::Waveform::Triangle);

    bool alive = heard > 0;
    float heardEnv = 0.0F;
    std::array<float, kFmxOperators> step{};
    std::array<std::size_t, kFmxOperators> mip{};
    float stepsFor = -1.0F;
    dsp::MidiHz noteHzOf;
    for (std::uint32_t i = 0; i < left.size(); ++i) {
        if (!alive) {
            left[i] = 0.0F;
            right[i] = 0.0F;
            continue;
        }
        const dsp::ModFrame& mod =
            modTick(state.mod, voice, render, kFmxMod, i, control(voice, i), scratch);
        const bool modulated = &mod == &scratch;
        const float cents = i < render.pitchCents.size() ? render.pitchCents[i] : 0.0F;
        const float noteHz = noteHzOf(pitch + (cents * 0.01F) + mod.of(dsp::ModDest::Pitch));
        if (noteHz != stepsFor) {
            for (std::uint32_t k = 0; k < kFmxOperators; ++k) {
                const float hz = ops[k].fixedHz > 0.0F ? ops[k].fixedHz : noteHz * ops[k].ratio;
                step[k] = hz * inverseRate;
                mip[k] = dsp::waveTableLevel(step[k]);
            }
            stepsFor = noteHz;
        }
        float out = 0.0F;
        bool sounding = false;
        heardEnv = 0.0F;
        for (std::uint32_t k = kFmxOperators; k-- > 0;) {
            const OpSetup& op = ops[k];
            if (!op.runs) {
                continue;
            }
            float modulation = 0.0F;
            for (std::uint32_t s = 0; s < kFmxOperators; ++s) {
                if (op.depth[s] == 0.0F) {
                    continue;
                }
                // Above k: this sample's output. At or below k: a loop, one sample late.
                const float source =
                    s > k ? state.output[s] : 0.5F * (state.output[s] + state.previous[s]);
                modulation += op.depth[s] * source;
            }
            float phase = state.phase[k] + modulation;
            phase -= dsp::floorExact(phase);
            float wave = 0.0F;
            switch (op.wave) {
            case FmxWave::Sine:
                wave = dsp::sinUnitF(phase);
                break;
            case FmxWave::Saw:
                wave = saw.read(0, mip[k], phase);
                break;
            case FmxWave::Square:
                wave = square.read(0, mip[k], phase);
                break;
            case FmxWave::Triangle:
                wave = triangle.read(0, mip[k], phase);
                break;
            case FmxWave::Pulse: {
                float shifted = phase + op.width;
                if (shifted >= 1.0F) {
                    shifted -= 1.0F;
                }
                wave = saw.read(0, mip[k], phase) - saw.read(0, mip[k], shifted) +
                       (2.0F * op.width) - 1.0F;
                break;
            }
            case FmxWave::Noise:
                wave = nextNoise(state.noise);
                break;
            case FmxWave::Drawn:
                for (std::uint32_t h = 0; h < kFmxHarmonics; ++h) {
                    const auto harmonic = static_cast<float>(h + 1);
                    if (op.harmonics[h] > 0.0F && step[k] * harmonic < 0.5F) {
                        const float hp = phase * harmonic;
                        wave += op.harmonics[h] * dsp::sinUnitF(hp - dsp::floorExact(hp));
                    }
                }
                break;
            }
            const float env = state.env[k].next(state.shape[k]);
            state.previous[k] = state.output[k];
            state.output[k] = wave * env * state.level[k];
            state.phase[k] += step[k];
            state.phase[k] -= dsp::floorExact(state.phase[k]);
            if (op.out > 0.0F) {
                out += state.output[k] * op.out;
                heardEnv = std::max(heardEnv, env);
                sounding = sounding || !state.env[k].finished();
            }
        }
        const float gain =
            norm * (levelAutomated ? dsp::dbToGainF(render.paramAt(levelIndex, i)) : level);
        left[i] = out * gain;
        right[i] = out * gain;
        if (modulated) {
            left[i] *= mod.of(dsp::ModDest::Level);
            right[i] *= mod.of(dsp::ModDest::Level);
            modPan(mod.of(dsp::ModDest::Pan), left[i], right[i]);
        }
        if (!sounding) {
            alive = false;
        }
    }
    voice.level = heardEnv;
    return alive;
}

} // namespace adx::instruments
