// adx-thread: main
#include "engine/rt/RealtimeThread.h"

#if defined(__APPLE__)
#    include <mach/mach.h>
#    include <mach/mach_time.h>
#    include <mach/thread_policy.h>
#    include <pthread.h>

#    include <cstdint>
#endif

namespace adx::rt {

#if defined(__APPLE__)
namespace {

std::uint32_t toAbsolute(double seconds) noexcept {
    mach_timebase_info_data_t base{};
    mach_timebase_info(&base);
    const double ticks =
        seconds * 1e9 * static_cast<double>(base.denom) / static_cast<double>(base.numer);
    return static_cast<std::uint32_t>(ticks);
}

} // namespace

bool setRealtimeThreadPolicy(double periodSeconds) noexcept {
    if (!(periodSeconds > 0.0)) {
        return false;
    }
    thread_time_constraint_policy_data_t policy{};
    policy.period = toAbsolute(periodSeconds);
    policy.computation = toAbsolute(periodSeconds * 0.5);
    policy.constraint = toAbsolute(periodSeconds);
    policy.preemptible = 1;
    const kern_return_t result = thread_policy_set(
        pthread_mach_thread_np(pthread_self()), THREAD_TIME_CONSTRAINT_POLICY,
        reinterpret_cast<thread_policy_t>(&policy), // NOLINT(*-reinterpret-cast) - Mach's API
        THREAD_TIME_CONSTRAINT_POLICY_COUNT);
    return result == KERN_SUCCESS;
}

bool hasRealtimeThreadPolicy() noexcept {
    thread_time_constraint_policy_data_t policy{};
    mach_msg_type_number_t count = THREAD_TIME_CONSTRAINT_POLICY_COUNT;
    boolean_t isDefault = FALSE;
    const kern_return_t result = thread_policy_get(
        pthread_mach_thread_np(pthread_self()), THREAD_TIME_CONSTRAINT_POLICY,
        reinterpret_cast<thread_policy_t>(&policy), // NOLINT(*-reinterpret-cast) - Mach's API
        &count, &isDefault);
    return result == KERN_SUCCESS && isDefault == FALSE && policy.period != 0;
}

void nameThisThread(const char* name) noexcept {
    pthread_setname_np(name);
}
#else
bool setRealtimeThreadPolicy(double periodSeconds) noexcept {
    static_cast<void>(periodSeconds);
    return false;
}

bool hasRealtimeThreadPolicy() noexcept {
    return false;
}

void nameThisThread(const char* name) noexcept {
    static_cast<void>(name);
}
#endif

} // namespace adx::rt
