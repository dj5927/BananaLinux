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
	constexpr int kReachMin = 750, kReachMax = 2545;
	constexpr int kDirections = 8;
	constexpr int kReachSamples = 12;
	using Vector = std::array<int, 2>;
	using Reach = std::array<int, kDirections>;
	// Clockwise from East; evdev's Y increases downwards.
	constexpr std::array<Vector, kDirections> kDirectionVectors{{
		{1,0}, {1,1}, {0,1}, {-1,1}, {-1,0}, {-1,-1}, {0,-1}, {1,-1}
	}};
	inline int magnitude(Vector v) { return (int)std::sqrt(v[0] * v[0] + v[1] * v[1]); }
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
		std::array<Reach, 2> reach{};
		bool useReach(int stick) const { return reach[stick][0] != 0; }
		bool valid() const {
			for (int d : dead) if (d < 0 || d > kMaxDead) return false;
			for (int a = 0; a < 4; ++a)
				if (lo[a] < -kFull || lo[a] > kFull || hi[a] < -kFull || hi[a] > kFull || center[a] < -kFull || center[a] > kFull ||
				    center[a] - lo[a] < kSpan || hi[a] - center[a] < kSpan) return false;
			for (int stick = 0; stick < 2; ++stick)
				for (int r : reach[stick])
					if (useReach(stick) ? (r < kReachMin || r > kReachMax) : r != 0) return false;
			return true;
		}
		std::string serialize() const {
			std::ostringstream out;
			const bool v2 = useReach(0) || useReach(1);
			out << (v2 ? "2 " : "1 ") << dead[0] << ' ' << dead[1];
			for (int a = 0; a < 4; ++a) out << ' ' << lo[a] << ' ' << center[a] << ' ' << hi[a];
			if (v2) for (const auto& stick : reach) for (int r : stick) out << ' ' << r;
			return out.str();
		}
		static bool read(std::istream& in, Profile& p, bool& custom) {
			int v = -1;
			if (!(in >> v)) return false;
			Profile parsed;
			if (v == 1 || v == 2) {
				if (!(in >> parsed.dead[0] >> parsed.dead[1])) return false;
				for (int a = 0; a < 4; ++a)
					if (!(in >> parsed.lo[a] >> parsed.center[a] >> parsed.hi[a])) return false;
				if (v == 2) for (auto& stick : parsed.reach) for (int& r : stick) if (!(in >> r)) return false;
				if (!parsed.valid()) return false;
			} else if (v != 0) return false;
			in >> std::ws;
			if (!in.eof()) return false;
			p = parsed;
			custom = v != 0;
			return true;
		}
		Vector normalized(const Axes& raw, int stick) const {
			Vector v{};
			for (int i = 0; i < 2; ++i) {
				const int a = stick * 2 + i;
				const int n = std::clamp(raw[a], -kFull, kFull) - center[a];
				const int span = n < 0 ? center[a] - lo[a] : hi[a] - center[a];
				v[i] = std::clamp(n * kFull / std::max(1, span), -kFull, kFull);
			}
			return v;
		}
		Vector preview(const Axes& raw, int stick) const {
			const Vector v = normalized(raw, stick);
			const int m = magnitude(v), d = kFull * dead[stick] / 100;
			int numerator = m - d, denominator = (kFull - d) * m;
			if (useReach(stick) && m) {
				const int x = std::abs(v[0]), y = std::abs(v[1]);
				const int major = std::max(x, y), minor = std::min(x, y);
				const int c = x >= y ? (v[0] >= 0 ? 0 : 4) : (v[1] >= 0 ? 2 : 6);
				const int q = v[1] >= 0 ? (v[0] >= 0 ? 1 : 3) : (v[0] >= 0 ? 7 : 5);
				const int limit = (reach[stick][c] * (major - minor) + reach[stick][q] * minor + major / 2) / major;
				const int target = magnitude({kFull, kFull * minor / major});
				numerator = std::min(m, limit) * target / limit - d;
				denominator = major * (target - d);
			}
			if (numerator <= 0 || denominator <= 0) return {};
			auto scale = [&](int a) { return std::clamp((int)((long long)a * kFull * numerator / denominator), -kFull, kFull); };
			return {scale(v[0]), scale(v[1])};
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
			probe.reach = {};	// direction radii belong to the old center and axis normalization
			if (!probe.valid()) return false;
			p = probe;
			return true;
		}
	};
	struct DirectionCapture {
		std::array<int, kReachSamples> measured{};
		int count = 0, next = 0, radius = 0;
		bool aimed = false;
		void add(Vector v, int direction) {
			const Vector aim = kDirectionVectors[direction];
			const int dot = v[0] * aim[0] + v[1] * aim[1];
			const int cross = std::abs(v[0] * aim[1] - v[1] * aim[0]);
			radius = magnitude(v);
			// 20 degrees lets a real diagonal be somewhat skewed, without accepting an adjoining target.
			aimed = dot > 0 && cross * 1000 <= dot * 364 && radius >= kReachMin;
			if (!aimed) { count = next = 0; return; }
			measured[next] = radius;
			next = (next + 1) % kReachSamples;
			count = std::min(count + 1, kReachSamples);
		}
		int estimate() const {
			if (count < kReachSamples) return 0;
			auto sorted = measured;
			std::sort(sorted.begin(), sorted.end());
			const int center = (sorted[kReachSamples / 2] + sorted[kReachSamples / 2 - 1]) / 2;
			// Ignore a single outlier at each end (quantization or a bumped ADC sample), not actual movement.
			return sorted[kReachSamples - 2] - sorted[1] <= std::max(45, center / 14) ? center : 0;
		}
	};

}
