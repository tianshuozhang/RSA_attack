#!/usr/bin/env python3
"""Benchmark: ROCA attack. 每 (bits, seed) 独立子进程隔离（同 bench_bd.py 模板）。"""
import sys, time, json, statistics
import subprocess
BASE = "/home/tWX1553831"  # 占位，上传后用真实路径替换

WORKER = r'''
import sys, time, json
sys.path.insert(0, "{base}")
from roca import gen_roca_case, roca_attack
bits, seed = {args}
N, p, q, M, a_p, a_q, k_p, k_q = gen_roca_case(bits, seed=seed)
t0 = time.time()
res = roca_attack(N, M, a_max=1 << 12)
dt = time.time() - t0
if res:
    p_rec, q_rec, a_rec, calls, atk_dt = res
    ok = p_rec in (p, q)
    print(json.dumps(dict(ok=ok, a_true=a_p, a_found=a_rec, lll=calls, time=round(dt, 2))))
else:
    print(json.dumps(dict(ok=False, a_true=a_p, a_found=None, lll=0, time=round(dt, 2))))
'''.replace("{base}", BASE)


def run_one(bits, seed):
    code = WORKER.replace("{args}", repr((bits, seed)))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=3600)
    line = out.stdout.strip().splitlines()[-1]
    return json.loads(line)


BITS = [512]
SEEDS = [1, 2, 3, 4, 5]

results = []
for bits in BITS:
    times, oks, a_counts = [], 0, []
    for seed in SEEDS:
        r = run_one(bits, seed)
        times.append(r["time"])
        oks += r["ok"]
        a_counts.append(r["a_found"] if r["ok"] else None)
        results.append(dict(bits=bits, seed=seed, ok=r["ok"], a_true=r["a_true"],
                            a_found=r["a_found"], lll_rounds=r["lll"], time=r["time"]))
        print(f"N={bits}b seed={seed}: ok={r['ok']} a_found={r['a_found']} "
              f"(true {r['a_true']}) time={r['time']}s", flush=True)
    print(f"N={bits}b: {oks}/{len(SEEDS)} success, median {statistics.median(times):.2f}s", flush=True)

with open(f"{BASE}/bench_roca_results.json", "w") as f:
    json.dump(results, f, indent=1)
print("saved bench_roca_results.json")
