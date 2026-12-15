#!/usr/bin/env python3
"""report.py — build a consolidated Markdown report from captures/sessions.

Sources: WPS-RESULT-*.txt, cracked-*.txt, the newest radar CSV and the newest
clients / LAN CSV. Prints the password table and writes the report file.
"""
import argparse
import csv
import glob
import os
import re
import sys
from datetime import datetime

C_0 = "\033[0m"
C_D = "\033[2m"
C_B = "\033[36m"
C_G = "\033[32m"
if not sys.stdout.isatty():
    C_0 = C_D = C_B = C_G = ""


def hex2str(h):
    try:
        return bytes.fromhex(h).decode("utf-8", "replace")
    except Exception:
        return "?"


def fmt_bssid(raw):
    h = re.sub(r"[^0-9a-fA-F]", "", raw or "")
    if len(h) == 12:
        h = h.lower()
        return ":".join(h[i:i + 2] for i in range(0, 12, 2))
    return (raw or "").lower()


def collect_passwords(sessions):
    rows = []
    for f in sorted(glob.glob(os.path.join(sessions, "WPS-RESULT-*.txt"))):
        try:
            txt = open(f, errors="replace").read()
        except Exception:
            continue
        first = txt.splitlines()[0] if txt else ""
        m = re.search(r"ssid=(.*?)\s\s+bssid=([0-9a-fA-F:]+)\s+ch=(\S+)\s+vendor=(.*)$", first)
        ssid, bssid, ch, vendor = "", "", "", ""
        if m:
            ssid, bssid, ch, vendor = m.group(1), m.group(2), m.group(3), m.group(4)
        pin = re.search(r"^PIN:\s*(.*)$", txt, re.M)
        psk = re.search(r"^PSK:\s*(.*)$", txt, re.M)
        rows.append({"ssid": ssid, "bssid": bssid, "ch": ch, "vendor": vendor,
                     "method": "wps", "pin": (pin.group(1).strip() if pin else ""),
                     "psk": (psk.group(1).strip() if psk else ""),
                     "source": os.path.basename(f)})
    for f in sorted(glob.glob(os.path.join(sessions, "cracked-*.txt"))):
        try:
            lines = open(f, errors="replace").read().splitlines()
        except Exception:
            continue
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#") or ":" not in line or "*" not in line:
                continue
            hashpart, _, plain = line.rpartition(":")
            parts = hashpart.split("*")
            if len(parts) < 6:
                continue
            rows.append({"ssid": hex2str(parts[5]), "bssid": fmt_bssid(parts[3]), "ch": "",
                         "vendor": "", "method": "crack", "pin": "", "psk": plain,
                         "source": os.path.basename(f)})

    merged = {}
    for r in rows:
        key = (r["ssid"].lower(), r["bssid"].lower())
        cur = merged.get(key)
        if cur is None:
            merged[key] = dict(r)
            continue
        if not cur["pin"] and r["pin"]:
            cur["pin"] = r["pin"]
        if not cur["psk"] and r["psk"]:
            cur["psk"] = r["psk"]
        if r["method"] not in cur["method"].split("+"):
            cur["method"] += "+" + r["method"]
        if r["source"] not in cur["source"]:
            cur["source"] += ", " + r["source"]
    out = list(merged.values())
    out.sort(key=lambda r: (r["ssid"].lower(), r["psk"]))
    return out


def latest(pattern):
    files = sorted(glob.glob(pattern), key=os.path.getmtime, reverse=True)
    return files[0] if files else ""


def radar_summary(captures):
    f = latest(os.path.join(captures, "radar-*.csv"))
    if not f:
        return None, []
    devices = {}
    try:
        with open(f, newline="") as fh:
            for row in csv.DictReader(fh):
                mac = row.get("mac", "")
                if not mac:
                    continue
                d = devices.setdefault(mac, {"vendor": row.get("vendor", "?"),
                                             "rssi": None, "ssids": []})
                try:
                    r = int(float(row.get("rssi", "")))
                    if d["rssi"] is None or r > d["rssi"]:
                        d["rssi"] = r
                except Exception:
                    pass
                s = row.get("ssid", "")
                if s and s not in d["ssids"]:
                    d["ssids"].append(s)
    except Exception:
        return f, []
    items = sorted(devices.items(), key=lambda kv: kv[1]["rssi"] or -999, reverse=True)
    return f, items


def lan_summary(captures):
    f = latest(os.path.join(captures, "lan-*.csv"))
    rows = []
    if f:
        try:
            with open(f, newline="") as fh:
                rows = list(csv.DictReader(fh))
        except Exception:
            rows = []
    c = latest(os.path.join(captures, "clients-*.csv"))
    crows = []
    if c:
        try:
            with open(c, newline="") as fh:
                crows = list(csv.DictReader(fh))
        except Exception:
            crows = []
    return f, rows, c, crows


