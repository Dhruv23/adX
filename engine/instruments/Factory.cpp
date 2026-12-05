// adx-thread: main
#include "engine/instruments/Factory.h"

#include <algorithm>

#include "engine/graph/nodes/TestToneNode.h"
#include "engine/instruments/additive/AdditiveInstrument.h"
#include "engine/instruments/drumsynth/DrumSynth.h"
#include "engine/instruments/dx7/Dx7Instrument.h"
#include "engine/instruments/fm/FmInstrument.h"
#include "engine/instruments/fmx/FmxInstrument.h"
#include "engine/instruments/gm/GmSetup.h"
#include "engine/instruments/granular/GranularInstrument.h"
#include "engine/instruments/midiout/MidiOutInstrument.h"
#include "engine/instruments/physical/PhysicalInstrument.h"
#include "engine/instruments/pool/SamplePoolChannel.h"
#include "engine/instruments/sampler/SamplerInstrument.h"
#include "engine/instruments/sampler/SamplerSetup.h"
#include "engine/instruments/slicer/Slicer.h"
#include "engine/instruments/va/VaInstrument.h"
#include "engine/instruments/voice/VoiceSetup.h"
#include "engine/instruments/wavetable/WavetableSetup.h"
#include "engine/plugin/PluginInstrument.h"
#include "engine/project/PluginRef.h"
#include "engine/project/Resources.h"
#include "engine/project/TypeCatalog.h"

namespace adx::instruments {

std::shared_ptr<graph::ChannelNode> makeInstrument(std::string_view type, std::uint32_t channelId,
                                                   std::uint16_t maxPolyphony,
                                                   project::VoiceStealMode stealMode) {
    if (type == "testtone") {
        return std::make_shared<graph::TestToneNode>(channelId, maxPolyphony, stealMode);
    }
    if (type == "additive") {
        return std::make_shared<AdditiveInstrument>(channelId, maxPolyphony, stealMode);
    }
    if (type == "sampler") {
        return std::make_shared<SamplerInstrument>(channelId, maxPolyphony, stealMode);
    }
    if (type == "va") {
        return std::make_shared<VaInstrument>(channelId, maxPolyphony, stealMode);
    }
    if (type == "slicer") {
        return std::make_shared<SlicerInstrument>(channelId, maxPolyphony, stealMode);
    }
    if (type == "pool") {
        return std::make_shared<SamplePoolChannel>(channelId, maxPolyphony, stealMode);
    }
    if (type == "drumsynth") {
        return std::make_shared<DrumSynth>(channelId, maxPolyphony, stealMode);
    }
    if (type == "granular") {
        return std::make_shared<GranularInstrument>(channelId, maxPolyphony, stealMode);
    }
    if (type == "gm") {
        return std::make_shared<GmInstrument>(channelId, maxPolyphony, stealMode);
    }
    if (type == "physical") {
        return std::make_shared<PhysicalInstrument>(channelId, maxPolyphony, stealMode);
    }
    if (type == "fm") {
        return std::make_shared<FmInstrument>(channelId, maxPolyphony, stealMode);
    }
    if (type == "fmx") {
        return std::make_shared<FmxInstrument>(channelId, maxPolyphony, stealMode);
    }
    if (type == "dx7") {
        return std::make_shared<dx7::Dx7Instrument>(channelId, maxPolyphony, stealMode);
    }
    if (type == "midiout") {
        return std::make_shared<MidiOutInstrument>(channelId, maxPolyphony, stealMode);
    }
    if (type == "wavetable") {
        return std::make_shared<WavetableInstrument>(channelId, maxPolyphony, stealMode);
    }
    if (type == "voice") {
        return std::make_shared<VoiceInstrument>(channelId, maxPolyphony, stealMode);
    }
    return std::make_shared<graph::SilentChannelNode>(channelId, maxPolyphony, stealMode);
}

std::shared_ptr<graph::ChannelNode> makeInstrument(const project::Channel& channel,
                                                   const InstrumentContext& context) {
    if (project::isPluginType(channel.instrument.type)) {
        return std::make_shared<plugin::PluginInstrument>(channel.id.value, channel.instrument.type,
                                                          channel.instrument.plugin);
    }
    std::shared_ptr<graph::ChannelNode> node = makeInstrument(
        channel.instrument.type, channel.id.value, channel.maxPolyphony, channel.stealMode);
    if (auto* sampler = dynamic_cast<ZoneSet*>(node.get())) {
        configureSampler(*sampler, channel, context.resources, context.pool);
    }
    if (auto* wavetable = dynamic_cast<WavetableInstrument*>(node.get())) {
        configureWavetable(*wavetable, channel, context.resources);
    }
    if (auto* voice = dynamic_cast<VoiceInstrument*>(node.get())) {
        configureVoice(*voice, channel, context.project, context.resources);
    }
    if (auto* gm = dynamic_cast<GmInstrument*>(node.get())) {
        configureGm(*gm, channel,
                    context.resources != nullptr ? context.resources->baseDirectory
                                                 : std::string{});
    }
    return node;
}

bool configMatches(const graph::ChannelNode& node, const project::Channel& channel,
                   const InstrumentContext& context) {
    if (const auto* hosted = dynamic_cast<const plugin::PluginInstrument*>(&node)) {
        // The plugin keeps its own voices: polyphony and stealing are not its node's.
        return hosted->core().matches(channel.instrument.type, channel.instrument.plugin);
    }
    if (node.maxPolyphony() != std::max<std::uint16_t>(channel.maxPolyphony, 1) ||
        node.stealMode() != channel.stealMode ||
        node.typeName() != canonicalType(channel.instrument.type)) {
        return false;
    }
    if (const auto* sampler = dynamic_cast<const ZoneSet*>(&node)) {
        return samplerMatches(*sampler, channel, context.resources, context.pool);
    }
    if (const auto* wavetable = dynamic_cast<const WavetableInstrument*>(&node)) {
        return wavetableMatches(*wavetable, channel, context.resources);
    }
    if (const auto* voice = dynamic_cast<const VoiceInstrument*>(&node)) {
        return voiceMatches(*voice, channel, context.project, context.resources);
    }
    if (const auto* gm = dynamic_cast<const GmInstrument*>(&node)) {
        return gmMatches(*gm, channel,
                         context.resources != nullptr ? context.resources->baseDirectory
                                                      : std::string{});
    }
    return true;
}

std::string_view canonicalType(std::string_view type) noexcept {
    if (type == "clap") {
        return "clap";
    }
    if (type == "vst3") {
        return "vst3";
    }
    if (type == "vst2") {
        return "vst2";
    }
    const project::TypeInfo* info = project::findInstrumentType(type);
    return info != nullptr ? info->name : std::string_view{};
}

} // namespace adx::instruments
