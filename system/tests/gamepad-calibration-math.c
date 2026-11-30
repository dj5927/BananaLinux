/* GPL-2.0-or-later */
#include <assert.h>
#include <math.h>
#include <stdlib.h>
#include "../../buildroot/board/rgds/kernel/banana-joystick-calibration.h"

static void compensate(int x, int y, const int radii[8], int dead, int *vx, int *vy)
{
	struct banana_direction d = banana_stick_direction(x, y, radii);
	int side = d.major ? BANANA_ADC_LIMIT * d.minor / d.major : 0;
	int mag = sqrt(x * x + y * y);
	int target = sqrt(BANANA_ADC_LIMIT * BANANA_ADC_LIMIT + side * side);

	*vx = banana_axis_directional(x, mag, target, d, dead);
	*vy = banana_axis_directional(y, mag, target, d, dead);
}

static void test_directions(void)
{
	/* Only the left-facing diagonals have half travel. All other rays remain precise. */
	const int reaches[8] = { 1800, 2545, 1800, 1272, 1800, 1272, 1800, 2545 };
	const int min_reaches[8] = { 750, 750, 750, 750, 750, 750, 750, 750 };
	const int disabled[8] = { 0 };
	int invalid[8] = { 0, 1800 };
	int x, y, a, b, dead, step, prev, j;
	static const int rays[8][2] = {
		{ 1, 0 }, { 1, 1 }, { 0, 1 }, { -1, 1 }, { -1, 0 }, { -1, -1 }, { 0, -1 }, { 1, -1 },
	};

	assert(banana_direction_valid(reaches));
	assert(banana_direction_valid(min_reaches));
	assert(banana_direction_valid(disabled));
	assert(!banana_direction_valid(invalid));
	invalid[0] = 1800;
	assert(!banana_direction_valid(invalid));
	for (j = 0; j < 8; j++)
		invalid[j] = 2546;
	assert(!banana_direction_valid(invalid));
	invalid[0] = 749;
	assert(!banana_direction_valid(invalid));

	for (dead = 0; dead <= 35; dead++) {
		compensate(0, 0, reaches, dead, &a, &b);
		assert(a == 0 && b == 0);
		compensate(-900, -900, reaches, dead, &a, &b);
		assert(a == -1800 && b == -1800);
		compensate(-900, 900, reaches, dead, &a, &b);
		assert(a == -1800 && b == 1800);
		compensate(900, -900, reaches, dead, &a, &b);
		assert(a > 0 && a <= 900 && b == -a);
		compensate(900, 900, reaches, dead, &a, &b);
		assert(a > 0 && a <= 900 && b == a);
		compensate(0, -1800, reaches, dead, &a, &b);
		assert(a == 0 && b == -1800);
		compensate(-1800, 0, reaches, dead, &a, &b);
		assert(a == -1800 && b == 0);

		for (j = 0; j < 8; j++) {
			prev = 0;
			for (step = 0; step <= 1800; step++) {
				x = rays[j][0] * step;
				y = rays[j][1] * step;
				compensate(x, y, reaches, dead, &a, &b);
				assert(abs(a) <= 1800 && abs(b) <= 1800);
				assert(a * y == b * x);
				assert(abs(a) + abs(b) >= prev);
				prev = abs(a) + abs(b);
			}
		}
	}
	/* Octant transitions introduce no abrupt angle/radius step. */
	compensate(-700, -699, reaches, 4, &a, &b);
	compensate(-699, -700, reaches, 4, &x, &y);
	assert(abs(a - x) < 8 && abs(b - y) < 8);
	compensate(-700, -1, reaches, 4, &a, &b);
	compensate(-700, 1, reaches, 4, &x, &y);
	assert(abs(a - x) < 8 && abs(b - y) < 8);
	/* A saturated off-axis ray retains the same angle rather than snapping. */
	compensate(-1500, -1000, min_reaches, 35, &a, &b);
	assert(a == -1800 && b == -1200);
	compensate(50, -50, min_reaches, 35, &a, &b);
	assert(!a && !b);
}

int main(void)
{
	struct banana_axis_cal cal = { -710, 30, 890 };
	struct banana_axis_cal too_small = { -130, 15, 700 };
	struct banana_axis_cal too_wide = { -3000, 20, 900 };
	struct banana_axis_cal bad_order = { 100, 80, 790 };
	int pct, value, prev;

	assert(banana_axis_valid(&cal));
	assert(!banana_axis_valid(&too_small));
	assert(!banana_axis_valid(&too_wide));
	assert(!banana_axis_valid(&bad_order));
	assert(banana_axis_scale(30, &cal) == 0);
	assert(banana_axis_scale(-710, &cal) == -1800);
	assert(banana_axis_scale(890, &cal) == 1800);
	assert(banana_axis_scale(-2147483647 - 1, &cal) == -1800);
	assert(banana_axis_scale(2147483647, &cal) == 1800);
	assert(banana_axis_scale(-340, &cal) == -900);
	assert(banana_axis_scale(460, &cal) == 900);
	assert(banana_axis_radial(0, 0, 0) == 0);
	assert(banana_axis_radial(126, 180, 10) == 0);
	assert(banana_axis_radial(127, 181, 10) > 0 || banana_axis_radial(181, 181, 10) > 0);
	assert(banana_axis_radial(1800, 2545, 35) == 1800);
	for (pct = 0; pct <= 35; pct++) {
		prev = 0;
		for (value = 1; value <= 1800; value++) {
			int positive = banana_axis_radial(value, value, pct);
			assert(positive >= prev && positive <= 1800);
			assert(positive == -banana_axis_radial(-value, value, pct));
			prev = positive;
		}
		assert(prev == 1800);
	}
	test_directions();
	return 0;
}
