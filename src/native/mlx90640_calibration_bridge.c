#include "mlx90640_calibration_bridge.h"

#include <errno.h>
#include <stdlib.h>
#include <string.h>

#include "MLX90640_API.h"

struct rm_mlx90640_context {
    paramsMLX90640 params;
    float temperatures[768];
    unsigned int seen_subpages;
};

void MLX90640_I2CInit(void)
{
}

int MLX90640_I2CGeneralReset(void)
{
    return -ENOSYS;
}

/*
 * MLX90640_API.c also contains optional direct-I2C functions.  This project
 * deliberately performs I2C in the kernel driver, so these symbols must never
 * be called.  They are supplied only to satisfy the shared-library linker.
 */
int MLX90640_I2CRead(uint8_t slave_addr, uint16_t start_address,
                     uint16_t words, uint16_t *data)
{
    (void)slave_addr;
    (void)start_address;
    (void)words;
    (void)data;
    return -ENOSYS;
}

int MLX90640_I2CWrite(uint8_t slave_addr, uint16_t address, uint16_t data)
{
    (void)slave_addr;
    (void)address;
    (void)data;
    return -ENOSYS;
}

void MLX90640_I2CFreqSet(int frequency)
{
    (void)frequency;
}

void *rm_mlx90640_create(const uint16_t eeprom[832])
{
    struct rm_mlx90640_context *ctx;

    if (!eeprom)
        return NULL;

    ctx = calloc(1, sizeof(*ctx));
    if (!ctx)
        return NULL;

    if (MLX90640_ExtractParameters((uint16_t *)eeprom, &ctx->params) != 0) {
        free(ctx);
        return NULL;
    }

    return ctx;
}

void rm_mlx90640_destroy(void *context)
{
    free(context);
}

int rm_mlx90640_calculate(void *context, const uint16_t frame[834],
                          float emissivity, float reflected_temperature_shift_c,
                          float temperatures[768], float *ambient_temperature_c)
{
    struct rm_mlx90640_context *ctx = context;
    float ambient;
    float reflected;
    unsigned int subpage;
    int mode;

    if (!ctx || !frame || !temperatures || !ambient_temperature_c)
        return -EINVAL;
    if (emissivity <= 0.0f || emissivity > 1.0f)
        return -EINVAL;

    subpage = frame[833] & 1U;
    ambient = MLX90640_GetTa((uint16_t *)frame, &ctx->params);
    reflected = ambient - reflected_temperature_shift_c;
    MLX90640_CalculateTo((uint16_t *)frame, &ctx->params, emissivity,
                         reflected, ctx->temperatures);

    mode = (frame[832] & 0x1000U) >> 12;
    MLX90640_BadPixelsCorrection(ctx->params.brokenPixels, ctx->temperatures,
                                 mode, &ctx->params);
    MLX90640_BadPixelsCorrection(ctx->params.outlierPixels, ctx->temperatures,
                                 mode, &ctx->params);

    ctx->seen_subpages |= 1U << subpage;
    *ambient_temperature_c = ambient;
    if (ctx->seen_subpages != 0x3U)
        return 1;

    memcpy(temperatures, ctx->temperatures, sizeof(ctx->temperatures));
    return 0;
}
