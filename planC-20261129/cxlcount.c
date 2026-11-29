/* Device-wide CXL counter reader.
 *
 * The CXL PMU is a device-scoped uncore PMU. Opened with pid=-1 and the CPU
 * from its cpumask, the counts cover every request reaching that device from
 * any CPU, which is exactly what is needed to separate "the link is the
 * bottleneck" from "the device is at its service limit": a separate reader
 * process can measure device traffic while a multi-threaded load runs.
 *
 * Usage: cxlcount <seconds>
 * Prints one line per counter: dev event count rate_per_s
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <linux/perf_event.h>

#define MAX 32
static struct { int fd; const char *dev; const char *ev; } e[MAX];
static int n;

static int sys_u64(const char *p, uint64_t *o)
{
    FILE *f = fopen(p, "r"); char b[128];
    if (!f) return 0;
    if (!fgets(b, sizeof b, f)) { fclose(f); return 0; }
    fclose(f);
    char *q = strchr(b, '=');
    q = q ? q + 1 : b;
    while (*q == ' ') q++;
    *o = strtoull(q, NULL, 0);
    return 1;
}

int main(int argc, char **argv)
{
    double secs = argc > 1 ? atof(argv[1]) : 1.0;
    static const char *devs[] = { "cxl_pmu_mem0.0", "cxl_pmu_mem1.0" };
    static const char *evs[] = { "clock_ticks", "ddr_casrd", "ddr_caswr",
                                 "m2s_req_memrd", "m2s_rwd_memwr", "s2m_ndr_cmp" };
    char path[256];
    for (size_t d = 0; d < 2; d++) {
        uint64_t type;
        snprintf(path, sizeof path, "/sys/bus/event_source/devices/%s/type", devs[d]);
        if (!sys_u64(path, &type)) continue;
        for (size_t i = 0; i < 6; i++) {
            uint64_t cfg;
            snprintf(path, sizeof path, "/sys/bus/event_source/devices/%s/events/%s",
                     devs[d], evs[i]);
            if (!sys_u64(path, &cfg)) continue;
            struct perf_event_attr a;
            memset(&a, 0, sizeof a);
            a.type = (uint32_t)type; a.size = sizeof a; a.config = cfg; a.disabled = 1;
            int fd = (int)syscall(__NR_perf_event_open, &a, -1, 0, -1, 0);
            if (fd >= 0 && n < MAX) {
                e[n].fd = fd; e[n].dev = devs[d]; e[n].ev = evs[i]; n++;
            }
        }
    }
    if (!n) { fprintf(stderr, "no counters opened (root required)\n"); return 1; }
    for (int i = 0; i < n; i++) { ioctl(e[i].fd, PERF_EVENT_IOC_RESET, 0); ioctl(e[i].fd, PERF_EVENT_IOC_ENABLE, 0); }
    usleep((useconds_t)(secs * 1e6));
    for (int i = 0; i < n; i++) {
        uint64_t v = 0;
        ioctl(e[i].fd, PERF_EVENT_IOC_DISABLE, 0);
        if (read(e[i].fd, &v, sizeof v) == (ssize_t)sizeof v)
            printf("%s %s %llu %.1f\n", e[i].dev, e[i].ev, (unsigned long long)v, v / secs);
        close(e[i].fd);
    }
    return 0;
}
