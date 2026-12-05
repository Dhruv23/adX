// adx-thread: main
#include "engine/plugin/vst2/Vst2Module.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <bitset>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <thread>
#include <utility>
#include <vector>

#include "engine/plugin/Bridge/EditorWindow.h"
#include "engine/plugin/Bridge/Platform.h"
#include "engine/plugin/vst2/Vst2Abi.h"

namespace adx::plugin::vst2 {

namespace {

class Vst2Instance;

/// The instance whose VSTPluginMain is running on this thread: a plugin calls back
/// before its AEffect exists, so before the host can find itself through it.
// NOLINTNEXTLINE(cppcoreguidelines-avoid-non-const-global-variables,readability-identifier-naming)
thread_local Vst2Instance* t_constructing = nullptr;
/// True while this thread is inside setParameter: a plugin that reports the host's own
/// change back through audioMasterAutomate is not reporting an edit.
// NOLINTNEXTLINE(cppcoreguidelines-avoid-non-const-global-variables,readability-identifier-naming)
thread_local bool t_settingParameter = false;
/// True while this thread is inside process: what the plugin reports goes straight
/// into the block's output.
// NOLINTNEXTLINE(cppcoreguidelines-avoid-non-const-global-variables,readability-identifier-naming)
thread_local bool t_processing = false;

VstIntPtr ADX_VST2_CALL hostCallback(AEffect* effect, VstInt32 opcode, VstInt32 index,
                                     VstIntPtr value, void* ptr, float opt);

/// State blob: "AXV2", a kind, the program number, then the payload.
constexpr std::array<std::uint8_t, 4> kStateMagic{'A', 'X', 'V', '2'};
enum StateKind : std::uint8_t { kChunkState = 0, kParamState = 1 };

void putU32(StateBlob& out, std::uint32_t v) {
    for (unsigned shift = 0; shift < 32; shift += 8) {
        out.push_back(static_cast<std::uint8_t>((v >> shift) & 0xFFU));
    }
}

std::uint32_t getU32(std::span<const std::uint8_t> in, std::size_t at) {
    std::uint32_t v = 0;
    for (unsigned i = 0; i < 4; ++i) {
        v |= static_cast<std::uint32_t>(in[at + i]) << (8U * i);
    }
    return v;
}

std::string cString(const char* text, std::size_t max) {
    return {text, strnlen(text, max)};
}

class Vst2Instance final : public Instance {
public:
    explicit Vst2Instance(std::shared_ptr<bridge::Library> library, std::string path)
        : m_library(std::move(library)), m_path(std::move(path)) {
        m_mainThread = std::this_thread::get_id();
    }

    ~Vst2Instance() override {
        closeEditor();
        if (m_effect != nullptr) {
            deactivate();
            dispatch(effClose);
            m_effect = nullptr;
        }
    }
    Vst2Instance(const Vst2Instance&) = delete;
    Vst2Instance& operator=(const Vst2Instance&) = delete;
    Vst2Instance(Vst2Instance&&) = delete;
    Vst2Instance& operator=(Vst2Instance&&) = delete;

    bool create(EntryProc entry, std::string& error) {
        t_constructing = this;
        AEffect* effect = entry(hostCallback);
        t_constructing = nullptr;
        if (effect == nullptr || effect->magic != kEffectMagic) {
            error = "VSTPluginMain returned no plugin";
            return false;
        }
        m_effect = effect;
        m_effect->hostReserved = reinterpret_cast<VstIntPtr>(this);
        if (dispatch(effGetPlugCategory) == kCategoryShell) {
            error = "a VST2 shell plugin (several plugins in one file) is not hosted";
            dispatch(effClose);
            m_effect = nullptr;
            return false;
        }
        dispatch(effOpen);
        m_numInputs = std::max(0, m_effect->numInputs);
        m_numOutputs = std::max(0, m_effect->numOutputs);
        return true;
    }

