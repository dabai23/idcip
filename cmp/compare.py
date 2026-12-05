#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对比本地生成的 IP 段与 axpwx/IP-Data 上游数据。"""
import ipaddress
from pathlib import Path

ROOT = Path(__file__).resolve().parent
UP = ROOT / "upstream"
MINE = ROOT.parent / "out" / "provider"
MYALL = ROOT.parent / "out"


def load(path: Path):
    nets = []
    if not path.exists():
        return nets
    for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        try:
            nets.append(ipaddress.ip_network(ln, strict=False))
        except ValueError:
            pass
    return nets


def ranges(nets):
    rs = sorted((int(n.network_address), int(n.broadcast_address)) for n in nets)
    out = []
    for s, e in rs:
        if out and s <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def size(rs):
    return sum(e - s + 1 for s, e in rs)


def inter(a, b):
    out = []
    i = j = 0
    while i < len(a) and j < len(b):
        s = max(a[i][0], b[j][0])
        e = min(a[i][1], b[j][1])
        if s <= e:
            out.append((s, e))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return out


def diff(a, b):
    """a 减 b"""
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


def fmt(n):
    return f"{n:,}"


def int2ip(x):
    return str(ipaddress.ip_address(x))


def collapse_nets(nets):
    return list(ipaddress.collapse_addresses(nets))


print("=" * 78)
print("全量 IPv4 对比")
print("=" * 78)
u = load(UP / "all-cidr-ipv4.txt")
m = load(MYALL / "all-cidr-ipv4.txt")
print(f"上游  行数 {fmt(len(u)):>8}   合并后 {fmt(len(collapse_nets(u))):>6} 条")
print(f"本地  行数 {fmt(len(m)):>8}   合并后 {fmt(len(collapse_nets(m))):>6} 条")

ur, mr = ranges(u), ranges(m)
us, ms = size(ur), size(mr)
ov = size(inter(ur, mr))
print(f"上游地址数 {fmt(us)}   本地地址数 {fmt(ms)}   重叠 {fmt(ov)}")
print(f"上游被覆盖比例 {ov/us*100:.1f}%    本地被上游覆盖比例 {ov/ms*100:.1f}%")
only_u, only_m = diff(ur, mr), diff(mr, ur)
print(f"仅上游有 {fmt(len(only_u))} 个区间 / {fmt(size(only_u))} 地址")
print(f"仅本地有 {fmt(len(only_m))} 个区间 / {fmt(size(only_m))} 地址")

print("\n仅上游有的最大 10 段（本地漏掉的）：")
for s, e in sorted(only_u, key=lambda x: x[0] - x[1])[:10]:
    print(f"  {int2ip(s):>16} - {int2ip(e):<16} {fmt(e-s+1):>14} 地址")

print("\n仅本地有的最大 10 段（上游没有的）：")
for s, e in sorted(only_m, key=lambda x: x[0] - x[1])[:10]:
    print(f"  {int2ip(s):>16} - {int2ip(e):<16} {fmt(e-s+1):>14} 地址")

print()
print("=" * 78)
print("全量 IPv6 对比")
print("=" * 78)
u6 = load(UP / "all-cidr-ipv6.txt")
m6 = load(MYALL / "all-cidr-ipv6.txt")
print(f"上游 行数 {fmt(len(u6)):>8}   合并后 {fmt(len(collapse_nets(u6))):>6} 条")
print(f"本地 行数 {fmt(len(m6)):>8}   合并后 {fmt(len(collapse_nets(m6))):>6} 条")
ur6, mr6 = ranges(u6), ranges(m6)
print(f"上游 /48 等值块 {size(ur6)//2**80:,} / 本地 {size(mr6)//2**80:,}   "
      f"重叠 {size(inter(ur6, mr6))//2**80:,}")

print()
print("=" * 78)
print("按厂商 IPv4 对比（条数 / 地址数 / 本地对上游的覆盖率）")
print("=" * 78)
print(f"{'provider':<14}{'上游条':>8}{'本地条':>8}{'上游地址':>14}{'本地地址':>14}{'覆盖率':>9}")
print("-" * 78)
providers = sorted({p.stem.replace("-cidr-ipv4", "") for p in UP.glob("*-ipv4.txt")} |
                   {p.stem.replace("-cidr-ipv4", "") for p in MINE.glob("*-ipv4.txt")})
rows = []
for p in providers:
    if p == "all":
        continue
    un = load(UP / f"{p}-cidr-ipv4.txt")
    mn = load(MINE / f"{p}-cidr-ipv4.txt")
    ur_, mr_ = ranges(un), ranges(mn)
    s_u, s_m = size(ur_), size(mr_)
    cov = size(inter(ur_, mr_)) / s_u * 100 if s_u else float("nan")
    rows.append((p, len(collapse_nets(un)), len(collapse_nets(mn)), s_u, s_m, cov))
for p, cu, cm, su, sm, cov in rows:
    print(f"{p:<14}{cu:>8}{cm:>8}{fmt(su):>14}{fmt(sm):>14}{cov:>8.1f}%")
print("-" * 78)
tot_u = sum(r[3] for r in rows)
tot_m = sum(r[4] for r in rows)
print(f"{'各厂商合计':<14}{'':>8}{'':>8}{fmt(tot_u):>14}{fmt(tot_m):>14}")

print("\n仅上游有的厂商文件：", ", ".join(sorted(
    {p.stem.replace("-cidr-ipv4", "") for p in UP.glob("*-ipv4.txt")} -
    {p.stem.replace("-cidr-ipv4", "") for p in MINE.glob("*-ipv4.txt")})) or "无")
print("仅本地有的厂商文件：", ", ".join(sorted(
    {p.stem.replace("-cidr-ipv4", "") for p in MINE.glob("*-ipv4.txt")} -
    {p.stem.replace("-cidr-ipv4", "") for p in UP.glob("*-ipv4.txt")})) or "无")
