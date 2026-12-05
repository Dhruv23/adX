// adx-thread: main
//
// The VST 2.4 binary interface, as much of it as adX hosts (phase_21.md G1). Written
// from the ABI itself - struct layouts, opcode numbers, flag bits - not copied from
// Steinberg's SDK, which is no longer licensed to new hosts. Plugins only ever see these
// as bytes and numbers, so the names here are adX's own.
//
// Every callback is __cdecl on 32-bit Windows; on x64 there is one convention.
#pragma once

#include <cstdint>

namespace adx::plugin::vst2 {

#if defined(_WIN32) && !defined(_WIN64)
#    define ADX_VST2_CALL __cdecl
#else
#    define ADX_VST2_CALL
#endif

using VstInt32 = std::int32_t;
using VstIntPtr = std::intptr_t;

struct AEffect;

using HostCallback = VstIntPtr(ADX_VST2_CALL*)(AEffect* effect, VstInt32 opcode, VstInt32 index,
                                               VstIntPtr value, void* ptr, float opt);
using DispatcherProc = VstIntPtr(ADX_VST2_CALL*)(AEffect* effect, VstInt32 opcode,
                                                 VstInt32 index, VstIntPtr value, void* ptr,
                                                 float opt);
using ProcessProc = void(ADX_VST2_CALL*)(AEffect* effect, float** inputs, float** outputs,
                                         VstInt32 frames);
using ProcessDoubleProc = void(ADX_VST2_CALL*)(AEffect* effect, double** inputs,
                                               double** outputs, VstInt32 frames);
using SetParameterProc = void(ADX_VST2_CALL*)(AEffect* effect, VstInt32 index, float value);
using GetParameterProc = float(ADX_VST2_CALL*)(AEffect* effect, VstInt32 index);
/// VSTPluginMain, or `main` in older plugins.
using EntryProc = AEffect*(ADX_VST2_CALL*)(HostCallback host);

/// 'VstP'.
inline constexpr VstInt32 kEffectMagic = 0x56737450;

struct AEffect {
    VstInt32 magic;
    DispatcherProc dispatcher;
    /// The accumulating process of VST 1. Only for a plugin with no processReplacing.
    ProcessProc process;
    SetParameterProc setParameter;
    GetParameterProc getParameter;
    VstInt32 numPrograms;
    VstInt32 numParams;
    VstInt32 numInputs;
    VstInt32 numOutputs;
    VstInt32 flags;
    /// The host's: adX keeps its instance here.
    VstIntPtr hostReserved;
    VstIntPtr reserved2;
    VstInt32 initialDelay;
    VstInt32 realQualities;
    VstInt32 offQualities;
    float ioRatio;
    void* object;
    void* user;
    VstInt32 uniqueId;
    VstInt32 version;
    ProcessProc processReplacing;
    ProcessDoubleProc processDoubleReplacing;
    char future[56];
};

enum EffectFlags : VstInt32 {
    kFlagHasEditor = 1 << 0,
    kFlagCanReplacing = 1 << 4,
    kFlagProgramChunks = 1 << 5,
    kFlagIsSynth = 1 << 8,
    kFlagNoSoundInStop = 1 << 9,
    kFlagCanDoubleReplacing = 1 << 12,
};

/// What the host asks of the plugin, through its dispatcher.
enum EffectOpcode : VstInt32 {
    effOpen = 0,
    effClose = 1,
    effSetProgram = 2,
    effGetProgram = 3,
    effGetProgramName = 5,
    effGetParamLabel = 6,
    effGetParamDisplay = 7,
    effGetParamName = 8,
    effSetSampleRate = 10,
    effSetBlockSize = 11,
    effMainsChanged = 12,
    effEditGetRect = 13,
    effEditOpen = 14,
    effEditClose = 15,
    effEditIdle = 19,
    effGetChunk = 23,
    effSetChunk = 24,
    effProcessEvents = 25,
    effCanBeAutomated = 26,
    effGetPlugCategory = 35,
    effGetEffectName = 45,
    effGetVendorString = 47,
    effGetProductString = 48,
    effGetVendorVersion = 49,
    effCanDo = 51,
    effGetTailSize = 52,
    effIdle = 53,
    effGetVstVersion = 58,
    effShellGetNextPlugin = 70,
    effStartProcess = 71,
    effStopProcess = 72,
    effSetProcessPrecision = 77,
};

/// What the plugin asks of the host, through the host callback.
enum HostOpcode : VstInt32 {
    audioMasterAutomate = 0,
    audioMasterVersion = 1,
    audioMasterCurrentId = 2,
    audioMasterIdle = 3,
    audioMasterWantMidi = 6,
    audioMasterGetTime = 7,
    audioMasterProcessEvents = 8,
    audioMasterIOChanged = 13,
    audioMasterNeedIdle = 14,
    audioMasterSizeWindow = 15,
    audioMasterGetSampleRate = 16,
    audioMasterGetBlockSize = 17,
    audioMasterGetInputLatency = 18,
    audioMasterGetOutputLatency = 19,
    audioMasterGetCurrentProcessLevel = 23,
    audioMasterGetAutomationState = 24,
    audioMasterGetVendorString = 32,
    audioMasterGetProductString = 33,
    audioMasterGetVendorVersion = 34,
    audioMasterCanDo = 37,
    audioMasterGetLanguage = 38,
    audioMasterGetDirectory = 41,
    audioMasterUpdateDisplay = 42,
    audioMasterBeginEdit = 43,
    audioMasterEndEdit = 44,
};

enum PlugCategory : VstInt32 {
    kCategoryUnknown = 0,
    kCategoryEffect = 1,
    kCategorySynth = 2,
    kCategoryShell = 10,
};

enum ProcessLevel : VstInt32 {
    kLevelUser = 1,
    kLevelRealtime = 2,
    kLevelOffline = 4,
};

enum ProcessPrecision : VstInt32 {
    kPrecision32 = 0,
    kPrecision64 = 1,
};

inline constexpr VstInt32 kHostVstVersion = 2400;

enum EventType : VstInt32 {
    kMidiType = 1,
};

/// 32 bytes on every platform.
struct MidiEvent {
    VstInt32 type;
    VstInt32 byteSize;
    VstInt32 deltaFrames;
    VstInt32 flags;
    VstInt32 noteLength;
    VstInt32 noteOffset;
    char midiData[4];
    char detune;
    char noteOffVelocity;
    char reserved1;
    char reserved2;
};
static_assert(sizeof(MidiEvent) == 32);

inline constexpr VstInt32 kMidiEventIsRealtime = 1;

/// A block's events: a count and that many pointers. The array is declared with two
/// entries and allocated longer, as every host does.
struct Events {
    VstInt32 numEvents;
    VstIntPtr reserved;
    MidiEvent* events[2];
};

struct TimeInfo {
    double samplePos;
    double sampleRate;
    double nanoSeconds;
    double ppqPos;
    double tempo;
    double barStartPos;
    double cycleStartPos;
    double cycleEndPos;
    VstInt32 timeSigNumerator;
    VstInt32 timeSigDenominator;
    VstInt32 smpteOffset;
    VstInt32 smpteFrameRate;
    VstInt32 samplesToNextClock;
    VstInt32 flags;
};

enum TimeInfoFlags : VstInt32 {
    kTransportChanged = 1 << 0,
    kTransportPlaying = 1 << 1,
    kTransportCycleActive = 1 << 2,
    kNanosValid = 1 << 8,
    kPpqPosValid = 1 << 9,
    kTempoValid = 1 << 10,
    kBarsValid = 1 << 11,
    kCyclePosValid = 1 << 12,
    kTimeSigValid = 1 << 13,
};

struct Rect {
    std::int16_t top;
    std::int16_t left;
    std::int16_t bottom;
    std::int16_t right;
};

} // namespace adx::plugin::vst2
