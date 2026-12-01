#!/usr/bin/env python3
"""Benchmark: ROCA attack at 512/1024-bit (parameterized primorial M).
子进程隔离（同 bench_roca 模板）。"""
import sys, time, json, statistics
import subprocess

BASE = "/mnt/shared_data_1/home_new/zhangtianshuo/rsa_attack"

WORKER = r'''
import sys, time, json
sys.path.insert(0, "{base}")
from roca2 import gen_roca_case2, roca_attack2
n_bits, seed = {args}
t0 = time.time()
N, p, q, M, a_p, a_q, k_p, k_q = gen_roca_case2(n_bits, seed=seed)
gen_dt = time.time() - t0
t1 = time.time()
res = roca_attack2(N, M, a_max=1 << 12, verbose=False)
atk_dt = time.time() - t1
ok = (res is not None and res[0] in (p, q))
print(json.dumps(dict(ok=ok, a_found=res[2] if res else None,
                      lll_rounds=res[3] if res else 0,
                      gen_time=round(gen_dt, 1), atk_time=round(atk_dt, 1))))
'''.replace("{base}", BASE)


def run_one(n_bits, seed, timeout=2400):
    code = WORKER.replace("{args}", repr((n_bits, seed)))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                         text=True, timeout=timeout)
    return json.loads(out.stdout.strip().splitlines()[-1])


results = []
for n_bits in [512, 1024]:
    times, oks = [], 0
    for seed in [1, 2, 3]:
        try:
            r = run_one(n_bits, seed)
        except Exception:
            r = dict(ok=False, atk_time=-1)
        oks += r["ok"]
        times.append(r["atk_time"])
        results.append(dict(bits=n_bits, seed=seed, ok=r["ok"],
                            a_found=r.get("a_found"), lll=r.get("lll_rounds"),
                            atk_time=r.get("atk_time")))
        print(f"N={n_bits}b seed={seed}: ok={r['ok']} a={r.get('a_found')} "
              f"lll={r.get('lll_rounds')} {r.get('atk_time')}s", flush=True)
    print(f"N={n_bits}b: {oks}/3 success, median {statistics.median(times):.0f}s",
          flush=True)

with open(f"{BASE}/bench_roca2_results.json", "w") as f:
    json.dump(results, f, indent=1)
print("saved bench_roca2_results.json")
