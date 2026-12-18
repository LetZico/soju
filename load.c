// A finite, private CPU workload. Each child reports useful arithmetic units and time.
#include <time.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <errno.h>
#include <math.h>
#include <sys/resource.h>
static uint64_t now(void) { return clock_gettime_nsec_np(CLOCK_REALTIME); }
int main(int argc, char **argv)
{
    if (argc != 6)
        return 2;
    uint64_t start = strtoull(argv[1], NULL, 10), delta = strtoull(argv[2], NULL, 10),
             on = strtoull(argv[3], NULL, 10);
    int count = atoi(argv[4]), slot = atoi(argv[5]);
    if (on > 90000000000ull || on < 100000000ull || delta < on || count < 1 || count > 40 ||
        delta * count > 900000000000ull || slot < 0 || slot >= 48 || start > now() + 30000000000ull)
        return 3;
    pid_t parent = getppid();
    double x = 0.01 + .00001 * slot;
    for (int block = 0; block < count; block++) {
        uint64_t begin = start + delta * block, end = begin + on;
        while (1) {
            uint64_t t = now();
            if (t >= begin)
                break;
            uint64_t gap = begin - t;
            struct timespec delay = {.tv_sec = (time_t)(gap / 1000000000),
                                     .tv_nsec = (long)(gap % 1000000000)};
            nanosleep(&delay, NULL);
        }
        if (getppid() != parent)
            return 4;
        uint64_t t0 = now(), c0 = clock_gettime_nsec_np(CLOCK_PROCESS_CPUTIME_ID);
        unsigned long long units = 0;
        while (now() < end) {
            for (int k = 0; k < 8192; k++)
                x = 3.998 * x * (1. - x);
            units++;
            if (!(units % 1024) && getppid() != parent)
                return 5;
        }
        uint64_t cpu = clock_gettime_nsec_np(CLOCK_PROCESS_CPUTIME_ID) - c0, t1 = now();
        printf("%d,%d,%llu,%llu,%llu,%llu,%.13g\n", block, slot, t0, t1, cpu, units, x);
        fflush(stdout);
    }
    return 0;
}
