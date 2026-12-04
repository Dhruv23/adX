#include "tests/cpp/render/GoldenHashes.h"

#include <catch2/catch_test_macros.hpp>

#include <algorithm>
#include <cmath>
#include <complex>
#include <fstream>
#include <numbers>
#include <optional>
#include <sstream>
#include <vector>

#include "tests/cpp/Corpus.h"
#include "tests/cpp/Env.h"

namespace adx::tests {

std::filesystem::path goldenDirectory() {
    return repoRoot() / "tests" / "golden";
}

std::map<std::string, std::string> readHashes(const std::filesystem::path& file) {
    std::map<std::string, std::string> hashes;
    std::ifstream in(file);
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line.front() == '#') {
            continue;
        }
        std::istringstream fields(line);
        std::string name;
        std::string hash;
        fields >> name >> hash;
        if (!name.empty()) {
            hashes[name] = hash;
        }
    }
    return hashes;
}

void checkGolden(const std::filesystem::path& file, std::string_view header,
                 const std::map<std::string, std::string>& actual) {
    if (environment("ADX_UPDATE_GOLDEN")) {
        std::ofstream out(file, std::ios::binary);
        out << header;
        for (const auto& [name, hash] : actual) {
            out << name << ' ' << hash << '\n';
        }
        WARN("golden hashes rewritten: " << file.string());
        return;
    }

    const std::map<std::string, std::string> committed = readHashes(file);
    for (const auto& [name, hash] : actual) {
        INFO(name);
        const auto found = committed.find(name);
        REQUIRE(found != committed.end());
        CHECK(found->second == hash);
    }
    for (const auto& [name, hash] : committed) {
        INFO(name << " is committed but no longer rendered");
        CHECK(actual.contains(name));
    }
}

namespace {

void fft(std::vector<std::complex<double>>& a) {
    const std::size_t n = a.size();
    for (std::size_t i = 1, j = 0; i < n; ++i) {
        std::size_t bit = n >> 1U;
        for (; (j & bit) != 0; bit >>= 1U) {
            j ^= bit;
        }
        j ^= bit;
        if (i < j) {
            std::swap(a[i], a[j]);
        }
    }
    for (std::size_t len = 2; len <= n; len <<= 1U) {
        const double angle = -2.0 * std::numbers::pi / static_cast<double>(len);
        const std::complex<double> step{std::cos(angle), std::sin(angle)};
        for (std::size_t i = 0; i < n; i += len) {
            std::complex<double> w{1.0, 0.0};
            for (std::size_t k = 0; k < len / 2; ++k) {
                const std::complex<double> u = a[i + k];
                const std::complex<double> v = a[i + k + (len / 2)] * w;
                a[i + k] = u + v;
                a[i + k + (len / 2)] = u - v;
                w *= step;
            }
        }
    }
}

/// Power-weighted spectral centroid of the mono sum, Hann frames of 2048 at 48 kHz.
double centroidHz(std::span<const float> interleaved) {
    constexpr std::size_t kFrame = 2048;
    const std::size_t frames = interleaved.size() / 2;
    std::vector<double> power(kFrame / 2, 0.0);
    std::vector<std::complex<double>> buffer(kFrame);
    for (std::size_t start = 0; start + kFrame <= frames; start += kFrame / 2) {
        for (std::size_t i = 0; i < kFrame; ++i) {
            const double hann =
                0.5 - (0.5 * std::cos(2.0 * std::numbers::pi * static_cast<double>(i) /
                                      static_cast<double>(kFrame - 1)));
            const double mono = 0.5 * (static_cast<double>(interleaved[2 * (start + i)]) +
                                       static_cast<double>(interleaved[(2 * (start + i)) + 1]));
            buffer[i] = {mono * hann, 0.0};
        }
        fft(buffer);
        for (std::size_t k = 0; k < kFrame / 2; ++k) {
            power[k] += std::norm(buffer[k]);
        }
    }
    double weighted = 0.0;
    double total = 0.0;
    for (std::size_t k = 0; k < kFrame / 2; ++k) {
        weighted += static_cast<double>(k) * 48000.0 / static_cast<double>(kFrame) * power[k];
        total += power[k];
    }
    return total > 0.0 ? weighted / total : 0.0;
}

/// BS.1770 K-weighted loudness at 48 kHz, ungated, in LUFS.
double loudnessLu(std::span<const float> interleaved) {
    double sum = 0.0;
    for (std::size_t channel = 0; channel < 2; ++channel) {
        double x1 = 0.0;
        double x2 = 0.0;
        double y1 = 0.0;
        double y2 = 0.0;
        double z1 = 0.0;
        double z2 = 0.0;
        double w1 = 0.0;
        double w2 = 0.0;
        for (std::size_t i = channel; i < interleaved.size(); i += 2) {
            const double x = interleaved[i];
            const double y = (1.53512485958697 * x) - (2.69169618940638 * x1) +
                             (1.19839281085285 * x2) + (1.69065929318241 * y1) -
                             (0.73248077421585 * y2);
            x2 = x1;
            x1 = x;
            y2 = y1;
            y1 = y;
            const double z =
                y - (2.0 * z1) + z2 + (1.99004745483398 * w1) - (0.99007225036621 * w2);
            z2 = z1;
            z1 = y;
            w2 = w1;
            w1 = z;
            sum += z * z;
        }
    }
    const double frames = static_cast<double>(interleaved.size() / 2);
    const double meanSquare = frames > 0.0 ? sum / frames : 0.0;
    return meanSquare > 0.0 ? -0.691 + (10.0 * std::log10(meanSquare)) : -200.0;
}

} // namespace

void noteBands(std::string_view name, std::span<const float> interleaved) {
    const std::optional<std::string> file = environment("ADX_GOLDEN_BANDS");
    if (!file || file->empty()) {
        return;
    }
    std::string key{name};
    std::ranges::replace(key, ' ', '_');
    std::ofstream out(*file, std::ios::binary | std::ios::app);
    out << key << ' ' << centroidHz(interleaved) << ' ' << loudnessLu(interleaved) << '\n';
}

} // namespace adx::tests
