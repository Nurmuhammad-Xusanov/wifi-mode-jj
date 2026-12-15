#!/usr/bin/env python3
"""wifi-mode-jj radar — passive probe-request radar with a live table.

Listens in monitor mode for probe requests (and probe responses, to name hidden
APs). Nothing is transmitted. Channel hopping is done here because rtw89 only
accepts a channel change while the interface is down; each window re-opens the
sniffer, so a down/up cycle between windows loses nothing.
"""
import argparse
import json
import os
import pwd
import shutil
import subprocess
import sys
import time
from datetime import datetime

try:
    from scapy.all import Dot11, Dot11Elt, RadioTap, sniff
except Exception as exc:  # pragma: no cover
    sys.stderr.write("radar: python3-scapy is required (%s)\n" % exc)
    sys.exit(1)

C_0 = "\033[0m"
C_D = "\033[2m"
C_B = "\033[36m"
C_G = "\033[32m"
C_Y = "\033[33m"
C_R = "\033[31m"
if not sys.stdout.isatty():
    C_0 = C_D = C_B = C_G = C_Y = C_R = ""

# last resort when no OUI database is installed (only the most common vendors)
MINI_OUI = {
    "F01898": "Apple", "3C22FB": "Apple", "A4C361": "Apple", "F0DBE2": "Apple",
    "8C8590": "Apple", "BC92B0": "Apple",
    "3C5AB4": "Samsung", "34C3AC": "Samsung", "5CF6DC": "Samsung", "F409D8": "Samsung",
    "64A2F9": "Xiaomi", "50EC50": "Xiaomi", "8CBEBE": "Xiaomi", "286C07": "Xiaomi",
    "F8E61A": "Xiaomi", "9C99A0": "Xiaomi",
    "001A11": "Google", "3C286D": "Google", "F4F5D8": "Google",
    "001122": "Intel", "3C9C0F": "Intel", "A0A8CD": "Intel",
    "001B63": "OnePlus", "C0EEFB": "OnePlus", "94652D": "OnePlus",
    "B0C4E7": "Huawei", "E0247F": "Huawei", "00259E": "Huawei",
    "E4A471": "Intel", "2C337A": "Huawei", "7C1E4A": "Realtek",
    "D8BBC1": "Micro-Star", "001C42": "Parallels", "525400": "QEMU",
}


def load_oui():
    """prefix(6 hex) -> vendor, from nmap or hwdata, whichever exists."""
    db = dict(MINI_OUI)
    nmap = "/usr/share/nmap/nmap-mac-prefixes"
    hw = "/usr/share/hwdata/oui.txt"
    try:
        if os.path.isfile(nmap):
            with open(nmap, "r", errors="replace") as fh:
                for line in fh:
                    if not line or line[0] == "#":
                        continue
                    parts = line.split(None, 1)
                    if len(parts) == 2 and len(parts[0]) == 6:
                        db.setdefault(parts[0].upper(), parts[1].strip())
        elif os.path.isfile(hw):
            with open(hw, "r", errors="replace") as fh:
                for line in fh:
                    if "(hex)" in line:
                        left, _, right = line.partition("(hex)")
                        key = left.strip().replace("-", "").upper()
                        v = right.strip()
                        if len(key) == 6 and v:
                            db.setdefault(key, v)
    except Exception:
        pass
    return db


def vendor_of(mac, oui):
    key = mac.replace(":", "").upper()[:6]
    v = oui.get(key)
    if v:
        return v
    try:
        first = int(key[:2], 16)
    except ValueError:
        return "?"
    if first & 1:
        return "multicast"
    if first & 2:
        return "random"       # locally administered (phones randomise per probe)
    return "?"


def get_chan(iface):
    try:
        out = subprocess.run(["iw", "dev", iface, "info"], capture_output=True,
                             text=True, timeout=5).stdout
    except Exception:
        return None
    for line in out.splitlines():
        if "channel" in line:
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                return int(parts[1])
    return None


