# IDC / 公有云 IP 段抓取工具

对标 [axpwx/IP-Data](https://github.com/axpwx/IP-Data) 的自建实现：多路数据源聚合，去重合并成最小 CIDR 集合，并标注每个厂商的数据可信度。

## 快速开始

```bash
python idcip.py --with-rir --web --out out   # 抓数据
python build.py                              # 打包成 dist/
```

Windows 双击 `run.bat` 等价于第一条。

部署到腾讯云 EdgeOne Makers 的完整步骤见 [部署清单.md](部署清单.md)。

## 数据可信度分级

不同厂商公开程度差很多，本库把每个厂商标成三档，前端会显示徽章：

| 等级 | 含义 | 厂商 |
|---|---|---|
| 官方清单 | 厂商公布完整 IP 清单，直接采用，最准 | AWS、Azure、Google Cloud、Oracle、Linode |
| 路由推断 | 靠 ASN 路由公告与注册归属推断，可能含厂商自营业务 | 阿里云、腾讯云、华为云、UCloud、金山云、百度云、京东云、火山引擎、天翼云、IBM、DigitalOcean、Vultr、Hetzner、OVH |
| CDN 节点 | 官方公布，但性质是 CDN 边缘节点，不是可租用云主机 | Cloudflare |

**AWS 采用「只用官方清单」模式**：`AS16509` 的路由公告里混着 Amazon 骨干网、Echo/Kindle 等消费设备、以及客户自带 IP（BYOIP），共 5,413 条 / 1.93 亿地址；官方 `ip-ranges.json` 只有 1,761 条 / 1.02 亿。两者差 9,100 万，后者才是真正的云主机段，所以 AWS 只吃官方清单。这个开关是 `OFFICIAL_ONLY`，想改回混合口径把它删掉即可。

## 数据来源

| 类别 | 来源 | 说明 |
|---|---|---|
| BGP 路由 | `stat.ripe.net/data/announced-prefixes` | 默认。JSON API，单次几十 KB，快；数据与 bgp.he.net 同源（RIPE RIS / RouteViews） |
| BGP 路由 | `bgp.he.net/ASxxxxx` | `--source bgphe` 启用。HTML 解析 `<a href="/net/...">`，单 ASN 页面 4MB+，慢但可读 |
| 厂商公示 | `ip-ranges.amazonaws.com/ip-ranges.json` | AWS 官方 |
| 厂商公示 | `ServiceTags_Public_latest.json`（微软 download） | Azure 官方，`latest` 别名长期有效 |
| 厂商公示 | `gstatic.com/ipranges/cloud.json` | GCP 官方 |
| 厂商公示 | `docs.oracle.com/.../public_ip_ranges.json` | Oracle 官方 |
| 厂商公示 | `cloudflare.com/ips-v4`、`ips-v6` | Cloudflare 官方 |
| 厂商公示 | `geoip.linode.com` | Linode/Akamai geofeed（RFC8805），逐行取首列 |
| RIR 注册 | `wq.apnic.net` whois 全文检索 | `--with-rir` 用，按 netname 捞出登记在厂商名下的段，补 BGP 抓不到的代播段 |
| RIR 注册 | `ftp.ripe.net/ripe/asnames/asn.txt` | `--discover` 用，按名称关键词扩展同厂商子 ASN |

## 内置厂商（20 家）

### 国内云（9 家）

| key | 厂商 | 种子 ASN | 取数方式 | 可信度 | v4 条数 | v4 地址 |
|---|---|---|---|---|---|---|
| `aliyun` | 阿里云 | 37963 / 45102 / 134963 / 24429 | ASN 推导 | 路由推断 | 557 | 1,567 万 |
| `tencent` | 腾讯云 | 45090 / 132203 / 132591 | ASN 推导 | 路由推断 | 234 | 840 万 |
| `huawei` | 华为云 | 136907 / 55990 | ASN + APNIC(HWCSNET) | 路由推断 | 307 | 394 万 |
| `ucloud` | 优刻得 UCloud | 135377 | ASN + APNIC(UCLOUD-NET) | 路由推断 | 168 | 45.6 万 |
| `ksyun` | 金山云 | 59019 / 137280 / 146791 | ASN 推导 | 路由推断 | 21 | 13.3 万 |
| `baidu` | 百度云 | 38365 / 55967 | ASN + APNIC(BAIDU) | 路由推断 | 34 | 59.5 万 |
| `jdcloud` | 京东云 | 131486 / 137753 / 137787 | ASN + APNIC(JDCOM) | 路由推断 | 14 | 65.7 万 |
| `volcengine` | 火山引擎 | 137718 / 137775 / 396986 | ASN 推导 | 路由推断 | 141 | 68.0 万 |
| `ctyun` | 天翼云 | 58519 | ASN 推导 | 路由推断 | 113 | 51.8 万 |

### 国外云（8 家）

| key | 厂商 | 种子 ASN | 取数方式 | 可信度 | v4 条数 | v4 地址 |
|---|---|---|---|---|---|---|
| `aws` | Amazon AWS | 16509 / 14618 / 8987 | **仅官方 JSON** | 官方清单 | 1,761 | 1.02 亿 |
| `azure` | Microsoft Azure | 8075 / 8068 / 8069 | 官方 ServiceTags + ASN | 官方清单 | 981 | 8,112 万 |
| `googlecloud` | Google Cloud | 396982 / 19527 | 官方 JSON + ASN | 官方清单 | 623 | 2,385 万 |
| `oracle` | Oracle Cloud | 31898 / 7160 | 官方 JSON + ASN | 官方清单 | 1,229 | 608 万 |
| `ibmcloud` | IBM Cloud | 36351 | ASN 推导 | 路由推断 | 180 | 364 万 |
| `cloudflare` | Cloudflare | 13335 | 官方 ips-v4/v6 + ASN | CDN 节点 | 579 | 194 万 |
| `digitalocean` | DigitalOcean | 14061 | ASN 推导 | 路由推断 | 176 | 317 万 |
| `linode` | Linode / Akamai | 63949 | 官方 geofeed + ASN | 官方清单 | 125 | 141 万 |

### IDC / 独立服务器商（3 家）

| key | 厂商 | 种子 ASN | 取数方式 | 可信度 | v4 条数 | v4 地址 |
|---|---|---|---|---|---|---|
| `vultr` | Vultr | 20473 / 64515 | ASN 推导 | 路由推断 | 919 | 162 万 |
| `hetzner` | Hetzner | 24940 / 213230 | ASN 推导 | 路由推断 | 88 | 357 万 |
| `ovh` | OVHcloud | 16276 | ASN 推导 | 路由推断 | 658 | 463 万 |

本次全量合计：v4 8,835 条 CIDR / 约 2.64 亿个地址，v6 4,961 条。

> AWS 改为仅官方清单后，全量从 12,264 条 / 3.55 亿降到 8,835 条 / 2.64 亿。少的 9,100 万是剔除的 Amazon 非云业务段，属于变准，不是变少。

## 用法

```bash
python idcip.py                                   # 全量抓取到 out/
python idcip.py --providers aws,azure,aliyun      # 只抓指定厂商
python idcip.py --discover                        # 按关键词自动扩展 ASN
python idcip.py --source bgphe                    # 改用 bgp.he.net
python idcip.py --no-official                     # 纯 BGP，忽略官方 JSON
python idcip.py --with-rir                        # 并入 APNIC 注册归属，补代播段
python idcip.py --web                             # 额外生成 ipdb.json 与 update-config
python idcip.py --workers 10 --delay 0.3          # 并发与限速
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `--out` | `out` | 输出目录 |
| `--providers` | 全部 | 逗号分隔，见 `PROVIDERS` |
| `--source` | `ripestat` | `ripestat` / `bgphe` |
| `--workers` | 6 | 并发数 |
| `--delay` | 0 | 每次请求后 sleep 秒数，防限流 |
| `--timeout` | 30 | 单请求超时 |
| `--discover` | 关 | 用 ASN 名称库按关键词扩 ASN |
| `--no-official` | 关 | 跳过官方公示数据 |
| `--with-rir` | 关 | 并入 APNIC 注册归属段（按 netname 检索） |
| `--web` | 关 | 生成 `ipdb.json`（前端索引）与 `update-config`（时间） |

## 输出

```
out/
├─ provider/
│  ├─ aliyun-cidr-ipv4.txt    aliyun-cidr-ipv6.txt
│  ├─ aws-cidr-ipv4.txt       aws-cidr-ipv6.txt
│  ├─ ucloud-rir-ipv4.txt     仅 whois 补进来的段（--with-rir 且有 netname 配置时才有）
│  └─ ...（每家厂商各一对）
├─ all-cidr-ipv4.txt          全量并集（所有厂商）
├─ all-cidr-ipv6.txt
├─ ipdb.json                  前端查询索引，含厂商归属与可信度
├─ update-config              数据更新时间
├─ Last-Checked-At            本次抓取时间（UTC ISO8601）
└─ meta.json                  每家的 ASN、tier、取数模式、条数、地址数
```

`all-*` 取的是 `provider/` 目录下**所有文件**的并集，所以 `--providers` 子集运行不会把全量文件写窄。

脚本还会顺手生成 `out/block/`，供防火墙直接使用：

| 文件 | 内容 | 条数 | 覆盖地址 |
|---|---|---|---|
| `block-cidr-24-ipv4.txt` | 只含 /24 及更细，最保守 | 3,179 | 68 万 |
| `block-cidr-20-ipv4.txt` | 含 /20 及更细，折中 | 6,157 | 519 万 |
| `block-cidr-all-ipv4.txt` | 全量，含超大段 | 8,274 | 2.62 亿 |
| `stats.json` `说明.txt` | 统计与使用建议 | — | — |

三档都已排除 Cloudflare（CDN 边缘节点，封了会误伤大量正常访问）。

`build.py` 把 `web/` + `out/` 拼成 `dist/`，`all-*` 会被复制进 `dist/provider/`，与站点原有链接路径保持一致；`block/` 一并复制。

## 用在防护上的注意事项

这个库是「云厂商 IP 归属」，**不是「攻击 IP 库」**，直接整段拉黑有实际风险。

先看粒度分布（2026-12-06 实测）：

| 粒度 | 条数 | 覆盖地址 | 占比 |
|---|---|---|---|
| /8–/15 | 478 | 2.01 亿 | 76% |
| /16–/20 | 2,158 | 5,949 万 | 22% |
| /21–/23 | 2,638 | 270 万 | 1% |
| /24 及更细 | 3,634 | 80 万 | 0.3% |

一条 `/10` 就是 419 万个地址。把 `44.192.0.0/10` 这类段直接加进防火墙，等于一次封掉四百万个 IP，正常业务会一起遭殃。

推荐做法：

1. **优先用精确档**（`/24` 及更细）做 ipset，规则三千多条，哈希匹配性能没有压力。
2. **判定 + 限流**比直接封更稳：来自库内 IP 的请求触发人机验证或频率限制，而不是拉黑。
3. **别封 Cloudflare**：大量正常用户流量经过 CDN 边缘节点，封了会把真实访客一起挡在门外。
4. **认清楚它的边界**：住宅代理、秒拨 IP、被入侵的普通家用主机都不在这个库里，纯 IP 黑名单挡不住这类攻击。

ipset 用法示例：

```bash
ipset create idcip hash:net family inet hashsize 8192 maxelem 65536
while read c; do ipset add idcip "$c" 2>/dev/null; done < block-cidr-24-ipv4.txt
iptables -I INPUT -m set --match-set idcip src -j DROP
```

## 三路口径的差别（实测）

| 口径 | 能抓到 | 抓不到 | 典型例子 |
|---|---|---|---|
| BGP 公告 | 当前真的在路由的段 | 登记在厂商名下、但由 ISP 代播的段 | 优刻得 `106.75.0.0/16` 现在不是 AS135377 在播 |
| 官方公示 | 厂商自报的服务段，最准 | 只覆盖自报范围 | AWS 官方并集 1,761 条 / 102,116,269 地址 |
| RIR 归属 | 登记归属，含代播段和历史段 | 已转让、已停用的旧段 | `74.52.0.0/14` 原 SoftLayer，现归 IPXO |

对 `axpwx/IP-Data` 实测（2026-12-05）：上游 88.5% 被纯 BGP 版覆盖。加 `--with-rir` 后：

| 厂商 | 覆盖上游比例（纯 BGP → 加 RIR） |
|---|---|
| ucloud | 0% → 98.1% |
| jdcloud | 8.9% → 100% |
| baidu | 95.3% → 100% |
| huawei | 92.6% → 93.0% |

另注：上游 `all-cidr-ipv4.txt` 有 7,837 段 / 2.536 亿地址，但它自己 15 个厂商文件的并集只有 3,151 段 / 2.264 亿。**多出的 4,920 段 / 3,134 万属于没有单独列文件的 IDC**，所以「全量」不能按厂商条数直接对齐比较。

## 加新厂商

改 `PROVIDERS` 字典加一条，再决定要不要进 `TIER` 表：

```python
"mysite": {
    "asn": [12345, 67890],          # 种子 ASN
    "kw": ["mysite", "my site"],    # --discover 关键词（可选）
    "official": "aws",              # 有官方 JSON 时填 OFFICIAL 里的函数名（可选）
},
```

有官方清单的，把它加进 `TIER` 标成 `official`；想只用官方清单不吃路由，再把它加进 `OFFICIAL_ONLY`。

ASN 查法：`https://bgp.he.net/search?search[search]=厂商名`，或 `python idcip.py --discover --providers mysite` 看能捞出什么。

## 已知局限

- **路由推断档天生带杂质**：腾讯云用的 AS45090 是整个腾讯的 AS，微信、QQ、视频业务都在里面，公开数据里没有区分，所以腾讯云那一栏必然掺着自营业务段。做风控时别当精确白名单用。
- **国内云 ASN 覆盖不全**：京东云、金山云自建段很少，量大的是第三方 IDC 转售，不在其 AS 里。
- **Vultr 的 v6 条数虚高**：AS20473 公告大量 /48、/64 碎片，合并后仍偏多，属正常现象。
- **Azure 走 `latest` 别名**：微软换了下载链接就得改 `AZURE_URL`。
- **`--with-rir` 单次检索上限约 50 个对象**：华为这类注册对象上百条的厂商会被截断，`116.63.0.0/16` 就没抓到（它的 netname 确实是 HWCSNET）。补的办法是拆更细的关键词分次查，或拿上游数据反查缺口后手工核对。
- **whois 口径会混进同集团非云业务**：京东 `JDCOM` 名下除云还有电商、CDN，补齐后 65.7 万地址，比上游的 13.3 万多 5 倍。
- **ARIN 无法按名字检索**：其 REST `nets;q=` 只按 handle 精确匹配，按名字搜返回 200 但空结果，所以只接了 APNIC。
- **没有历史版本**：线上永远只有最新一份。要 diff 自己另存或用 git 提交。

## 部署

见 [部署清单.md](部署清单.md)。简述：GitHub Actions 每天定时跑脚本 → 打包 → 用 API Token 推到 EdgeOne Makers，不经过任何自有服务器。