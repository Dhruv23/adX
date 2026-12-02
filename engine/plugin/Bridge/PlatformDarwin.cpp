// adx-thread: main
//
// Platform.h on a Mac (phase_20.md 4.3). The Windows half is PlatformWin32.cpp; the
// interface, Phase 9's protocol and its watchdog are the same on both.
//
// - SharedRegion: shm_open + ftruncate + mmap(MAP_SHARED). The creator unlinks the
//   name when it closes.
// - Event: a 32-bit word in a small shared region of its own. set() stores 1 and wakes
//   one waiter (os_sync_wake_by_address_any, SHARED); wait() takes the 1 back
//   (auto-reset) or sleeps on the word with a timeout (os_sync_wait_on_address, SHARED).
//   Neither allocates nor locks, so Phase 9 §4.3's audio-thread rules hold. Needs macOS
//   14.4, the deployment target.
// - ChildProcess: posix_spawn with only stdin, stdout and stderr inherited
//   (POSIX_SPAWN_CLOEXEC_DEFAULT); waitExit is a kqueue NOTE_EXIT, not a sleep loop.
// - Library: a .clap is a bundle directory here; its executable comes from CFBundle,
//   then dlopen. VST3 loads through the SDK's own module_mac.mm (bundleEntry).
#include "engine/plugin/Bridge/AudioLink.h"
#include "engine/plugin/Bridge/Platform.h"

#if !defined(__APPLE__)
#    error "PlatformDarwin.cpp is the Mac half of Platform.h"
#endif

#include <algorithm>
#include <array>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <cstring>
#include <filesystem>
#include <memory>
#include <string_view>
#include <thread>

#include <CoreFoundation/CoreFoundation.h>
#include <crt_externs.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <mach/mach_time.h>
#include <os/clock.h>
#include <os/os_sync_wait_on_address.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <sys/event.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

