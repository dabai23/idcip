#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补齐 RIR 后，各厂商对上游客商的覆盖率。"""
import ipaddress
from pathlib import Path

UP = Path("cmp/upstream")
M = Path("out-rir/provider")


def load(p):
    if not p.exists():
        return []
    return [ipaddress.ip_network(l.strip(), strict=False)
            for l in p.read_text().splitlines() if l.strip()]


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


def inter(x, y):
    o, i, j = [], 0, 0
    while i < len(x) and j < len(y):
        s, e = max(x[i][0], y[j][0]), min(x[i][1], y[j][1])
        if s <= e:
            o.append((s, e))
        if x[i][1] < y[j][1]:
            i += 1
        else:
            j += 1
    return o


print(f"{'provider':<10}{'上游地址':>12}{'补齐后本地':>14}{'覆盖率':>9}")
for n in ["ucloud", "jdcloud", "huawei", "baidu"]:
    u, m = rng(load(UP / f"{n}-cidr-ipv4.txt")), rng(load(M / f"{n}-cidr-ipv4.txt"))
    print(f"{n:<10}{size(u):>12,}{size(m):>14,}{size(inter(u, m)) / size(u) * 100:>8.1f}%")

print("\nucloud 的 rir 段:")
for net in list(ipaddress.collapse_addresses(load(M / "ucloud-rir-ipv4.txt")))[:10]:
    print("  ", net)