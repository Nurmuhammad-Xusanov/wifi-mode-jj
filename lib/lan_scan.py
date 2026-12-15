#!/usr/bin/env python3
"""lan_scan.py — name the devices on the network this machine is connected to.

Combines: nmap ping scan (who is up), ARP table (IP<->MAC), OUI vendor lookup,
mDNS/Bonjour via avahi-browse (iPhone.local, _airplay._tcp, _googlecast._tcp …)
and SSDP/UPnP M-SEARCH (TV / console / router model names). This is the only
way to get real device names — Wi-Fi frames alone only carry MAC addresses.
"""
import argparse
import csv
import os
import re
import socket
import struct
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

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


def run(cmd, timeout=120):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def iface_net(iface):
    out = run(["ip", "-4", "-o", "addr", "show", "dev", iface], 5)
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)/(\d+)", out)
    if not m:
        return None, None, None
    ip, plen = m.group(1), int(m.group(2))
    mask = (0xffffffff << (32 - plen)) & 0xffffffff
    num = struct.unpack("!I", socket.inet_aton(ip))[0]
    net = socket.inet_ntoa(struct.pack("!I", num & mask))
    return ip, "%s/%d" % (net, plen), plen


def ip_key(ip):
    try:
        return tuple(int(x) for x in ip.split("."))
    except Exception:
        return (999, 999, 999, 999)


def nmap_scan(cidr):
    found = {}
    out = run(["nmap", "-sn", "-n", "-T4", "-oX", "-", cidr], 180)
    if not out:
        return found
    try:
        root = ET.fromstring(out)
    except Exception:
        return found
    for h in root.findall("host"):
        st = h.find("status")
        if st is None or st.get("state") != "up":
            continue
        rec = {"mac": None, "vendor": None, "hostname": None}
        ip = None
        for a in h.findall("address"):
            if a.get("addrtype") == "ipv4":
                ip = a.get("addr")
            elif a.get("addrtype") == "mac":
                rec["mac"] = (a.get("addr") or "").lower()
                rec["vendor"] = a.get("vendor")
        hn = h.find("hostnames/hostname")
        if hn is not None and hn.get("name"):
            rec["hostname"] = hn.get("name")
        if ip:
            found[ip] = rec
    return found


def arp_table(iface):
    out = run(["ip", "-4", "neigh", "show", "dev", iface], 5)
    res = {}
    for line in out.splitlines():
        parts = line.split()
        if not parts:
            continue
        ip = parts[0]
        m = re.search(r"lladdr ([0-9a-f:]{17})", line)
        if m:
            res[ip] = m.group(1).lower()
    return res


def clean_host(h):
    h = h.strip()
    if h.endswith(".local"):
        h = h[:-6]
    return h


def avahi_scan():
    """IP -> dict(names set, services set) from mDNS."""
    res = {}

    def ent(ip, **kw):
        e = res.setdefault(ip, {"names": set(), "services": set()})
        for k, v in kw.items():
            if v:
                e[k].update(v) if isinstance(v, (set, list)) else e[k].add(v)

    out = run(["avahi-browse", "-artp"], 25)
    for line in out.splitlines():
        if not line.startswith("="):
            continue
        f = line.split(";")
        if len(f) < 10:
            continue
        _eq, _if, proto, name, stype, _dom, host, addr, _port, txt = f[:10]
        if proto != "IPv4" or not re.match(r"^\d+\.\d+\.\d+\.\d+$", addr):
            continue
        svc = stype.strip(".")
        names = set()
        if name and name not in ("_device-info",) and not name.startswith("_") and svc in (
                "_airplay._tcp", "_raop._tcp", "_googlecast._tcp", "_ipp._tcp",
                "_pdl-datastream._tcp", "_http._tcp", "_smb._tcp", "_adb._tcp"):
            names.add(name)
        if host:
            names.add(clean_host(host))
        # TXT records: model=, fn=, md=, ty=
        for kv in (txt or "").split('" "'):
            kv = kv.strip('"')
            if "=" in kv:
                k, v = kv.split("=", 1)
                v = v.replace("\\032", " ")
                if k in ("fn", "model", "md", "ty", "usb_MDL") and v:
                    names.add(v)
        services = set()
        short = svc.split(".")[0]
        if short:
            services.add(short)
        ent(addr, names=names, services=services)
    return res


