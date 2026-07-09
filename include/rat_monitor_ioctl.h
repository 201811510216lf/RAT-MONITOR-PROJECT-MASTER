#ifndef RAT_MONITOR_IOCTL_H
#define RAT_MONITOR_IOCTL_H

#include <linux/ioctl.h>
#include <linux/types.h>

#define RAT_MLX90640_FRAME_WORDS 834
#define RAT_MLX90640_EEPROM_WORDS 832
#define RAT_MLX90640_MAGIC 0x524d4c58u
#define RAT_MLX90640_ABI_VERSION 2u

#define RAT_MLX90640_FRAME_DATA_READY (1u << 0)
#define RAT_MLX90640_FRAME_INTEGRITY_OK (1u << 1)
#define RAT_MLX90640_FRAME_FIFO_OVERRUN (1u << 2)

/*
 * words[0..831] are the 0x0400 RAM block used by the Melexis API.
 * words[832] is control register 0x800D.
 * words[833] is the subpage number (status register bit 0).
 */
struct rat_mlx90640_raw_frame {
    __u32 magic;
    __u32 version;
    __u32 sequence;
    __u32 word_count;
    __u64 timestamp_ns;
    __s32 status;
    __u16 status_register;
    __u16 control_register;
    __u16 subpage;
    __u16 flags;
    __u16 words[RAT_MLX90640_FRAME_WORDS];
} __attribute__((packed));

struct rat_mlx90640_eeprom {
    __u32 magic;
    __u32 version;
    __u16 word_count;
    __u16 reserved;
    __u16 words[RAT_MLX90640_EEPROM_WORDS];
} __attribute__((packed));

struct rat_mlx90640_stats {
    __u64 frames_captured;
    __u64 frames_dropped;
    __u64 i2c_errors;
    __u64 integrity_errors;
    __u32 last_sequence;
    __u8 refresh_rate_code;
    __u8 fifo_depth;
    __u16 reserved;
} __attribute__((packed));

#define RAT_MLX90640_IOC_MAGIC 'M'
#define RAT_MLX90640_IOC_GET_EEPROM \
    _IOR(RAT_MLX90640_IOC_MAGIC, 1, struct rat_mlx90640_eeprom)
#define RAT_MLX90640_IOC_SET_REFRESH_RATE \
    _IOW(RAT_MLX90640_IOC_MAGIC, 2, __u8)
#define RAT_MLX90640_IOC_GET_STATS \
    _IOR(RAT_MLX90640_IOC_MAGIC, 3, struct rat_mlx90640_stats)
#define RAT_MLX90640_IOC_FLUSH _IO(RAT_MLX90640_IOC_MAGIC, 4)

#endif