def set_chan(iface, ch):
    if get_chan(iface) == ch:
        return True
    subprocess.run(["iw", "dev", iface, "set", "channel", str(ch)],
                   capture_output=True, timeout=5)
    if get_chan(iface) != ch:
        subprocess.run(["ip", "link", "set", iface, "down"], capture_output=True, timeout=5)
        subprocess.run(["iw", "dev", iface, "set", "channel", str(ch)],
                       capture_output=True, timeout=5)
        subprocess.run(["ip", "link", "set", iface, "up"], capture_output=True, timeout=5)
    return get_chan(iface) == ch


def ssid_of(pkt):
    el = pkt.getlayer(Dot11Elt)
    while el is not None:
        if isinstance(el, Dot11Elt):
            if el.ID == 0:
                try:
                    return bytes(el.info).decode("utf-8", "replace")
                except Exception:
                    return ""
            nxt = el.payload
            el = nxt.getlayer(Dot11Elt) if hasattr(nxt, "getlayer") else None
        else:
            break
    return None


def rssi_of(pkt):
    if pkt.haslayer(RadioTap):
        try:
            v = pkt[RadioTap].dBm_AntSignal
            if v is not None:
                return int(v)
        except Exception:
            pass
    return None


def send_notify(title, body):
    """Desktop notification to the invoking user (script runs as root via sudo)."""
    user = os.environ.get("SUDO_USER") or ""
    if not user:
        try:
            user = pwd.getpwuid(os.getuid()).pw_name
        except Exception:
            user = "root"
    try:
        uid = pwd.getpwnam(user).pw_uid
    except Exception:
        uid = os.getuid()
    if os.geteuid() == 0 and user != "root" and shutil.which("runuser"):
        cmd = ["runuser", "-u", user, "--", "env",
               "XDG_RUNTIME_DIR=/run/user/%d" % uid,
               "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/%d/bus" % uid,
               "notify-send", "-a", "wifi-mode-jj", "-i", "network-wireless", title, body]
    else:
        cmd = ["notify-send", "-a", "wifi-mode-jj", "-i", "network-wireless", title, body]
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def load_known(path):
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, "r") as fh:
            data = json.load(fh)
        devs = data.get("devices", data) if isinstance(data, dict) else {}
        return devs if isinstance(devs, dict) else {}
    except Exception:
        return {}


