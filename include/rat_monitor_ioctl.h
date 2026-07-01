#ifndef RAT_MONITOR_IOCTL_H
#define RAT_MONITOR_IOCTL_H

#include <linux/ioctl.h>
#include <linux/types.h>

#define RAT_MLX90640_WORDS 834
#define RAT_MLX90640_MAGIC 0x524d4c58u

struct rat_mlx90640_raw_frame {
    __u32 magic;
    __u32 version;
    __u32 sequence;
    __u32 word_count;
    __u64 timestamp_ns;
    __s32 status;
    __u16 words[RAT_MLX90640_WORDS];
};

#define RAT_MLX90640_IOC_MAGIC 'M'
#define RAT_MLX90640_IOC_GET_FRAME _IOR(RAT_MLX90640_IOC_MAGIC, 1, struct rat_mlx90640_raw_frame)

#endif

