#!/usr/bin/env python3
"""Benchmark: Boneh-Durfee attack (Herrmann-May variant, pure Python).
网格: N bits x delta(逼近理论边界 0.292) x seeds。
每个 (bits, delta) 组在独立子进程运行 — 隔离 sympy/fpylll 全局状态
（观察到同进程跨组存在状态污染导致假阴性）。"""
import sys, time, json, statistics
import subprocess
BASE = "/mnt/shared_data_1/home_new/zhangtianshuo/rsa_attack"

WORKER = r'''
import sys, time, json
sys.path.insert(0, "{base}")
from boneh_durfee import gen_bd_case, boneh_durfee
bits, delta, mm, tt, seed = {args}
N, e, d_true, p, q = gen_bd_case(bits, delta, seed=seed)
t0 = time.time()
p_rec, q_rec = boneh_durfee(e, N, delta, mm=mm, tt=tt)
dt = time.time() - t0
ok = (p_rec in (p, q)) if p_rec else False
print(json.dumps(dict(ok=ok, time=round(dt, 2))))
'''.replace("{base}", BASE)


def run_one(bits, delta, mm, tt, seed):
    code = WORKER.replace("{args}", repr((bits, delta, mm, tt, seed)))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=900)
    line = out.stdout.strip().splitlines()[-1]
    return json.loads(line)


BITS = [512, 1024]
DELTAS = [0.20, 0.25, 0.27]
SEEDS = [1, 2, 3]

results = []
for bits in BITS:
    for delta in DELTAS:
        if delta <= 0.25:
            mm, tt = 3, 1
        elif delta <= 0.26:
            mm, tt = 4, 2
        else:
            mm, tt = 6, 3
        times, ok = [], 0
        for seed in SEEDS:
            r = run_one(bits, delta, mm, tt, seed)
            times.append(r["time"])
            ok += r["ok"]
            results.append(dict(bits=bits, delta=delta, seed=seed, m=mm, t=tt,
                                ok=r["ok"], time=r["time"]))
        print(f"N={bits}b delta={delta}: {ok}/{len(SEEDS)} success, "
              f"median {statistics.median(times):.2f}s", flush=True)

with open(f"{BASE}/bench_bd_results.json", "w") as f:
    json.dump(results, f, indent=1)
print("saved bench_bd_results.json")
