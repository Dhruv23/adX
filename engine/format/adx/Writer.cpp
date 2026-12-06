#include "engine/format/adx/Writer.h"

#include <algorithm>
#include <string>
#include <variant>
#include <vector>

#include "engine/format/adx/Lexer.h"
#include "engine/format/adx/NoteName.h"
#include "engine/format/adx/Value.h"
#include "engine/project/ParamRegistry.h"
#include "engine/project/Project.h"

namespace adx::format {
namespace {

using project::Project;

/// Accumulates lines and hands out the indentation.
///
/// Everything the writer emits goes through here, so "exactly one blank line
/// between sections, none within" is enforced in one place rather than by every
/// caller remembering to add one.
class Emitter {
public:
    explicit Emitter(std::string_view lineEnding) : m_lineEnding(lineEnding) {}

    void line(std::string_view text) {
        m_out += text;
        m_out += m_lineEnding;
        m_pendingBlank = false;
    }

    void indented(std::size_t depth, std::string_view text) {
        m_out.append(depth * 2, ' ');
        line(text);
    }

    /// Starts a section, putting exactly one blank line before it unless it is the
    /// first thing in the file.
    void section(std::string_view header) {
        if (!m_out.empty() && !m_pendingBlank) {
            m_out += m_lineEnding;
            m_pendingBlank = true;
        }
        line(header);
    }