    bool activate(double sampleRate, std::uint32_t maxFrames, std::string& error) override {
        if (m_active) {
            deactivate();
        }
        m_sampleRate = sampleRate;
        m_maxFrames = maxFrames;
        m_inBuffers.assign(static_cast<std::size_t>(m_numInputs), std::vector<float>(maxFrames));
        m_outBuffers.assign(static_cast<std::size_t>(m_numOutputs), std::vector<float>(maxFrames));
        m_midi.resize(bridge::kMaxEvents + (16 * 2));
        // Events with room for every pointer the block can need.
        m_eventsStorage.assign(sizeof(Events) + (sizeof(MidiEvent*) * m_midi.size()), 0);
        const bool canFloat = (m_effect->flags & kFlagCanReplacing) != 0;
        m_double = !canFloat && (m_effect->flags & kFlagCanDoubleReplacing) != 0 &&
                   m_effect->processDoubleReplacing != nullptr;
        if (m_double) {
            m_inDouble.assign(static_cast<std::size_t>(m_numInputs),
                              std::vector<double>(maxFrames));
            m_outDouble.assign(static_cast<std::size_t>(m_numOutputs),
                               std::vector<double>(maxFrames));
            dispatch(effSetProcessPrecision, 0, kPrecision64);
        } else if ((m_effect->flags & kFlagCanDoubleReplacing) != 0) {
            dispatch(effSetProcessPrecision, 0, kPrecision32);
        }
        dispatch(effSetSampleRate, 0, 0, nullptr, static_cast<float>(sampleRate));
        dispatch(effSetBlockSize, 0, static_cast<VstIntPtr>(maxFrames));
        dispatch(effMainsChanged, 0, 1);
        dispatch(effStartProcess);
        m_held.reset();
        m_active = true;
        noteLatencyRead();
        static_cast<void>(error);
        return true;
    }

    void deactivate() override {
        if (!m_active) {
            return;
        }
        dispatch(effStopProcess);
        dispatch(effMainsChanged, 0, 0);
        m_active = false;
    }

    bool restart(std::string& error) override {
        m_restartRequested.store(false);
        deactivate();
        return activate(m_sampleRate, m_maxFrames, error);
    }

    void process(ProcessIo& io) noexcept override {
        if (!m_active) {
            return;
        }
        t_processing = true;
        m_io = &io;
        drainEdits(io);
        // VST2 has no timed parameter events: the block is cut at every parameter
        // change, so each lands on its own sample.
        std::uint32_t at = 0;
        std::size_t nextParam = 0;
        std::size_t nextEvent = 0;
        while (at < io.frames) {
            while (nextParam < io.params.size() && io.params[nextParam].offset <= at) {
                const bridge::WireParam& p = io.params[nextParam++];
                setParam(p.id, p.value);
            }
            std::uint32_t end = io.frames;
            for (std::size_t k = nextParam; k < io.params.size(); ++k) {
                if (io.params[k].offset > at) {
                    end = std::min(end, io.params[k].offset);
                    break;
                }
            }
            sendEvents(io, at, end, nextEvent);
            runSegment(io, at, end - at);
            at = end;
        }
        while (nextParam < io.params.size()) {
            const bridge::WireParam& p = io.params[nextParam++];
            setParam(p.id, p.value);
        }
        m_io = nullptr;
        t_processing = false;
        m_samplePos += io.frames;
        if (m_numOutputs == 1 && io.outputs.size() > 1) {
            std::copy_n(io.outputs[0], io.frames, io.outputs[1]);
        }
        const auto delay = static_cast<std::uint32_t>(std::max(0, m_effect->initialDelay));
        if (delay != m_reportedLatency) {
            m_reportedLatency = delay;
            io.status |= bridge::kLatencyChanged;
        }
        if (m_restartRequested.load(std::memory_order_acquire)) {
            io.status |= bridge::kRestartRequested;
        }
    }