namespace adx::plugin::bridge {

namespace {

// --- handles ---------------------------------------------------------------------
// Platform.h's handles are void*. A pipe is its fd + 1 (so 0 stays "none"), a process
// its pid.

void* fdHandle(int fd) noexcept {
    return reinterpret_cast<void*>(static_cast<std::intptr_t>(fd) +
                                   1); // NOLINT(*-reinterpret-cast,performance-no-int-to-ptr)
}

int handleFd(void* handle) noexcept {
    return static_cast<int>(reinterpret_cast<std::intptr_t>(handle) -
                            1); // NOLINT(*-reinterpret-cast)
}

void* pidHandle(pid_t pid) noexcept {
    return reinterpret_cast<void*>(
        static_cast<std::intptr_t>(pid)); // NOLINT(*-reinterpret-cast,performance-no-int-to-ptr)
}

pid_t handlePid(void* handle) noexcept {
    return static_cast<pid_t>(
        reinterpret_cast<std::intptr_t>(handle)); // NOLINT(*-reinterpret-cast)
}

void closeFd(void*& handle) noexcept {
    if (handle != nullptr) {
        ::close(handleFd(handle));
    }
    handle = nullptr;
}

std::string lastError(const char* what) {
    return std::string(what) + " failed (" + std::strerror(errno) +
           ")"; // NOLINT(concurrency-mt-unsafe)
}

std::filesystem::path pathOf(const std::string& utf8) {
    std::u8string u8;
    u8.reserve(utf8.size());
    for (const char c : utf8) {
        u8.push_back(static_cast<char8_t>(c));
    }
    return std::filesystem::path{u8};
}

std::uint64_t nowNanos() noexcept {
    return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
}

using Word = std::atomic<std::uint32_t>;
static_assert(sizeof(Word) == sizeof(std::uint32_t) && Word::is_always_lock_free);

Word* wordOf(void* event) noexcept {
    return static_cast<Word*>(event);
}

/// Takes a pending signal, if there is one: the auto-reset half of an Event.
bool consume(Word* word) noexcept {
    return word->exchange(0, std::memory_order_acq_rel) != 0;
}

/// Records the child's status the way Windows reports an exit code: the process's own
/// code, or 128 + the signal that ended it.
std::uint32_t exitCodeOf(int status) noexcept {
    if (WIFEXITED(status)) {
        return static_cast<std::uint32_t>(WEXITSTATUS(status));
    }
    if (WIFSIGNALED(status)) {
        return 128U + static_cast<std::uint32_t>(WTERMSIG(status));
    }
    return 0;
}

void ignoreSigpipe() noexcept {
    // A write to a pipe whose reader died must fail with EPIPE, not end the process:
    // the host survives a crashed child, and the child an exited host.
    static const bool done = [] {
        ::signal(SIGPIPE, SIG_IGN);
        return true;
    }();
    static_cast<void>(done);
}

} // namespace

std::string uniqueName(const char* prefix) {
    // "adx-plugin-region" -> 'r': the kind, in one letter. The pid and counter make it
    // unique in this boot; the clock's low bits keep a reused pid from colliding with
    // a name a crashed host left behind.
    static std::atomic<std::uint32_t> counter{0};
    const std::string_view text{prefix};
    const std::size_t dash = text.rfind('-');
    const char kind = text.empty() ? 'x' : text[dash == std::string_view::npos ? 0 : dash + 1];
    std::string name = "/adx";
    name.push_back(kind);
    name += std::to_string(::getpid());
    name.push_back('.');
    name += std::to_string(counter.fetch_add(1));
    name.push_back('.');
    name += std::to_string(mach_absolute_time() % 100000U);
    if (name.size() > 30) {
        name.resize(30); // PSHMNAMLEN is 31, the leading '/' included
    }
    return name;
}

// --- SharedRegion ------------------------------------------------------------------

SharedRegion::~SharedRegion() {
    close();
}

SharedRegion::SharedRegion(SharedRegion&& other) noexcept
    : m_mapping(other.m_mapping), m_view(other.m_view), m_size(other.m_size),
      m_name(std::move(other.m_name)), m_owner(other.m_owner) {
    other.m_mapping = nullptr;
    other.m_view = nullptr;
    other.m_owner = false;
}

SharedRegion& SharedRegion::operator=(SharedRegion&& other) noexcept {
    if (this != &other) {
        close();
        m_mapping = other.m_mapping;
        m_view = other.m_view;
        m_size = other.m_size;
        m_name = std::move(other.m_name);
        m_owner = other.m_owner;
        other.m_mapping = nullptr;
        other.m_view = nullptr;
        other.m_owner = false;
    }
    return *this;
}

bool SharedRegion::create(const std::string& name, std::size_t size) {
    close();
    ::shm_unlink(name.c_str()); // a name a crashed host left behind
    const int fd =
        ::shm_open(name.c_str(), O_CREAT | O_EXCL | O_RDWR, S_IRUSR | S_IWUSR); // NOLINT(*-vararg)
    if (fd < 0) {
        return false;
    }
    void* view = MAP_FAILED;
    if (::ftruncate(fd, static_cast<off_t>(size)) == 0) {
        view = ::mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    }
    ::close(fd);
    if (view == MAP_FAILED) {
        ::shm_unlink(name.c_str());
        return false;
    }
    m_view = view;
    m_size = size;
    m_name = name;
    m_owner = true;
    // Zeroed by the kernel; touch it so the audio thread never page-faults into it.
    std::memset(m_view, 0, size);
    return true;
}

bool SharedRegion::open(const std::string& name, std::size_t size) {
    close();
    const int fd = ::shm_open(name.c_str(), O_RDWR); // NOLINT(*-vararg)
    if (fd < 0) {
        return false;
    }
    void* view = ::mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    ::close(fd);
    if (view == MAP_FAILED) {
        return false;
    }
    m_view = view;
    m_size = size;
    m_name = name;
    m_owner = false;
    return true;
}

void SharedRegion::close() noexcept {
    if (m_view != nullptr) {
        ::munmap(m_view, m_size);
        m_view = nullptr;
    }
    if (m_owner && !m_name.empty()) {
        ::shm_unlink(m_name.c_str());
    }
    m_owner = false;
    m_name.clear();
    m_size = 0;
    m_mapping = nullptr;
}

// --- Event -------------------------------------------------------------------------
// m_handle is the shared word; m_timer owns the SharedRegion it lives in (there is no
// timer on a Mac: os_sync's timeouts are already microsecond-accurate).

Event::~Event() {
    close();
}

Event::Event(Event&& other) noexcept : m_handle(other.m_handle), m_timer(other.m_timer) {
    other.m_handle = nullptr;
    other.m_timer = nullptr;
}

Event& Event::operator=(Event&& other) noexcept {
    if (this != &other) {
        close();
        m_handle = other.m_handle;
        m_timer = other.m_timer;
        other.m_handle = nullptr;
        other.m_timer = nullptr;
    }
    return *this;
}

namespace {

/// One cache line: the word alone in its region, so nothing else shares its line.
constexpr std::size_t kEventRegionBytes = 64;

} // namespace

bool Event::create(const std::string& name) {
    close();
    auto region = std::make_unique<SharedRegion>();
    if (!region->create(name, kEventRegionBytes)) {
        return false;
    }
    m_handle = region->data();
    m_timer = region.release();
    return true;
}

bool Event::open(const std::string& name) {
    close();
    auto region = std::make_unique<SharedRegion>();
    if (!region->open(name, kEventRegionBytes)) {
        return false;
    }
    m_handle = region->data();
    m_timer = region.release();
    return true;
}

void Event::close() noexcept {
    delete static_cast<SharedRegion*>(m_timer); // NOLINT(cppcoreguidelines-owning-memory)
    m_timer = nullptr;
    m_handle = nullptr;
}

void Event::set() const noexcept {
    signalHandle(m_handle);
}

bool Event::wait(std::uint32_t timeoutMicros) const noexcept {
    return waitHandle(m_handle, m_timer, timeoutMicros);
}

void signalHandle(void* event) noexcept {
    if (event == nullptr) {
        return;
    }
    Word* word = wordOf(event);
    word->store(1, std::memory_order_release);
    // ENOENT when nobody is waiting: nothing to do, the waiter will see the 1.
    static_cast<void>(
        os_sync_wake_by_address_any(word, sizeof(std::uint32_t), OS_SYNC_WAKE_BY_ADDRESS_SHARED));
}

bool waitHandle(void* event, void* timer, std::uint32_t timeoutMicros) noexcept {
    static_cast<void>(timer);
    if (event == nullptr) {
        return false;
    }
    Word* word = wordOf(event);
    if (consume(word)) {
        return true;
    }
    if (timeoutMicros == 0) {
        return false;
    }
    const std::uint64_t deadline = nowNanos() + (std::uint64_t{timeoutMicros} * 1000U);
    while (true) {
        const std::uint64_t now = nowNanos();
        if (now >= deadline) {
            return consume(word);
        }
        // Sleeps only while the word is still 0, so a set() between the check above and
        // this call is never lost.
        const int result = os_sync_wait_on_address_with_timeout(
            word, 0, sizeof(std::uint32_t), OS_SYNC_WAIT_ON_ADDRESS_SHARED,
            OS_CLOCK_MACH_ABSOLUTE_TIME, deadline - now);
        if (consume(word)) {
            return true;
        }
        if (result < 0 && errno == ETIMEDOUT) {
            return false;
        }
        // Woken without a signal (another waiter took it, or EINTR): wait out the rest.
    }
}

int waitAny(std::span<void* const> handles, std::uint32_t timeoutMillis) noexcept {
    // os_sync waits on one address. One handle is the common case (an idle child, or
    // one plugin); more are polled, spinning briefly first because the host's go
    // signal usually lands within microseconds of the last block's reply. Whether
    // the polling costs late blocks is sandbox_late_blocks_mac's to say (phase_20.md
    // §5, correction in §11).
    if (handles.size() == 1) {
        return waitHandle(handles[0], nullptr, timeoutMillis * 1000U) ? 0 : -1;
    }
    const std::uint64_t deadline = nowNanos() + (std::uint64_t{timeoutMillis} * 1'000'000U);
    const std::uint64_t spinUntil = nowNanos() + 20'000U;
    while (true) {
        for (std::size_t i = 0; i < handles.size(); ++i) {
            if (handles[i] != nullptr && consume(wordOf(handles[i]))) {
                return static_cast<int>(i);
            }
        }
        const std::uint64_t now = nowNanos();
        if (now >= deadline) {
            return -1;
        }
        if (now < spinUntil) {
            __builtin_arm_yield();
            continue;
        }
        timespec pause{0, 100'000};
        ::nanosleep(&pause, nullptr);
    }
}

// --- ChildProcess --------------------------------------------------------------------

ChildProcess::~ChildProcess() {
    if (running()) {
        kill();
    }
    closeHandles();
}

void ChildProcess::closeHandles() noexcept {
    closeFd(m_stdinWrite);
    closeFd(m_stdoutRead);
    if (m_process != nullptr && !m_reaped) {
        int status = 0;
        if (::waitpid(handlePid(m_process), &status, WNOHANG) == handlePid(m_process)) {
            m_reaped = true;
            m_exitCode = exitCodeOf(status);
        }
    }
    m_process = nullptr;
}

bool ChildProcess::spawn(const std::string& exe, const std::vector<std::string>& args,
                         std::string& error) {
    closeHandles();
    m_reaped = false;
    m_exitCode = 0;
    ignoreSigpipe();

    std::array<int, 2> toChild{-1, -1};
    std::array<int, 2> fromChild{-1, -1};
    if (::pipe(toChild.data()) != 0 || ::pipe(fromChild.data()) != 0) {
        error = lastError("pipe");
        for (const int fd : {toChild[0], toChild[1], fromChild[0], fromChild[1]}) {
            if (fd >= 0) {
                ::close(fd);
            }
        }
        return false;
    }
    // Our ends never reach any process we start, this one or another.
    ::fcntl(toChild[1], F_SETFD, FD_CLOEXEC);   // NOLINT(*-vararg)
    ::fcntl(fromChild[0], F_SETFD, FD_CLOEXEC); // NOLINT(*-vararg)

    posix_spawn_file_actions_t actions{};
    posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_adddup2(&actions, toChild[0], STDIN_FILENO);
    posix_spawn_file_actions_adddup2(&actions, fromChild[1], STDOUT_FILENO);
    posix_spawn_file_actions_addinherit_np(&actions, STDERR_FILENO);
    posix_spawnattr_t attributes{};
    posix_spawnattr_init(&attributes);
    // Every descriptor not named above is closed in the child: a Python host holds
    // plenty, and none of them is a plugin's business.
    posix_spawnattr_setflags(&attributes, POSIX_SPAWN_CLOEXEC_DEFAULT);

    std::vector<std::string> argvText;
    argvText.reserve(args.size() + 1);
    argvText.push_back(exe);
    argvText.insert(argvText.end(), args.begin(), args.end());
    std::vector<char*> argv;
    argv.reserve(argvText.size() + 1);
    for (std::string& arg : argvText) {
        argv.push_back(arg.data());
    }
    argv.push_back(nullptr);

    pid_t pid = 0;
    const int spawned =
        ::posix_spawn(&pid, exe.c_str(), &actions, &attributes, argv.data(), *_NSGetEnviron());
    posix_spawn_file_actions_destroy(&actions);
    posix_spawnattr_destroy(&attributes);
    ::close(toChild[0]);
    ::close(fromChild[1]);
    if (spawned != 0) {
        error = std::string("posix_spawn failed (") + std::strerror(spawned) + ") for " +
                exe; // NOLINT(concurrency-mt-unsafe)
        ::close(toChild[1]);
        ::close(fromChild[0]);
        return false;
    }
    m_process = pidHandle(pid);
    m_stdinWrite = fdHandle(toChild[1]);
    m_stdoutRead = fdHandle(fromChild[0]);
    return true;
}

bool ChildProcess::running() const noexcept {
    if (m_process == nullptr || m_reaped) {
        return false;
    }
    int status = 0;
    const pid_t result = ::waitpid(handlePid(m_process), &status, WNOHANG);
    if (result == 0) {
        return true;
    }
    m_reaped = true;
    m_exitCode = result == handlePid(m_process) ? exitCodeOf(status) : 0;
    return false;
}

std::uint32_t ChildProcess::exitCode() const noexcept {
    static_cast<void>(running()); // collects the status if it has just exited
    return m_exitCode;
}

void ChildProcess::kill() noexcept {
    if (m_process != nullptr && !m_reaped) {
        ::kill(handlePid(m_process), SIGKILL);
        static_cast<void>(waitExit(5000));
    }
}

bool ChildProcess::waitExit(std::uint32_t timeoutMillis) const noexcept {
    if (m_process == nullptr || !running()) {
        return true;
    }
    const pid_t pid = handlePid(m_process);
    const int queue = ::kqueue();
    if (queue < 0) {
        return false;
    }
    struct kevent change{};
    EV_SET(&change, static_cast<uintptr_t>(pid), EVFILT_PROC, EV_ADD | EV_ONESHOT, NOTE_EXIT, 0,
           nullptr);
    bool exited = false;
    if (::kevent(queue, &change, 1, nullptr, 0, nullptr) < 0) {
        // ESRCH: it exited between running() and here, and only needs reaping.
        exited = errno == ESRCH;
    } else {
        timespec timeout{static_cast<time_t>(timeoutMillis / 1000U),
                         static_cast<long>((timeoutMillis % 1000U) * 1'000'000L)};
        struct kevent event{};
        exited = ::kevent(queue, nullptr, 0, &event, 1, &timeout) == 1;
    }
    ::close(queue);
    if (exited) {
        int status = 0;
        if (::waitpid(pid, &status, 0) == pid) {
            m_exitCode = exitCodeOf(status);
        }
        m_reaped = true;
    }
    return exited;
}

bool ChildProcess::write(std::span<const std::uint8_t> bytes) noexcept {
    return writeAll(m_stdinWrite, bytes);
}

namespace {

/// poll() for input on `fd` until `deadline` (steady ns): 1 readable, 0 timed out,
/// -1 closed or failed.
int waitReadable(int fd, std::uint64_t deadline) noexcept {
    while (true) {
        const std::uint64_t now = nowNanos();
        if (now >= deadline) {
            return 0;
        }
        pollfd entry{fd, POLLIN, 0};
        const auto millis = static_cast<int>(
            std::min<std::uint64_t>(((deadline - now) + 999'999U) / 1'000'000U, 1'000'000U));
        const int ready = ::poll(&entry, 1, millis);
        if (ready < 0) {
            if (errno == EINTR) {
                continue;
            }
            return -1;
        }
        if (ready == 0) {
            continue;
        }
        // POLLHUP with data still buffered reads the data first; read() then says EOF.
        return (entry.revents & (POLLIN | POLLHUP)) != 0 ? 1 : -1;
    }
}

} // namespace

bool ChildProcess::read(std::span<std::uint8_t> out, std::uint32_t timeoutMillis) noexcept {
    const int fd = handleFd(m_stdoutRead);
    const std::uint64_t deadline = nowNanos() + (std::uint64_t{timeoutMillis} * 1'000'000U);
    std::size_t got = 0;
    while (got < out.size()) {
        if (waitReadable(fd, deadline) != 1) {
            return false;
        }
        const ssize_t n = ::read(fd, out.data() + got, out.size() - got);
        if (n == 0) {
            return false; // the child closed its end
        }
        if (n < 0) {
            if (errno == EINTR) {
                continue;
            }
            return false;
        }
        got += static_cast<std::size_t>(n);
    }
    return true;
}

bool ChildProcess::readAll(std::string& out, std::uint32_t timeoutMillis) {
    const int fd = handleFd(m_stdoutRead);
    const std::uint64_t deadline = nowNanos() + (std::uint64_t{timeoutMillis} * 1'000'000U);
    std::array<char, 4096> buffer{};
    while (true) {
        const int ready = waitReadable(fd, deadline);
        if (ready == 0) {
            return false;
        }
        if (ready < 0) {
            return true;
        }
        const ssize_t n = ::read(fd, buffer.data(), buffer.size());
        if (n == 0) {
            return true; // closed: the child has exited
        }
        if (n < 0) {
            if (errno == EINTR) {
                continue;
            }
            return true;
        }
        out.append(buffer.data(), static_cast<std::size_t>(n));
    }
}

ChildStdio claimStdio() noexcept {
    ignoreSigpipe();
    ChildStdio stdio;
    // Our own copies of the protocol's pipes, then fd 1 becomes stderr and fd 0
    // /dev/null: whatever a plugin prints cannot reach the protocol.
    const int in = ::fcntl(STDIN_FILENO, F_DUPFD_CLOEXEC, 3);   // NOLINT(*-vararg)
    const int out = ::fcntl(STDOUT_FILENO, F_DUPFD_CLOEXEC, 3); // NOLINT(*-vararg)
    stdio.in = in >= 0 ? fdHandle(in) : nullptr;
    stdio.out = out >= 0 ? fdHandle(out) : nullptr;
    ::dup2(STDERR_FILENO, STDOUT_FILENO);
    const int nul = ::open("/dev/null", O_RDONLY); // NOLINT(*-vararg)
    if (nul >= 0) {
        ::dup2(nul, STDIN_FILENO);
        ::close(nul);
    }
    return stdio;
}

bool readExact(void* pipe, std::span<std::uint8_t> out) noexcept {
    const int fd = handleFd(pipe);
    std::size_t got = 0;
    while (got < out.size()) {
        const ssize_t n = ::read(fd, out.data() + got, out.size() - got);
        if (n == 0) {
            return false;
        }
        if (n < 0) {
            if (errno == EINTR) {
                continue;
            }
            return false;
        }
        got += static_cast<std::size_t>(n);
    }
    return true;
}

bool writeAll(void* pipe, std::span<const std::uint8_t> bytes) noexcept {
    const int fd = handleFd(pipe);
    std::size_t sent = 0;
    while (sent < bytes.size()) {
        const ssize_t n = ::write(fd, bytes.data() + sent, bytes.size() - sent);
        if (n < 0) {
            if (errno == EINTR) {
                continue;
            }
            return false;
        }
        sent += static_cast<std::size_t>(n);
    }
    return true;
}

// --- Library -----------------------------------------------------------------------

Library::~Library() {
    if (m_module != nullptr) {
        ::dlclose(m_module);
    }
    if (m_bundle != nullptr) {
        CFRelease(static_cast<CFBundleRef>(m_bundle));
    }
}

bool Library::load(const std::string& path, std::string& error) {
    std::string binary = path;
    std::error_code ec;
    if (std::filesystem::is_directory(pathOf(path), ec)) {
        // A bundle (.clap, .vst3): its executable is Contents/MacOS/<CFBundleExecutable>.
        CFURLRef url = CFURLCreateFromFileSystemRepresentation(
            nullptr, reinterpret_cast<const UInt8*>(path.c_str()), // NOLINT(*-reinterpret-cast)
            static_cast<CFIndex>(path.size()), true);
        CFBundleRef bundle = url != nullptr ? CFBundleCreate(nullptr, url) : nullptr;
        if (url != nullptr) {
            CFRelease(url);
        }
        if (bundle == nullptr) {
            error = "not a bundle: " + path;
            return false;
        }
        CFURLRef executable = CFBundleCopyExecutableURL(bundle);
        std::array<char, PATH_MAX> resolved{};
        const bool found =
            executable != nullptr &&
            CFURLGetFileSystemRepresentation(
                executable, true,
                reinterpret_cast<UInt8*>(resolved.data()), // NOLINT(*-reinterpret-cast)
                static_cast<CFIndex>(resolved.size()));
        if (executable != nullptr) {
            CFRelease(executable);
        }
        if (!found) {
            CFRelease(bundle);
            error = "bundle has no executable: " + path;
            return false;
        }
        binary = resolved.data();
        m_bundle = bundle;
    }
    // RTLD_LOCAL: two plugins exporting the same symbol must not see each other's.
    m_module = ::dlopen(binary.c_str(), RTLD_NOW | RTLD_LOCAL);
    if (m_module == nullptr) {
        const char* why = ::dlerror(); // NOLINT(concurrency-mt-unsafe)
        error = std::string("dlopen failed for ") + path + ": " + (why != nullptr ? why : "?");
        return false;
    }
    return true;
}

void* Library::symbol(const char* name) const noexcept {
    return m_module != nullptr ? ::dlsym(m_module, name) : nullptr;
}

bool fileStamp(const std::string& path, std::int64_t& mtime, std::uint64_t& size) {
    namespace fs = std::filesystem;
    std::error_code ec;
    const fs::path p = pathOf(path);
    if (!fs::exists(p, ec)) {
        return false;
    }
    const auto stampOf = [](const fs::file_time_type time) {
        return static_cast<std::int64_t>(time.time_since_epoch().count());
    };
    if (!fs::is_directory(p, ec)) {
        mtime = stampOf(fs::last_write_time(p, ec));
        size = fs::file_size(p, ec);
        return !ec;
    }
    // A bundle (.vst3, and here .clap too): the newest file inside and the total size.
    mtime = stampOf(fs::last_write_time(p, ec));
    size = 0;
    for (const auto& entry : fs::recursive_directory_iterator(p, ec)) {
        if (entry.is_regular_file(ec)) {
            mtime = std::max(mtime, stampOf(entry.last_write_time(ec)));
            size += entry.file_size(ec);
        }
    }
    return true;
}

std::string thisModuleDirectory() {
    Dl_info info{};
    if (::dladdr(reinterpret_cast<const void*>(&thisModuleDirectory), &info) ==
            0 || // NOLINT(*-reinterpret-cast)
        info.dli_fname == nullptr) {
        return {};
    }
    std::array<char, PATH_MAX> real{};
    const char* path =
        ::realpath(info.dli_fname, real.data()) != nullptr ? real.data() : info.dli_fname;
    const std::u8string parent = std::filesystem::path(path).parent_path().u8string();
    return {parent.begin(), parent.end()};
}

std::int64_t nowMicros() noexcept {
    return std::chrono::duration_cast<std::chrono::microseconds>(
               std::chrono::steady_clock::now().time_since_epoch())
        .count();
}

void exitWithParent() noexcept {
    const pid_t parent = ::getppid();
    if (parent <= 1) {
        ::_exit(0); // already orphaned: launchd adopted us
    }
    std::thread([parent] {
        const int queue = ::kqueue();
        if (queue < 0) {
            return;
        }
        struct kevent change{};
        EV_SET(&change, static_cast<uintptr_t>(parent), EVFILT_PROC, EV_ADD | EV_ONESHOT, NOTE_EXIT,
               0, nullptr);
        if (::kevent(queue, &change, 1, nullptr, 0, nullptr) < 0) {
            if (errno == ESRCH) {
                ::_exit(0);
            }
            return;
        }
        struct kevent event{};
        if (::kevent(queue, nullptr, 0, &event, 1, nullptr) == 1) {
            ::_exit(0);
        }
    }).detach();
}

} // namespace adx::plugin::bridge
