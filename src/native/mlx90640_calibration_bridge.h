#ifndef RM_MLX90640_CALIBRATION_BRIDGE_H
#define RM_MLX90640_CALIBRATION_BRIDGE_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

void *rm_mlx90640_create(const uint16_t eeprom[832]);
void rm_mlx90640_destroy(void *context);

/*
 * Returns 0 when a complete 24x32 temperature image is available,
 * 1 while waiting for the other subpage, and a negative value on error.
 */
int rm_mlx90640_calculate(void *context, const uint16_t frame[834],
                          float emissivity, float reflected_temperature_shift_c,
                          float temperatures[768], float *ambient_temperature_c);

#ifdef __cplusplus
}
#endif

#endif

