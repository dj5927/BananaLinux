/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BANANA_JOYSTICK_CALIBRATION_H
#define BANANA_JOYSTICK_CALIBRATION_H

#define BANANA_ADC_LIMIT 1800
#define BANANA_ADC_DEAD_MAX 35
#define BANANA_ADC_MIN_TRAVEL 200
#define BANANA_ADC_AXES 4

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

#endif