def ssdp_scan(local_ip, timeout=2.5):
    """IP -> dict(names, services) from SSDP/UPnP."""
    res = {}
    msg = ("M-SEARCH * HTTP/1.1\r\n"
           "HOST: 239.255.255.250:1900\r\n"
           "MAN: \"ssdp:discover\"\r\n"
           "MX: 1\r\n"
           "ST: ssdp:all\r\n\r\n").encode()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(local_ip))
        sock.settimeout(0.4)
        sock.sendto(msg, ("239.255.255.250", 1900))
    except Exception:
        sock.close()
        return res
    seen_locations = {}
    end = time.time() + timeout
    while time.time() < end:
        try:
            data, addr = sock.recvfrom(65535)
        except socket.timeout:
            continue
        except Exception:
            break
        ip = addr[0]
        text = data.decode("utf-8", "replace")
        e = res.setdefault(ip, {"names": set(), "services": set()})
        m = re.search(r"(?im)^SERVER:\s*(.+)$", text)
        if m:
            e["names"].add(m.group(1).strip()[:60])
        m = re.search(r"(?im)^ST:\s*urn:([^\s]+)", text)
        if m:
            svc = m.group(1).split(":")[-2] if ":" in m.group(1) else m.group(1)
            e["services"].add(svc[:24])
        m = re.search(r"(?im)^LOCATION:\s*(\S+)", text)
        if m:
            seen_locations.setdefault(m.group(1).strip(), ip)
    sock.close()
    for loc, ip in list(seen_locations.items())[:20]:
        try:
            with urllib.request.urlopen(loc, timeout=1.2) as r:
                xml = r.read(30000).decode("utf-8", "replace")
            e = res.setdefault(ip, {"names": set(), "services": set()})
            m = re.search(r"<friendlyName>([^<]+)</friendlyName>", xml)
            if m:
                e["names"].add(m.group(1).strip()[:60])
            m = re.search(r"<modelName>([^<]+)</modelName>", xml)
            if m:
                e["names"].add(m.group(1).strip()[:60])
            m = re.search(r"<manufacturer>([^<]+)</manufacturer>", xml)
            if m and len(e["names"]) < 2:
                e["names"].add(m.group(1).strip()[:40])
        except Exception:
            pass
    return res


def main():
    ap = argparse.ArgumentParser(prog="lan_scan.py")
    ap.add_argument("--iface", required=True)
    ap.add_argument("--csv", default="")
    ap.add_argument("--no-nmap", action="store_true")
    args = ap.parse_args()

    oui = load_oui()
    local_ip, cidr, plen = iface_net(args.iface)
    if not local_ip:
        sys.stderr.write("lan_scan: %s has no IPv4 address (connected to a Wi-Fi?)\n" % args.iface)
        return 1
    print("%sLAN scan on %s — %s (%s)%s" % (C_B, args.iface, local_ip, cidr, C_0))

    devices = {}

    def dev(ip):
        return devices.setdefault(ip, {"mac": None, "vendor": None, "names": set(),
                                       "services": set()})

    neigh = arp_table(args.iface)
    for ip, mac in neigh.items():
        d = dev(ip)
        d["mac"] = mac

    if not args.no_nmap and plen and plen >= 22:
        print("%s  nmap ping scan…%s" % (C_D, C_0))
        for ip, rec in nmap_scan(cidr).items():
            d = dev(ip)
            if rec.get("mac"):
                d["mac"] = rec["mac"]
            if rec.get("vendor"):
                d["vendor"] = rec["vendor"]
            if rec.get("hostname"):
                d["names"].add(rec["hostname"])

    print("%s  mDNS (avahi)…%s" % (C_D, C_0))
    for ip, rec in avahi_scan().items():
        d = dev(ip)
        d["names"] |= rec["names"]
        d["services"] |= rec["services"]

    print("%s  SSDP/UPnP…%s" % (C_D, C_0))
    for ip, rec in ssdp_scan(local_ip).items():
        d = dev(ip)
        d["names"] |= rec["names"]
        d["services"] |= rec["services"]

    dev(local_ip)["names"].add("(bu kompyuter)")

    # vendor + reverse DNS fallback for names
    for ip, d in devices.items():
        if not d["vendor"] and d["mac"]:
            d["vendor"] = vendor_of(d["mac"], oui)
        if d["mac"] and not d["vendor"]:
            d["vendor"] = vendor_of(d["mac"], oui)
        if not d["names"]:
            try:
                socket.setdefaulttimeout(0.5)
                h = socket.gethostbyaddr(ip)[0]
                if h and h != ip:
                    d["names"].add(h)
            except Exception:
                pass

    rows = sorted(devices.items(), key=lambda kv: ip_key(kv[0]))
    print("\n%-15s %-19s %-24s %-30s %s" % ("IP", "MAC", "VENDOR", "NAME", "SERVICES"))
    csv_fh = None
    if args.csv:
        try:
            csv_fh = open(args.csv, "w", newline="")
            w = csv.writer(csv_fh)
            w.writerow(["ip", "mac", "vendor", "names", "services"])
        except Exception as exc:
            sys.stderr.write("lan_scan: cannot write csv: %s\n" % exc)
            csv_fh = None
    n_named = 0
    for ip, d in rows:
        names = [n for n in sorted(d["names"]) if n]
        if names:
            n_named += 1
        name_s = "; ".join(names)[:56] if names else "-"
        svc_s = ", ".join(sorted(d["services"]))[:34]
        vendor = d["vendor"] or "-"
        print("%-15s %-19s %-24s %-30s %s" % (
            ip, d["mac"] or "-", vendor[:24],
            name_s + (C_D if not names else ""),
            svc_s))
        if csv_fh:
            w.writerow([ip, d["mac"] or "", d["vendor"] or "", "; ".join(names),
                        "; ".join(sorted(d["services"]))])
    if csv_fh:
        csv_fh.close()
    print("\n%s%d device(s), %d with a name%s" % (C_D, len(rows), n_named, C_0))
    if n_named <= 1:
        print("%s  names are only visible for devices that announce mDNS/SSDP/DHCP hostnames;%s\n"
              "%s  phones on guest/isolated Wi-Fi may show vendor only%s" % (C_D, C_0, C_D, C_0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
