#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""定位"仅本地有"的大段来自哪个厂商文件。"""
import ipaddress
import json
from pathlib import Path

P = Path(__file__).resolve().parent.parent / "out" / "provider"
samples = [
    "173.96.0.1", "3.176.0.1", "108.96.0.1", "184.224.0.1", "56.12.0.1",
    "18.35.224.1", "16.114.0.1", "18.69.0.1", "3.45.160.1", "35.111.254.1",
]
idx = {}
for f in sorted(P.glob("*-cidr-ipv4.txt")):
    name = f.name.replace("-cidr-ipv4.txt", "")
    idx[name] = [ipaddress.ip_network(l.strip(), strict=False)
                 for l in f.read_text().splitlines() if l.strip()]

for ip in samples:
    a = ipaddress.ip_address(ip)
    hits = [n for n, nets in idx.items() if any(a in net for net in nets if net.version == 4)]
    print(f"{ip:<16} -> {', '.join(hits) or '无'}")

# AWS 官方 JSON 里这些段的 service 标签
try:
    js = json.loads((Path(__file__).parent / "aws.json").read_text())
    for ip in ["3.176.0.1", "3.45.160.1", "18.35.224.1", "173.96.0.1"]:
        a = ipaddress.ip_address(ip)
        for p in js.get("prefixes", []):
            net = ipaddress.ip_network(p["ip_prefix"])
            if a in net:
                print(f"{ip:<16} AWS service={p['service']:<12} region={p['region']:<14} {net}")
                break
        else:
            print(f"{ip:<16} 不在 AWS 官方列表")
except FileNotFoundError:
    print("(无 aws.json，跳过 service 核对)")