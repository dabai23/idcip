#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模拟前端最长前缀匹配，验证 ipdb.json 可用。"""
import json
import time

db = json.load(open("out/ipdb.json", encoding="utf-8"))
provs = db["providers"]

items = []
for cidr, idx in db["v4"]:
    base, ln = cidr.split("/")
    ln = int(ln)
    parts = [int(x) for x in base.split(".")]
    net = (parts[0] << 24) | (parts[1] << 16) | (parts[2] << 8) | parts[3]
    items.append((ln, net, idx))
items.sort(key=lambda x: -x[0])          # 前缀长的先试，保证最长匹配

def to_int(ip):
    p = [int(x) for x in ip.split(".")]
    return (p[0] << 24) | (p[1] << 16) | (p[2] << 8) | p[3]

def lookup(ip):
    v = to_int(ip)
    for ln, net, idx in items:
        if (v >> (32 - ln)) == (net >> (32 - ln)):
            return provs[idx]["name"]
    return None

tests = ["117.50.0.1", "47.96.0.1", "3.5.140.1", "45.32.1.1", "95.216.0.1",
         "1.1.1.1", "106.75.0.1", "8.8.8.8", "114.114.114.114"]
t0 = time.time()
for ip in tests:
    print(f"{ip:<18} -> {lookup(ip)}")
print(f"\n9 次查询耗时 {int((time.time()-t0)*1000)}ms（样本 {len(items)} 段）")
print("ipdb.json 大小", len(open('out/ipdb.json','rb').read()), "字节")