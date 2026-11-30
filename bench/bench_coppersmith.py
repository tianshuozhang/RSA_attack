#!/usr/bin/env python3
"""Benchmark: Coppersmith high-bits attack. 在 NCS 上运行。
网格: N bits x known fraction x seeds. 记录成功率 / 时间 / m。"""
import sys, time, json, statistics
sys.path.insert(0, "/mnt/shared_data_1/home_new/zhangtianshuo/rsa_attack")
from coppersmith_high_bits import gen_case, coppersmith_high_bits_auto

BITS = [256, 512, 1024]
FRACS = [0.60, 0.55, 0.52]
SEEDS = [1, 2, 3]

results = []
for bits in BITS:
    for frac in FRACS:
        times, ok = [], 0
        for seed in SEEDS:
            N, p, q, P0, ub = gen_case(bits, frac, seed=seed)
            t0 = time.time()
            (p_rec, _), m_used = coppersmith_high_bits_auto(N, P0, 1 << ub)
            dt = time.time() - t0
            times.append(dt)
            success = p_rec in (p, q)
            ok += success
            results.append(dict(bits=bits, frac=frac, seed=seed,
                                ok=success, m=m_used, time=round(dt, 2)))
        print(f"N={bits}b high={int(frac*100)}%: "
              f"{ok}/{len(SEEDS)} success, median {statistics.median(times):.2f}s")

with open("/mnt/shared_data_1/home_new/zhangtianshuo/rsa_attack/bench_results.json", "w") as f:
    json.dump(results, f, indent=1)
print("saved bench_results.json")
