#include "psp_icon.h"
#include <algorithm>
#include <array>
#include <cstdio>
#include <cstring>
#include <memory>
#include <sys/stat.h>
#include <zlib.h>

namespace banana {
namespace {
	constexpr size_t sector = 2048;
	constexpr size_t maxPng = 512 * 1024;
	uint32_t le32(const uint8_t* p) { return uint32_t(p[0]) | uint32_t(p[1]) << 8 | uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24; }
	uint32_t be32(const uint8_t* p) { return uint32_t(p[3]) | uint32_t(p[2]) << 8 | uint32_t(p[1]) << 16 | uint32_t(p[0]) << 24; }
	struct Reader {
		struct CloseFile { void operator()(FILE* f) const { fclose(f); } };
		std::unique_ptr<FILE, CloseFile> file;
		uint64_t stored = 0, logical = 0, indexEnd = 0, cached = UINT64_MAX;
		size_t frame = 0;
		unsigned shift = 0;
		std::vector<uint8_t> plain;
		explicit Reader(const std::string& path) {
			struct stat st;
			if (stat(path.c_str(), &st) || !S_ISREG(st.st_mode) || st.st_size <= 0) return;
			stored = logical = st.st_size;
			file.reset(fopen(path.c_str(), "rb"));
		}
		bool raw(uint64_t off, void* out, size_t n) {
			return file && off <= stored && n <= stored - off && !fseeko(file.get(), off, SEEK_SET) &&
				fread(out, 1, n, file.get()) == n;
		}
		bool openCso(const uint8_t* h) {
			frame = le32(h + 16); shift = h[21];
			logical = le32(h + 8) | uint64_t(le32(h + 12)) << 32;
			if (h[20] > 1 || shift > 20 || frame < sector || frame > 65536 || (frame & (frame - 1)) ||
				logical < 17 * sector || logical > (16ULL << 30)) return false;
			// CSO v1 indexes start after the fixed header, including files that report a zero header size.
			indexEnd = 24 + 4 * ((logical + frame - 1) / frame + 1);
			if (indexEnd > stored) return false;
			plain.resize(frame);
			return true;
		}
		bool loadFrame(uint64_t i) {
			if (cached == i) return true;
			uint8_t idx[8];
			if (!raw(24 + i * 4, idx, sizeof idx)) return false;
			uint32_t a = le32(idx), b = le32(idx + 4);
			uint64_t start = uint64_t(a & 0x7fffffff) << shift, end = uint64_t(b & 0x7fffffff) << shift;
			size_t n = std::min<uint64_t>(frame, logical - i * frame);
			if (start < indexEnd || end > stored || end <= start) return false;
			if (a & 0x80000000) {
				if (n > end - start || !raw(start, plain.data(), n)) return false;
			} else {
				if (end - start > 2 * frame + (1u << shift)) return false;
				std::vector<uint8_t> encoded(end - start);
				if (!raw(start, encoded.data(), encoded.size())) return false;
				z_stream z{};
				z.next_in = encoded.data(); z.avail_in = encoded.size();
				z.next_out = plain.data(); z.avail_out = plain.size();
				if (inflateInit2(&z, -MAX_WBITS) != Z_OK) return false;
				int result = inflate(&z, Z_FINISH);
				inflateEnd(&z);
				if (result != Z_STREAM_END || z.total_out < n) return false;
			}
			cached = i;
			return true;
		}
		bool read(uint64_t off, void* out, size_t n) {
			if (off > logical || n > logical - off) return false;
			if (!frame) return raw(off, out, n);
			auto p = static_cast<uint8_t*>(out);
			while (n) {
				if (!loadFrame(off / frame)) return false;
				size_t tail = off % frame, count = std::min(n, frame - tail);
				memcpy(p, plain.data() + tail, count);
				p += count; off += count; n -= count;
			}
			return true;
		}
	};

