#include <fcntl.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <unistd.h>

#include "rat_monitor_ioctl.h"

int main(int argc, char **argv) {
    const char *dev = argc > 1 ? argv[1] : "/dev/mlx90640";
    int fd = open(dev, O_RDONLY);
    if (fd < 0) {
        perror("open");
        return 1;
    }

    struct rat_mlx90640_raw_frame frame = {0};
    if (ioctl(fd, RAT_MLX90640_IOC_GET_FRAME, &frame) < 0) {
        perror("ioctl");
        close(fd);
        return 1;
    }

    printf("magic=0x%x seq=%u words=%u status=%d timestamp_ns=%llu\n",
           frame.magic, frame.sequence, frame.word_count, frame.status,
           (unsigned long long)frame.timestamp_ns);
    close(fd);
    return 0;
}

