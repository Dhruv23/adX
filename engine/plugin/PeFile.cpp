// adx-thread: main
#include "engine/plugin/PeFile.h"

#include <array>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <vector>

namespace adx::plugin {

namespace {

std::filesystem::path fromUtf8(const std::string& text) {
    return {std::u8string(text.begin(), text.end())};
}

std::uint16_t le16(const std::uint8_t* p) {
    return static_cast<std::uint16_t>(p[0] | (p[1] << 8U));
}

std::uint32_t le32(const std::uint8_t* p) {
    return static_cast<std::uint32_t>(p[0]) | (static_cast<std::uint32_t>(p[1]) << 8U) |
           (static_cast<std::uint32_t>(p[2]) << 16U) | (static_cast<std::uint32_t>(p[3]) << 24U);
}

struct Section {
    std::uint32_t virtualAddress;
    std::uint32_t virtualSize;
    std::uint32_t rawOffset;
    std::uint32_t rawSize;
};

class Reader {
public:
    explicit Reader(const std::string& path) : m_file(fromUtf8(path), std::ios::binary) {
        if (m_file) {
            m_file.seekg(0, std::ios::end);
            m_size = static_cast<std::uint64_t>(m_file.tellg());
        }
    }

    [[nodiscard]] bool ok() const {
        return static_cast<bool>(m_file);
    }

    bool read(std::uint64_t offset, void* out, std::size_t size) {
        if (offset + size > m_size) {
            return false;
        }
        m_file.clear();
        m_file.seekg(static_cast<std::streamoff>(offset));
        m_file.read(static_cast<char*>(out), static_cast<std::streamsize>(size));
        return static_cast<bool>(m_file);
    }

private:
    std::ifstream m_file;
    std::uint64_t m_size{0};
};

PeMachine machineOf(std::uint16_t value) {
    switch (value) {
    case 0x014C:
        return PeMachine::X86;
    case 0x8664:
        return PeMachine::X64;
    case 0xAA64:
        return PeMachine::Arm64;
    default:
        return PeMachine::Unknown;
    }
}

} // namespace

PeInfo readPe(const std::string& path) {
    PeInfo info;
    Reader file(path);
    if (!file.ok()) {
        return info;
    }
    std::array<std::uint8_t, 64> dos{};
    if (!file.read(0, dos.data(), dos.size()) || dos[0] != 'M' || dos[1] != 'Z') {
        return info;
    }
    const std::uint32_t peOffset = le32(&dos[0x3C]);
    // Signature (4), COFF header (20), then the optional header.
    std::array<std::uint8_t, 24> coff{};
    if (!file.read(peOffset, coff.data(), coff.size()) ||
        std::memcmp(coff.data(), "PE\0\0", 4) != 0) {
        return info;
    }
    info.valid = true;
    info.machine = machineOf(le16(&coff[4]));
    const std::uint16_t sectionCount = le16(&coff[6]);
    const std::uint16_t optionalSize = le16(&coff[20]);
    const std::uint64_t optionalAt = peOffset + 24ULL;

    std::vector<std::uint8_t> optional(optionalSize);
    if (optionalSize < 2 || !file.read(optionalAt, optional.data(), optional.size())) {
        return info;
    }
    // PE32 keeps its data directories at 96, PE32+ at 112; the export table is first.
    const std::uint16_t magic = le16(optional.data());
    const std::size_t directories = magic == 0x20B ? 112 : 96;
    if (optional.size() < directories + 8) {
        return info;
    }
    const std::uint32_t exportRva = le32(&optional[directories]);
    if (exportRva == 0) {
        return info;
    }

    std::vector<Section> sections(sectionCount);
    for (std::uint16_t i = 0; i < sectionCount; ++i) {
        std::array<std::uint8_t, 40> header{};
        if (!file.read(optionalAt + optionalSize + (40ULL * i), header.data(), header.size())) {
            return info;
        }
        sections[i] = Section{.virtualAddress = le32(&header[12]),
                              .virtualSize = le32(&header[8]),
                              .rawOffset = le32(&header[20]),
                              .rawSize = le32(&header[16])};
    }
    const auto toOffset = [&sections](std::uint32_t rva, std::uint64_t& out) {
        for (const Section& s : sections) {
            const std::uint32_t extent = s.virtualSize > s.rawSize ? s.virtualSize : s.rawSize;
            if (rva >= s.virtualAddress && rva < s.virtualAddress + extent) {
                out = static_cast<std::uint64_t>(rva - s.virtualAddress) + s.rawOffset;
                return true;
            }
        }
        return false;
    };

    std::uint64_t exportAt = 0;
    std::array<std::uint8_t, 40> exports{};
    if (!toOffset(exportRva, exportAt) || !file.read(exportAt, exports.data(), exports.size())) {
        return info;
    }
    const std::uint32_t nameCount = le32(&exports[24]);
    const std::uint32_t namesRva = le32(&exports[32]);
    std::uint64_t namesAt = 0;
    if (nameCount > 65536 || !toOffset(namesRva, namesAt)) {
        return info;
    }
    std::vector<std::uint8_t> nameRvas(4ULL * nameCount);
    if (!file.read(namesAt, nameRvas.data(), nameRvas.size())) {
        return info;
    }
    for (std::uint32_t i = 0; i < nameCount; ++i) {
        std::uint64_t nameAt = 0;
        if (!toOffset(le32(&nameRvas[4ULL * i]), nameAt)) {
            continue;
        }
        std::array<char, 16> name{};
        // Short names only matter; a read past the end of the file is a miss.
        if (!file.read(nameAt, name.data(), name.size() - 1)) {
            static_cast<void>(file.read(nameAt, name.data(), 5));
        }
        if (std::strcmp(name.data(), "VSTPluginMain") == 0 ||
            std::strcmp(name.data(), "main") == 0) {
            info.vst2Entry = true;
            break;
        }
    }
    return info;
}

PeMachine pluginMachine(const std::string& path) {
    namespace fs = std::filesystem;
    std::error_code ec;
    const fs::path p = fromUtf8(path);
    if (fs::is_directory(p, ec)) {
        // A .vst3 bundle: Contents/<arch>-win/<name>.vst3.
        const fs::path contents = p / "Contents";
        if (fs::is_directory(contents / "x86_64-win", ec)) {
            return PeMachine::X64;
        }
        if (fs::is_directory(contents / "arm64-win", ec) ||
            fs::is_directory(contents / "arm64x-win", ec)) {
            return PeMachine::Arm64;
        }
        if (fs::is_directory(contents / "x86-win", ec)) {
            return PeMachine::X86;
        }
        return PeMachine::Unknown;
    }
    return readPe(path).machine;
}

const char* toString(PeMachine machine) noexcept {
    switch (machine) {
    case PeMachine::X86:
        return "x86";
    case PeMachine::X64:
        return "x64";
    case PeMachine::Arm64:
        return "arm64";
    case PeMachine::Unknown:
        break;
    }
    return "unknown";
}

} // namespace adx::plugin
