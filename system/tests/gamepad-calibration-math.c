/* GPL-2.0-or-later */
#include <assert.h>
#include "../../buildroot/board/rgds/kernel/banana-joystick-calibration.h"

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
	return 0;
}
