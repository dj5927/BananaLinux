#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <sstream>
#include <string>

namespace banana::gamepad
{
	constexpr int kFull = 1800;
	constexpr int kSpan = 200;
	constexpr int kFactorySpan = 720;
	constexpr int kMaxDead = 35;
	constexpr int kCenterMotion = 120;
	constexpr int kCenterSamples = 20;
	using Axes = std::array<int, 4>;
	enum Button {
		Up, Down, Left, Right, A, B, X, Y, L1, R1, L2, R2, L3, R3, Select, Start, Fn, Back, Count
	};
	struct Pad {
		unsigned down = 0;
		unsigned present = 0;
		Axes axes{};
		unsigned analog = 0;
	};

	struct Profile {
		Axes lo{-kFactorySpan, -kFactorySpan, -kFactorySpan, -kFactorySpan}, center{}, hi{kFactorySpan, kFactorySpan, kFactorySpan, kFactorySpan};
		std::array<int, 2> dead{8, 8};
		bool valid() const {
			for (int d : dead) if (d < 0 || d > kMaxDead) return false;
			for (int a = 0; a < 4; ++a)
				if (lo[a] < -kFull || lo[a] > kFull || hi[a] < -kFull || hi[a] > kFull || center[a] < -kFull || center[a] > kFull ||
				    center[a] - lo[a] < kSpan || hi[a] - center[a] < kSpan) return false;
			return true;
		}
		std::string serialize() const {
			std::ostringstream out;
			out << "1 " << dead[0] << ' ' << dead[1];
			for (int a = 0; a < 4; ++a) out << ' ' << lo[a] << ' ' << center[a] << ' ' << hi[a];
			return out.str();
		}
		static bool read(std::istream& in, Profile& p, bool& custom) {
			int v = -1;
			if (!(in >> v)) return false;
			Profile parsed;
			if (v == 1) {
				if (!(in >> parsed.dead[0] >> parsed.dead[1])) return false;
				for (int a = 0; a < 4; ++a)
					if (!(in >> parsed.lo[a] >> parsed.center[a] >> parsed.hi[a])) return false;
				if (!parsed.valid()) return false;
			} else if (v != 0) return false;
			in >> std::ws;
			if (!in.eof()) return false;
			p = parsed;
			custom = v != 0;
			return true;
		}
		std::array<int, 2> preview(const Axes& raw, int stick) const {
			std::array<double, 2> pos{};
			for (int i = 0; i < 2; ++i) {
				const int a = stick * 2 + i;
				const int n = raw[a] - center[a];
				const int span = n < 0 ? center[a] - lo[a] : hi[a] - center[a];
				pos[i] = std::clamp((double)n / std::max(1, span), -1.0, 1.0);
			}
			const double r = std::hypot(pos[0], pos[1]), d = dead[stick] / 100.0;
			if (r <= d) return {};
			const double scale = (r - d) / ((1.0 - d) * r);
			return { (int)std::lround(std::clamp(pos[0] * scale, -1.0, 1.0) * kFull),
			         (int)std::lround(std::clamp(pos[1] * scale, -1.0, 1.0) * kFull) };
		}
	};

	struct Capture {
		Axes lo{}, hi{}, sum{};
		int count = 0;
		void add(const Axes& axes) {
			for (int a = 0; a < 4; ++a) {
				lo[a] = count == 0 ? axes[a] : std::min(lo[a], axes[a]);
				hi[a] = count == 0 ? axes[a] : std::max(hi[a], axes[a]);
				if (count < kCenterSamples) sum[a] += axes[a];
			}
			++count;
		}
		bool stable() const {
			if (count != kCenterSamples) return false;
			for (int a = 0; a < 4; ++a) if (hi[a] - lo[a] > kCenterMotion) return false;
			return true;
		}
		Axes center() const {
			Axes result{};
			for (int a = 0; a < 4; ++a) result[a] = sum[a] / kCenterSamples;
			return result;
		}
		bool range(Profile& p) const {
			if (!count) return false;
			Profile probe = p;
			probe.lo = lo;
			probe.hi = hi;
			if (!probe.valid()) return false;
			p = probe;
			return true;
		}
	};
}
