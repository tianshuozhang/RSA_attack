#!/usr/bin/env python3
"""Benchmark: our implementations vs RsaCtfTool baseline (相同用例, 相同机器)。

用例类型（我方已有攻击对应 RsaCtfTool 的攻击面）:
1. known-high-bits of p  (Coppersmith)  → rsactftool --p-high --p-unknown-bits
2. small d               (Wiener 类, e 大) → rsactftool wiener 攻击
3. Boneh-Durfee 用例     → rsactftool 的 boneh_durfee 需要 sage — 记录为 N/A
"""
import sys, time, json, subprocess, statistics
BASE = "/mnt/shared_data_1/home_new/zhangtianshuo/rsa_attack"
RSACTF = f"{BASE}/RsaCtfTool-master"

# 生成用例 + 我们的实现计时（子进程隔离）
OURS = r'''
import sys, time, json
sys.path.insert(0, "{base}")
kind, bits, seed = {args}
from coppersmith_high_bits import gen_case, coppersmith_high_bits_auto
from boneh_durfee import gen_bd_case, boneh_durfee
from partial_key_exposure import gen_pke_case, pke_lsb

t0 = time.time(); res = None; ok = False
if kind == "highbits":
    N, p, q, P0, ub = gen_case(bits, 0.55, seed=seed)
    (p_rec, _), m = coppersmith_high_bits_auto(N, P0, 1 << ub)
    ok = p_rec in (p, q)
elif kind == "smalld":
    N, e, d, p, q = gen_bd_case(bits, 0.20, seed=seed)
    p_rec, _ = boneh_durfee(e, N, 0.20, mm=3, tt=1)
    ok = p_rec in (p, q)
elif kind == "lsb_d":
    N, e, d, p, q, dlsb, t = gen_pke_case(bits, 3, 0.5, seed=seed, mode="lsb")
    p_rec, _ = pke_lsb(N, e, dlsb, t)
    ok = p_rec in (p, q)
print(json.dumps(dict(ok=ok, time=round(time.time() - t0, 2))))
'''.replace("{base}", BASE)


def run_ours(kind, bits, seed):
    code = OURS.replace("{args}", repr((kind, bits, seed)))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=900)
    return json.loads(out.stdout.strip().splitlines()[-1])


def run_rsactftool(kind, bits, seed):
    """生成用例写临时文件, 调 RsaCtfTool CLI 计时。"""
    gen = r'''
import sys
sys.path.insert(0, "{base}"
'''.replace("{base}", BASE)
    # 用例参数内嵌生成（复用我们的 gen）
    if kind == "highbits":
        pre = r'''
import sys; sys.path.insert(0, "{base}")
from coppersmith_high_bits import gen_case
N, p, q, P0, ub = gen_case({bits}, 0.55, seed={seed})
print(N, p, P0, ub)
'''.replace("{base}", BASE).replace("{bits}", str(bits)).replace("{seed}", str(seed))
        out = subprocess.run([sys.executable, "-c", pre], capture_output=True, text=True)
        N, p, P0, ub = out.stdout.split()
        N, P0, ub = int(N), int(P0), int(ub)
        # RsaCtfTool: --p-high 0.55 需要它对 N 估计 — 用 --p-high <hex/msb> 语义: 官方用
        # --p-high <bit string>? 查其 README: --p-high 提供已知高位(十六进制), --p-unknown-bits 未知位数
        cmd = [sys.executable, "-m", "RsaCtfTool", "-n", str(N), "-e", "65537",
               "--p-high", hex(P0), "--p-unknown-bits", str(ub), "--attack",
               "partial_p", "--timeout", "300"]
    elif kind == "smalld":
        pre = r'''
import sys; sys.path.insert(0, "{base}")
from boneh_durfee import gen_bd_case
N, e, d, p, q = gen_bd_case({bits}, 0.20, seed={seed})
print(N, e, p, q, d)
'''.replace("{base}", BASE).replace("{bits}", str(bits)).replace("{seed}", str(seed))
        out = subprocess.run([sys.executable, "-c", pre], capture_output=True, text=True)
        N, e, p, q, d = out.stdout.split()
        N, e = int(N), int(e)
        cmd = [sys.executable, "-m", "RsaCtfTool", "-n", str(N), "-e", str(e),
               "--attack", "wiener", "--timeout", "300"]
    elif kind == "lsb_d":
        pre = r'''
import sys; sys.path.insert(0, "{base}")
from partial_key_exposure import gen_pke_case
N, e, d, p, q, dlsb, t = gen_pke_case({bits}, 3, 0.5, seed={seed}, mode="lsb")
print(N, e, dlsb, t)
'''.replace("{base}", BASE).replace("{bits}", str(bits)).replace("{seed}", str(seed))
        out = subprocess.run([sys.executable, "-c", pre], capture_output=True, text=True)
        N, e, dlsb, t = out.stdout.split()
        N, e, dlsb, t = int(N), int(e), int(dlsb), int(t)
        cmd = [sys.executable, "-m", "RsaCtfTool", "-n", str(N), "-e", str(e),
               "--d-known-bits", hex(dlsb), "--attack", "partial_d", "--timeout", "300"]
    t0 = time.time()
    out = subprocess.run(cmd, capture_output=True, text=True,
                         timeout=320, cwd=RSACTF,
                         env={"PYTHONPATH": "src", "PATH": "/usr/bin:/bin", "HOME": "/mnt/shared_data_1/home_new/zhangtianshuo"})
    dt = time.time() - t0
    combined = out.stdout + out.stderr   # RsaCtfTool 的日志走 stderr (logging)
    ok = ("Attack success" in combined or "found factors" in combined
          or "Success" in combined)
    sage_blocked = "sage binary is not installed" in combined
    return dict(ok=ok, time=round(dt, 2), sage_blocked=sage_blocked), combined[-300:], cmd


if __name__ == "__main__":
    results = []
    for kind, bits, seeds in [("highbits", 512, [1, 2, 3]),
                              ("highbits", 1024, [1, 2, 3]),
                              ("smalld", 512, [1, 2, 3]),
                              ("lsb_d", 512, [1, 2, 3])]:
        for seed in seeds:
            r_ours = run_ours(kind, bits, seed)
            r_base, tail, cmd = run_rsactftool(kind, bits, seed)
            results.append(dict(kind=kind, bits=bits, seed=seed,
                                ours_ok=r_ours["ok"], ours_time=r_ours["time"],
                                base_ok=r_base["ok"], base_time=r_base["time"],
                                base_sage_blocked=r_base.get("sage_blocked", False)))
            print(f"{kind}/{bits}b/seed{seed}: ours={r_ours['ok']}({r_ours['time']}s) "
                  f"base={r_base['ok']}({r_base['time']}s"
                  f"{' SAGE-BLOCKED' if r_base.get('sage_blocked') else ''})", flush=True)
            if not r_base["ok"]:
                print(f"  base tail: {tail[:120]}", flush=True)
    with open(f"{BASE}/bench_vs_base_results.json", "w") as f:
        json.dump(results, f, indent=1)
    print("saved bench_vs_base_results.json")
