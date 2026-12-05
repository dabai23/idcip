#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
idcip.py —— IDC / 公有云 IP 段抓取合并工具（对标 axpwx/IP-Data）

三路数据源聚合：
  1) BGP 路由    : RIPEstat announced-prefixes API（默认，轻快）
                   或 bgp.he.net 页面解析（--source bgphe，单 ASN 页面 4MB+，慢）
  2) 厂商公示     : AWS / Azure ServiceTags / GCP / Cloudflare / Oracle / Linode geofeed
  3) RIR 注册数据 : RIPE asnames ASN 名称库，用于 --discover 自动发现同厂商子 ASN

输出（与 IP-Data 仓库一致的目录结构）：
  <out>/provider/<p>-cidr-ipv4.txt  <p>-cidr-ipv6.txt
  <out>/all-cidr-ipv4.txt           <out>/all-cidr-ipv6.txt
  <out>/Last-Checked-At             <out>/meta.json

用法示例：
  python idcip.py                                  # 全量抓取到 out/
  python idcip.py --providers aws,azure,aliyun     # 只抓指定厂商
  python idcip.py --discover                       # 额外按关键词自动扩展 ASN
  python idcip.py --source bgphe                   # 改用 bgp.he.net 取路由
  python idcip.py --no-official                    # 忽略官方 JSON，纯 BGP
