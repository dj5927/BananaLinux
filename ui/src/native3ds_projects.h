#pragma once
// Compiled Pocket Native folders, read without creating launch scripts.
#include <algorithm>
#include <array>
#include <cctype>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace banana::native3ds {
namespace fs = std::filesystem;
struct Project { std::string rel, title; };
inline bool isSystem(const std::string& id) { return id == "3ds_native"; }
inline std::string lower(std::string s) {
    for (auto& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}
inline bool skip(const std::string& name) {
    const auto n = lower(name);
    return n.empty() || n[0] == '.' || n.find_first_of("\r\n\t") != std::string::npos ||
        n == "data" || n == "vertex" || n == "titles" || n == "assets" || n == "config" ||
        n == "media" || n == "images" || n == "shaders" || n == "cache";
}
inline std::vector<fs::directory_entry> entries(const fs::path& dir) {
    std::vector<fs::directory_entry> out;
    std::error_code ec;
    for (fs::directory_iterator it(dir, fs::directory_options::skip_permission_denied, ec), end;
         !ec && it != end; it.increment(ec)) {
        std::error_code st;
        if (!it->is_symlink(st) && !st) out.push_back(*it);
    }
    std::sort(out.begin(), out.end(), [](const auto& a, const auto& b) { return a.path().native() < b.path().native(); });
    return out;
}
inline bool files(const fs::path& dir, fs::path& rom, fs::path& code) {
    std::map<std::string, std::vector<fs::path>> names;
    for (const auto& e : entries(dir)) {
        std::error_code ec;
        if (e.is_regular_file(ec) && !ec) names[lower(e.path().filename().string())].push_back(e.path());
    }
    if (names["game.3ds"].size() != 1 || names["title.so"].size() != 1) return false;
    rom = names["game.3ds"][0]; code = names["title.so"][0];
    std::error_code ec;
    const auto a = fs::file_size(rom, ec); if (ec || a < 0x200) return false;
    const auto b = fs::file_size(code, ec); return !ec && b >= 64;
}
inline std::uint32_t u32(const unsigned char* b) {
    return std::uint32_t(b[0]) | std::uint32_t(b[1]) << 8 | std::uint32_t(b[2]) << 16 | std::uint32_t(b[3]) << 24;
}
inline bool readAt(std::ifstream& f, std::uint64_t at, void* bytes, std::size_t size) {
    if (at > (std::uint64_t{1} << 40)) return false;
    f.clear(); f.seekg(static_cast<std::streamoff>(at));
    return bool(f.read(static_cast<char*>(bytes), static_cast<std::streamsize>(size)));
}
inline std::string utf16(const unsigned char* b, std::size_t units) {
    std::string s;
    auto append = [&](std::uint32_t c) {
        if (c < 128) s += c < 32 ? ' ' : char(c);
        else if (c < 2048) { s += char(0xc0 | c >> 6); s += char(0x80 | (c & 63)); }
        else if (c < 65536) { s += char(0xe0 | c >> 12); s += char(0x80 | ((c >> 6) & 63)); s += char(0x80 | (c & 63)); }
        else { s += char(0xf0 | c >> 18); s += char(0x80 | ((c >> 12) & 63)); s += char(0x80 | ((c >> 6) & 63)); s += char(0x80 | (c & 63)); }
    };
    for (std::size_t i = 0; i < units; ++i) {
        std::uint32_t c = b[2*i] | b[2*i+1] << 8;
        if (!c) break;
        if (c >= 0xd800 && c <= 0xdbff && i + 1 < units) {
            const auto d = std::uint32_t(b[2*i+2] | b[2*i+3] << 8);
            if (d < 0xdc00 || d > 0xdfff) continue;
            c = 0x10000 + ((c-0xd800) << 10) + d-0xdc00; ++i;
        } else if (c >= 0xd800 && c <= 0xdfff) continue;
        append(c);
    }
    while (!s.empty() && s.back() == ' ') s.pop_back();
    return s;
}
inline std::string romTitle(const fs::path& rom) {
    std::ifstream f(rom, std::ios::binary);
    std::array<unsigned char, 0x200> h{};
    if (!readAt(f, 0, h.data(), h.size())) return {};
    std::uint64_t ncch = 0;
    if (std::equal(h.begin()+0x100, h.begin()+0x104, "NCSD")) {
        ncch = std::uint64_t(u32(h.data()+0x120)) * 0x200;
        if (!readAt(f, ncch, h.data(), h.size())) return {};
    }
    if (!std::equal(h.begin()+0x100, h.begin()+0x104, "NCCH")) return {};
    const auto exefs = ncch + std::uint64_t(u32(h.data()+0x1a0)) * 0x200;
    if (!readAt(f, exefs, h.data(), h.size())) return {};
    for (int i = 0; i < 10; ++i) {
        const auto* e = h.data()+i*16;
        if (std::string(reinterpret_cast<const char*>(e), 8).find("icon\0", 0, 5) != 0) continue;
        if (u32(e+12) < 0x2008 || u32(e+12) > 0x100000) return {};
        std::array<unsigned char, 0x2008> smdh{};
        if (!readAt(f, exefs+0x200+u32(e+8), smdh.data(), smdh.size()) || !std::equal(smdh.begin(), smdh.begin()+4, "SMDH")) return {};
        for (int language : {7, 1, 0}) {
            auto title = utf16(smdh.data()+8+language*0x200, 0x40);
            if (!title.empty()) return title;
        }
    }
    return {};
}
inline void scan(const fs::path& root, std::vector<Project>& out, std::vector<std::string>* watch = nullptr,
                 const std::string& rel = "", unsigned depth = 0) {
    if (depth > 8 || std::count(rel.begin(),rel.end(),'/')>=32) return;
    const auto here = root / fs::path(rel);
    if (watch) watch->push_back(here.string());
    fs::path rom, code;
    if (!rel.empty() && files(here, rom, code)) {
        auto title = romTitle(rom);
        if (title.empty()) title = here.filename().string();
        out.push_back({rel, title}); return;
    }
    for (const auto& e : entries(here)) {
        const auto n = e.path().filename().string();
        if (skip(n)) continue;
        std::error_code ec;
        if (e.is_directory(ec) && !ec) scan(root, out, watch, rel.empty() ? n : rel+"/"+n, n.size()>1 && n[0]=='_'?0:depth+1);
    }
}
}
