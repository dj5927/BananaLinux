#include "../src/gamepad_calibration.h"
#include <cassert>
#include <iostream>

using namespace banana::gamepad;

int main()
{
	Profile p;
	bool custom = false;
	assert(p.valid());
	std::istringstream reset("0\n"), bad("0 1\n");
	assert(Profile::read(reset, p, custom) && !custom);
	assert(!Profile::read(bad, p, custom));
	assert(p.lo[0] == -720 && p.hi[0] == 720);
	p.dead = {12, 24};
	std::istringstream roundTrip(p.serialize() + "\n");
	Profile q;
	assert(Profile::read(roundTrip, q, custom) && custom && q.serialize() == p.serialize());
	assert(q.preview({20, -20, 0, 0}, 0) == decltype(q.preview({}, 0)){});
	assert(q.preview({720, -720, 0, 0}, 0)[0] == kFull);
	assert(q.preview({-720, 720, 0, 0}, 0)[0] == -kFull);
	q.lo[2] = 2147483647;
	assert(!q.valid());
	Capture sample;
	for (int i = 0; i < kCenterSamples; ++i) sample.add({44, 1 + i % 3, -17, -2});
	assert(sample.stable());
	p.center = sample.center();
	assert(p.center[0] == 44 && p.center[1] == 1 && p.center[2] == -17);
	sample.hi[0] += kCenterMotion + 1;
	assert(!sample.stable());
	Capture sweep;
	sweep.add({800, 800, 800, 800});
	sweep.add({-800, -800, -800, 0});
	assert(!sweep.range(p));
	assert(p.hi[0] == 720);
	sweep.add({0, 0, 0, -800});
	assert(sweep.range(p));
	assert(p.lo[3] == -800 && p.hi[0] == 800);
	assert(p.preview({44, 1, -17, -2}, 0)[0] == 0);
	std::cout << "PASS factory fallback, strict roundtrip, deadzone, stable centering, incomplete and complete range captures\n";
}