仅依赖 Python 3.8+ 标准库。
"""

from __future__ import annotations

import argparse
import html as htmlmod
import ipaddress
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# ---------------------------------------------------------------- 厂商配置
# asn     : 种子 ASN（人工整理，覆盖各厂商自建 / 收购的主要 AS）
# kw      : --discover 时在 ASN 名称库里匹配的关键词（小写）
# official: 官方公示数据抓取函数名
PROVIDERS = {
    # ---- 国内云 ----
    "aliyun": {
        "asn": [37963, 45102, 134963, 24429],
        "kw": ["alibaba", "aliyun"],
    },
    "tencent": {
        "asn": [45090, 132203, 132591],
        "kw": ["tencent"],
    },
    "huawei": {
        "asn": [136907, 55990],
        "kw": ["huawei cloud", "huaweicloud"],
        "rir": {"apnic": ["HWCSNET"]},
    },
    "ucloud": {
        "asn": [135377],
        "kw": ["ucloud"],
        "rir": {"apnic": ["UCLOUD-NET"]},
    },
    "ksyun": {
        "asn": [59019, 137280, 146791],
        "kw": ["kingsoft"],
    },
    "baidu": {
        "asn": [38365, 55967],
        "kw": ["baidu"],
        "rir": {"apnic": ["BAIDU"]},
    },
    "jdcloud": {
        "asn": [131486, 137753, 137787],
        "kw": ["jingdong", "jdcom"],
        "rir": {"apnic": ["JDCOM"]},
    },
    "volcengine": {
        "asn": [137718, 137775, 396986],
        "kw": ["volcano engine", "bytedance"],
    },
    "ctyun": {
        "asn": [58519],
        "kw": ["ctcloud", "chinatelcom-ctcloud"],
        "rir": {"apnic": ["CTCLOUD"]},
    },
    # ---- 国外云 ----
    "aws": {
        "asn": [16509, 14618, 8987],
        "kw": ["amazon"],
        "official": "aws",
    },
    "azure": {
        "asn": [8075, 8068, 8069],
        "kw": ["microsoft"],
        "official": "azure",
    },
    "googlecloud": {
        "asn": [396982, 19527],
        "kw": ["google cloud"],
        "official": "gcp",
    },
    "oracle": {
        "asn": [31898, 7160],
        "kw": ["oracle"],
        "official": "oracle",
    },
    "ibmcloud": {
        "asn": [36351],
        "kw": ["softlayer", "ibm cloud"],
    },
    "cloudflare": {
        "asn": [13335],
        "kw": ["cloudflare"],
        "official": "cloudflare",
    },
    "digitalocean": {
        "asn": [14061],
        "kw": ["digitalocean", "digital ocean"],
    },
    "linode": {
        "asn": [63949],
        "kw": ["linode", "akamai"],
        "official": "linode",
    },
    # ---- IDC / 独立服务器 ----
    "vultr": {
        "asn": [20473, 64515],
        "kw": ["vultr", "choopa", "constant company"],
    },
    "hetzner": {
        "asn": [24940, 213230],
        "kw": ["hetzner"],
    },
    "ovh": {
        "asn": [16276],
        "kw": ["ovh"],
    },
}

# 前端展示用的中文名
NAME_CN = {
    "aliyun": "阿里云", "tencent": "腾讯云", "huawei": "华为云", "ucloud": "UCloud",
    "ksyun": "金山云", "baidu": "百度云", "jdcloud": "京东云",
    "volcengine": "火山引擎", "ctyun": "天翼云",
    "aws": "AWS", "azure": "Azure", "googlecloud": "Google Cloud",
    "oracle": "Oracle Cloud", "ibmcloud": "IBM Cloud", "cloudflare": "Cloudflare",
    "digitalocean": "DigitalOcean", "linode": "Linode",
    "vultr": "Vultr", "hetzner": "Hetzner", "ovh": "OVHcloud",
}

# ---------------------------------------------------------------- 数据可信度分级
# official : 厂商官方公布了完整 IP 清单，直接采用，最准
# inferred : 靠 ASN 路由公告 + 注册归属推断，可能掺入厂商自营业务（如腾讯的微信/QQ）
# special  : 官方公布，但性质是 CDN 边缘节点，不是可供租用的云主机
TIER = {
    "aws": "official",
    "azure": "official",
    "googlecloud": "official",
    "oracle": "official",
    "linode": "official",
    "cloudflare": "special",
}
TIER_LABEL = {
    "official": "官方清单",
    "inferred": "路由推断",
    "special": "CDN 节点",
}
for _name, _cfg in PROVIDERS.items():
    _cfg["tier"] = TIER.get(_name, "inferred")

# 只用官方清单、不掺 ASN 路由的厂商。
# AWS 的 AS16509 公告里混着骨干网、Echo/Kindle 等消费设备和客户自带 IP（BYOIP），
# 官方 ip-ranges.json 才是真正的云主机段，两者差了近一倍。
OFFICIAL_ONLY = {"aws"}

ASN_NAMES_URL = "https://ftp.ripe.net/ripe/asnames/asn.txt"
AZURE_URL = (
    "https://download.microsoft.com/download/7/1/D/71D86715-5596-4529-9B13-DA13A5DE5B63/"
    "ServiceTags_Public_latest.json"
)

_print_lock = threading.Lock()


def log(msg: str) -> None:
    with _print_lock:
        print(msg, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- HTTP
def http_get(url: str, timeout: float = 30.0, retries: int = 3) -> str:
    """带 UA、重试、退避的 GET，返回文本。"""
    headers = {
        "User-Agent": UA,
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "close",
    }
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = Request(url, headers=headers)
            with urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
            return raw.decode("utf-8", errors="replace")
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last = exc
            code = getattr(exc, "code", None)
            if code in (403, 404, 410):  # 无需重试
                break
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"GET failed: {url} -> {last}")


# ---------------------------------------------------------------- 数据源 1：BGP
def asn_prefixes_ripestat(asn: int, timeout: float) -> list[str]:
    url = (
        "https://stat.ripe.net/data/announced-prefixes/data.json"
        f"?resource=AS{asn}&sourceapp=idcip"
    )
    js = json.loads(http_get(url, timeout))
    if js.get("status") != "ok":
        raise RuntimeError(f"RIPEstat status={js.get('status')} for AS{asn}")
    return [p["prefix"] for p in js["data"].get("prefixes", []) if p.get("prefix")]


_NET_HREF = re.compile(r'href="/net/([^"\'<>]+)"')


def asn_prefixes_bgphet(asn: int, timeout: float) -> list[str]:
    page = http_get(f"https://bgp.he.net/AS{asn}", timeout, retries=2)
    out: set[str] = set()
    for m in _NET_HREF.finditer(page):
        cand = htmlmod.unescape(m.group(1)).strip()
        try:
            ipaddress.ip_network(cand, strict=False)
        except ValueError:
            continue
        out.add(cand)
    return sorted(out)


# ---------------------------------------------------------------- 数据源 2：官方公示
def _walk_cidrs(obj, out: list[str]) -> None:
    """递归收集 JSON 中所有能解析为网段的字符串。"""
    if isinstance(obj, str):
        s = obj.strip()
        if s and ("/" in s or ":" in s) and len(s) < 64:
            try:
                ipaddress.ip_network(s, strict=False)
            except ValueError:
                return
            out.append(s)
    elif isinstance(obj, dict):
        for v in obj.values():
            _walk_cidrs(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _walk_cidrs(v, out)


def _official_aws(timeout: float) -> list[str]:
    js = json.loads(http_get("https://ip-ranges.amazonaws.com/ip-ranges.json", timeout))
    return [p["ip_prefix"] for p in js.get("prefixes", [])] + [
        p["ipv6_prefix"] for p in js.get("ipv6_prefixes", [])
    ]


def _official_azure(timeout: float) -> list[str]:
    js = json.loads(http_get(AZURE_URL, timeout))
    out: list[str] = []
    _walk_cidrs(js, out)
    return out


def _official_gcp(timeout: float) -> list[str]:
    js = json.loads(http_get("https://www.gstatic.com/ipranges/cloud.json", timeout))
    out: list[str] = []
    _walk_cidrs(js, out)
    return out


def _official_oracle(timeout: float) -> list[str]:
    js = json.loads(
        http_get("https://docs.oracle.com/en-us/iaas/tools/public_ip_ranges.json", timeout)
    )
    out: list[str] = []
    _walk_cidrs(js, out)
    return out


def _official_cloudflare(timeout: float) -> list[str]:
    v4 = http_get("https://www.cloudflare.com/ips-v4", timeout).split()
    v6 = http_get("https://www.cloudflare.com/ips-v6", timeout).split()
    return v4 + v6


def _official_linode(timeout: float) -> list[str]:
    """Linode 自发布 geofeed（CSV/RFC8805），首列即网段。"""
    text = http_get("https://geoip.linode.com/", timeout)
    out: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        cidr = line.split(",")[0].strip()
        if cidr:
            out.append(cidr)
    return out


OFFICIAL = {
    "aws": _official_aws,
    "azure": _official_azure,
    "gcp": _official_gcp,
    "oracle": _official_oracle,
    "cloudflare": _official_cloudflare,
    "linode": _official_linode,
}


# ---------------------------------------------------------------- 数据源 3：RIR 注册归属
_PRE = re.compile(r"<pre>(.*?)</pre>", re.S)
_INETNUM = re.compile(r"inetnum</u></b>:\s*([0-9.]+)\s*-\s*([0-9.]+)")
_INET6NUM = re.compile(r"inet6num</u></b>:\s*([0-9a-fA-F:]+/\d+)")
_NETNAME = re.compile(r"netname:\s*(\S+)")
_ARIN_NET = re.compile(r"<net\b[^>]*>(.*?)</net>", re.S)


def rir_apnic(keyword: str, timeout: float) -> list[str]:
    """APNIC whois 按 netname 检索，返回登记在该名字下的网段。"""
    url = (
        "https://wq.apnic.net/apnic-bin/whois.pl"
        f"?searchtext={quote(keyword)}&objtypes=inetnum,inet6num"
    )
    page = http_get(url, timeout)
    out: list[str] = []
    for block in _PRE.findall(page):
        m = _NETNAME.search(block)
        if not m or keyword.lower() not in m.group(1).lower():
            continue
        for s, e in _INETNUM.findall(block):
            try:
                out += [str(n) for n in ipaddress.summarize_address_range(
                    ipaddress.ip_address(s), ipaddress.ip_address(e))]
            except ValueError:
                pass
        for cidr in _INET6NUM.findall(block):
            try:
                ipaddress.ip_network(cidr, strict=False)
                out.append(cidr)
            except ValueError:
                pass
    return out


RIR_SOURCES = {"apnic": rir_apnic}
# 注：ARIN 的 REST 检索只按 handle 精确匹配，不支持按名字批量查，故未接入。
#     需要补 ARIN 区域的段，用 `whois -h whois.arin.net "n + <ASN>"` 走 Bulk Whois 更实际。


# ---------------------------------------------------------------- 数据源 4：ASN 名称库
def discover_asns(keywords: list[str], timeout: float, cache: Path | None) -> list[int]:
    """从 RIPE asn.txt（'13335 Cloudflare, Inc.'）按关键词捞 ASN，带本地缓存。"""
    text = None
    if cache and cache.exists():
        text = cache.read_text(encoding="utf-8", errors="replace")
    if not text:
        text = http_get(ASN_NAMES_URL, timeout)
        if cache:
            try:
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(text, encoding="utf-8")
            except OSError:
                pass
    hits: list[int] = []
    kws = [k.lower() for k in keywords if k]
    for line in text.splitlines():
        parts = line.split(" ", 1)
        if len(parts) != 2 or not parts[0].isdigit():
            continue
        name = parts[1].lower()
        if any(k in name for k in kws):
            hits.append(int(parts[0]))
    return hits


# ---------------------------------------------------------------- 合并
def split_versions(prefixes) -> tuple[list, list]:
    v4, v6 = [], []
    for p in prefixes:
        try:
            net = ipaddress.ip_network(str(p).strip(), strict=False)
        except ValueError:
            continue
        (v4 if net.version == 4 else v6).append(net)
    return v4, v6


def collapse(nets: list) -> list:
    """相邻 / 被包含的段合并成最小 CIDR 集合。"""
    if not nets:
        return []
    return list(ipaddress.collapse_addresses(nets))


def write_list(path: Path, nets: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join(str(n) for n in nets)
    path.write_text(body + ("\n" if body else ""), encoding="utf-8")


def _scan_provider_dir(pdir: Path) -> tuple[list, list]:
    """读出目录里已有的所有厂商网段（用于生成 all-*）。"""
    v4: list = []
    v6: list = []
    if not pdir.is_dir():
        return v4, v6
    for f in sorted(pdir.glob("*-cidr-ipv4.txt")):
        v4 += [ln.strip() for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip()]
    for f in sorted(pdir.glob("*-cidr-ipv6.txt")):
        v6 += [ln.strip() for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return v4, v6


def export_web(out_dir: Path, stamp: str) -> None:
    """生成前端可直接查询的索引：ipdb.json（含厂商归属）+ update-config。"""
    pdir = out_dir / "provider"
    provs: list[dict] = []
    v4: list = []
    v6: list = []
    for name in PROVIDERS:
        f4 = pdir / f"{name}-cidr-ipv4.txt"
        if not f4.exists():
            continue
        idx = len(provs)
        lines4 = [ln.strip() for ln in f4.read_text(encoding="utf-8").splitlines() if ln.strip()]
        tier = PROVIDERS[name].get("tier", "inferred")
        provs.append({
            "key": name,
            "name": NAME_CN.get(name, name),
            "tier": tier,
            "tierLabel": TIER_LABEL[tier],
            "v4": len(lines4),
            "v6": 0,
        })
        v4 += [[ln, idx] for ln in lines4]
        f6 = pdir / f"{name}-cidr-ipv6.txt"
        if f6.exists():
            lines6 = [ln.strip() for ln in f6.read_text(encoding="utf-8").splitlines() if ln.strip()]
            provs[-1]["v6"] = len(lines6)
            v6 += [[ln, idx] for ln in lines6]

    db = {"updated": stamp, "providers": provs, "v4": v4, "v6": v6}
    (out_dir / "ipdb.json").write_text(
        json.dumps(db, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )

    # 与站点现有 update-config 键名保持一致（LAST_CHECKED_AT / LAST_CHECK_TIME）
    local = datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")
    local = local[:-2] + ":" + local[-2:]
    (out_dir / "update-config").write_text(
        f"LAST_CHECKED_AT={local}\nLAST_CHECK_TIME={local}\n", encoding="utf-8"
    )
    log(f"[web] ipdb.json: v4 {len(v4)} 条 / v6 {len(v6)} 条，厂商 {len(provs)} 家")


def export_blocklist(out_dir: Path, per_provider: dict, exclude=("cloudflare",)) -> None:
    """按粒度生成防火墙黑名单。

    整段拉黑的风险随前缀长度急剧放大：一条 /10 就是 419 万个地址。
    这里按「最小前缀长度」分三档输出，让使用者自己选精度。

    exclude: 默认排除 Cloudflare —— 它是 CDN 边缘节点，封了会误伤大量正常访问。
    """
    bdir = out_dir / "block"
    bdir.mkdir(parents=True, exist_ok=True)

    merged = []
    for name, nets in per_provider.items():
        if name in exclude:
            continue
        merged += nets
    merged = sorted(set(collapse(split_versions(merged)[0])), key=lambda n: (int(n.network_address), n.prefixlen))

    # 安全阀：/8 以上的超宽段一律不进黑名单。
    # 正常数据里最小的段是 /10，出现 /0~/7 基本意味着上游接口返回了脏数据，
    # 直接写进防火墙会把整站封死。
    wide = [n for n in merged if n.prefixlen < 8]
    if wide:
        log(f"[!] 黑名单过滤掉 {len(wide)} 条异常宽段（< /8），示例：{', '.join(str(n) for n in wide[:3])}")
        merged = [n for n in merged if n.prefixlen >= 8]

    levels = [
        ("block-cidr-24-ipv4.txt", 24, "精确档", "只含 /24 及更细的段，适合直接做防火墙规则"),
        ("block-cidr-20-ipv4.txt", 20, "均衡档", "含 /20 及更细的段，覆盖更全，误伤风险中等"),
        ("block-cidr-all-ipv4.txt", 0, "全量档（仅供识别）", "含 /8~/15 超大段，不建议直接拦截"),
    ]

    summary = ["IDC / 公有云 IP 段黑名单（按粒度分级）", "", f"生成时间：{datetime.now().isoformat(timespec='seconds')}",
               "已排除：Cloudflare（CDN 边缘节点，封禁会误伤大量正常访问）", ""]
    stats = {"generated": datetime.now().isoformat(timespec="seconds"),
             "excluded": list(exclude), "levels": []}
    for fname, min_len, title, desc in levels:
        items = [str(n) for n in merged if n.prefixlen >= min_len]
        (bdir / fname).write_text("\n".join(items) + ("\n" if items else ""), encoding="utf-8")
        addrs = sum(n.num_addresses for n in merged if n.prefixlen >= min_len)
        summary.append(f"{fname}")
        summary.append(f"  {desc}")
        summary.append(f"  {len(items)} 条规则，覆盖 {addrs:,} 个地址")
        summary.append("")
        stats["levels"].append({"file": fname, "title": title, "minPrefix": min_len, "rules": len(items),
                                "addrs": addrs, "desc": desc})

    summary += [
        "使用建议",
        "  1. 不要整段拉黑超大段。/10 一条就是 419 万个地址，会连正常业务一起封掉。",
        "  2. 优先用第 1 个文件（/24 及更细）做 ipset，规则多但精准，性能也没问题。",
        "  3. 更稳的做法是「判定 + 限流」：来自本库的 IP 触发人机验证或频率限制，而不是直接封。",
        "  4. 本库是「云厂商 IP 归属」，不等于「攻击 IP」。住宅代理、秒拨 IP、被入侵的普通主机都不在库里。",
    ]
    (bdir / "说明.txt").write_text("\n".join(summary), encoding="utf-8")
    (bdir / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"[block] 黑名单已生成：{len(merged)} 条段，分 {len(levels)} 档")


# ---------------------------------------------------------------- 主流程
def build(args) -> int:
    names = args.providers or list(PROVIDERS)
    unknown = [n for n in names if n not in PROVIDERS]
    if unknown:
        log(f"[!] 未知厂商: {', '.join(unknown)}")
        return 2

    out_dir = Path(args.out)
    timeout = args.timeout
    lock_free: dict[str, dict] = {}

    # 1) 组装任务：每家厂商的 ASN 列表（含 --discover 扩展）
    plans: dict[str, dict] = {}
    name_cache = out_dir / ".cache" / "asn.txt"
    for name in names:
        cfg = PROVIDERS[name]
        asns = list(cfg["asn"])
        if args.discover and cfg.get("kw"):
            try:
                extra = discover_asns(cfg["kw"], timeout, name_cache)
                added = [a for a in extra if a not in asns]
                asns += added
                log(f"[+] {name}: --discover 追加 {len(added)} 个 ASN")
            except Exception as exc:
                log(f"[!] {name}: ASN 发现失败 {exc}")
        plans[name] = {"asns": asns, "prefixes": [], "official": [], "rir": []}

    # 2) 并发抓 BGP + 官方数据 + RIR 注册归属
    fetcher = asn_prefixes_bgphet if args.source == "bgphe" else asn_prefixes_ripestat
    tasks = []
    for name, plan in plans.items():
        # 只用官方清单的厂商，忽略 --no-official 时仍需回落 ASN
        if name in OFFICIAL_ONLY and not args.no_official:
            log(f"[*] {name}: 仅采用官方清单，跳过 ASN 路由抓取")
            continue
        for asn in plan["asns"]:
            tasks.append(("asn", name, asn))
    if not args.no_official:
        for name in names:
            key = PROVIDERS[name].get("official")
            if key:
                tasks.append(("official", name, key))
    if args.with_rir:
        for name in names:
            for src, kws in (PROVIDERS[name].get("rir") or {}).items():
                for kw in kws:
                    tasks.append(("rir", name, (src, kw)))

    log(f"[*] 任务数 {len(tasks)}，并发 {args.workers}，路由源 {args.source}")
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {}
        for kind, name, payload in tasks:
            if kind == "asn":
                futures[pool.submit(fetcher, payload, timeout)] = (kind, name, payload)
            elif kind == "official":
                futures[pool.submit(OFFICIAL[payload], timeout)] = (kind, name, payload)
            else:
                src, kw = payload
                futures[pool.submit(RIR_SOURCES[src], kw, timeout)] = (kind, name, payload)
        for fut in as_completed(futures):
            kind, name, payload = futures[fut]
            done += 1
            if kind == "asn":
                tag = f"AS{payload}"
            elif kind == "official":
                tag = f"official:{payload}"
            else:
                tag = f"rir:{payload[0]}/{payload[1]}"
            try:
                got = fut.result()
            except Exception as exc:
                log(f"  [{done}/{len(tasks)}] {name} {tag} 失败: {exc}")
                continue
            bucket = {"asn": "prefixes", "official": "official", "rir": "rir"}[kind]
            plans[name][bucket].extend(got)
            log(f"  [{done}/{len(tasks)}] {name} {tag} -> {len(got)} 条")
            if args.delay:
                time.sleep(args.delay)

    # 3) 合并 + 落盘
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    all_v4: list = []
    all_v6: list = []
    provider_v4: dict = {}
    meta = {"checked_at": stamp, "source": args.source, "providers": {}}

    for name in names:
        plan = plans[name]
        # 只吃官方清单的厂商（AWS），官方抓不到时才退回 ASN 路由
        if name in OFFICIAL_ONLY and plan["official"]:
            merged_raw = list(plan["official"])
            mode = "official-only"
        else:
            merged_raw = plan["prefixes"] + plan["official"] + plan["rir"]
            mode = "merged"
        v4, v6 = split_versions(merged_raw)
        v4c, v6c = collapse(v4), collapse(v6)
        write_list(out_dir / "provider" / f"{name}-cidr-ipv4.txt", v4c)
        write_list(out_dir / "provider" / f"{name}-cidr-ipv6.txt", v6c)
        rir_v4, rir_v6 = split_versions(plan["rir"])
        rir_v4c, rir_v6c = collapse(rir_v4), collapse(rir_v6)
        if rir_v4c or rir_v6c:
            # 单独留一份 whois 归属段，便于人工核对哪些是补进来的
            if rir_v4c:
                write_list(out_dir / "provider" / f"{name}-rir-ipv4.txt", rir_v4c)
            if rir_v6c:
                write_list(out_dir / "provider" / f"{name}-rir-ipv6.txt", rir_v6c)
        all_v4 += v4c
        all_v6 += v6c
        provider_v4[name] = v4c
        meta["providers"][name] = {
            "asns": plan["asns"],
            "tier": PROVIDERS[name]["tier"],
            "mode": mode,
            "raw": len(merged_raw),
            "rir_v4_cidr": len(rir_v4c),
            "v4_cidr": len(v4c),
            "v6_cidr": len(v6c),
            "v4_addrs": sum(n.num_addresses for n in v4c),
        }
        if not v4c and not v6c:
            log(f"[!] {name}: 无数据，检查 ASN 是否正确")

    all_v4c = collapse(split_versions(all_v4)[0])
    all_v6c = collapse(split_versions(all_v6)[1])
    # 全量文件取"目录内所有厂商文件"的并集，避免 --providers 子集运行时把 all-* 写窄
    disk_v4, disk_v6 = _scan_provider_dir(out_dir / "provider")
    if disk_v4 or disk_v6:
        all_v4c = collapse(split_versions(disk_v4)[0])
        all_v6c = collapse(split_versions(disk_v6)[1])
    write_list(out_dir / "all-cidr-ipv4.txt", all_v4c)
    write_list(out_dir / "all-cidr-ipv6.txt", all_v6c)
    (out_dir / "Last-Checked-At").write_text(stamp + "\n", encoding="utf-8")
    try:
        export_blocklist(out_dir, provider_v4)
    except Exception as exc:
        log(f"[!] 黑名单生成失败: {exc}")
    meta["total"] = {
        "v4_cidr": len(all_v4c),
        "v6_cidr": len(all_v6c),
        "v4_addrs": sum(n.num_addresses for n in all_v4c),
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    if args.web:
        export_web(out_dir, stamp)

    # 4) 汇总
    print(f"\n{'provider':<14}{'v4 cidr':>9}{'v6 cidr':>9}{'v4 地址数':>12}")
    print("-" * 46)
    for name in names:
        m = meta["providers"][name]
        print(f"{name:<14}{m['v4_cidr']:>9}{m['v6_cidr']:>9}{m['v4_addrs']:>12,}")
    print("-" * 46)
    print(f"{'ALL':<14}{meta['total']['v4_cidr']:>9}{meta['total']['v6_cidr']:>9}"
          f"{meta['total']['v4_addrs']:>12,}")
    print(f"\n输出目录: {out_dir.resolve()}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(
        description="IDC / 公有云 IP 段抓取合并工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例: python idcip.py --providers aws,aliyun --out data",
    )
    ap.add_argument("--out", default="out", help="输出目录（默认 out）")
    ap.add_argument("--providers", help="逗号分隔的厂商名，默认全部")
    ap.add_argument("--source", choices=["ripestat", "bgphe"], default="ripestat",
                    help="BGP 路由来源（默认 ripestat）")
    ap.add_argument("--workers", type=int, default=6, help="并发数（默认 6）")
    ap.add_argument("--delay", type=float, default=0.0, help="每次请求后的间隔秒数")
    ap.add_argument("--timeout", type=float, default=30.0, help="单请求超时秒数")
    ap.add_argument("--discover", action="store_true", help="按关键词自动发现厂商子 ASN")
    ap.add_argument("--no-official", action="store_true", help="忽略官方公示数据")
    ap.add_argument("--with-rir", action="store_true",
                    help="合并 APNIC 注册归属段（补 BGP 抓不到的代播段）")
    ap.add_argument("--web", action="store_true",
                    help="额外生成前端查询索引 ipdb.json 与 update-config")
    args = ap.parse_args()
    if args.providers:
        args.providers = [p.strip().lower() for p in args.providers.split(",") if p.strip()]
    try:
        return build(args)
    except KeyboardInterrupt:
        log("\n已中断")
        return 130


if __name__ == "__main__":
    sys.exit(main())