    PluginDescriptor describe() override {
        PluginDescriptor d;
        d.id.format = PluginFormat::Vst2;
        std::array<char, 16> uid{};
        std::snprintf(uid.data(), uid.size(), "%08X", static_cast<unsigned>(m_effect->uniqueId));
        d.id.uid = uid.data();
        d.id.path = m_path;
        std::array<char, 256> text{};
        dispatch(effGetEffectName, 0, 0, text.data());
        d.id.name = cString(text.data(), text.size());
        if (d.id.name.empty()) {
            text.fill(0);
            dispatch(effGetProductString, 0, 0, text.data());
            d.id.name = cString(text.data(), text.size());
        }
        if (d.id.name.empty()) {
            d.id.name =
                std::filesystem::path(std::u8string(m_path.begin(), m_path.end())).stem().string();
        }
        text.fill(0);
        dispatch(effGetVendorString, 0, 0, text.data());
        d.vendor = cString(text.data(), text.size());
        d.id.version = std::to_string(dispatch(effGetVendorVersion));
        d.instrument =
            (m_effect->flags & kFlagIsSynth) != 0 || dispatch(effGetPlugCategory) == kCategorySynth;
        d.audioInputs =
            std::min<std::uint32_t>(static_cast<std::uint32_t>(m_numInputs), bridge::kMaxChannels);
        d.audioOutputs =
            std::min<std::uint32_t>(static_cast<std::uint32_t>(m_numOutputs), bridge::kMaxChannels);
        d.hasEditor = (m_effect->flags & kFlagHasEditor) != 0;
        d.latency = latency();
        for (VstInt32 i = 0; i < m_effect->numParams; ++i) {
            ParamInfo p;
            p.id = static_cast<std::uint32_t>(i);
            text.fill(0);
            dispatch(effGetParamName, i, 0, text.data());
            p.name = cString(text.data(), text.size());
            if (p.name.empty()) {
                p.name = "Param " + std::to_string(i + 1);
            }
            p.minimum = 0.0;
            p.maximum = 1.0;
            p.defaultValue = m_effect->getParameter(m_effect, i);
            p.automatable = true;
            d.params.push_back(std::move(p));
        }
        assignParamKeys(d.params);
        return d;
    }

    bool paramValue(std::uint32_t id, double& out) override {
        if (std::cmp_greater_equal(id, m_effect->numParams)) {
            return false;
        }
        out = m_effect->getParameter(m_effect, static_cast<VstInt32>(id));
        return true;
    }

    bool paramText(std::uint32_t id, double value, std::string& out) override {
        const auto index = static_cast<VstInt32>(id);
        if (index >= m_effect->numParams) {
            return false;
        }
        // VST2 shows only the current value: set it, read it, put it back.
        const float before = m_effect->getParameter(m_effect, index);
        setParam(id, value);
        std::array<char, 256> display{};
        std::array<char, 256> label{};
        dispatch(effGetParamDisplay, index, 0, display.data());
        dispatch(effGetParamLabel, index, 0, label.data());
        setParam(id, before);
        out = cString(display.data(), display.size());
        const std::string unit = cString(label.data(), label.size());
        if (!unit.empty()) {
            out += " " + unit;
        }
        return true;
    }

    bool saveState(StateBlob& out) override {
        out.clear();
        out.insert(out.end(), kStateMagic.begin(), kStateMagic.end());
        const bool chunks = (m_effect->flags & kFlagProgramChunks) != 0;
        putU32(out, chunks ? kChunkState : kParamState);
        putU32(out, static_cast<std::uint32_t>(dispatch(effGetProgram)));
        if (chunks) {
            void* data = nullptr;
            const VstIntPtr size = dispatch(effGetChunk, 0, 0, static_cast<void*>(&data));
            if (size < 0 || (size > 0 && data == nullptr)) {
                return false;
            }
            putU32(out, static_cast<std::uint32_t>(size));
            const auto* bytes = static_cast<const std::uint8_t*>(data);
            out.insert(out.end(), bytes, bytes + size);
            return true;
        }
        putU32(out, static_cast<std::uint32_t>(m_effect->numParams));
        for (VstInt32 i = 0; i < m_effect->numParams; ++i) {
            const float v = m_effect->getParameter(m_effect, i);
            std::uint32_t bits = 0;
            std::memcpy(&bits, &v, sizeof bits);
            putU32(out, bits);
        }
        return true;
    }