def md_cell(s):
    return str(s or "-").replace("|", "\\|").replace("\n", " ")


def main():
    ap = argparse.ArgumentParser(prog="wifi-mode-jj report")
    ap.add_argument("--captures", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "captures"))
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    captures = args.captures
    sessions = os.path.join(captures, "sessions")
    out = args.out or os.path.join(sessions, "report-%s.md" % datetime.now().strftime("%Y%m%d-%H%M%S"))

    pw = collect_passwords(sessions)
    radar_file, radar_items = radar_summary(captures)
    lan_file, lan_rows, cli_file, cli_rows = lan_summary(captures)

    md = []
    md.append("# wifi-mode-jj — hisobot")
    md.append("")
    md.append("Sana: %s" % datetime.now().strftime("%Y-%m-%d %H:%M"))
    md.append("")
    md.append("## Topilgan Wi-Fi parollari")
    md.append("")
    if pw:
        md.append("| SSID | BSSID | Kanal | Vendor | Usul | PIN | Parol | Manba |")
        md.append("|---|---|---|---|---|---|---|---|")
        for r in pw:
            md.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
                md_cell(r["ssid"]), md_cell(r["bssid"]), md_cell(r["ch"]),
                md_cell(r["vendor"]), r["method"], md_cell(r["pin"]), md_cell(r["psk"]),
                md_cell(r["source"])))
    else:
        md.append("_hali parol topilmagan_")
    md.append("")

    if radar_items:
        md.append("## Radar (oxirgi: %s)" % os.path.basename(radar_file))
        md.append("")
        md.append("| MAC | Vendor | RSSI | Qidirgan SSID'lar |")
        md.append("|---|---|---|---|")
        for mac, d in radar_items[:25]:
            md.append("| %s | %s | %s | %s |" % (
                mac, md_cell(d["vendor"]), d["rssi"] if d["rssi"] is not None else "-",
                md_cell(", ".join(d["ssids"][:5]))))
        md.append("")

    if lan_rows:
        md.append("## LAN qurilmalari (oxirgi: %s)" % os.path.basename(lan_file))
        md.append("")
        md.append("| IP | MAC | Vendor | Nomi | Xizmatlar |")
        md.append("|---|---|---|---|---|")
        for r in lan_rows:
            md.append("| %s | %s | %s | %s | %s |" % (
                md_cell(r.get("ip")), md_cell(r.get("mac")), md_cell(r.get("vendor")),
                md_cell(r.get("names")), md_cell(r.get("services"))))
        md.append("")

    if cli_rows:
        md.append("## AP → klientlar (oxirgi: %s)" % os.path.basename(cli_file))
        md.append("")
        md.append("| AP (SSID) | BSSID | Klient MAC | Vendor | RSSI | Kadrlar |")
        md.append("|---|---|---|---|---|---|")
        for r in cli_rows:
            md.append("| %s | %s | %s | %s | %s | %s |" % (
                md_cell(r.get("ssid")), md_cell(r.get("ap_bssid")), md_cell(r.get("client_mac")),
                md_cell(r.get("vendor")), md_cell(r.get("rssi")), md_cell(r.get("packets"))))
        md.append("")

    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as fh:
        fh.write("\n".join(md) + "\n")

    if pw:
        print("%s%-18s %-18s %-5s %-8s %-12s %-12s %s%s" % (
            C_B, "SSID", "BSSID", "CH", "USUL", "PIN", "PAROL", "MANBA", C_0))
        for r in pw:
            print("%-18s %-18s %-5s %-8s %-12s %s%s%s  %s%s%s" % (
                r["ssid"][:18], r["bssid"] or "-", r["ch"] or "-", r["method"][:8],
                (r["pin"] or "-")[:12], C_G, (r["psk"] or "-")[:22], C_0,
                C_D, r["source"][:32], C_0))
    else:
        print("%shali parol topilmagan%s" % (C_D, C_0))
    if radar_items:
        print("\n%sradar: %d qurilma (%s)%s" % (C_D, len(radar_items), os.path.basename(radar_file), C_0))
    if lan_rows:
        print("%sLAN: %d qurilma (%s)%s" % (C_D, len(lan_rows), os.path.basename(lan_file), C_0))
    if cli_rows:
        print("%sAP→klient: %d yozuv (%s)%s" % (C_D, len(cli_rows), os.path.basename(cli_file), C_0))
    print("%s  report: %s%s" % (C_D, out, C_0))


if __name__ == "__main__":
    main()
