#pragma once
#include "input.h"
#include <algorithm>
#include <cmath>

namespace banana
{
// ---- held buttons repeat, like a list in any frontend -----------------------------------------------------------
struct Repeat
{
	Key key = Key::NONE;
	double since = 0, last = 0;
	bool due(double now)
	{
		if (key == Key::NONE) return false;
		double held = now - since, gap = held > 1500 ? 60 : 120;
		if (held < 400 || now - last < gap) return false;
		last = now;
		return true;
	}
	int wait(double now) const
	{
		if (key == Key::NONE) return -1;
		double held = now - since;
		if (held < 400) return (int)std::ceil(400 - held);
		double gap = held > 1500 ? 60 : 120;
		return (int)std::max(0.0, std::ceil(last + gap - now));
	}
};


// Ignore both synthetic edges, notably a stick release matching a held physical D-pad direction.
inline void calibrationRepeatEdge(Repeat& repeat, const InputEvent& event, bool optionsOpen, double now)
{
	if (!optionsOpen) { repeat.key = Key::NONE; return; }
	if (event.stickDirection) return;
	if (event.type == InputEvent::RELEASE) {
		if (repeat.key == event.key) repeat.key = Key::NONE;
		return;
	}
	if (event.type != InputEvent::PRESS || !event.code) return;
	if (event.key == Key::UP || event.key == Key::DOWN || event.key == Key::LEFT || event.key == Key::RIGHT) {
		repeat.key = event.key;
		repeat.since = repeat.last = now;
	} else {
		repeat.key = Key::NONE;
	}
}

inline int calibrationDeadzoneDelta(Key key)
{
	return key == Key::LEFT || key == Key::L ? -1 : key == Key::RIGHT || key == Key::R ? 1 : 0;
}
}