    bool loadState(std::span<const std::uint8_t> bytes) override {
        if (bytes.empty()) {
            return true;
        }
        if (bytes.size() < 16 ||
            !std::equal(kStateMagic.begin(), kStateMagic.end(), bytes.begin())) {
            return false;
        }
        const std::uint32_t kind = getU32(bytes, 4);
        const std::uint32_t program = getU32(bytes, 8);
        const std::uint32_t count = getU32(bytes, 12);
        if (kind == kChunkState) {
            if (bytes.size() != 16ULL + count) {
                return false;
            }
            dispatch(effSetProgram, 0, static_cast<VstIntPtr>(program));
            std::vector<std::uint8_t> copy(bytes.begin() + 16, bytes.end());
            dispatch(effSetChunk, 0, static_cast<VstIntPtr>(copy.size()), copy.data());
            noteLatencyRead();
            return true;
        }
        if (kind != kParamState || bytes.size() != 16ULL + (4ULL * count)) {
            return false;
        }
        dispatch(effSetProgram, 0, static_cast<VstIntPtr>(program));
        const auto n = std::min<VstInt32>(static_cast<VstInt32>(count), m_effect->numParams);
        for (VstInt32 i = 0; i < n; ++i) {
            const std::uint32_t bits = getU32(bytes, 16 + (4 * static_cast<std::size_t>(i)));
            float v = 0.0F;
            std::memcpy(&v, &bits, sizeof v);
            setParam(static_cast<std::uint32_t>(i), v);
        }
        noteLatencyRead();
        return true;
    }

    std::uint32_t latency() override {
        return static_cast<std::uint32_t>(std::max(0, m_effect->initialDelay));
    }

    /// What the child last stored: after activate and after a state load it reads
    /// latency() itself, so the first block does not report a "change" mid-render (which
    /// re-planned PDC at a time that depended on scheduling: CI-only mismatches).
    void noteLatencyRead() {
        m_reportedLatency = latency();
    }

    void idle() override {
        if (m_needIdle.load()) {
            dispatch(effIdle);
        }
        if (m_editorOpen) {
            dispatch(effEditIdle);
        }
    }

    bool openEditor(std::uint64_t& window, std::uint32_t& width, std::uint32_t& height) override {
        if ((m_effect->flags & kFlagHasEditor) == 0) {
            return false;
        }
        if (!m_editorOpen) {
            Rect* rect = nullptr;
            dispatch(effEditGetRect, 0, 0, static_cast<void*>(&rect));
            std::uint32_t w = 400;
            std::uint32_t h = 300;
            if (rect != nullptr && rect->right > rect->left && rect->bottom > rect->top) {
                w = static_cast<std::uint32_t>(rect->right - rect->left);
                h = static_cast<std::uint32_t>(rect->bottom - rect->top);
            }
            std::array<char, 256> name{};
            dispatch(effGetEffectName, 0, 0, name.data());
            if (!m_window.create(name.data(), w, h)) {
                return false;
            }
            dispatch(effEditOpen, 0, 0, m_window.handle());
            // Many plugins know their size only once open.
            rect = nullptr;
            dispatch(effEditGetRect, 0, 0, static_cast<void*>(&rect));
            if (rect != nullptr && rect->right > rect->left && rect->bottom > rect->top) {
                w = static_cast<std::uint32_t>(rect->right - rect->left);
                h = static_cast<std::uint32_t>(rect->bottom - rect->top);
                m_window.resize(w, h);
            }
            m_window.show();
            m_editorWidth = w;
            m_editorHeight = h;
            m_editorOpen = true;
        }
        window = reinterpret_cast<std::uintptr_t>(m_window.handle());
        width = m_editorWidth;
        height = m_editorHeight;
        return true;
    }

    void closeEditor() override {
        if (m_editorOpen) {
            dispatch(effEditClose);
            m_window.destroy();
            m_editorOpen = false;
        }
    }

