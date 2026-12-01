#!/usr/bin/env python3
"""Benchmark: Heninger-Shacham bit-level key recovery (dual-constraint version).
网格: key size x leak rate x seeds, 子进程隔离。"""
import sys, time, json, statistics
import subprocess
BASE = "/mnt/shared_data_1/home_new/zhangtianshuo/rsa_attack"

WORKER = r'''
import sys, time, json
sys.path.insert(0, "{base}")
from heninger_shacham import gen_hs_case, heninger_shacham
bits, leak, seed = {args}
t0 = time.time()
N, e, p, q, known, nbits = gen_hs_case(bits, leak, seed=seed)
beam = 20000 if bits <= 512 else 200000
p_rec, q_rec = heninger_shacham(N, e, known, nbits, beam=beam)
dt = time.time() - t0
ok = (p_rec == p and q_rec == q) if p_rec else False
print(json.dumps(dict(ok=ok, time=round(dt, 2))))
'''.replace("{base}", BASE)


def run_one(bits, leak, seed):
    code = WORKER.replace("{args}", repr((bits, leak, seed)))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=600)
    return json.loads(out.stdout.strip().splitlines()[-1])


BITS = [512, 1024]
LEAKS = [0.6, 0.5]
SEEDS = [1, 2, 3]

results = []
for bits in BITS:
    for leak in LEAKS:
        times, ok = [], 0
        for seed in SEEDS:
            r = run_one(bits, leak, seed)
            times.append(r["time"])
            ok += r["ok"]
            results.append(dict(bits=bits, leak=leak, seed=seed, ok=r["ok"], time=r["time"]))
        print(f"N={bits}b leak={leak}: {ok}/{len(SEEDS)} success, "
              f"median {statistics.median(times):.2f}s", flush=True)

with open(f"{BASE}/bench_hs_results.json", "w") as f:
    json.dump(results, f, indent=1)
print("saved bench_hs_results.json")
