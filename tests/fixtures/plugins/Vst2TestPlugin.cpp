// adx_test_plugin as VST2 (phase_21.md G7): TestCore behind the VST 2.4 ABI, built from
// adX's own ABI header. One plugin per file, so it is built twice: ADX_VST2_SYNTH picks
// the synth, otherwise the effect.
//
// Parameters are VST2's normalised 0..1, mapped to TestCore's plain units:
//   0 Gain    0..2     1 Mode  0..kModeCount-1
//   2 Latency 0..4096  3 Seed  0..1
// State is a program chunk holding TestCore's own bytes.

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

#include "engine/plugin/vst2/Vst2Abi.h"
#include "tests/fixtures/plugins/TestCore.h"

namespace v = adx::plugin::vst2;

namespace {

#if defined(ADX_VST2_SYNTH)
constexpr bool kInstrument = true;
constexpr v::VstInt32 kUniqueId = 0x41445853; // ADXS
constexpr const char* kName = "adX Test Synth";
#else
constexpr bool kInstrument = false;
constexpr v::VstInt32 kUniqueId = 0x41445845; // ADXE
constexpr const char* kName = "adX Test Effect";
#endif

constexpr std::array<std::uint32_t, 4> kIds{adxtest::kGain, adxtest::kMode, adxtest::kLatency,
                                            adxtest::kSeed};
constexpr std::array<const char*, 4> kNames{"Gain", "Mode", "Latency", "Seed"};
constexpr std::array<double, 4> kMax{2.0, adxtest::kModeCount - 1, adxtest::kMaxLatency, 1.0};

struct Plugin {
    v::AEffect effect{};
    v::HostCallback host{nullptr};
    adxtest::Core core{kInstrument};
    std::array<float, 4> normalised{0.5F, 0.0F, 0.0F, 0.0F};
    std::vector<std::uint8_t> chunk;
    double sampleRate{48000.0};
    std::uint32_t blockSize{512};
    bool restartAsked{false};
    std::vector<v::MidiEvent> pending;
};

void play(Plugin& p, const v::MidiEvent& m) {
    const auto status = static_cast<unsigned char>(m.midiData[0]) & 0xF0U;
    const int key = m.midiData[1];
    const int velocity = m.midiData[2];
    if (status == 0x90 && velocity > 0) {
        p.core.noteOn(key, static_cast<float>(velocity) / 127.0F);
    } else if (status == 0x80 || (status == 0x90 && velocity == 0)) {
        p.core.noteOff(key);
    } else if (status == 0xB0 && key == 123) {
        p.core.noteOff(-1);
    }
}

Plugin* self(v::AEffect* e) {
    return static_cast<Plugin*>(e->object);
}

void apply(Plugin& p, int index, float value) {
    p.normalised.at(static_cast<std::size_t>(index)) = value;
    p.core.setParam(kIds.at(static_cast<std::size_t>(index)),
                    static_cast<double>(value) * kMax.at(static_cast<std::size_t>(index)));
}

void copyString(void* dst, const char* src, std::size_t max) {
    std::strncpy(static_cast<char*>(dst), src, max - 1);
    static_cast<char*>(dst)[max - 1] = 0;
}

v::VstIntPtr ADX_VST2_CALL dispatcher(v::AEffect* e, v::VstInt32 opcode, v::VstInt32 index,
                                      v::VstIntPtr value, void* ptr, float opt) {
    Plugin& p = *self(e);
    switch (opcode) {
    case v::effClose:
        delete &p;
        return 1;
    case v::effSetSampleRate:
        p.sampleRate = opt;
        return 0;
    case v::effSetBlockSize:
        p.blockSize = static_cast<std::uint32_t>(value);
        return 0;
    case v::effMainsChanged:
        if (value != 0) {
            p.core.activate(p.sampleRate, p.blockSize);
            e->initialDelay = static_cast<v::VstInt32>(p.core.reportedLatency());
        }
        return 0;
    case v::effGetParamName:
        copyString(ptr, kNames.at(static_cast<std::size_t>(index)), 32);
        return 0;
    case v::effGetParamLabel:
        copyString(ptr, "", 8);
        return 0;
    case v::effGetParamDisplay: {
        std::array<char, 32> text{};
        std::snprintf(text.data(), text.size(), "%.3f",
                      p.core.param(kIds.at(static_cast<std::size_t>(index))));
        copyString(ptr, text.data(), 32);
        return 0;
    }
    case v::effGetEffectName:
    case v::effGetProductString:
        copyString(ptr, kName, 64);
        return 1;
    case v::effGetVendorString:
        copyString(ptr, "adX", 64);
        return 1;
    case v::effGetVendorVersion:
        return 1;
    case v::effGetVstVersion:
        return 2400;
    case v::effGetPlugCategory:
        return kInstrument ? v::kCategorySynth : v::kCategoryEffect;
    case v::effGetChunk: {
        p.chunk = p.core.save();
        *static_cast<void**>(ptr) = p.chunk.data();
        return static_cast<v::VstIntPtr>(p.chunk.size());
    }
    case v::effSetChunk: {
        const bool ok = p.core.load(static_cast<const std::uint8_t*>(ptr),
                                    static_cast<std::size_t>(value));
        if (ok) {
            for (std::size_t i = 0; i < kIds.size(); ++i) {
                p.normalised.at(i) = static_cast<float>(p.core.param(kIds.at(i)) / kMax.at(i));
            }
            e->initialDelay = static_cast<v::VstInt32>(p.core.reportedLatency());
        }
        return ok ? 1 : 0;
    }
    case v::effProcessEvents: {
        // Kept for processReplacing, which plays each at its deltaFrames.
        const auto* events = static_cast<const v::Events*>(ptr);
        for (v::VstInt32 i = 0; i < events->numEvents; ++i) {
            const v::MidiEvent* m = events->events[i]; // NOLINT
            if (m->type == v::kMidiType) {
                p.pending.push_back(*m);
            }
        }
        return 1;
    }
    case v::effCanDo: {
        const char* what = static_cast<const char*>(ptr);
        return (std::strcmp(what, "receiveVstEvents") == 0 ||
                std::strcmp(what, "receiveVstMidiEvent") == 0)
                   ? 1
                   : 0;
    }
    default:
        return 0;
    }
}

void ADX_VST2_CALL setParameter(v::AEffect* e, v::VstInt32 index, float value) {
    if (index >= 0 && index < 4) {
        apply(*self(e), index, value);
    }
}

float ADX_VST2_CALL getParameter(v::AEffect* e, v::VstInt32 index) {
    return index >= 0 && index < 4 ? self(e)->normalised.at(static_cast<std::size_t>(index)) : 0.0F;
}

void ADX_VST2_CALL processReplacing(v::AEffect* e, float** inputs, float** outputs,
                                    v::VstInt32 frames) {
    Plugin& p = *self(e);
    const auto n = static_cast<std::uint32_t>(frames);
    p.core.beginBlock(n);
    // Render up to each event, then play it: a note starts on its own sample.
    std::uint32_t at = 0;
    for (const v::MidiEvent& m : p.pending) {
        const auto when = std::min<std::uint32_t>(static_cast<std::uint32_t>(std::max(0, m.deltaFrames)), n);
        if (when > at) {
            p.core.render(inputs, outputs, at, when - at);
            at = when;
        }
        play(p, m);
    }
    p.pending.clear();
    if (at < n) {
        p.core.render(inputs, outputs, at, n - at);
    }
    if (p.core.endBlock(outputs, n) && !p.restartAsked && p.host != nullptr) {
        p.restartAsked = true;
        p.host(e, v::audioMasterIOChanged, 0, 0, nullptr, 0.0F);
    }
}

} // namespace

extern "C" {
#if defined(_WIN32)
__declspec(dllexport)
#else
__attribute__((visibility("default")))
#endif
v::AEffect* ADX_VST2_CALL VSTPluginMain(v::HostCallback host) {
    adxtest::misbehaveAtLoad();
    if (host == nullptr || host(nullptr, v::audioMasterVersion, 0, 0, nullptr, 0.0F) == 0) {
        return nullptr;
    }
    auto* p = new Plugin;
    p->host = host;
    v::AEffect& e = p->effect;
    e.magic = v::kEffectMagic;
    e.dispatcher = dispatcher;
    e.setParameter = setParameter;
    e.getParameter = getParameter;
    e.processReplacing = processReplacing;
    e.numPrograms = 1;
    e.numParams = 4;
    e.numInputs = kInstrument ? 0 : 2;
    e.numOutputs = 2;
    e.flags = v::kFlagCanReplacing | v::kFlagProgramChunks | (kInstrument ? v::kFlagIsSynth : 0);
    e.object = p;
    e.uniqueId = kUniqueId;
    e.version = 1;
    apply(*p, 0, 0.5F); // gain 1.0
    return &e;
}
}