    // Host callbacks land here.
    VstIntPtr onHost(VstInt32 opcode, VstInt32 index, VstIntPtr value, void* ptr, float opt) {
        switch (opcode) {
        case audioMasterVersion:
            return kHostVstVersion;
        case audioMasterCurrentId:
            return m_effect != nullptr ? m_effect->uniqueId : 0;
        case audioMasterIdle:
            return 0;
        case audioMasterWantMidi:
            return 1;
        case audioMasterGetTime:
            return reinterpret_cast<VstIntPtr>(&m_time);
        case audioMasterAutomate:
            onAutomate(index, opt);
            return 0;
        case audioMasterBeginEdit:
            setGesture(index, true);
            return 0;
        case audioMasterEndEdit:
            setGesture(index, false);
            return 0;
        case audioMasterIOChanged:
            m_restartRequested.store(true);
            return 1;
        case audioMasterNeedIdle:
            m_needIdle.store(true);
            return 1;
        case audioMasterSizeWindow:
            m_editorWidth = static_cast<std::uint32_t>(index);
            m_editorHeight = static_cast<std::uint32_t>(value);
            m_window.resize(m_editorWidth, m_editorHeight);
            return 1;
        case audioMasterGetSampleRate:
            return static_cast<VstIntPtr>(m_sampleRate);
        case audioMasterGetBlockSize:
            return static_cast<VstIntPtr>(m_maxFrames);
        case audioMasterGetCurrentProcessLevel:
            return std::this_thread::get_id() == m_mainThread ? kLevelUser : kLevelRealtime;
        case audioMasterGetAutomationState:
            return 1; // off
        case audioMasterGetVendorString:
        case audioMasterGetProductString:
            if (ptr != nullptr) {
                // The buffer is kVstMaxVendorStrLen (64); "adX" and its terminator fit.
                std::memcpy(ptr, "adX", 4);
            }
            return 1;
        case audioMasterGetVendorVersion:
            return 1;
        case audioMasterCanDo:
            return canDo(static_cast<const char*>(ptr)) ? 1 : 0;
        case audioMasterGetLanguage:   // 1: English
        case audioMasterUpdateDisplay: // 1: handled
            return 1;
        default:
            return 0;
        }
    }

private:
    VstIntPtr dispatch(VstInt32 opcode, VstInt32 index = 0, VstIntPtr value = 0,
                       void* ptr = nullptr, float opt = 0.0F) {
        return m_effect->dispatcher(m_effect, opcode, index, value, ptr, opt);
    }

    static bool canDo(const char* what) {
        if (what == nullptr) {
            return false;
        }
        constexpr std::array<const char*, 7> kYes{
            "sendVstEvents",       "sendVstMidiEvent", "sendVstTimeInfo", "receiveVstEvents",
            "receiveVstMidiEvent", "sizeWindow",       "supplyIdle"};
        return std::ranges::any_of(kYes,
                                   [what](const char* yes) { return std::strcmp(what, yes) == 0; });
    }

    void setParam(std::uint32_t id, double value) noexcept {
        if (std::cmp_greater_equal(id, m_effect->numParams)) {
            return;
        }
        t_settingParameter = true;
        m_effect->setParameter(m_effect, static_cast<VstInt32>(id),
                               static_cast<float>(std::clamp(value, 0.0, 1.0)));
        t_settingParameter = false;
    }

    void setGesture(VstInt32 index, bool on) noexcept {
        if (index >= 0 && index < 4096) {
            m_gesture[static_cast<std::size_t>(index)].store(on);
        }
    }
    [[nodiscard]] bool inGesture(VstInt32 index) const noexcept {
        return index >= 0 && index < 4096 && m_gesture[static_cast<std::size_t>(index)].load();
    }