    [[nodiscard]] const std::string& text() const noexcept {
        return m_out;
    }

private:
    std::string m_out;
    std::string_view m_lineEnding;
    bool m_pendingBlank{false};
};

[[nodiscard]] std::string keyValue(std::string_view key, std::string_view value) {
    return std::string(key) + "=" + std::string(value);
}

/// Appends ` key=value` only when `value` differs from the default, which is what
/// keeps adding a note to a one-line diff instead of a twelve-field one.
void appendIfChanged(std::string& out, std::string_view key, double value, double fallback) {
    if (value == fallback) {
        return;
    }
    out += ' ';
    out += key;
    out += '=';
    out += formatDouble(value);
}

/// The float overload matters more than it looks. A float 0.3 widened to double is
/// 0.30000001192092896, and formatDouble faithfully writes all of it - so a gain of
/// 0.3 would come back out as a number nobody typed, and `fmt` would not be
/// idempotent because the second pass would read that longer number as exact.
void appendIfChanged(std::string& out, std::string_view key, float value, float fallback) {
    if (value == fallback) {
        return;
    }
    out += ' ';
    out += key;
    out += '=';
    out += formatFloat(value);
}

void appendIfChanged(std::string& out, std::string_view key, bool value, bool fallback) {
    if (value == fallback) {
        return;
    }
    out += ' ';
    out += key;
    out += '=';
    out += formatBool(value);
}

/// `fadein=<duration>` and, when it is not a straight line, `fadeincurve=<curve>`.
void appendFade(std::string& out, std::string_view key, const project::ClipFade& fade,
                const core::TempoMap& tempo) {
    if (fade.length.value <= 0) {
        return;
    }
    out += ' ';
    out += key;
    out += '=';
    out += formatDuration(fade.length, tempo);
    if (!(fade.curve == core::Curve{})) {
        out += ' ';
        out += key;
        out += "curve=";
        out += formatCurve(fade.curve);
    }
}

/// Residue belonging to one section, re-emitted verbatim at the end of it.
void emitResidue(Emitter& emitter, const project::Project& project, std::string_view type,
                 std::string_view name) {
    const ResidueBlock* block = project.residue.forSection(type, name);
    if (block == nullptr) {
        return;
    }
    for (const ResidueLine& residue : block->lines) {
        emitter.line(residue.raw);
    }
}

void writeProjectSection(Emitter& emitter, const Project& project) {
    emitter.section("[PROJECT]");
    // The writer emits v2 syntax, so the file it produces is a v2 file whatever the
    // project was read from. `meta.version` keeps the *source* version so the CLI can
    // say "this was a v1 file"; writing it here would produce v2 text labelled v1,
    // which the next load would then hand to the v1 shim.
    emitter.line(keyValue("ADX_VERSION",
                          std::to_string(std::max(project.meta.version, project::kAdxVersion))));
    if (!project.meta.title.empty()) {
        emitter.line(keyValue("TITLE", quoteAlways(project.meta.title)));
    }
    if (!project.meta.author.empty()) {
        emitter.line(keyValue("AUTHOR", quoteAlways(project.meta.author)));
    }
    if (!project.meta.created.empty()) {
        emitter.line(keyValue("CREATED", quoteAlways(project.meta.created)));
    }
    if (!project.resources.searchPaths.empty()) {
        std::string joined;
        for (const std::string& path : project.resources.searchPaths) {
            joined += joined.empty() ? "" : ";";
            joined += path;
        }
        emitter.line(keyValue("SAMPLE_PATHS", quoteAlways(joined)));
    }
    emitter.line(keyValue("TUNING", formatDouble(project.meta.tuning)));
    if (project.meta.loopEnabled) {
        emitter.line(keyValue("LOOP", formatPosition(project.meta.loopStart, project.tempo) + "-" +
                                          formatPosition(project.meta.loopEnd, project.tempo)));
    }
    emitResidue(emitter, project, "PROJECT", "");
}

void writeTempoSections(Emitter& emitter, const Project& project) {
    emitter.section("[TEMPO]");
    for (const core::TempoEvent& event : project.tempo.tempoEvents()) {
        std::string text = formatPosition(event.at, project.tempo);
        text += ' ';
        text += formatDouble(event.bpm);
        if (event.ramp) {
            text += " ramp";
        }
        emitter.line(text);
    }
    // A recorded performance's rate changes: the position and rate are for reading;
    // anchor, step and sr are what plays (P11-11).
    for (const core::RateEvent& event : project.tempo.rateEvents()) {
        const std::int64_t samples = event.anchor >> core::kRateFractionBits;
        const core::Ticks at =
            event.sampleRate == 0 ? core::Ticks{0}
                                  : project.tempo.toTicks(core::Samples{samples}, event.sampleRate);
        emitter.line(
            "RATE " + formatPosition(at, project.tempo) + ' ' +
            formatDouble(static_cast<double>(event.step) / static_cast<double>(core::kRateOne)) +
            " anchor=" + std::to_string(event.anchor) + " step=" + std::to_string(event.step) +
            " sr=" + std::to_string(event.sampleRate));
    }
    emitResidue(emitter, project, "TEMPO", "");

    emitter.section("[METER]");
    for (const core::MeterEvent& event : project.tempo.meterEvents()) {
        std::string text = formatPosition(event.at, project.tempo);
        text += ' ';
        text += std::to_string(event.numerator);
        text += '/';
        text += std::to_string(event.denominator);
        emitter.line(text);
    }
    emitResidue(emitter, project, "METER", "");
}

/// One ZONE line (docs/adx-format-v2.md, ZONE).
std::string formatZone(const Project& project, const project::SampleZone& zone) {
    const project::SampleRef* sample = project.resources.find(zone.sample);
    return "ZONE " + quoteAlways(sample != nullptr ? sample->path : std::string{}) +
           formatZoneFields(zone);
}

void writeChannel(Emitter& emitter, const Project& project, const project::Channel& channel) {
    emitter.section("[CHANNEL " + channel.name + "]");
    emitter.line(keyValue("INSTRUMENT", channel.instrument.type));
    if (const project::PluginRef& plugin = channel.instrument.plugin; !plugin.empty()) {
        emitter.line(keyValue("PLUGIN", quoteAlways(plugin.uid)));
        if (!plugin.name.empty()) {
            emitter.line(keyValue("PLUGIN_NAME", quoteAlways(plugin.name)));
        }
        if (!plugin.path.empty()) {
            emitter.line(keyValue("PLUGIN_PATH", quoteAlways(plugin.path)));
        }
        if (plugin.isolated) {
            emitter.line(keyValue("PLUGIN_ISOLATED", formatBool(true)));
        }
    }
    if (!channel.instrument.voicebank.empty()) {
        emitter.line(keyValue(channel.instrument.type == "gm" ? "BANK" : "VOICEBANK",
                              quoteAlways(channel.instrument.voicebank)));
    }
    emitter.line(keyValue("OUTPUT", "insert." + std::to_string(channel.output.value)));
    if (!channel.frozen.empty()) {
        emitter.line(keyValue("FROZEN", quoteAlways(channel.frozen)));
    }
    emitter.line(keyValue("POLYPHONY", std::to_string(channel.maxPolyphony)));
    if (channel.stealMode != project::VoiceStealMode::OldestReleased) {
        emitter.line(keyValue("STEAL", project::toString(channel.stealMode)));
    }
    emitter.line(keyValue("VOLUME", formatFloat(channel.volume)));
    emitter.line(keyValue("PAN", formatFloat(channel.pan)));
    if (channel.pitchOffsetCents != 0.0F) {
        emitter.line(keyValue("PITCH", formatFloat(channel.pitchOffsetCents)));
    }
    if (channel.muted) {
        emitter.line(keyValue("MUTE", formatBool(true)));
    }
    if (channel.soloed) {
        emitter.line(keyValue("SOLO", formatBool(true)));
    }
    if (!(channel.color == project::kDefaultColor)) {
        emitter.line(keyValue("COLOR", formatColor(channel.color)));
    }

    for (const project::ParamValue& param : channel.instrument.params) {
        std::string text = "PARAM " + param.name + "=" + formatDouble(param.value);
        if (param.hasCurve) {
            text += " curve=";
            text += formatCurve(param.curve);
        }
        emitter.line(text);
    }

    for (const project::SampleZone& zone : channel.instrument.zones) {
        emitter.line(formatZone(project, zone));
    }

    if (channel.noteFilter.keyLow != 0 || channel.noteFilter.keyHigh < 127) {
        emitter.line(keyValue("KEYS", std::to_string(channel.noteFilter.keyLow) + ".." +
                                          std::to_string(channel.noteFilter.keyHigh)));
    }
    if (channel.noteFilter.velocityLow != 0 || channel.noteFilter.velocityHigh < 127) {
        emitter.line(keyValue("VELOCITY", std::to_string(channel.noteFilter.velocityLow) + ".." +
                                              std::to_string(channel.noteFilter.velocityHigh)));
    }

    if (channel.arp.mode != project::ArpMode::Off) {
        std::string text = "ARP mode=";
        text += project::toString(channel.arp.mode);
        text += " rate=";
        text += formatFraction(channel.arp.rate);
        text += " octaves=";
        text += std::to_string(channel.arp.octaves);
        text += " gate=";
        text += formatFloat(channel.arp.gate);
        emitter.line(text);
    }

    // Last, on a line of its own: the opaque remainder never sits between lines a
    // reader diffs (phase_9.md §4.7).
    if (!channel.instrument.plugin.state.empty()) {
        emitter.line(keyValue("STATE", quoteAlways("base64:" + channel.instrument.plugin.state)));
    }

    emitResidue(emitter, project, "CHANNEL", channel.name);
}

/// Appends a note's slide, bend and lyric. Absent ones write nothing, so a file that
/// uses none of them is byte-identical to what Phase 2 wrote (phase_4.md §4.0).
void appendExtras(std::string& text, const Project& project, const project::NoteExtras* extras) {
    if (extras == nullptr) {
        return;
    }
    if (extras->slide.has_value()) {
        text += " slide=";
        text += formatSlide(*extras->slide, project.tempo);
    }
    if (!extras->pitchCurve.empty()) {
        text += " bend=";
        text += formatBend(extras->pitchCurve, project.tempo);
    }
    if (!extras->lyric.empty()) {
        text += " lyric=";
        text += quoteAlways(extras->lyric);
    }
}

void writeBreakpoints(Emitter& emitter, const Project& project,
                      const std::vector<project::Breakpoint>& points, std::size_t depth) {
    for (const project::Breakpoint& point : points) {
        std::string body = formatPosition(point.at, project.tempo);
        body += ' ';
        body += formatFloat(point.value);
        if (point.curve.kind != core::CurveKind::Linear || point.curve.tension != 0.0F) {
            body += ' ';
            body += formatCurve(point.curve);
        }
        emitter.indented(depth, body);
    }
}

void writeNoteClip(Emitter& emitter, const Project& project, const project::NoteClip& clip) {
    const project::Channel* channel = project.find(clip.channel);
    if (channel == nullptr) {
        return;
    }
    emitter.line("NOTES " + quoteIfNeeded(channel->name));

    // Sorted by (start, pitch), so two projects that differ only in edit history
    // write the same bytes.
    std::vector<const project::Note*> ordered;
    ordered.reserve(clip.notes.size());
    for (const project::Note& note : clip.notes) {
        ordered.push_back(&note);
    }
    std::ranges::sort(ordered, [](const project::Note* lhs, const project::Note* rhs) {
        return project::noteOrderBefore(*lhs, *rhs);
    });

    for (const project::Note* note : ordered) {
        std::string text = midiToNoteName(note->pitch);
        text += ' ';
        text += formatPosition(note->start, project.tempo);
        text += ' ';
        text += formatDuration(note->length, project.tempo);
        text += ' ';
        text += std::to_string(note->velocity);
        appendIfChanged(text, "pan", note->pan, 0.0F);
        appendIfChanged(text, "cutoff", note->cutoff, 0.0F);
        appendIfChanged(text, "res", note->resonance, 0.0F);
        appendIfChanged(text, "fine", static_cast<double>(note->fineTuneCents), 0.0);
        appendIfChanged(text, "rel", static_cast<double>(note->releaseVelocity),
                        static_cast<double>(project::kDefaultReleaseVelocity));
        appendIfChanged(text, "mute", note->muted, false);
        appendIfChanged(text, "ch", static_cast<double>(note->part) + 1.0, 1.0);
        appendExtras(text, project, clip.extrasFor(note->id));
        emitter.indented(1, text);
    }
}

void writeAutomationClip(Emitter& emitter, const Project& project,
                         const project::AutomationClip& clip, std::size_t depth) {
    std::string path = project::ParamRegistry::pathOf(clip.target, project);
    if (path.empty()) {
        // The target was deleted. The original text is still the best thing to write:
        // it says what the user meant, and a reload reports it rather than losing it.
        path = clip.targetPath;
    }
    if (path.empty()) {
        return;
    }
    emitter.indented(depth, "AUTOMATION " + path);
    for (const project::Breakpoint& point : clip.points) {
        std::string text = formatPosition(point.at, project.tempo);
        text += ' ';
        text += formatFloat(point.value);
        if (point.curve.kind != core::CurveKind::Linear || point.curve.tension != 0.0F) {
            text += ' ';
            text += formatCurve(point.curve);
        }
        emitter.indented(depth + 1, text);
    }
}

void writePattern(Emitter& emitter, const Project& project, const project::Pattern& pattern) {
    emitter.section("[PATTERN " + pattern.name + "]");
    emitter.line(keyValue("LENGTH", formatDuration(pattern.length, project.tempo)));
    if (!(pattern.color == project::kDefaultColor)) {
        emitter.line(keyValue("COLOR", formatColor(pattern.color)));
    }
    for (const project::NoteClip& clip : pattern.noteClips) {
        writeNoteClip(emitter, project, clip);
    }
    for (const project::MiniNotationSource& source : pattern.mini) {
        const project::Channel* channel = project.find(source.channel);
        if (channel == nullptr) {
            continue;
        }
        emitter.line("MINI " + quoteIfNeeded(channel->name));
        for (const std::string& text : source.lines) {
            emitter.indented(1, text);
        }
    }
    for (const project::AutomationClip& clip : pattern.autoClips) {
        writeAutomationClip(emitter, project, clip, 0);
    }
    emitResidue(emitter, project, "PATTERN", pattern.name);
}

void writePlaylistItem(Emitter& emitter, const Project& project,
                       const project::PlaylistItem& item) {
    std::string text;
    const project::AutomationClip* lane = nullptr;

    if (const auto* ref = std::get_if<project::PatternRef>(&item.content)) {
        const project::Pattern* pattern = project.find(ref->pattern);
        if (pattern == nullptr) {
            return;
        }
        text = "PATTERN " + quoteIfNeeded(pattern->name);
    } else if (const auto* audio = std::get_if<project::AudioClipRef>(&item.content)) {
        const project::SampleRef* sample = project.resources.find(audio->sample);
        if (sample == nullptr) {
            return;
        }
        text = "AUDIO " + quoteAlways(sample->path);
    } else if (const auto* automation = std::get_if<project::AutomationRef>(&item.content)) {
        lane = project.findAutomationClip(automation->clip);
        if (lane == nullptr) {
            return;
        }
        std::string path = project::ParamRegistry::pathOf(lane->target, project);
        if (path.empty()) {
            path = lane->targetPath;
        }
        text = "AUTOMATION " + path;
    } else {
        return;
    }

    text += ' ';
    text += formatPosition(item.start, project.tempo);
    if (item.length.value > 0) {
        text += " length=";
        text += formatDuration(item.length, project.tempo);
    }
    if (item.sourceOffset.value > 0) {
        text += " offset=";
        text += formatDuration(item.sourceOffset, project.tempo);
    }
    if (const auto* ref = std::get_if<project::PatternRef>(&item.content)) {
        appendIfChanged(text, "gain", ref->gain, 1.0F);
    }
    const auto* audio = std::get_if<project::AudioClipRef>(&item.content);
    if (audio != nullptr) {
        appendIfChanged(text, "stretch", audio->stretch, 1.0F);
        appendIfChanged(text, "pitch", audio->pitchSemitones, 0.0F);
        appendIfChanged(text, "reverse", audio->reverse, false);
        appendFade(text, "fadein", audio->fadeIn, project.tempo);
        appendFade(text, "fadeout", audio->fadeOut, project.tempo);
        if (audio->crossfade == project::CrossfadeKind::Linear) {
            text += " crossfade=linear";
        }
        if (!audio->edits.empty()) {
            text += " edit=";
            for (const project::ClipEdit& edit : audio->edits) {
                if (&edit != audio->edits.data()) {
                    text += ',';
                }
                text += project::toString(edit.kind);
                if (edit.kind != project::EditKind::Reverse &&
                    edit.kind != project::EditKind::RemoveDc) {
                    text += ':';
                    text += formatFloat(edit.amount);
                }
            }
        }
    }
    appendIfChanged(text, "mute", item.muted, false);
    if (item.lane != 0) {
        text += " lane=";
        text += std::to_string(item.lane);
    }
    emitter.indented(1, text);

    if (lane != nullptr) {
        writeBreakpoints(emitter, project, lane->points, 2);
        return;
    }
    if (audio != nullptr) {
        for (const project::WarpMarker& marker : audio->warps) {
            emitter.indented(2, "WARP " + formatDouble(marker.source) + ' ' +
                                    formatDuration(marker.at, project.tempo));
        }
    }
    for (const project::ClipEnvelope& envelope : item.envelopes) {
        std::string target;
        if (envelope.local != project::ClipTarget::Param) {
            target = project::toString(envelope.local);
        } else {
            target = project::ParamRegistry::pathOf(envelope.target, project);
            if (target.empty()) {
                target = envelope.targetPath;
            }
        }
        if (target.empty()) {
            continue;
        }
        emitter.indented(2, "ENVELOPE " + target);
        writeBreakpoints(emitter, project, envelope.points, 3);
    }
}

void writeTracks(Emitter& emitter, const Project& project,
                 const std::vector<project::PlaylistTrack>& tracks) {
    for (const project::PlaylistTrack& track : tracks) {
        std::string text = "TRACK " + std::to_string(track.id.value);
        if (!track.name.empty()) {
            text += " name=";
            text += quoteAlways(track.name);
        }
        if (track.height != project::kDefaultTrackHeight) {
            text += " height=";
            text += std::to_string(track.height);
        }
        appendIfChanged(text, "mute", track.muted, false);
        appendIfChanged(text, "solo", track.soloed, false);
        if (track.group.valid()) {
            text += " group=";
            text += std::to_string(track.group.value);
        }
        appendIfChanged(text, "collapsed", track.collapsed, false);
        if (track.output.valid() && track.output != project.mixer.master) {
            text += " out=insert.";
            text += std::to_string(track.output.value);
        }
        if (!(track.color == project::kDefaultColor)) {
            text += " color=";
            text += formatColor(track.color);
        }
        emitter.line(text);
        for (const project::PlaylistItem& item : track.items) {
            writePlaylistItem(emitter, project, item);
        }
    }
}

void writePlaylist(Emitter& emitter, const Project& project) {
    emitter.section("[PLAYLIST]");
    if (!project.playlist.arrangementName.empty()) {
        emitter.line(keyValue("NAME", project.playlist.arrangementName));
    }
    writeTracks(emitter, project, project.playlist.tracks);
    emitResidue(emitter, project, "PLAYLIST", "");
    // The arrangements that are not live, each in its own section of the same grammar
    // (docs/adx-format-v2.md 7.4).
    for (const project::Arrangement& arrangement : project.playlist.arrangements) {
        emitter.section("[ARRANGEMENT " + arrangement.name + "]");
        writeTracks(emitter, project, arrangement.tracks);
        emitResidue(emitter, project, "ARRANGEMENT", arrangement.name);
    }
}

/// One [MACRO] section (docs/adx-format-v2.md, MACRO).
void writeMacro(Emitter& emitter, const Project& project, const project::Macro& macro) {
    emitter.section("[MACRO " + macro.name + "]");
    emitter.line(keyValue("VALUE", formatFloat(macro.value)));
    for (const project::MacroTarget& target : macro.targets) {
        std::string path = project::ParamRegistry::pathOf(target.target, project);
        if (path.empty()) {
            path = target.path;
        }
        std::string text = "TARGET " + path + " range=" + formatFloat(target.minimum) + ".." +
                           formatFloat(target.maximum);
        if (!(target.curve == core::Curve{})) {
            text += " curve=";
            text += formatCurve(target.curve);
        }
        emitter.line(text);
    }
    emitResidue(emitter, project, "MACRO", macro.name);
}

void writeController(Emitter& emitter, const Project& project,
                     const project::Controller& controller) {
    using project::ControllerKind;
    emitter.section("[CONTROLLER " + controller.name + "]");
    emitter.line(keyValue("TYPE", project::toString(controller.kind)));
    std::string target = project::ParamRegistry::pathOf(controller.target, project);
    if (target.empty()) {
        target = controller.targetPath;
    }
    if (!target.empty()) {
        emitter.line(keyValue("TARGET", target));
    }
    const project::Controller defaults;
    const auto number = [&emitter](std::string_view key, float value, float fallback) {
        if (value != fallback) {
            emitter.line(keyValue(key, formatFloat(value)));
        }
    };
    switch (controller.kind) {
    case ControllerKind::Lfo:
        if (controller.shape != defaults.shape) {
            emitter.line(keyValue("SHAPE", project::toString(controller.shape)));
        }
        if (controller.period != defaults.period) {
            emitter.line(keyValue("PERIOD", formatDuration(controller.period, project.tempo)));
        }
        number("PHASE", controller.phase, defaults.phase);
        if (controller.seed != defaults.seed) {
            emitter.line(keyValue("SEED", std::to_string(controller.seed)));
        }
        break;
    case ControllerKind::Formula:
        emitter.line(keyValue("FORMULA", quoteAlways(controller.formula)));
        if (controller.period != defaults.period) {
            emitter.line(keyValue("PERIOD", formatDuration(controller.period, project.tempo)));
        }
        number("PHASE", controller.phase, defaults.phase);
        number("A", controller.a, defaults.a);
        number("B", controller.b, defaults.b);
        number("C", controller.c, defaults.c);
        break;
    case ControllerKind::Keyboard:
        if (const project::Channel* source = project.find(controller.sourceChannel)) {
            emitter.line(keyValue("SOURCE", "channel." + quoteIfNeeded(source->name)));
        }
        if (controller.input != defaults.input) {
            emitter.line(keyValue("INPUT", project::toString(controller.input)));
        }
        if (controller.low != defaults.low || controller.high != defaults.high) {
            emitter.line(keyValue("RANGE", std::to_string(controller.low) + ".." +
                                               std::to_string(controller.high)));
        }
        number("GLIDE", controller.glideMs, defaults.glideMs);
        break;
    case ControllerKind::Xy: {
        std::string targetY = project::ParamRegistry::pathOf(controller.targetY, project);
        if (targetY.empty()) {
            targetY = controller.targetYPath;
        }
        if (!targetY.empty()) {
            emitter.line(keyValue("TARGET_Y", targetY));
        }
        number("X", controller.x, defaults.x);
        number("Y", controller.y, defaults.y);
        break;
    }
    case ControllerKind::Envelope:
        if (const project::Channel* source = project.find(controller.sourceChannel)) {
            emitter.line(keyValue("SOURCE", "channel." + quoteIfNeeded(source->name)));
        }
        number("ATTACK", controller.attackMs, defaults.attackMs);
        number("DECAY", controller.decayMs, defaults.decayMs);
        number("SUSTAIN", controller.sustain, defaults.sustain);
        number("RELEASE", controller.releaseMs, defaults.releaseMs);
        break;
    case ControllerKind::Peak:
        if (controller.sourceInsert.valid()) {
            emitter.line(
                keyValue("SOURCE", "insert." + std::to_string(controller.sourceInsert.value)));
        }
        number("ATTACK", controller.attackMs, defaults.attackMs);
        number("RELEASE", controller.releaseMs, defaults.releaseMs);
        number("GAIN", controller.gainDb, defaults.gainDb);
        break;
    }
    number("DEPTH", controller.depth, defaults.depth);
    number("CENTER", controller.center, defaults.center);
    emitResidue(emitter, project, "CONTROLLER", controller.name);
}

void writeMixer(Emitter& emitter, const Project& project) {
    emitter.section("[MIXER]");
    for (const project::Insert& insert : project.mixer.inserts) {
        std::string text = "INSERT " + std::to_string(insert.id.value);
        if (!insert.name.empty()) {
            text += " name=";
            text += quoteAlways(insert.name);
        }
        appendIfChanged(text, "gain", insert.gain, 1.0F);
        appendIfChanged(text, "pan", insert.pan, 0.0F);
        appendIfChanged(text, "width", insert.stereoSeparation, 1.0F);
        appendIfChanged(text, "mute", insert.muted, false);
        appendIfChanged(text, "solo", insert.soloed, false);
        appendIfChanged(text, "invert", insert.polarityInvert, false);
        if (!(insert.color == project::kDefaultColor)) {
            text += " color=";
            text += formatColor(insert.color);
        }
        emitter.line(text);

        for (const project::Slot& slot : insert.slots) {
            std::string body = "SLOT " + std::to_string(slot.id.value) + " " + slot.type;
            appendIfChanged(body, "mix", slot.mix, 1.0F);
            appendIfChanged(body, "bypass", slot.bypass, false);
            if (slot.sidechain.valid()) {
                body += " sidechain=insert." + std::to_string(slot.sidechain.value);
            }
            if (const project::SampleRef* impulse = project.resources.find(slot.impulse)) {
                body += " ir=" + quoteAlways(impulse->path);
            }
            if (!slot.plugin.empty()) {
                body += " plugin=" + quoteAlways(slot.plugin.uid);
                if (!slot.plugin.name.empty()) {
                    body += " name=" + quoteAlways(slot.plugin.name);
                }
                if (!slot.plugin.path.empty()) {
                    body += " path=" + quoteAlways(slot.plugin.path);
                }
                if (slot.plugin.isolated) {
                    body += " isolated=yes";
                }
            }
            for (const project::SlotParam& param : slot.params) {
                body += ' ';
                body += param.name;
                body += '=';
                body += formatDouble(param.value);
            }
            emitter.indented(1, body);
            if (!slot.plugin.state.empty()) {
                // Quoted: base64's '=' padding would otherwise read as a key=value.
                emitter.indented(2, "STATE " + quoteAlways("base64:" + slot.plugin.state));
            }
        }
        for (const project::Send& send : insert.sends) {
            std::string body = "SEND " + std::to_string(send.id.value) + " insert." +
                               std::to_string(send.target.value);
            appendIfChanged(body, "level", send.level, 0.0F);
            appendIfChanged(body, "pre", send.preFader, false);
            emitter.indented(1, body);
        }
    }
    for (const project::Route& route : project.mixer.routes) {
        emitter.line("ROUTE insert." + std::to_string(route.from.value) + " -> insert." +
                     std::to_string(route.to.value));
    }
    emitResidue(emitter, project, "MIXER", "");
}

/// "1,2,10" for a channel mask; empty when every channel passes.
std::string formatChannels(std::uint16_t mask) {
    if (mask == 0xFFFF) {
        return {};
    }
    std::string out;
    for (unsigned c = 0; c < 16; ++c) {
        if ((mask & (1U << c)) != 0) {
            out += (out.empty() ? "" : ",") + std::to_string(c + 1);
        }
    }
    return out;
}

void writeMidi(Emitter& emitter, const Project& project) {
    if (project.midi.empty()) {
        return;
    }
    emitter.section("[MIDI]");
    for (const project::MidiRouteSetting& route : project.midi.routes) {
        const project::Channel* channel = project.find(route.target);
        if (channel == nullptr) {
            continue; // the channel is gone, and so is its route
        }
        std::string text = "ROUTE " + quoteIfNeeded(channel->name);
        if (!route.device.empty()) {
            text += " device=" + quoteAlways(route.device);
        }
        if (const std::string channels = formatChannels(route.channels); !channels.empty()) {
            text += " channels=" + channels;
        }
        if (route.keyLow != 0 || route.keyHigh != 127) {
            text += " keys=" + std::to_string(route.keyLow) + ".." + std::to_string(route.keyHigh);
        }
        if (route.velocityLow != 1 || route.velocityHigh != 127) {
            text += " vel=" + std::to_string(route.velocityLow) + ".." +
                    std::to_string(route.velocityHigh);
        }
        if (route.transpose != 0) {
            text += " transpose=" + std::to_string(route.transpose);
        }
        if (route.curve != 0.0F) {
            text += " curve=" + formatFloat(route.curve);
        }
        emitter.line(text);
    }
    for (const project::MidiBinding& binding : project.midi.bindings) {
        // Through the ref, so a renamed channel's binding is written with its new name;
        // the spelling the file had when the target no longer exists.
        std::string path = binding.target.valid()
                               ? project::ParamRegistry::pathOf(binding.target, project)
                               : std::string{};
        if (path.empty()) {
            path = binding.targetPath;
        }
        std::string text = std::string("LEARN ") + project::toString(binding.kind) + " " +
                           std::to_string(binding.number) + " " + path;
        if (binding.channel != project::kAnyMidiChannel) {
            text += " channel=" + std::to_string(binding.channel + 1);
        }
        if (!binding.device.empty()) {
            text += " device=" + quoteAlways(binding.device);
        }
        if (binding.minimum != 0.0F) {
            text += " min=" + formatFloat(binding.minimum);
        }
        if (binding.maximum != 1.0F) {
            text += " max=" + formatFloat(binding.maximum);
        }
        if (binding.toggle) {
            text += " toggle=yes";
        }
        emitter.line(text);
    }
    emitResidue(emitter, project, "MIDI", "");
}

void writeMarkers(Emitter& emitter, const Project& project) {
    if (project.markers.empty()) {
        return;
    }
    emitter.section("[MARKERS]");
    std::vector<const project::Marker*> ordered;
    ordered.reserve(project.markers.size());
    for (const project::Marker& marker : project.markers) {
        ordered.push_back(&marker);
    }
    std::ranges::stable_sort(ordered, [](const project::Marker* lhs, const project::Marker* rhs) {
        return lhs->at < rhs->at;
    });
    for (const project::Marker* marker : ordered) {
        emitter.line(formatPosition(marker->at, project.tempo) + " " + quoteAlways(marker->name));
    }
    emitResidue(emitter, project, "MARKERS", "");
}

void writeSession(Emitter& emitter, const Project& project) {
    const project::SessionModel& model = project.session;
    if (model.empty()) {
        return;
    }
    emitter.section("[SESSION]");
    emitter.line(keyValue("QUANTIZE", session::toString(model.quantize)));
    for (const project::SessionScene& scene : model.scenes) {
        std::string text = "SCENE " + quoteAlways(scene.name);
        if (scene.tempo) {
            text += " tempo=" + formatFloat(static_cast<float>(*scene.tempo));
        }
        emitter.line(text);
    }
    for (const project::SessionTrack& track : model.tracks) {
        const project::Channel* channel = project.find(track.channel);
        if (channel == nullptr) {
            continue;
        }
        std::string text = "TRACK " + quoteIfNeeded(channel->name);
        if (track.linked.valid()) {
            text += " linked=" + std::to_string(track.linked.value);
        }
        if (!track.stopOnEmptyScene) {
            text += " stop_on_empty=no";
        }
        emitter.line(text);
        for (std::size_t row = 0; row < track.slots.size(); ++row) {
            if (!track.slots[row].has_value()) {
                continue;
            }
            const project::ClipSlot& slot = *track.slots[row];
            std::string cell = std::to_string(row + 1);
            if (slot.sample.valid()) {
                const project::SampleRef* sample = project.resources.find(slot.sample);
                if (sample == nullptr) {
                    continue;
                }
                cell += " AUDIO " + quoteAlways(sample->path);
            } else {
                const project::Pattern* pattern = project.find(slot.pattern);
                if (pattern == nullptr) {
                    continue;
                }
                cell += " " + quoteIfNeeded(pattern->name);
            }
            if (slot.length.value > 0) {
                cell += " length=" + formatPosition(slot.length, project.tempo);
            }
            if (!slot.loop) {
                cell += " loop=no";
            }
            if (slot.quantize != session::LaunchQuantize::Global) {
                cell += std::string(" quantize=") + session::toString(slot.quantize);
            }
            if (slot.follow != session::FollowAction::None) {
                cell += std::string(" follow=") + session::toString(slot.follow);
            }
            if (slot.followRepeats != 1) {
                cell += " repeats=" + std::to_string(slot.followRepeats);
            }
            if (slot.legato) {
                cell += " legato=yes";
            }
            if (slot.gain != 1.0F) {
                cell += " gain=" + formatFloat(slot.gain);
            }
            emitter.indented(1, cell);
        }
    }
    emitResidue(emitter, project, "SESSION", "");
}

/// Whole sections the model never understood, re-emitted after everything it did.
///
/// After, not in place: their original position is between two sections whose own
/// order is canonical, and there is no canonical answer to "between which two".
/// Putting them at the end makes the rule simple, stable and idempotent, which is
/// what Rule 2 actually needs (docs/adx-format-v2.md §9).
void writeUnknownSections(Emitter& emitter, const Project& project) {
    for (const ResidueBlock& block : project.residue.blocks) {
        if (!block.wholeSection) {
            continue;
        }
        emitter.section(block.headerRaw);
        for (const ResidueLine& line : block.lines) {
            emitter.line(line.raw);
        }
    }
}

} // namespace

std::string write(const Project& project, const WriteOptions& options) {
    Emitter emitter(options.lineEnding);

    writeProjectSection(emitter, project);
    writeTempoSections(emitter, project);
    for (const project::Channel& channel : project.channels) {
        writeChannel(emitter, project, channel);
    }
    for (const project::Pattern& pattern : project.patterns) {
        writePattern(emitter, project, pattern);
    }
    writePlaylist(emitter, project);
    writeMixer(emitter, project);
    for (const project::Controller& controller : project.controllers) {
        writeController(emitter, project, controller);
    }
    for (const project::Macro& macro : project.macros) {
        writeMacro(emitter, project, macro);
    }
    writeMidi(emitter, project);
    writeMarkers(emitter, project);
    writeSession(emitter, project);
    writeUnknownSections(emitter, project);

    std::string out;
    if (options.emitBom) {
        out += "\xEF\xBB\xBF";
    }
    out += emitter.text();
    return out;
}

} // namespace adx::format
