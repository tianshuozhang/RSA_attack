#!/usr/bin/env python3
"""Benchmark: Partial Key Exposure attack (pure Python).
网格: scenario x N bits x known_frac x e x seeds。
每个组合独立子进程运行 — 隔离 sympy/fpylll 全局状态（参考 bench_bd.py）。
场景 A (MSB): 小 e, t=18 未知位 (已知 ~1-18/n); 及 0.5 演示（预期失败）。
场景 B (LSB): e ∈ {3, 65537}, known_frac ∈ {0.5, 0.35}。
结果存 bench_pke_results.json。"""
import sys, time, json, statistics
import subprocess

BASE = "/mnt/shared_data_1/home_new/zhangtianshuo/rsa_attack"

WORKER = r'''
import sys, time, json
sys.path.insert(0, "{base}")
from partial_key_exposure import gen_pke_case, pke_msb, pke_lsb
mode, bits, e, frac, seed = {args}
N, e_v, d, p, q, leak, t = gen_pke_case(bits, e, frac, seed=seed, mode=mode)
t0 = time.time()
if mode == "msb":
    p_rec, q_rec = pke_msb(N, e_v, leak, t)
else:
    p_rec, q_rec = pke_lsb(N, e_v, leak, t)
dt = time.time() - t0
ok = (p_rec in (p, q)) if p_rec else False
print(json.dumps(dict(ok=ok, time=round(dt, 2))))
'''.replace("{base}", BASE)


def run_one(mode, bits, e, frac, seed, timeout=1200):
    code = WORKER.replace("{args}", repr((mode, bits, e, frac, seed)))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                         text=True, timeout=timeout)
    line = out.stdout.strip().splitlines()[-1]
    return json.loads(line)


SEEDS = [1, 2, 3]
results = []

def sweep(mode, bits, e, frac, label):
    times, ok = [], 0
    for seed in SEEDS:
        try:
            r = run_one(mode, bits, e, frac, seed)
        except Exception as ex:
            r = dict(ok=False, time=-1)
        times.append(r["time"])
        ok += r["ok"]
        results.append(dict(mode=mode, bits=bits, e=e, frac=frac, seed=seed,
                            ok=r["ok"], time=r["time"]))
    print(f"[{label}] N={bits}b e={e} {mode} frac={frac}: "
          f"{ok}/{len(SEEDS)} success, median {statistics.median(times):.2f}s",
          flush=True)

print("=== Scenario A: MSB of d (small e, t=18) ===")
for e in [3, 5, 17]:
    for bits in [512, 1024]:
        frac = round(1 - 18.0 / bits, 4)
        sweep("msb", bits, e, frac, "MSB-t18")

print("=== Scenario B: LSB of d (e=3: 50%/35%; e=65537: 50% via shallow prefilter) ===")
for e in [3]:
    for bits in [512, 1024]:
        for frac in [0.5, 0.35]:
            sweep("lsb", bits, e, frac, "LSB")
sweep("lsb", 512, 65537, 0.5, "LSB-e65537")
# 1024b e=65537: 单次实测 ~69s 可行但 3-seed 网格偶发超时(worker 1200s) — 记录在 experiment_log

with open(f"{BASE}/bench_pke_results.json", "w") as f:
    json.dump(results, f, indent=1)
print("saved bench_pke_results.json")