    /// A value the plugin changed itself. On the audio thread it goes straight into the
    /// block; from its editor it waits in a ring the next block drains.
    void onAutomate(VstInt32 index, float value) noexcept {
        if (t_settingParameter || index < 0) {
            return;
        }
        const bridge::WireParam param{.offset = 0,
                                      .id = static_cast<std::uint32_t>(index),
                                      .value = static_cast<double>(value),
                                      .flags = inGesture(index) ? bridge::kParamGesture : 0U,
                                      .reserved = 0};
        if (t_processing && m_io != nullptr) {
            if (m_io->outCount < m_io->outParams.size()) {
                m_io->outParams[m_io->outCount++] = param;
            }
            return;
        }
        const std::uint32_t head = m_editHead.load(std::memory_order_relaxed);
        if (head - m_editTail.load(std::memory_order_acquire) >= m_edits.size()) {
            return;
        }
        m_edits[head % m_edits.size()] = param;
        m_editHead.store(head + 1, std::memory_order_release);
    }

    void drainEdits(ProcessIo& io) noexcept {
        std::uint32_t tail = m_editTail.load(std::memory_order_relaxed);
        const std::uint32_t head = m_editHead.load(std::memory_order_acquire);
        while (tail != head && io.outCount < io.outParams.size()) {
            io.outParams[io.outCount++] = m_edits[tail % m_edits.size()];
            ++tail;
        }
        m_editTail.store(tail, std::memory_order_release);
    }

    void pushMidi(std::size_t& count, std::uint32_t delta, std::uint8_t status, std::uint8_t d1,
                  std::uint8_t d2) noexcept {
        if (count >= m_midi.size()) {
            return;
        }
        MidiEvent& e = m_midi[count++];
        e = MidiEvent{};
        e.type = kMidiType;
        e.byteSize = sizeof(MidiEvent);
        e.deltaFrames = static_cast<VstInt32>(delta);
        e.flags = kMidiEventIsRealtime;
        e.midiData[0] = static_cast<char>(status);
        e.midiData[1] = static_cast<char>(d1);
        e.midiData[2] = static_cast<char>(d2);
    }

    /// Hands the plugin every event in [from, to), timed from `from`.
    void sendEvents(const ProcessIo& io, std::uint32_t from, std::uint32_t to,
                    std::size_t& next) noexcept {
        std::size_t count = 0;
        while (next < io.events.size()) {
            const bridge::WireEvent& e = io.events[next];
            const std::uint32_t offset = std::min(e.offset, io.frames == 0 ? 0 : io.frames - 1);
            if (offset >= to) {
                break;
            }
            ++next;
            const std::uint32_t delta = offset > from ? offset - from : 0;
            const auto channel = static_cast<std::uint8_t>(e.channel & 0x0FU);
            switch (e.kind) {
            case bridge::WireEventKind::NoteOn:
                pushMidi(count, delta, static_cast<std::uint8_t>(0x90U | channel), e.key & 0x7FU,
                         static_cast<std::uint8_t>(std::max<int>(1, e.velocity & 0x7F)));
                m_held.set((static_cast<std::size_t>(channel) * 128) + (e.key & 0x7FU));
                break;
            case bridge::WireEventKind::NoteOff:
                pushMidi(count, delta, static_cast<std::uint8_t>(0x80U | channel), e.key & 0x7FU,
                         e.velocity & 0x7FU);
                m_held.reset((static_cast<std::size_t>(channel) * 128) + (e.key & 0x7FU));
                break;
            case bridge::WireEventKind::AllNotesOff:
                for (std::size_t n = 0; n < m_held.size(); ++n) {
                    if (m_held.test(n)) {
                        pushMidi(count, delta, static_cast<std::uint8_t>(0x80U | (n / 128)),
                                 static_cast<std::uint8_t>(n % 128), 0);
                    }
                }
                m_held.reset();
                for (std::uint8_t c = 0; c < 16; ++c) {
                    pushMidi(count, delta, static_cast<std::uint8_t>(0xB0U | c), 123, 0);
                }
                break;
            case bridge::WireEventKind::Midi:
                pushMidi(count, delta, e.status, e.key, e.velocity);
                break;
            case bridge::WireEventKind::Tuning:
                // VST2 has no per-note tuning; the note keeps its key (phase_21.md §9).
                break;
            }
        }
        if (count == 0) {
            return;
        }
        auto* events = reinterpret_cast<Events*>(m_eventsStorage.data());
        events->numEvents = static_cast<VstInt32>(count);
        events->reserved = 0;
        for (std::size_t i = 0; i < count; ++i) {
            events->events[i] = &m_midi[i]; // NOLINT: the storage is allocated longer
        }
        dispatch(effProcessEvents, 0, 0, events);
    }

