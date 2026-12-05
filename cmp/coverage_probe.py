#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查上游 all 文件是否包含分厂商文件之外的段。"""
import ipaddress
from pathlib import Path

UP = Path("cmp/upstream")
allnets = [ipaddress.ip_network(l.strip(), strict=False)
           for l in (UP / "all-cidr-ipv4.txt").read_text().splitlines() if l.strip()]


def has(t):
    a = ipaddress.ip_network(t)
    hit = [n for n in allnets if a.subnet_of(n) or n.subnet_of(a)]
    return hit[0] if hit else None


tests = {
    "3.176.0.0/12  AWS 消费级段": "3.176.0.1",
    "173.96.0.0/14  Amazon 段": "173.96.0.1",
    "74.52.0.0/14   现属 IPXO": "74.52.0.1",
    "117.50.0.0/16  优刻得代播": "117.50.0.1",
    "95.216.0.0/16  Hetzner": "95.216.0.1",
    "45.32.0.0/16   Vultr": "45.32.0.1",
    "51.38.0.0/16   OVH": "51.38.0.1",
}
for label, ip in tests.items():
    a = ipaddress.ip_address(ip)
    hit = [n for n in allnets if a in n]
    print(f"{label:<28} {'收录 ' + str(hit[0]) if hit else '未收录'}")