#pragma once

namespace banana {
	// F remains a chord modifier. Only a clean tap, on release, opens a menu.
	class StandaloneMenuTap {
		enum class Phase { Idle, Tap, Chord };
		Phase phase = Phase::Idle;
	public:
		void reset() { phase = Phase::Idle; }
		void press(bool f, bool otherHeld = false) {
			if (f) {
				if (phase == Phase::Idle) phase = otherHeld ? Phase::Chord : Phase::Tap;
			} else if (phase == Phase::Tap) {
				phase = Phase::Chord;
			}
		}
		bool release(bool f) {
			if (!f) return false;
			const bool tap = phase == Phase::Tap;
			reset();
			return tap;
		}
	};
}
