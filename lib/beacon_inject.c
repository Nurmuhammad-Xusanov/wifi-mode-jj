/* beacon_inject.c — fixed-BSSID 802.11 beacon injector for wifi-mode-jj.
 *
 * scapy's sendp does not transmit on rtw89 (frames are dropped before the
 * radio), but libpcap's pcap_inject does — the same path aireplay-ng uses.
 * That lets us keep one BSSID and change its SSID over time, so a phone's
 * Wi-Fi list shows a scrolling marquee instead of a pile of separate names.
 *
 * usage:
 *   beacon_inject <iface> <channel> <pps> <bssid> <mode> <arg>
 *                 [step_ms] [duration_s] [limit_passes]
 *   mode: single  <ssid>
 *         list    <file with one SSID per line>   (one BSSID per line)
 *         marquee <text>                          (same BSSID, sliding window)
 *   bssid: aa:bb:cc:dd:ee:ff (first byte must be even / unicast)
 */
#include <arpa/inet.h>
#include <errno.h>
#include <pcap/pcap.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define MAX_SSIDS 256
#define MAX_FRAMES 64
#define SSID_MAX 32
#define WIN 16

struct entry {
    char ssid[SSID_MAX + 1];
    unsigned char ssid_len;
    unsigned char bssid[6];
};

static uint64_t now_us(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000ULL + (uint64_t)ts.tv_nsec / 1000ULL;
}

static void sleep_until(uint64_t target_us) {
    struct timespec ts;
    ts.tv_sec = (time_t)(target_us / 1000000ULL);
    ts.tv_nsec = (long)((target_us % 1000000ULL) * 1000ULL);
    while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL) == EINTR)
        ;
}

static int parse_mac(const char *s, unsigned char out[6]) {
    unsigned int b[6];
    if (sscanf(s, "%x:%x:%x:%x:%x:%x", &b[0], &b[1], &b[2], &b[3], &b[4], &b[5]) != 6)
        return -1;
    for (int i = 0; i < 6; i++) {
        if (b[i] > 0xff)
            return -1;
        out[i] = (unsigned char)b[i];
    }
    out[0] &= (unsigned char)~0x01; /* unicast */
    return 0;
}

static size_t build_beacon(unsigned char *buf, size_t cap, unsigned char bssid[6],
                           const unsigned char *ssid, size_t ssid_len, int channel,
                           uint16_t seq, int privacy, uint64_t ts_us) {
    size_t n = 0;
    if (cap < 8 + 24 + 12 + 2 + 32 + 16)
        return 0;
    /* radiotap: 8-byte header, no fields */
    buf[n++] = 0; buf[n++] = 0;
    uint16_t rtlen = 8;
    memcpy(buf + n, &rtlen, 2); n += 2;
    uint32_t present = 0;
    memcpy(buf + n, &present, 4); n += 4;
    /* 802.11 beacon header */
    buf[n++] = 0x80; buf[n++] = 0x00;              /* type mgt, subtype beacon */
    buf[n++] = 0x00; buf[n++] = 0x00;              /* duration */
    memset(buf + n, 0xff, 6); n += 6;              /* DA broadcast */
    memcpy(buf + n, bssid, 6); n += 6;             /* SA */
    memcpy(buf + n, bssid, 6); n += 6;             /* BSSID */
    uint16_t sc = (uint16_t)((seq & 0x0fff) << 4);
    memcpy(buf + n, &sc, 2); n += 2;
    /* fixed parameters */
    memcpy(buf + n, &ts_us, 8); n += 8;            /* timestamp */
    uint16_t interval = 100;                        /* 100 TU */
    memcpy(buf + n, &interval, 2); n += 2;
    uint16_t capab = (uint16_t)(0x0001 | 0x0400 | (privacy ? 0x0010 : 0));
    memcpy(buf + n, &capab, 2); n += 2;
    /* SSID IE */
    buf[n++] = 0; buf[n++] = (unsigned char)(ssid_len > SSID_MAX ? SSID_MAX : ssid_len);
    memcpy(buf + n, ssid, ssid_len > SSID_MAX ? SSID_MAX : ssid_len);
    n += ssid_len > SSID_MAX ? SSID_MAX : ssid_len;
    /* supported rates IE */
    static const unsigned char rates[] = {0x82, 0x84, 0x8b, 0x96, 0x0c, 0x12, 0x18, 0x24};
    buf[n++] = 1; buf[n++] = sizeof(rates);
    memcpy(buf + n, rates, sizeof(rates)); n += sizeof(rates);
    /* DS parameter set IE */
    buf[n++] = 3; buf[n++] = 1; buf[n++] = (unsigned char)channel;
    return n;
}

static int read_list(const char *path, struct entry *ents, int max,
                     const unsigned char base[6]) {
    FILE *fh = fopen(path, "r");
    if (!fh)
        return -1;
    char line[512];
    int n = 0;
    while (n < max && fgets(line, sizeof(line), fh)) {
        size_t l = strlen(line);
        while (l && (line[l - 1] == '\n' || line[l - 1] == '\r'))
            line[--l] = 0;
        if (l == 0)
            continue;
        if (l > SSID_MAX)
            l = SSID_MAX;
        memcpy(ents[n].ssid, line, l);
        ents[n].ssid[l] = 0;
        ents[n].ssid_len = (unsigned char)l;
        memcpy(ents[n].bssid, base, 6);
        ents[n].bssid[5] = (unsigned char)(base[5] + n * 7 + 1);
        n++;
    }
    fclose(fh);
    return n;
}