def save_known(path, known):
    if not path:
        return
    try:
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump({"updated": datetime.now().isoformat(timespec="seconds"),
                       "devices": known}, fh, indent=1, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception as exc:
        sys.stderr.write("radar: cannot save known list: %s\n" % exc)


def load_hidden(path):
    hidden = set()
    if not path or not os.path.isfile(path):
        return hidden
    try:
        with open(path) as fh:
            for line in fh:
                mac = line.strip().lower()
                if mac:
                    hidden.add(mac)
    except Exception:
        pass
    return hidden


def fmt_age(sec):
    sec = int(sec)
    if sec < 60:
        return "%ds" % sec
    return "%dm%02ds" % (sec // 60, sec % 60)


def main():
    ap = argparse.ArgumentParser(prog="wifi-mode-jj radar")
    ap.add_argument("--iface", required=True)
    ap.add_argument("--channels", default="1,6,11")
    ap.add_argument("--hop", type=float, default=0.5)
    ap.add_argument("--time", type=float, default=0)
    ap.add_argument("--csv", default="")
    ap.add_argument("--hidden", default="")
    ap.add_argument("--notify", action="store_true")
    ap.add_argument("--known", default="")
    args = ap.parse_args()

    chans = []
    for c in args.channels.replace(" ", ",").split(","):
        if c.strip().isdigit():
            chans.append(int(c))
    if not chans:
        chans = [1, 6, 11]
    hop = max(0.15, args.hop)
    oui = load_oui()
    hidden = load_hidden(args.hidden)
    known = load_known(args.known)
    known_before = set(known.keys())
    notified = set()
    known_seen = 0
    hidden_names = {}
    devices = {}
    events = []
    order = []
    probe_count = 0
    cur_ch = None
    t0 = time.time()
    csv_fh = None
    if args.csv:
        try:
            csv_fh = open(args.csv, "a", buffering=1)
            if csv_fh.tell() == 0:
                csv_fh.write("time,epoch,mac,vendor,rssi,channel,subtype,ssid\n")
        except Exception as exc:
            sys.stderr.write("radar: cannot open csv %s: %s\n" % (args.csv, exc))
            csv_fh = None

    def log_csv(mac, rssi, ch, sub, ssid):
        if not csv_fh:
            return
        now = datetime.now()
        clean = (ssid or "").replace(",", " ").replace('"', "'")
        csv_fh.write('%s,%.3f,%s,"%s",%s,%s,%s,"%s"\n' % (
            now.strftime("%Y-%m-%d %H:%M:%S"), time.time(), mac,
            vendor_of(mac, oui), "" if rssi is None else rssi,
            "" if ch is None else ch, sub, clean))

    def add_event(text):
        events.append("%s %s" % (datetime.now().strftime("%H:%M:%S"), text))
        del events[:-6]

    def handle(pkt):
        nonlocal probe_count
        if not pkt.haslayer(Dot11):
            return
        d = pkt[Dot11]
        if d.type != 0:
            return
        sub = int(d.subtype)
        mac = (d.addr2 or "").lower()
        if not mac or mac == "ff:ff:ff:ff:ff:ff":
            return
        rssi = rssi_of(pkt)
        ssid = ssid_of(pkt)

        if sub == 5 and mac in hidden and ssid:          # probe response names a hidden AP
            if hidden_names.get(mac) != ssid:
                hidden_names[mac] = ssid
                add_event("%sHIDDEN%s %s is %r" % (C_R, C_0, mac, ssid))
        if sub != 4:                                      # only probe requests count as devices
            return
        if ssid is None:
            ssid = ""
        ssid = ssid.replace("\x00", "").strip()[:64]
        probe_count += 1
        now = time.time()
        ent = devices.get(mac)
        if ent is None:
            was_known = mac in known_before
            ent = {"first": now, "last": now, "count": 0, "max": -999, "ssids": [],
                   "ch": cur_ch, "vendor": vendor_of(mac, oui), "known": was_known}
            devices[mac] = ent
            order.append(mac)
            if was_known:
                known_seen += 1
                label = known.get(mac, {}).get("label") or ent["vendor"]
                add_event("%sKNOWN%s %s %s %s" % (C_B, C_0, mac, label,
                                                  "probe %r" % ssid if ssid else "wildcard probe"))
                if args.notify and mac not in notified:
                    notified.add(mac)
                    send_notify("Tanish qurilma: %s" % label,
                                "probe: %s · RSSI %s · %s" % (ssid or "(wildcard)", rssi, mac))
            else:
                add_event("%sNEW%s  %s %s %s" % (C_G, C_0, mac, ent["vendor"],
                                                 "probe %r" % ssid if ssid else "wildcard probe"))
                if args.notify and mac not in notified:
                    notified.add(mac)
                    send_notify("Yangi qurilma: %s" % ent["vendor"],
                                "probe: %s · RSSI %s · %s" % (ssid or "(wildcard)", rssi, mac))
            if args.notify:
                sys.stdout.write("\a")
        ent["count"] += 1
        ent["last"] = now
        ent["ch"] = cur_ch
        if rssi is not None and rssi > ent["max"]:
            ent["max"] = rssi
        if ssid and ssid not in ent["ssids"]:
            ent["ssids"].append(ssid)
            del ent["ssids"][:-6]
        log_csv(mac, rssi, cur_ch, "probe-req", ssid)

    def redraw():
        now = time.time()
        cols = 100
        out = ["\033[H\033[2J"]
        el = int(now - t0)
        mode = ("ch %s" % cur_ch) if len(chans) == 1 else ("hopping %s (now ch %s)" % (
            ",".join(map(str, chans)), cur_ch))
        out.append("%s%s wifi-mode-jj radar%s  %s  %sdevices %d  known %d  probes %d  %s  %s%s\n" % (
            C_B, "=", C_0, mode, C_D, len(devices), known_seen, probe_count,
            fmt_age(el), "Ctrl-C to stop", C_0))
        if hidden_names:
            out.append("%s   hidden APs named: %s%s\n" % (
                C_D, ", ".join("%s=%s" % (m, n) for m, n in hidden_names.items()), C_0))
        out.append("%s  %5s %-3s %-25s %-20s %5s  %s%s\n" % (
            C_D, "RSSI", "CH", "VENDOR", "MAC", "AGE", "PROBED SSIDS", C_0))
        rows = sorted(devices.items(), key=lambda kv: (kv[1]["max"], kv[1]["last"]),
                      reverse=True)
        if not rows:
            out.append("%s  no probe requests yet — phones probe on every channel; try"
                       " hopping 1,6,11 or leave it running%s\n" % (C_D, C_0))
        for mac, e in rows[:24]:
            r = e["max"]
            if r == -999:
                rs, rc = "  ?  ", C_D
            else:
                rs, rc = "%4d" % r, (C_G if r >= -60 else (C_Y if r >= -75 else C_D))
            ss = ", ".join(e["ssids"][-3:]) or "(wildcard)"
            vend = e["vendor"]
            if len(vend) > 25:
                vend = vend[:24] + "…"
            mark = "*" if e.get("known") else " "
            out.append("%s%s%s%s %-3s %-25s %-20s %5s  %s\n" % (
                mark, rc, rs, C_0, e["ch"] if e["ch"] is not None else "-", vend,
                (mac + ("" if not e.get("known") else " *")), fmt_age(now - e["first"]), ss[:40]))
        if len(rows) > 24:
            out.append("%s  … and %d more%s\n" % (C_D, len(rows) - 24, C_0))
        out.append("\n%srecent%s  (* = tanish qurilma, known list: %s)\n" % (
            C_D, C_0, args.known or "off"))
        for ev in events[-5:]:
            out.append("  %s\n" % ev)
        sys.stdout.write("".join(out))
        sys.stdout.flush()

    end_at = t0 + args.time if args.time > 0 else None
    idx = 0
    try:
        while True:
            now = time.time()
            if end_at is not None and now >= end_at:
                break
            ch = chans[idx % len(chans)]
            cur_ch = ch
            set_chan(args.iface, ch)
            if len(chans) > 1:
                idx = (idx + 1) % len(chans)
            window = min(hop, 1.0)
            if end_at is not None:
                window = min(window, max(0.05, end_at - time.time()))
            sniff(iface=args.iface, prn=handle, store=False, timeout=window)
            redraw()
    except KeyboardInterrupt:
        sys.stdout.write("\n")
    finally:
        if csv_fh:
            csv_fh.close()
        el = int(time.time() - t0)
        if args.known:
            stamp = datetime.now().isoformat(timespec="seconds")
            for mac, e in devices.items():
                k = known.get(mac, {})
                old_ssids = k.get("ssids", []) if isinstance(k.get("ssids"), list) else []
                merged = old_ssids + [s for s in e["ssids"] if s not in old_ssids]
                known[mac] = {
                    "vendor": e["vendor"],
                    "label": k.get("label") or e["vendor"],
                    "ssids": merged[-10:],
                    "first": k.get("first") or stamp,
                    "last": stamp,
                    "seen": int(k.get("seen", 0)) + e["count"],
                }
            save_known(args.known, known)
        sys.stdout.write("%sradar: %d probe(s) from %d device(s) (%d known before), %s, %s%s%s\n" % (
            C_D, probe_count, len(devices), known_seen, fmt_age(el),
            "saved " + args.csv if args.csv else "no csv",
            (", known list updated: " + args.known) if args.known else "", C_0))


if __name__ == "__main__":
    main()
