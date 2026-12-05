#include "ctr_icon.h"
#include <array>
#include <cstdint>
#include <cstring>
#include <fstream>

namespace banana
{
namespace
{
constexpr size_t iconOffset = 0x24c0, smdhSize = 0x36c0;

uint32_t le(const uint8_t* p) {
    return uint32_t(p[0]) | uint32_t(p[1]) << 8 | uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24;
}
bool within(uint64_t off, uint64_t len, uint64_t end) {
    return off <= end && len <= end - off;
}
struct File {
    explicit File(const std::string& path) : in(path, std::ios::binary | std::ios::ate) {
        const auto n = in.tellg();
        if (n > 0) size = static_cast<uint64_t>(n);
    }
    bool read(uint64_t off, uint8_t* p, size_t len) {
        if (!within(off, len, size)) return false;
        in.clear();
        return bool(in.seekg(static_cast<std::streamoff>(off)).read(reinterpret_cast<char*>(p), len));
    }
    std::ifstream in;
    uint64_t size = 0;
};
std::vector<uint8_t> smdh(File& f, uint64_t off, uint64_t len) {
    std::array<uint8_t, 4> magic{};
    std::array<uint8_t, 0x1200> src{};
    if (len < smdhSize || !within(off, smdhSize, f.size) ||
        !f.read(off, magic.data(), magic.size()) || std::memcmp(magic.data(), "SMDH", 4) ||
        !f.read(off + iconOffset, src.data(), src.size())) return {};
    std::vector<uint8_t> rgba(48 * 48 * 4);
    for (unsigned y = 0; y < 48; ++y)
        for (unsigned x = 0; x < 48; ++x) {
            unsigned tile = (y / 8 * 6 + x / 8) * 64;
            for (unsigned bit = 0; bit < 3; ++bit) {
                tile += ((x >> bit) & 1) << (2 * bit);
                tile += ((y >> bit) & 1) << (2 * bit + 1);
            }
            const unsigned rgb = src[2 * tile] | unsigned(src[2 * tile + 1]) << 8;
            auto* p = &rgba[(y * 48 + x) * 4];
            p[0] = ((rgb >> 11) & 31) * 255 / 31;
            p[1] = ((rgb >> 5) & 63) * 255 / 63;
            p[2] = (rgb & 31) * 255 / 31;
            p[3] = 255;
        }
    return rgba;
}
std::vector<uint8_t> ncch(File& f, uint64_t off, uint64_t extent) {
    std::array<uint8_t, 0x200> h{}, exefs{};
    if (extent < h.size() || !within(off, extent, f.size) || !f.read(off, h.data(), h.size()) ||
        std::memcmp(h.data() + 0x100, "NCCH", 4) || !(h[0x18f] & 4) || h[0x18e] > 7) return {};
    const uint64_t unit = uint64_t(0x200) << h[0x18e];
    const uint64_t size = uint64_t(le(&h[0x104])) * unit;
    const uint64_t exoff = uint64_t(le(&h[0x1a0])) * unit;
    const uint64_t exsize = uint64_t(le(&h[0x1a4])) * unit;
    if (size > extent || exoff < h.size() || exsize < exefs.size() ||
        !within(exoff, exsize, size) || !f.read(off + exoff, exefs.data(), exefs.size())) return {};
    for (size_t i = 0; i < 10; ++i) {
        const auto* e = exefs.data() + i * 16;
        if (std::memcmp(e, "icon\0\0\0\0", 8)) continue;
        const uint64_t start = exefs.size() + uint64_t(le(e + 8));
        const uint64_t length = le(e + 12);
        if (within(start, length, exsize)) return smdh(f, off + exoff + start, length);
    }
    return {};
}
}
std::vector<uint8_t> readCtrIcon(const std::string& path) {
    File f(path);
    std::array<uint8_t, 0x200> h{};
    if (!f.read(0, h.data(), 0x20)) return {};
    if (!std::memcmp(h.data(), "3DSX", 4)) {
        const unsigned header = h[4] | unsigned(h[5]) << 8;
        if (header < 0x2c || !f.read(0x20, h.data() + 0x20, 12)) return {};
        const uint64_t off = le(&h[0x20]), len = le(&h[0x24]);
        return off >= header && within(off, len, f.size) ? smdh(f, off, len) : std::vector<uint8_t>{};
    }
    if (f.read(0, h.data(), h.size())) {
        if (!std::memcmp(h.data() + 0x100, "NCSD", 4)) {
            const uint64_t off = uint64_t(le(&h[0x120])) * 0x200;
            const uint64_t len = uint64_t(le(&h[0x124])) * 0x200;
            return off >= 0x200 ? ncch(f, off, len) : std::vector<uint8_t>{};
        }
        if (!std::memcmp(h.data() + 0x100, "NCCH", 4)) return ncch(f, 0, f.size);
    }
    // A CIA can carry a cleartext menu icon even if its content is encrypted.
    // Only inspect declared sections; don't scan the archive or decrypt it.
    const uint64_t header = le(h.data());
    if (header < 0x2020 || header > f.size || h[4] || h[5]) return {};
    uint64_t at = header;
    auto advance = [&](uint64_t length) {
        if (at > UINT64_MAX - 63) return false;
        at = (at + 63) & ~uint64_t(63);
        if (!within(at, length, f.size)) return false;
        at += length;
        return true;
    };
    for (size_t i : {8u, 12u, 16u})
        if (!advance(le(&h[i]))) return {};
    const uint64_t contentLen = le(&h[24]) | uint64_t(le(&h[28])) << 32;
    if (at > UINT64_MAX - 63) return {};
    const uint64_t contentOff = (at + 63) & ~uint64_t(63);
    if (!advance(contentLen)) return {};
    const uint64_t metaLen = le(&h[20]);
    if (metaLen >= 0x400 + smdhSize && at <= UINT64_MAX - 63) {
        const uint64_t meta = (at + 63) & ~uint64_t(63);
        if (within(meta, metaLen, f.size)) {
            auto icon = smdh(f, meta + 0x400, metaLen - 0x400);
            if (!icon.empty()) return icon;
        }
    }
    return ncch(f, contentOff, contentLen);
}
}
