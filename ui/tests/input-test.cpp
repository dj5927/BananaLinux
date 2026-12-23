// the left stick as a d-pad (input.cpp's stickStep), on the RG DS joypad's range: -1800..1800, at rest 0
#include "input.h"
#include "input_repeat.h"
#include <linux/input.h>
#include <cstdio>
using banana::stickStep;
static int fails;
static void expect(int got, int want, const char* what) { if (got != want) { fprintf(stderr, "FAIL %s: %d, not %d\n", what, got, want); fails++; } }
int main()
{
	const int H = 1800;
	expect(stickStep(0, 0, H), 0, "at rest");
	expect(stickStep(0, 300, H), 0, "inside the deadzone");
	expect(stickStep(0, 899, H), 0, "just under half way");
	expect(stickStep(0, 1000, H), 1, "past half way: right/down");
	expect(stickStep(0, -1000, H), -1, "past half way: left/up");
	expect(stickStep(1, 700, H), 1, "coming back, over a third: still held");
	expect(stickStep(1, 500, H), 0, "under a third: let go");
	expect(stickStep(1, -1500, H), -1, "flicked to the other side");
	expect(stickStep(-1, -200, H), 0, "back to the middle");
	using namespace banana;
	Repeat rep;
	const auto push = stickDirectionEvent(InputEvent::PRESS, Key::RIGHT);
	const auto center = stickDirectionEvent(InputEvent::RELEASE, Key::RIGHT);
	expect(push.stickDirection && center.stickDirection, true, "both synthetic navigation edges are marked");
	calibrationRepeatEdge(rep, push, true, 0);
	expect(rep.due(430), false, "synthetic-only press has no calibration repeat");
	InputEvent physical{};
	physical.type = InputEvent::PRESS; physical.key = Key::RIGHT; physical.code = BTN_DPAD_RIGHT;
	calibrationRepeatEdge(rep, physical, true, 1000);
	calibrationRepeatEdge(rep, push, true, 1150);
	expect(rep.due(1400), true, "physical Right still repeats while stick is pushed Right");
	calibrationRepeatEdge(rep, center, true, 1440);
	expect(rep.due(1520), true, "synthetic Return does not cancel held physical Right");
	physical.type = InputEvent::RELEASE;
	calibrationRepeatEdge(rep, physical, true, 1530);
	expect(rep.due(1700), false, "physical release cancels repeat");
	physical.type = InputEvent::PRESS; physical.code = ABS_HAT0X;
	calibrationRepeatEdge(rep, physical, true, 2000);
	expect(rep.due(2400), true, "a physical HAT direction repeats");
	calibrationRepeatEdge(rep, physical, false, 2420);
	expect(rep.due(2700), false, "pad test and capture pages suppress calibration repeat");
	for (Key k : {Key::LEFT, Key::L}) expect(calibrationDeadzoneDelta(k), -1, "left d-pad or shoulder decreases");
	for (Key k : {Key::RIGHT, Key::R}) expect(calibrationDeadzoneDelta(k), 1, "right d-pad or shoulder increases");
	expect(calibrationDeadzoneDelta(Key::A), 0, "A never adjusts a deadzone");
	if (!fails) fprintf(stderr, "input-test: all passed\n");
	return fails ? 1 : 0;
}