static int split_marquee(const char *text, struct entry *frames,
                         const unsigned char bssid[6]) {
    unsigned char b[256];
    size_t blen = strlen(text);
    if (blen > sizeof(b) - 1)
        blen = sizeof(b) - 1;
    memcpy(b, text, blen);
    int n = 0;
    if (blen <= WIN) {
        memcpy(frames[n].ssid, b, blen);
        frames[n].ssid_len = (unsigned char)blen;
        memcpy(frames[n].bssid, bssid, 6);
        return 1;
    }
    /* forward windows: 16 bytes each, sliding 8 bytes */
    for (size_t i = 0; i < blen; i += 8) {
        size_t len = blen - i > WIN ? WIN : blen - i;
        if (n >= MAX_FRAMES / 2)
            break;
        memcpy(frames[n].ssid, b + i, len);
        frames[n].ssid[len] = 0;
        frames[n].ssid_len = (unsigned char)len;
        memcpy(frames[n].bssid, bssid, 6);
        n++;
        if (i + WIN >= blen)
            break;
    }
    /* bounce back, skipping the two end frames so the text never jumps */
    int fwd = n;
    for (int i = fwd - 2; i > 0 && n < MAX_FRAMES; i--) {
        frames[n] = frames[i];
        n++;
    }
    return n;
}

int main(int argc, char **argv) {
    if (argc < 7) {
        fprintf(stderr, "usage: %s <iface> <channel> <pps> <bssid> <single|list|marquee> <arg> [step_ms] [duration_s] [limit]\n", argv[0]);
        return 2;
    }
    const char *iface = argv[1];
    int channel = atoi(argv[2]);
    int pps = atoi(argv[3]);
    unsigned char bssid[6];
    const char *mode = argv[5];
    const char *arg = argv[6];
    int step_ms = argc > 7 ? atoi(argv[7]) : 700;
    int duration = argc > 8 ? atoi(argv[8]) : 0;
    int limit = argc > 9 ? atoi(argv[9]) : 0;
    if (pps < 1) pps = 1;
    if (pps > 2000) pps = 2000;
    if (step_ms < 100) step_ms = 100;
    if (parse_mac(argv[4], bssid) != 0) {
        fprintf(stderr, "bad bssid: %s\n", argv[4]);
        return 2;
    }

    struct entry ents[MAX_FRAMES];
    int nents = 0;
    if (strcmp(mode, "single") == 0) {
        size_t l = strlen(arg);
        if (l > SSID_MAX) l = SSID_MAX;
        memcpy(ents[0].ssid, arg, l);
        ents[0].ssid[l] = 0;
        ents[0].ssid_len = (unsigned char)l;
        memcpy(ents[0].bssid, bssid, 6);
        nents = 1;
    } else if (strcmp(mode, "list") == 0) {
        nents = read_list(arg, ents, MAX_FRAMES, bssid);
        if (nents <= 0) {
            fprintf(stderr, "no SSIDs in %s\n", arg);
            return 2;
        }
    } else if (strcmp(mode, "marquee") == 0) {
        nents = split_marquee(arg, ents, bssid);
    } else {
        fprintf(stderr, "unknown mode: %s\n", mode);
        return 2;
    }

    char errbuf[PCAP_ERRBUF_SIZE];
    pcap_t *pcap = pcap_open_live(iface, 256, 1, 100, errbuf);
    if (!pcap) {
        fprintf(stderr, "pcap_open_live(%s): %s\n", iface, errbuf);
        return 1;
    }
    if (pcap_datalink(pcap) != DLT_IEEE802_11_RADIO)
        fprintf(stderr, "warning: %s datalink is %d, expected radiotap (%d)\n",
                iface, pcap_datalink(pcap), DLT_IEEE802_11_RADIO);

    unsigned char frame[512];
    uint16_t seq = 0;
    uint64_t start = now_us();
    uint64_t period_us = 1000000ULL / (uint64_t)pps;
    uint64_t next = now_us();
    int cur = 0, dir = 1, passes = 1;
    uint64_t step_at = start;
    uint64_t sent = 0, failed = 0;

    for (;;) {
        uint64_t now = now_us();
        if (duration > 0 && now - start >= (uint64_t)duration * 1000000ULL)
            break;
        if (nents > 1 && strcmp(mode, "marquee") == 0) {
            if (now - step_at >= (uint64_t)step_ms * 1000ULL) {
                step_at = now;
                int nextc = cur + dir;
                if (nextc > nents - 1) {
                    dir = -1;
                    nextc = cur - 1;
                }
                if (nextc < 0) {
                    dir = 1;
                    passes++;
                    if (limit > 0 && passes > limit)
                        break;
                    nextc = 1;
                }
                cur = nextc;
            }
        } else if (nents > 1) {
            cur = (int)((seq % (uint16_t)nents));
        } else {
            cur = 0;
        }
        size_t len = build_beacon(frame, sizeof(frame), ents[cur].bssid,
                                  (const unsigned char *)ents[cur].ssid,
                                  ents[cur].ssid_len, channel, seq++, 0,
                                  (uint64_t)time(NULL) * 1000000ULL);
        if (pcap_inject(pcap, frame, len) < 0) {
            if (++failed <= 5)
                fprintf(stderr, "pcap_inject: %s\n", pcap_geterr(pcap));
            if (failed > 50) {
                pcap_close(pcap);
                return 1;
            }
        } else {
            sent++;
        }
        next += period_us;
        if (next < now) /* fell behind — resync instead of bursting */
            next = now + period_us;
        sleep_until(next);
    }
    double secs = (double)(now_us() - start) / 1000000.0;
    if (secs > 0)
        fprintf(stderr, "beacon_inject: sent %llu frame(s) in %.1fs (%.0f pps), %llu failed\n",
                (unsigned long long)sent, secs, (double)sent / secs,
                (unsigned long long)failed);
    pcap_close(pcap);
    return 0;
}
