# wifi-mode-jj (v2)

A standalone fork of [`wifi-mode`](https://github.com/Nurmuhammad-Xusanov/wifi-mode)
that adds more wireless tools on top of the same single-card design. It switches a
Wi-Fi card between managed and monitor mode, scans APs and deauths — **plus** a
passive probe-request radar, a fixed-BSSID beacon spammer with an SSID marquee, WPS
PixieDust, a PMKID/handshake → hashcat pipeline, an evil-twin captive portal, an
AP→client mapper with LAN device names, and a one-shot `autopwn` with Markdown reports.

The original `wifi-mode` stays untouched. This repo is self-contained: script, helpers,
captures and wordlists all live here; `install.sh` only symlinks
`~/.local/bin/wifi-mode-jj → <repo>/wifi-mode-jj`.

Most of the core exists because getting monitor mode and injection to work on a Realtek
`rtw89` card is not obvious — see [Why the rtw89 path is different](#why-the-rtw89-path-is-different).
v2 also fixes two bugs found while building the new tools: channel numbers for 2.4 GHz
and 5 GHz were off by one / wrong in the original `chan_of`/`parse_iw`, and `diag`
tested injection on a hardcoded channel instead of the strongest AP's channel.

> Only the Realtek RTL8922AE has been tested. Every other chip in the module table is
> an expectation, not a result. Run `wifi-mode-jj diag` on your own hardware to know.

## Why the rtw89 path is different

The test card is a Realtek RTL8922AE (`rtw89_8922ae`). On paper it supports monitor
mode. In practice it failed in three separate ways (unchanged from `wifi-mode`):

1. **Retyping the base card into monitor is deaf.** A monitor *vif* created while the
   base is down (`wlo1mon`) is what works.
2. **`mdk4 d` only deauths clients it sees transmitting.** Default engine stays
   `aireplay-ng`.
3. **scapy `sendp` doesn't transmit** on this chip (TX counter does not move).
   `aireplay-ng` and libpcap's `pcap_inject` do radiate, so the injectors are
   `aireplay-ng` and the small C helper `lib/beacon_inject` (which uses `pcap_inject`).

`wifi-mode-jj diag` checks this on the strongest AP's channel and runs
`aireplay-ng --test` as a real air test.

## Requirements

Core: `iw`, `iproute2`, `wireless-tools`, `aircrack-ng` (`aireplay-ng`), `tcpdump`,
`sudo`, `python3` + `python-scapy` (client discovery + radar).

| tool | packages | used by |
|---|---|---|
| radar | `python3`, `python-scapy` (optional: `nmap` or `hwdata` for the OUI vendor DB) | `radar`, `clients` |
| clients --lan | `nmap`, `avahi` (`avahi-browse`), UDP 1900 for SSDP | `clients --lan` |
| report | `python3` (reads `captures/`) | `report`, `autopwn` |
| beacon | `gcc`, `libpcap` headers — built by `install.sh` into `lib/beacon_inject` | `beacon` |
| WPS | `reaver`, `pixiewps` | `wps` |
| crack | `hcxdumptool`, `hcxtools`, `hashcat` (+ an OpenCL runtime: tested with `ocl-icd` + `opencl-mesa`/rusticl, ~47 kH/s on the Radeon 840M) | `crack` |
| twin | `hostapd`, `dnsmasq`, `python3`, `nftables` (or `iptables`) | `twin` |

## Docs

- `README.md` (this file) — English.
- `QOLLANMA.md` — plain-language Uzbek user guide.

## Install

```bash
git clone https://github.com/Nurmuhammad-Xusanov/wifi-mode-jj.git
cd wifi-mode-jj
./install.sh
# wifi-mode-jj --help
```

Arch Linux packages (adjust for your distro):

```bash
sudo pacman -S --needed iw iproute2 wireless_tools aircrack-ng tcpdump python-scapy \
  gcc libpcap mdk4 reaver pixiewps hcxdumptool hcxtools hashcat \
  hostapd dnsmasq nftables nmap avahi ocl-icd opencl-mesa
```

`install.sh` compiles `lib/beacon_inject` (if `gcc` + `pcap.h` are available), marks
`lib/radar.py` executable, and symlinks `~/.local/bin/wifi-mode-jj`. If
`~/.local/bin` is not on your `PATH`, the script prints the line to add.

Runtime output goes **inside the repo** (all git-ignored):

- `captures/` — pcapng files, `.22000` hash files, radar CSV, `captures/sessions/` logs
  (cracked passwords, WPS results, twin creds), `captures/hashcat.pot`
- `wordlists/` — `rockyou.txt` (auto-downloaded on first `crack` if missing)

## Usage — core (same as wifi-mode)

```
wifi-mode-jj                 interactive menu (1–18)
wifi-mode-jj status          adapter / mode / channel / driver
wifi-mode-jj scan [pattern]  list nearby APs (optional SSID filter)
wifi-mode-jj mon [iface]     switch to monitor mode
wifi-mode-jj managed [iface] back to managed + NetworkManager
wifi-mode-jj deauth          scan, pick targets, fire
wifi-mode-jj deauth -a BSSID -c CH [-n ROUNDS] [-m]
wifi-mode-jj watch [pcap]    capture deauth/auth frames
wifi-mode-jj diag            RX + injection self-test on the strongest AP's channel
wifi-mode-jj reset [iface]   force a clean managed state on a stuck card
wifi-mode-jj clean           delete /tmp leftovers + stray monitor vifs
```

Every subcommand self-elevates with `sudo` (except `status`) and restores the card on
exit, including Ctrl-C. One card = one role at a time.

## Usage — v2 tools

### 1. `radar` — passive probe-request radar

```bash
wifi-mode-jj radar                       # hop 1,6,11 every 0.5 s, endless
wifi-mode-jj radar -c 6 -t 60 --csv out.csv
wifi-mode-jj radar -c 36,40,44,48,52     # 5 GHz channels, custom channel list
wifi-mode-jj radar -c 1,6,11 --hop 0.4 --notify     # "who's home" notifications
```

Listens only (nothing is transmitted) for probe requests: MAC, RSSI, vendor (from
`/usr/share/nmap/nmap-mac-prefixes` / `/usr/share/hwdata/oui.txt` / built-in mini table),
and the SSIDs each phone is searching for — including remembered networks and hidden AP
names recovered from probe responses of hidden BSSIDs. Live table refreshed every
window; `--csv` appends one row per probe (default path `captures/radar-<ts>.csv`).

`--notify` sends a desktop notification (as the invoking user via `runuser` +
`notify-send`) and rings the terminal bell when a device appears. Identities are kept in
`captures/radar-known.json` (`--known FILE` to change): a MAC already in that file is a
**known device** — marked with `*` in the table, `known N` in the header, `KNOWN` in the
event log and a "Tanish qurilma" ("known device") notification; a new MAC gets
"Yangi qurilma" ("new device"). At exit
the JSON is updated (vendor, last SSIDs seen, first/last time, probe count). Note that
phones randomise their probe MACs, so a device may show up as a new identity each
session — known-file tracking works best for the stable-MAC devices (IoT, laptops,
older phones).

Notes: modern phones randomise their MAC per probe (shown as vendor `random`), RSSI is a
proximity hint, not distance. Channel hopping is done by `lib/radar.py` because rtw89
only takes a channel change with the interface down; each window re-opens the sniffer.

### 2. `beacon` — beacon flood and SSID marquee

```bash
wifi-mode-jj beacon                                  # built-in fun SSID list, ch 6
wifi-mode-jj beacon -t "Free WiFi" -t "Guest" -c 6   # your own SSIDs
wifi-mode-jj beacon -f ssids.txt -s 200 --time 30
wifi-mode-jj beacon -T "FREE WiFi >> 1234567890" -c 6 --step 400
wifi-mode-jj beacon -T "TEXT" --step 500 -n 3 --time 30
```

Uses `lib/beacon_inject` (libpcap `pcap_inject`, radiotap + 802.11 beacon built by
hand, open network, ESS + short-slot):

- **list / `-t`** — each SSID gets its own BSSID derived from a random local base
  `02:xx:xx:xx:xx:xx` (override with `--bssid`), sent round-robin at `-s` pps.
- **`-T "TEXT"` marquee** — **one fixed BSSID** whose SSID changes over time: the text
  is cut into 16-byte windows sliding 8 bytes, sent forward then bounced back, each
  frame held for `--step` ms. Nearby phones' Wi-Fi lists should show the text scrolling
  in place. `-n` limits passes, `--time` limits seconds.

Measured: 200 frames in 2.0 s at 100 pps, 0 failed; loopback capture on the same vif
showed the SSID rotating (`FREE WiFi >> `, `WiFi >> 12345678`, `1234567890`).
`mdk4` is no longer needed for beacon (still used by `deauth -m`).

### 3. `wps` — WPS discovery + PixieDust

```bash
wifi-mode-jj wps                 # list WPS-enabled APs, pick, try PixieDust (2 tries per AP)
wifi-mode-jj wps HomeWiFi        # filter by SSID
wifi-mode-jj wps -a -t 40        # all APs, 40 s each
wifi-mode-jj wps -a -r 4        # up to 4 attempts per AP (flaky monitor TX on rtw89)
wifi-mode-jj wps -a -k           # also run incremental PIN brute force if pixie fails
```

Scans with `iw scan` (WPS blocks: vendor/model show up), skips 6 GHz (no WPS there),
switches to monitor on the AP channel, runs `reaver -K 1 -N -vv`. Parses `WPS PIN:` /
`WPA PSK:`; if only the PIN is found it fetches the PSK with that PIN. Logs stay in
`captures/sessions/wps-<ssid>-<ts>.log`; results go to `captures/sessions/WPS-RESULT-*.txt`.

By default each AP is tried twice (`-r N` changes that): on this card the first
exchange is often flaky (M1 repeats → NACK) while an immediate retry completes — that is
how two ZYXEL APs were opened.

When PixieDust does not succeed, it diagnoses from the reaver log:

| reaver log | meaning |
|---|---|
| `Pixiewps fail` | exchange completed, pixiewps ran and failed → AP uses a non-weak key (patched); no retry |
| M1 **and** M3/M5 seen | exchange completed but no PIN → AP likely patched; no retry |
| M1 only | AP sent M1, never answered our M2/M3 — monitor-mode data TX / AP quirk; retried |
| repeated `Received deauth request` | AP rejects monitor-mode association; retried |
| nothing | weak signal, WPS off, or frames ignored; retried |

**Measured:** two ZYXEL EMG5523-T50B APs opened via PixieDust (one needed a retry, the
other worked first time). A TP-Link TL-WR840N reached `Pixiewps fail` once and then
deauthed on the next attempt (weak signal). A MERCUSYS MR30G repeated M1 → NACK in
the single-AP 30 s tests; a retry (via `-r`) is worth trying. Reaver also works
normally on adapters where monitor data TX is reliable.

### 4. `crack` — PMKID / handshake capture → hcxpcapngtool → hashcat

```bash
wifi-mode-jj crack                              # scan APs, capture on their channels 180 s, crack
wifi-mode-jj crack HomeWiFi -T 60               # only APs matching "HomeWiFi"
wifi-mode-jj crack -c 6a -T 45 -w mylist.txt    # explicit channels, wordlist
wifi-mode-jj crack -T 60 --no-crack             # capture + convert only
wifi-mode-jj crack -f old.pcapng                # convert an existing capture + crack
wifi-mode-jj crack -H hash.22000 -w wordlist    # crack an existing hash file
wifi-mode-jj crack -H hash.22000 --show         # show passwords already in the potfile
```

1. `iw scan` lists target APs and builds the channel list (`6a` = 2.4 GHz ch 6,
   `40b` = 5 GHz ch 40, `c` = 6 GHz).
2. Monitor vif on, then `hcxdumptool` runs **per channel** (fixed `-c`; rtw89 does not
   hop reliably) for `-T / N` seconds each (min 8 s per channel) into
   `captures/pmkid-<ts>-<n>-<chan>.pcapng`. No deauth is sent: PMKID needs no client;
   EAPOL pairs come from clients that are active/roaming.
3. `hcxpcapngtool -o captures/pmkid-<ts>.22000` extracts best PMKID/EAPOL hashes.
4. `hashcat -m 22000 <hash> <wordlist> --potfile-path captures/hashcat.pot` — default
   wordlist `wordlists/rockyou.txt` (auto-downloaded, 51 MB gz → 134 MB, 14.3 M
   entries). Progress every 10 s; potfile is kept, so an interrupted run resumes.
5. `hashcat --show` prints `SSID  password: <plain>` and saves
   `captures/sessions/cracked-<ts>.txt`.

Limits: WPA2-PSK only; WPA3-only (SAE) is not covered; PMKID support is router-dependent
(roaming/802.11r APs usually send it). On the RTL8922AE + Radeon 840M (rusticl):
47 kH/s → full rockyou ≈ 5 min + ~40 s GPU init. Example hash cracked in testing.

### 5. `twin` — evil twin + captive portal

```bash
wifi-mode-jj twin                    # scan, pick the AP to clone
wifi-mode-jj twin -s "Free WiFi" -c 6    # clone an SSID without scanning
wifi-mode-jj twin HomeWiFi -d        # clone + deauth the real AP in the background
wifi-mode-jj twin HomeWiFi -p 12345678 -T hotel
                                     # WPA2 twin with the real PSK + same BSSID
                                     # (clients auto-join) and a hotel portal page
wifi-mode-jj twin -s "Airport" -c 11 -T airport -b 02:aa:bb:cc:dd:ee
```

v2 additions:

- `-p|--wpa2 PSK` — opens the twin as **WPA2-PSK** (CCMP) with that password instead
  of an open network. When the target was picked from a scan its **BSSID is cloned**
  too, so devices that saved that network (and know the password) associate
  automatically. Combine with `-d` to kick them off the real AP first.
- `-b|--bssid MAC` — set the AP BSSID explicitly (own value; useful with `-s`).
- `-T|--template default|hotel|airport|cafe|isp` — portal look: brand badge, title,
  text and accent colour change (portal wording is in Uzbek), same form/`/submit`
  logging.
- Portal button/label/hint are now generated from the template (see
  `write_twin_portal`); credentials still land in `captures/sessions/twin-<ts>.log`.

- Brings up an **open AP** with the cloned SSID via `hostapd` on 2.4 GHz (`hw_mode=g`,
  ch 1–13; if the target is 5 GHz it falls back to 2.4 GHz ch 6/current) on the base
  interface, `10.13.37.1/24`.
- `dnsmasq`: DHCP 10.13.37.10–200, DNS + gateway = 10.13.37.1, `address=/#/10.13.37.1`
  so every name resolves to us; logs to `captures/sessions/twin-<ts>.log` via the
  watcher below.
- Portal: `python3 -m http.server 80` serving a dark, phone-sized "network updated,
  re-enter your Wi-Fi password" page in Uzbek. The form submits with `fetch()` to
  `/submit?ssid=...&pass=...`; the access log is tailed live — each submission is shown
  as `CREDS ssid=...&pass=...` and appended to the creds file. Works with or without JS
  (GET form fallback).
- NAT redirect (so HTTPS/HTTP to any IP still opens the portal): nftables table
  `ip wifi_jj_twin` (prerouting + output redirect tcp 80/443 → :80), with an iptables
  fallback. Removed automatically on exit.
- `-d` (optional): starts a background deauth loop on a second monitor vif
  (`<iface>mon`) against the cloned AP's BSSID/channel every second while the AP runs —
  the phy handles AP + monitor vif simultaneously, verified live. Without `-d` the AP
  simply waits for people to join the open twin.
- Ctrl-C tears everything down (hostapd, dnsmasq, http server, tails, nft table, vif)
  and NetworkManager reconnects.

Measured: AP `AP-ENABLED` on wlo1 ch 6 + portal served + submit captured
(`ssid=JJ-TWIN-TEST&pass=test12345`); WPA2 twin on BSSID `02:aa:bb:cc:dd:ee` with the
hotel template served the "Grand Hotel" page; `iw` back to managed/AP-hotspot
afterwards, zero leftover processes/nft table.

### 6. `clients` — who is connected to which AP

```bash
wifi-mode-jj clients                       # watch every visible AP's channel, 15 s
wifi-mode-jj clients HomeWiFi -t 20        # only APs matching "HomeWiFi"
wifi-mode-jj clients -c 5,9 -t 12          # explicit channels
wifi-mode-jj clients --lan                 # name the devices on this network (own LAN)
wifi-mode-jj clients --lan -i enp195s0f0u1 # scan a specific (e.g. wired) interface
```

**Monitor mode (passive)**: tunes to the AP channels, captures `type mgt or type data`
for `-t` seconds (split across channels, min 5 s each), then `lib/clients_parse.py` maps
every 802.11 data / assoc / auth frame to an **(AP BSSID → client MAC)** pair and prints
a per-AP table: client MAC, vendor (OUI), RSSI, packet count, bytes, last seen. Nearby
probe-only devices are listed separately with the SSIDs they search for. Summary CSV:
`captures/clients-<ts>.csv`; pcap kept as `captures/clients-*-ch*.pcap`.

**`--lan` (names)**: Wi-Fi frames only carry MAC addresses, so the exact model name
(e.g. "Galaxy A54", "iPhone 15") must come from the device itself. `clients --lan`
combines `nmap -sn`, the ARP table, `avahi-browse -artp` (mDNS/Bonjour: `iPhone.local`,
`_airplay._tcp`, `_googlecast._tcp` with `fn=`/`model=`/`md=`) and SSDP/UPnP M-SEARCH
(friendlyName/modelName of TVs, consoles, routers, printers) into one table:
IP, MAC, vendor, name(s), services. Works on your own LAN or on the hotspot this
machine is serving (`wlo1` in AP mode, 10.42.0.0/24). CSV: `captures/lan-<ts>.csv`.
It exits with an explanation if the interface has no IPv4 address.

Measured: `clients HomeWiFi` on ch 5 mapped 3 clients of the AP (smart-home IoT
devices) with RSSI/packets/bytes; `clients --lan` found a phone by its mDNS name
(`Android_…`, `_adb-tls-connect`) on the wired interface.

### 7. `autopwn` — scan → WPS → crack → report in one go

```bash
wifi-mode-jj autopwn                        # every AP: WPS (2×25 s) then crack (90 s)
wifi-mode-jj autopwn HomeWiFi -t 15 -r 1 -T 20
wifi-mode-jj autopwn -T 120 -w wordlists/custom.txt
wifi-mode-jj autopwn --no-wps               # skip PixieDust, only capture+crack
wifi-mode-jj autopwn --no-crack             # only WPS
```

Flow (non-interactive):

1. `iw scan` → target table (SSID, BSSID, channel, band, vendor); state is kept per AP.
2. **WPS**: for every WPS-enabled target, up to `-r` attempts (default 2) of `-t` s
   (default 25) of `reaver -K 1` with the same diagnostics as `wps`; successes write
   `WPS-RESULT-*.txt` and fill PIN/PSK.
3. **crack** (for APs still without PSK, unless `--no-crack`): `hcxdumptool` runs per
   channel of the unsolved APs (`-T` total, default 90 s, min 8 s per channel) →
   `hcxpcapngtool` → `hashcat -m 22000` with `-w` wordlist (default rockyou, auto
   download). Results are matched back to APs by MAC and saved as `cracked-*.txt`.
4. **report**: writes `captures/report-<ts>.md` with one row per AP:
   `SSID | BSSID | Ch | Band | Vendor | Usul | PIN | Parol | Holat` (method, PIN,
   password, status), and prints the summary (`-` for nothing found, statuses like
   `WPS: M1 only (flaky TX) / crack topilmadi` = "not cracked"). Measured against
   HomeWiFi with `-t 10 -r 1 -T 16`:
   WPS diagnosed "M1 only", 1 hash captured, hashcat ran, report written, card restored.

### 8. `report` — everything in one Markdown file

```bash
wifi-mode-jj report
```

`lib/report.py` scans `captures/sessions/WPS-RESULT-*.txt` and `cracked-*.txt`
(deduplicating/merging WPS + crack rows per SSID/BSSID), the newest `radar-*.csv`
(device/MAC/vendor/RSSI/searched SSIDs), newest `lan-*.csv` (LAN names) and newest
`clients-*.csv` (AP→client map), writes `captures/sessions/report-<ts>.md`, and prints
the password table. No root needed for the files themselves (the CLI still self-elevates
like every other subcommand).

## How it works (short)

`wifi-mode-jj` is the control plane; injectors are `aireplay-ng` (deauth), `lib/beacon_inject`
(beacons/SSIDs) and the external tools above. Mode/restore still use the monitor-vif
trick with the base down, and a `trap` on EXIT/INT/TERM tears down helpers and restores
the base to managed + NetworkManager.

## Measured on this hardware

| check | result |
|---|---|
| Monitor vif RX on ch 4 | 61 beacons in 4 s; strongest AP's channel now chosen by `diag` |
| Injection `aireplay-ng --test` | working (APs answered injected probes) |
| `beacon -T "..."` | 200 frames / 2.0 s @ 100 pps, loopback shows rotating SSID |
| `radar` hopping 1,6,11 | captured a real probe request (`Amir`), hidden-AP map built |
| `crack` on 5 GHz ch 40 / 2.4 GHz ch 5 | captures EAPOL pairs → `.22000` hash (16–24 s) |
| `hashcat -m 22000` | 46–48 kH/s (Radeon 840M, rusticl); example hash cracked |
| `twin` | AP + dnsmasq + portal + nft redirect; creds logged; `-d` background deauth ran |
| `twin -p` | WPA2 AP on spoofed BSSID 02:aa:bb:cc:dd:ee, hotel template page served, cleanup restored AP hotspot |
| `clients` | 3 clients mapped to the target AP on ch 5 with vendor/RSSI/packets/bytes |
| `clients --lan` | found a phone's mDNS name (`Android_…`) on the wired interface |
| `radar --notify` | 2 devices tracked (an IoT device probing its home SSID, a random-MAC wildcard probe); `radar-known.json` saved |
| `autopwn` | WPS M1-only → 1 hash captured → hashcat → report `captures/report-*.md` |
| `wps` (`reaver -K 1`) | scan OK; reaver stops at M1 on rtw89 (documented above) |

## Troubleshooting

| symptom | cause | fix |
|---|---|---|
| `iw scan failed` / empty list | card was in AP mode or NM has it unmanaged | `wifi-mode-jj reset`, then retry |
| `radar` shows 0 probes | quiet channel / phones idle | hop `1,6,11` or stay on a busy channel longer |
| `beacon` does nothing | wrong channel / card not injected | run `diag`; check `lib/beacon_inject` built |
| `crack` finds no hash | capture windows too short, no PMKID/roaming client | increase `-T` (≥ 8 s per channel), target one AP, keep a device active |
| `hashcat` says no OpenCL | missing OpenCL runtime | install `ocl-icd` + `opencl-mesa` (or `pocl` for CPU) |
| `wps` "M1 but never answered M2" | rtw89 monitor data TX | try `-k`, or use an adapter/AP where reaver works |
| `twin` hostapd fails | 2.4 GHz ch busy/unsupported or 5 GHz channel passed | use `-c 1..13`; `hostapd.log` tail is printed |
| port 80 busy | another web server is running | stop it (the warning is shown; twin keeps running) |
| Card stuck / leftover vif | hard kill | `wifi-mode-jj reset && wifi-mode-jj clean` |

## Uninstall

```bash
wifi-mode-jj clean
rm ~/.local/bin/wifi-mode-jj
# optional: rm -rf ~/Projects/wifi-mode-v2
```

## Authorized use

Everything here sends 802.11 frames or queries real APs. Use it only on networks you own
or have written permission to test. A deauth/twin disconnects clients; beacons fill
nearby Wi-Fi lists; PMKID/WPS attempts talk to the AP.

## License

MIT. See [LICENSE](./LICENSE).
