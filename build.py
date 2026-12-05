"""把 web/ 和 out/ 组装成可直接部署的 dist/ 目录。

用法：python build.py
前提：先跑过 python idcip.py --with-rir --web --out out
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
OUT = ROOT / "out"
DIST = ROOT / "dist"


def main() -> int:
    if not (OUT / "provider").is_dir():
        print("找不到 out/provider，请先运行：python idcip.py --with-rir --web --out out")
        return 1
    if not (WEB / "index.html").is_file():
        print("找不到 web/index.html，站点文件缺失")
        return 1

    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()

    # 1. 站点静态文件（跳过已弃用的 Tailwind CDN 本地副本）
    for item in WEB.iterdir():
        if not item.is_file() or item.name == "3.4.17.js":
            continue
        shutil.copy2(item, DIST / item.name)

    # 2. 分厂商数据
    shutil.copytree(OUT / "provider", DIST / "provider")

    # 3. 全量列表放进 provider/，与旧站点路径保持一致
    for name in ("all-cidr-ipv4.txt", "all-cidr-ipv6.txt"):
        src = OUT / name
        if src.is_file():
            shutil.copy2(src, DIST / "provider" / name)

    # 4. 前端索引与时间配置
    for name in ("ipdb.json", "update-config"):
        src = OUT / name
        if src.is_file():
            shutil.copy2(src, DIST / name)
        else:
            print(f"缺少 {name}，前端查询会不可用")

    # 5. 分级黑名单
    blk = OUT / "block"
    if blk.is_dir():
        shutil.copytree(blk, DIST / "block")
    else:
        print("缺少 out/block，黑名单下载区会不可用")

    files = [p for p in DIST.rglob("*") if p.is_file()]
    total = sum(p.stat().st_size for p in files)
    data_files = len(list((DIST / "provider").glob("*.txt")))
    print(f"dist 就绪：{len(files)} 个文件，其中数据文件 {data_files} 个")
    print(f"总体积：{total / 1024 / 1024:.2f} MB")
    print(f"路径：{DIST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())