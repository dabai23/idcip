#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""列出上游有、本地没有的段，用于反查缺失 ASN。"""
import ipaddress
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UP, MINE = ROOT / "upstream", ROOT.parent / "out" / "provider"


def load(p):
    return [ipaddress.ip_network(l.strip(), strict=False)
            for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def ranges(ns):
    rs = sorted((int(n.network_address), int(n.broadcast_address)) for n in ns)
    out = []
    for s, e in rs:
        if out and s <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def diff(a, b):
    out = []
    for s, e in a:
        cur = s
        for bs, be in b:
            if be < cur or bs > e:
                continue
            if bs > cur:
                out.append((cur, min(bs - 1, e)))
            cur = max(cur, be + 1)
            if cur > e:
                break
        if cur <= e:
            out.append((cur, e))
    return out


for name in ["huawei", "baidu", "ibmcloud", "ucloud", "jdcloud"]:
    u = ranges(load(UP / f"{name}-cidr-ipv4.txt"))
    m = ranges(load(MINE / f"{name}-cidr-ipv4.txt"))
    miss = diff(u, m)
    tot = sum(e - s + 1 for s, e in miss)
    print(f"\n### {name}: 上游有本地无 {len(miss)} 段 / {tot:,} 地址")
    for s, e in sorted(miss, key=lambda x: -(x[1] - x[0]))[:5]:
        print(f"   {ipaddress.ip_address(s)} - {ipaddress.ip_address(e)}  ({e-s+1:,})")