	struct Entry { uint64_t off = 0; uint32_t size = 0; };
	Entry find(Reader& r, Entry dir, const char* expected, bool folder) {
		// Bound metadata reads even for malformed images. Entries cannot cross a sector boundary.
		if (!dir.size || dir.size > 256 * 1024 || dir.off > r.logical || dir.size > r.logical - dir.off) return {};
		std::array<uint8_t, sector> s;
		for (uint32_t base = 0; base < dir.size; base += sector) {
			size_t n = std::min<size_t>(sector, dir.size - base);
			if (!r.read(dir.off + base, s.data(), n)) return {};
			for (size_t pos = 0; pos < n && s[pos];) {
				auto p = s.data() + pos; size_t len = p[0];
				if (len < 34 || len > n - pos || p[32] > len - 33) return {};
				pos += len;
				if (bool(p[25] & 2) != folder || (p[25] & 0x80) || p[26] || p[27]) continue;
				std::string name(reinterpret_cast<const char*>(p + 33), p[32]);
				size_t version = name.find(';');
				if (version != std::string::npos) name.resize(version);
				for (char& c : name) if (c >= 'a' && c <= 'z') c -= 'a' - 'A';
				if (name == expected) return { (uint64_t(le32(p + 2)) + p[1]) * sector, le32(p + 10) };
			}
		}
		return {};
	}
	Entry discMember(Reader& r, const char* member) {
		std::array<uint8_t, sector> p;
		for (unsigned s = 16; s < 32; ++s) {
			if (!r.read(s * sector, p.data(), p.size()) || memcmp(p.data()+1, "CD001", 5) || p[6] != 1 || p[0] == 255) return {};
			if (p[0] != 1) continue;
			if (p[128] != 0 || p[129] != 8 || p[156] < 34) return {};
			Entry root{ (uint64_t(le32(p.data()+158)) + p[157]) * sector, le32(p.data()+166) };
			return find(r, find(r, root, "PSP_GAME", true), member, false);
		}
		return {};
	}
}

	std::string readPspDiscId(const std::string& path) {
		Reader r(path);
		uint8_t header[40];
		if (!r.raw(0, header, sizeof header)) return {};
		Entry param;
		if (!memcmp(header, "\0PBP", 4)) {
			const uint32_t start = le32(header + 8), end = le32(header + 12);
			if (start < sizeof header || end <= start) return {};
			param = {start, end - start};
		} else {
			if (!memcmp(header, "MComprHD", 8)) return {};
			if (!memcmp(header, "CISO", 4) && !r.openCso(header)) return {};
			param = discMember(r, "PARAM.SFO");
		}
		if (param.size < 20 || param.size > 65536) return {};
		std::vector<uint8_t> bytes(param.size);
		if (!r.read(param.off, bytes.data(), bytes.size()) || memcmp(bytes.data(), "\0PSF", 4)) return {};
		const auto keys = le32(bytes.data()+8), values = le32(bytes.data()+12), count = le32(bytes.data()+16);
		if (count > (bytes.size()-20)/16 || keys < 20+16*count || keys >= values || values > bytes.size()) return {};
		for (uint32_t i = 0; i < count; ++i) {
			const auto* e = bytes.data()+20+16*i;
			const auto k = uint64_t(keys) + e[0] + (uint32_t(e[1]) << 8);
			if (k+8 > values || memcmp(bytes.data()+k, "DISC_ID", 8)) continue;
			const auto n = le32(e+4);
			const auto offset = uint64_t(values) + le32(e+12);
			if (e[2] != 4 || e[3] != 2 || n < 2 || n > 64 || offset+n > bytes.size()) return {};
			const auto* v = bytes.data()+offset;
			const auto* end = static_cast<const uint8_t*>(memchr(v, 0, n));
			if (!end) return {};
			std::string id(v, end);
			const size_t start=id.find_first_not_of(" ");
			if (start==std::string::npos) return {};
			id=id.substr(start,id.find_last_not_of(" ")-start+1);
			if (id.size()>32 || id.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")!=std::string::npos) return {};
			return id;
		}
		return {};
	}

	std::vector<uint8_t> readPspIcon(const std::string& path) {
		Reader r(path);
		uint8_t header[40];
		if (!r.raw(0, header, sizeof header)) return {};
		Entry icon;
		if (!memcmp(header, "\0PBP", 4)) {
			uint32_t start = le32(header + 12), end = le32(header + 16);
			if (start < sizeof header || start < le32(header + 8) || end <= start) return {};
			icon = {start, end - start};
		} else {
			if (!memcmp(header, "MComprHD", 8)) return {}; // CHD needs a CHD block reader.
			if (!memcmp(header, "CISO", 4) && !r.openCso(header)) return {};
			icon = discMember(r, "ICON0.PNG");
		}
		if (icon.size < 33 || icon.size > maxPng) return {};
		std::vector<uint8_t> png(icon.size);
		if (!r.read(icon.off, png.data(), png.size()) ||
			memcmp(png.data(), "\x89PNG\r\n\x1a\n\0\0\0\rIHDR", 16)) return {};
		uint32_t w = be32(png.data() + 16), h = be32(png.data() + 20);
		if (!w || !h || w > 512 || h > 512) return {};
		return png;
	}
}
