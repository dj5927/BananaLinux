/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BANANA_JOYSTICK_CALIBRATION_H
#define BANANA_JOYSTICK_CALIBRATION_H

#define BANANA_ADC_LIMIT 1800
#define BANANA_ADC_DEAD_MAX 35
#define BANANA_ADC_MIN_TRAVEL 200
#define BANANA_ADC_AXES 4
#define BANANA_ADC_DIRECTIONS 8
/* About 29.5% of the full diagonal radius bounds compensation of noisy/bad samples. */
#define BANANA_ADC_MIN_REACH 750
#define BANANA_ADC_MAX_REACH 2545
#define BANANA_ADC_PROFILE_VERSION 2
#define BANANA_ADC_PROFILE_BYTES 256

struct banana_axis_cal {
	int min, center, max;
};

static inline int banana_axis_valid(const struct banana_axis_cal *cal)
{
	/* Explicit bounds also prevent integer overflow in the difference checks. */
	return cal->min >= -BANANA_ADC_LIMIT && cal->max <= BANANA_ADC_LIMIT &&
	       cal->min < cal->center && cal->center < cal->max &&
	       cal->center - cal->min >= BANANA_ADC_MIN_TRAVEL &&
	       cal->max - cal->center >= BANANA_ADC_MIN_TRAVEL;
}

static inline int banana_adc_clamp(int v)
{
	if (v < -BANANA_ADC_LIMIT)
		return -BANANA_ADC_LIMIT;
	if (v > BANANA_ADC_LIMIT)
		return BANANA_ADC_LIMIT;
	return v;
}

static inline int banana_axis_scale(int raw, const struct banana_axis_cal *cal)
{
	int diff = banana_adc_clamp(raw) - cal->center;
	int travel = diff < 0 ? cal->center - cal->min : cal->max - cal->center;

	return banana_adc_clamp(diff * BANANA_ADC_LIMIT / travel);
}

static inline int banana_axis_radial(int v, int mag, int percent)
{
	int dead = BANANA_ADC_LIMIT * percent / 100;

	if (mag <= dead)
		return 0;
	/* Keep the full square output at diagonals, like the original kernel path. */
	return banana_adc_clamp((long long)v * BANANA_ADC_LIMIT * (mag - dead) /
				(mag * (BANANA_ADC_LIMIT - dead)));
}

/* A block is either eight measured radii, or entirely disabled. */
static inline int banana_direction_valid(const int radii[BANANA_ADC_DIRECTIONS])
{
	int i;

	for (i = 0; i < BANANA_ADC_DIRECTIONS; i++) {
		if (!radii[0] && !radii[i])
			continue;
		if (!radii[0] || radii[i] < BANANA_ADC_MIN_REACH ||
		    radii[i] > BANANA_ADC_MAX_REACH)
			return 0;
	}
	return 1;
}

struct banana_direction {
	int major, minor, reach;
};

static inline struct banana_direction
banana_stick_direction(int x, int y, const int radii[BANANA_ADC_DIRECTIONS])
{
	struct banana_direction d = {};
	int ax = x < 0 ? -x : x;
	int ay = y < 0 ? -y : y;
	int cardinal, diagonal;

	/* Clockwise from East: E SE S SW W NW N NE, positive Y is down. */
	if (ax >= ay) {
		d.major = ax;
		d.minor = ay;
		cardinal = x < 0 ? 4 : 0;
	} else {
		d.major = ay;
		d.minor = ax;
		cardinal = y < 0 ? 6 : 2;
	}
	if (!d.major)
		return d;
	diagonal = x < 0 ? (y < 0 ? 5 : 3) : (y < 0 ? 7 : 1);
	/*
	 * Interpolate along the slope rather than jumping between sectors.
	 * The cardinals only determine their own rays, not the weaker diagonals.
	 */
	d.reach = (radii[cardinal] * (d.major - d.minor) +
		   radii[diagonal] * d.minor + d.major / 2) / d.major;
	return d;
}

static inline int banana_axis_directional(int v, int mag, int target,
					  struct banana_direction d, int percent)
{
	int dead = BANANA_ADC_LIMIT * percent / 100;
	int normalized;

	if (!d.major || !d.reach)
		return 0;
	normalized = (mag > d.reach ? d.reach : mag) * target / d.reach;
	if (normalized <= dead)
		return 0;
	/*
	 * Scale both axes by the same factor: reach the square output edge
	 * along this ray without snapping to a direction or altering its angle.
	 * The circular deadzone applies in compensated units, not raw travel.
	 */
	return (long long)v * BANANA_ADC_LIMIT * (normalized - dead) /
	       (d.major * (target - dead));
}

#endif
