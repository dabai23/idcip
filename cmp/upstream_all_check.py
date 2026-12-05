#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证上游 all-cidr 是否等于其各厂商文件的并集。"""
import ipaddress
from pathlib import Path

UP = Path("cmp/upstream")


def load(p):
    return [ipaddress.ip_network(l.strip(), strict=False)
            for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def rng(ns):
    rs = sorted((int(n.network_address), int(n.broadcast_address)) for n in ns)
    o = []
    for s, e in rs:
        if o and s <= o[-1][1] + 1:
            o[-1] = (o[-1][0], max(o[-1][1], e))
        else:
            o.append((s, e))
    return o


def size(r):
    return sum(e - s + 1 for s, e in r)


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


provs = [p for p in UP.glob("*-cidr-ipv4.txt") if not p.name.startswith("all")]
union = []
for p in provs:
    union += load(p)
u = load(UP / "all-cidr-ipv4.txt")
ur, un = rng(u), rng(union)
print(f"上游 all 文件      {len(ur):>6} 段 / {size(ur):,} 地址")
print(f"上游各厂商并集     {len(un):>6} 段 / {size(un):,} 地址")
extra = diff(ur, un)
print(f"all 里有、厂商文件里无 {len(extra)} 段 / {size(extra):,} 地址")
for s, e in sorted(extra, key=lambda x: -(x[1] - x[0]))[:6]:
    print(f"   {ipaddress.ip_address(s)} - {ipaddress.ip_address(e)}  ({e-s+1:,})")