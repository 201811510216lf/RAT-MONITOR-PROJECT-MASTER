#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#include "rat_monitor_ioctl.h"

int main(int argc, char **argv)
{
    const char *path = argc > 1 ? argv[1] : "/dev/mlx90640";
    struct rat_mlx90640_eeprom eeprom;
    struct rat_mlx90640_raw_frame frame;
    struct rat_mlx90640_stats stats;
    struct pollfd pfd;
    ssize_t n;
    int fd;

    fd = open(path, O_RDONLY | O_NONBLOCK);
    if (fd < 0) {
        perror("open");
        return 1;
    }

    memset(&eeprom, 0, sizeof(eeprom));
    if (ioctl(fd, RAT_MLX90640_IOC_GET_EEPROM, &eeprom) < 0) {
        perror("GET_EEPROM");
        close(fd);
        return 1;
    }
    printf("EEPROM: magic=0x%08x version=%u words=%u first=0x%04x\n",
           eeprom.magic, eeprom.version, eeprom.word_count, eeprom.words[0]);

    pfd.fd = fd;
    pfd.events = POLLIN;
    if (poll(&pfd, 1, 3000) <= 0) {
        fprintf(stderr, "poll timeout/error: %s\n", strerror(errno));
        close(fd);
        return 1;
    }

    n = read(fd, &frame, sizeof(frame));
    if (n != sizeof(frame)) {
        fprintf(stderr, "read returned %zd, expected %zu: %s\n",
                n, sizeof(frame), strerror(errno));
        close(fd);
        return 1;
    }

    printf("FRAME: seq=%u subpage=%u status_reg=0x%04x control=0x%04x "
           "flags=0x%04x words=%u timestamp_ns=%llu\n",
           frame.sequence, frame.subpage, frame.status_register,
           frame.control_register, frame.flags, frame.word_count,
           (unsigned long long)frame.timestamp_ns);

    memset(&stats, 0, sizeof(stats));
    if (ioctl(fd, RAT_MLX90640_IOC_GET_STATS, &stats) == 0) {
        printf("STATS: captured=%llu dropped=%llu i2c_errors=%llu "
               "integrity_errors=%llu refresh_code=%u\n",
               (unsigned long long)stats.frames_captured,
               (unsigned long long)stats.frames_dropped,
               (unsigned long long)stats.i2c_errors,
               (unsigned long long)stats.integrity_errors,
               stats.refresh_rate_code);
    }

    close(fd);
    return 0;
}