    void fillTime(const ProcessIo& io, std::uint32_t offset) noexcept {
        const bridge::WireTransport& t = io.transport;
        m_time = TimeInfo{};
        m_time.samplePos = static_cast<double>(m_samplePos + offset);
        m_time.sampleRate = m_sampleRate;
        m_time.tempo = t.tempo > 0.0 ? t.tempo : 120.0;
        m_time.ppqPos = t.beats + static_cast<double>(offset) / m_sampleRate * m_time.tempo / 60.0;
        m_time.timeSigNumerator = t.numerator > 0 ? t.numerator : 4;
        m_time.timeSigDenominator = t.denominator > 0 ? t.denominator : 4;
        const double barBeats =
            m_time.timeSigNumerator * 4.0 / static_cast<double>(m_time.timeSigDenominator);
        m_time.barStartPos = std::floor(m_time.ppqPos / barBeats) * barBeats;
        m_time.flags = kPpqPosValid | kTempoValid | kBarsValid | kTimeSigValid;
        if ((t.flags & bridge::kPlaying) != 0) {
            m_time.flags |= kTransportPlaying;
        }
        if ((t.flags & bridge::kLooping) != 0) {
            m_time.flags |= kTransportCycleActive;
        }
    }

    void runSegment(const ProcessIo& io, std::uint32_t offset, std::uint32_t frames) noexcept {
        if (frames == 0) {
            return;
        }
        fillTime(io, offset);
        std::array<float*, 64> ins{};
        std::array<float*, 64> outs{};
        const auto nIn = std::min<std::size_t>(m_inBuffers.size(), ins.size());
        const auto nOut = std::min<std::size_t>(m_outBuffers.size(), outs.size());
        for (std::size_t c = 0; c < nIn; ++c) {
            const float* source = c < io.inputs.size() ? io.inputs[c] : nullptr;
            float* dst = m_inBuffers[c].data();
            if (source != nullptr) {
                std::copy_n(source + offset, frames, dst);
            } else {
                std::fill_n(dst, frames, 0.0F);
            }
            ins.at(c) = dst;
        }
        for (std::size_t c = 0; c < nOut; ++c) {
            std::fill_n(m_outBuffers[c].data(), frames, 0.0F);
            outs.at(c) = m_outBuffers[c].data();
        }
        if (m_double) {
            std::array<double*, 64> dIns{};
            std::array<double*, 64> dOuts{};
            for (std::size_t c = 0; c < nIn; ++c) {
                std::copy_n(ins.at(c), frames, m_inDouble[c].data());
                dIns.at(c) = m_inDouble[c].data();
            }
            for (std::size_t c = 0; c < nOut; ++c) {
                std::fill_n(m_outDouble[c].data(), frames, 0.0);
                dOuts.at(c) = m_outDouble[c].data();
            }
            m_effect->processDoubleReplacing(m_effect, dIns.data(), dOuts.data(),
                                             static_cast<VstInt32>(frames));
            for (std::size_t c = 0; c < nOut; ++c) {
                std::transform(m_outDouble[c].begin(),
                               m_outDouble[c].begin() + static_cast<std::ptrdiff_t>(frames),
                               outs.at(c), [](double v) { return static_cast<float>(v); });
            }
        } else if (m_effect->processReplacing != nullptr &&
                   (m_effect->flags & kFlagCanReplacing) != 0) {
            m_effect->processReplacing(m_effect, ins.data(), outs.data(),
                                       static_cast<VstInt32>(frames));
        } else if (m_effect->process != nullptr) {
            // VST 1: accumulates into the outputs, which were cleared above.
            m_effect->process(m_effect, ins.data(), outs.data(), static_cast<VstInt32>(frames));
        }
        for (std::size_t c = 0; c < io.outputs.size(); ++c) {
            float* dst = io.outputs[c] + offset;
            if (c < nOut) {
                std::copy_n(outs.at(c), frames, dst);
            } else if (nOut == 0) {
                std::fill_n(dst, frames, 0.0F);
            }
        }
    }

