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
	// A severely clipped NW and SW should reach full output without changing the other stick.
	Profile d;
	d.dead = {8, 15};
	d.reach[0] = {1800, 2545, 1800, 1272, 1800, 1272, 1800, 2545};
	const Axes nw{-360, -360, 362, 411}, sw{-360, 360, 362, 411};
	const auto rightBefore = Profile{{-720, -720, -720, -720}, {}, {720, 720, 720, 720}, {8, 15}, {}}.preview(nw, 1);
	assert(d.valid() && d.useReach(0) && !d.useReach(1));
	assert((d.preview(nw, 0) == Vector{-1800, -1800}));
	assert((d.preview(sw, 0) == Vector{-1800, 1800}));
	assert(d.preview(nw, 1) == rightBefore);
	assert((d.preview({-10, -10, 0, 0}, 0) == Vector{}));
	assert(d.preview({-120, -120, 0, 0}, 0)[0] > -900);
	std::istringstream v2(d.serialize() + "\n");
	Profile readV2;
	assert(Profile::read(v2, readV2, custom) && custom && d.serialize() == readV2.serialize());
	readV2.reach[1][5] = 1400;
	assert(!readV2.valid());
	readV2.reach[1][5] = 0;
	readV2.reach[0][7] = 749;
	assert(!readV2.valid());
	DirectionCapture capture;
	for (int i = 0; i < kReachSamples; ++i) capture.add({-900, 900}, 5);
	assert(!capture.aimed && capture.estimate() == 0);  // SW cannot populate NW
	for (int i = 0; i < kReachSamples; ++i) capture.add({-400, -400}, 5);
	assert(!capture.aimed && capture.estimate() == 0);  // too near the center
	for (int i = 0; i < kReachSamples - 1; ++i) capture.add({-900 - i, -900}, 5);
	assert(capture.aimed && capture.estimate() == 0);  // no short hold
	capture.add({-900, -920}, 5);
	assert(capture.estimate() >= 1272 && capture.estimate() < 1300);
	for (int i = 0; i < kReachSamples; ++i) capture.add(i % 2 ? Vector{-1400, -1400} : Vector{-900, -900}, 5);
	assert(capture.aimed && capture.estimate() == 0);  // too much movement
	capture.add({0, 0}, 5);
	assert(!capture.aimed && capture.count == 0);
	sweep.add({0, 0, 0, 0});
	assert(sweep.range(d) && !d.useReach(0) && !d.useReach(1));  // new axis basis invalidates directional maps
	std::cout << "PASS factory fallback, strict roundtrip, deadzone, stable centering, range captures, v2 directional reach, capture rejection and isolation\n";
}
