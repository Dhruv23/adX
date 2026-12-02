// adx-thread: main
//
// Scheduling for threads with a deadline that the audio device does not create itself:
// the parallel render helpers and the sandbox child's audio thread (phase_20.md 4.4).
//
// On Windows those threads join MMCSS where they are created; this header is the Darwin
// counterpart. A Mach time-constraint policy tells the kernel how often the thread
// wakes and how much of each period it needs, which is what keeps it on a performance
// core under load. Joining the device's audio workgroup is the second half and lives
// with the CoreAudio code.
#pragma once

namespace adx::rt {

/// Gives the calling thread a time-constraint policy for a deadline every
/// `periodSeconds`, needing about half of it. False where the platform has no such
/// policy (everything but Darwin) or the kernel refused it.
bool setRealtimeThreadPolicy(double periodSeconds) noexcept;

/// True when the calling thread runs under a time-constraint policy. For tests
/// (`rt_policy_set`); always false off Darwin.
[[nodiscard]] bool hasRealtimeThreadPolicy() noexcept;

/// Names the calling thread for debuggers and profilers, where the platform allows it.
void nameThisThread(const char* name) noexcept;

} // namespace adx::rt