    std::shared_ptr<bridge::Library> m_library;
    std::string m_path;
    AEffect* m_effect{nullptr};
    std::thread::id m_mainThread;
    VstInt32 m_numInputs{0};
    VstInt32 m_numOutputs{0};
    double m_sampleRate{48000.0};
    std::uint32_t m_maxFrames{4096};
    bool m_active{false};
    bool m_double{false};
    std::uint32_t m_reportedLatency{0};
    std::uint64_t m_samplePos{0};
    ProcessIo* m_io{nullptr};
    TimeInfo m_time{};
    std::vector<std::vector<float>> m_inBuffers;
    std::vector<std::vector<float>> m_outBuffers;
    std::vector<std::vector<double>> m_inDouble;
    std::vector<std::vector<double>> m_outDouble;
    std::vector<MidiEvent> m_midi;
    std::vector<std::uint8_t> m_eventsStorage;
    std::bitset<std::size_t{16} * 128> m_held;
    std::array<std::atomic<bool>, 4096> m_gesture{};
    std::array<bridge::WireParam, 256> m_edits{};
    std::atomic<std::uint32_t> m_editHead{0};
    std::atomic<std::uint32_t> m_editTail{0};
    std::atomic<bool> m_restartRequested{false};
    std::atomic<bool> m_needIdle{false};
    bridge::EditorWindow m_window;
    bool m_editorOpen{false};
    std::uint32_t m_editorWidth{0};
    std::uint32_t m_editorHeight{0};
};

VstIntPtr ADX_VST2_CALL hostCallback(AEffect* effect, VstInt32 opcode, VstInt32 index,
                                     VstIntPtr value, void* ptr, float opt) {
    Vst2Instance* self = nullptr;
    if (effect != nullptr && effect->hostReserved != 0) {
        // NOLINTNEXTLINE(performance-no-int-to-ptr): the ABI's own slot for the host
        self = reinterpret_cast<Vst2Instance*>(effect->hostReserved);
    } else {
        self = t_constructing;
    }
    if (self == nullptr) {
        return opcode == audioMasterVersion ? kHostVstVersion : 0;
    }
    return self->onHost(opcode, index, value, ptr, opt);
}

class Vst2ModuleImpl final : public Module {
public:
    Vst2ModuleImpl(std::shared_ptr<bridge::Library> library, EntryProc entry, std::string path)
        : m_library(std::move(library)), m_entry(entry), m_path(std::move(path)) {}

    std::vector<PluginDescriptor> scan(std::string& error) override {
        std::vector<PluginDescriptor> out;
        auto instance = create({}, error);
        if (!instance) {
            return out;
        }
        std::string activateError;
        const bool active = instance->activate(48000.0, 512, activateError);
        out.push_back(instance->describe());
        if (active) {
            instance->deactivate();
        }
        return out;
    }

    std::unique_ptr<Instance> create(const std::string& uid, std::string& error) override {
        auto instance = std::make_unique<Vst2Instance>(m_library, m_path);
        if (!instance->create(m_entry, error)) {
            return nullptr;
        }
        static_cast<void>(uid); // one plugin per file
        return instance;
    }

private:
    std::shared_ptr<bridge::Library> m_library;
    EntryProc m_entry;
    std::string m_path;
};

} // namespace

std::unique_ptr<Module> loadVst2(const std::string& path, std::string& error) {
    auto library = std::make_shared<bridge::Library>();
    if (!library->load(path, error)) {
        return nullptr;
    }
    void* entry = library->symbol("VSTPluginMain");
    if (entry == nullptr) {
        entry = library->symbol("main");
    }
    if (entry == nullptr) {
        error = "not a VST2 plugin: no VSTPluginMain";
        return nullptr;
    }
    return std::make_unique<Vst2ModuleImpl>(library, reinterpret_cast<EntryProc>(entry), path);
}

} // namespace adx::plugin::vst2
