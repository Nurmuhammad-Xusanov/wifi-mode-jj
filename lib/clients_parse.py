#!/usr/bin/env python3
"""clients_parse.py — which station is talking to which AP, from monitor captures.

Reads 802.11 pcap files (radiotap), maps every data/assoc frame to a
(AP BSSID -> client MAC) pair, looks up the vendor and prints the result.
SSIDs come from beacons/probe-responses in the same capture.
"""
import argparse
import csv
import os
import sys
from collections import defaultdict
from datetime import datetime

from scapy.all import Dot11, Dot11Elt, RadioTap, rdpcap

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from radar import load_oui, vendor_of  # noqa: E402

C_0 = "\033[0m"
C_D = "\033[2m"
C_B = "\033[36m"
C_G = "\033[32m"
C_Y = "\033[33m"
if not sys.stdout.isatty():
    C_0 = C_D = C_B = C_G = C_Y = ""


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
    return ""


def rssi_of(pkt):
    if pkt.haslayer(RadioTap):
        try:
            v = pkt[RadioTap].dBm_AntSignal
            if v is not None:
                return int(v)
        except Exception:
            pass
    return None


def is_unicast(mac):
    try:
        return mac and mac != "ff:ff:ff:ff:ff:ff" and not (int(mac.split(":")[0], 16) & 1)
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser(prog="clients_parse.py")
    ap.add_argument("--csv", default="")
    ap.add_argument("--no-probes", action="store_true")
    ap.add_argument("pcaps", nargs="+")
    args = ap.parse_args()

    oui = load_oui()
    bssid_ssid = {}
    clients = defaultdict(lambda: {"pkts": 0, "bytes": 0, "rssi": None, "first": None,
                                   "last": None})
    probes = {}

    for path in args.pcaps:
        try:
            pkts = rdpcap(path)
        except Exception as exc:
            sys.stderr.write("clients: cannot read %s: %s\n" % (path, exc))
            continue
        for p in pkts:
            if not p.haslayer(Dot11):
                continue
            d = p[Dot11]
            try:
                ftype, stype = int(d.type), int(d.subtype)
            except Exception:
                continue
            rssi = rssi_of(p)
            ts = float(p.time) if p.time is not None else 0.0
            a1, a2, a3 = (d.addr1 or "").lower(), (d.addr2 or "").lower(), (d.addr3 or "").lower()

            if ftype == 0:  # management
                if stype in (5, 8):  # probe response / beacon
                    b = a3
                    s = ssid_of(p).replace("\x00", "").strip()
                    if b and s and b not in bssid_ssid:
                        bssid_ssid[b] = s
                    elif b and b not in bssid_ssid:
                        bssid_ssid.setdefault(b, "<hidden>")
                elif stype == 4:  # probe request
                    c = a2
                    if not is_unicast(c):
                        continue
                    s = ssid_of(p).replace("\x00", "").strip()
                    e = probes.setdefault(c, {"ssids": [], "rssi": None})
                    if s and s not in e["ssids"]:
                        e["ssids"].append(s)
                    if rssi is not None and (e["rssi"] is None or rssi > e["rssi"]):
                        e["rssi"] = rssi
                elif stype in (0, 2, 11):  # assoc-req / reassoc-req / auth
                    c, b = a2, (a3 if stype == 2 else a1)
                    if not (is_unicast(c) and b and c != b):
                        continue
                    key = (b, c)
                    e = clients[key]
                    e["pkts"] += 1
                    e["bytes"] += len(p)
                    if rssi is not None and (e["rssi"] is None or rssi > e["rssi"]):
                        e["rssi"] = rssi
                    if e["first"] is None or ts < e["first"]:
                        e["first"] = ts
                    if e["last"] is None or ts > e["last"]:
                        e["last"] = ts
            elif ftype == 2:  # data
                fc = d.FCfield
                try:
                    # scapy >= 2.6 names these to_DS/from_DS; older builds toDS/fromDS
                    tods = int(bool(getattr(fc, "to_DS", getattr(fc, "toDS", 0))))
                    fromds = int(bool(getattr(fc, "from_DS", getattr(fc, "fromDS", 0))))
                except Exception:
                    continue
                if tods and not fromds:
                    c, b = a2, a1
                elif fromds and not tods:
                    c, b = a1, a2
                else:
                    continue
                if not (is_unicast(c) and is_unicast(b) and c != b):
                    continue
                key = (b, c)
                e = clients[key]
                e["pkts"] += 1
                e["bytes"] += len(p)
                if rssi is not None and (e["rssi"] is None or rssi > e["rssi"]):
                    e["rssi"] = rssi
                if e["first"] is None or ts < e["first"]:
                    e["first"] = ts
                if e["last"] is None or ts > e["last"]:
                    e["last"] = ts

    # group by AP
    by_ap = defaultdict(list)
    for (b, c), e in clients.items():
        by_ap[b].append((c, e))
    for b in list(by_ap):
        by_ap[b].sort(key=lambda kv: (kv[1]["pkts"], kv[1]["bytes"]), reverse=True)

    csv_fh = None
    if args.csv:
        try:
            csv_fh = open(args.csv, "w", newline="")
            w = csv.writer(csv_fh)
            w.writerow(["ap_bssid", "ssid", "client_mac", "vendor", "rssi", "packets", "bytes"])
        except Exception as exc:
            sys.stderr.write("clients: cannot write csv: %s\n" % exc)
            csv_fh = None

    total_clients = 0
    for b in sorted(by_ap, key=lambda k: sum(e["pkts"] for _, e in by_ap[k]), reverse=True):
        ssid = bssid_ssid.get(b, "<unknown>")
        rows = by_ap[b]
        total_clients += len(rows)
        print("\n%s%s%s  %s  %s(%d client%s)%s" % (
            C_B, ssid, C_0, b, C_D, len(rows), "" if len(rows) == 1 else "s", C_0))
        print("  %-19s %-26s %5s %8s %8s %6s" % ("CLIENT MAC", "VENDOR", "RSSI", "PKTS", "BYTES", "LAST"))
        t_end = max((e["last"] or 0) for _, e in rows) or 0
        for c, e in rows:
            v = vendor_of(c, oui)
            if len(v) > 26:
                v = v[:25] + "…"
            r = "%4d" % e["rssi"] if e["rssi"] is not None else "   ?"
            kb = e["bytes"] / 1024.0
            ago = t_end - (e["last"] or t_end)
            print("  %-19s %-26s %5s %8d %7.1fK %5.0fs" % (c, v, r, e["pkts"], kb, ago))
            if csv_fh:
                w.writerow([b, ssid, c, vendor_of(c, oui),
                            "" if e["rssi"] is None else e["rssi"], e["pkts"], e["bytes"]])

    if not by_ap:
        print("%s  no associated clients seen — the channel may be quiet or the capture too short%s" % (C_D, C_0))

    if not args.no_probes:
        known = {c for (_, c) in clients}
        extra = [(m, e) for m, e in probes.items() if m not in known]
        extra.sort(key=lambda kv: (kv[1]["rssi"] if kv[1]["rssi"] is not None else -999),
                   reverse=True)
        if extra:
            print("\n%sprobe-only devices (not seen exchanging data with any AP)%s" % (C_D, C_0))
            for m, e in extra[:20]:
                v = vendor_of(m, oui)
                r = "%4d" % e["rssi"] if e["rssi"] is not None else "   ?"
                ss = ", ".join(e["ssids"][:3]) or "(wildcard)"
                print("  %-19s %-24s %5s  %s" % (m, v[:24], r, ss[:50]))
                if csv_fh:
                    w.writerow(["", "", m, vendor_of(m, oui),
                                "" if e["rssi"] is None else e["rssi"], 0, 0])

    if csv_fh:
        csv_fh.close()
    print("\n%s%d AP(s), %d associated client(s) observed%s  %s" % (
        C_D, len(by_ap), total_clients, C_0,
        "(csv: %s)" % args.csv if args.csv else ""))


if __name__ == "__main__":
    main()
