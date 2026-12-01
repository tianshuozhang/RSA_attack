#!/usr/bin/env python3
"""
Heninger-Shacham (2009) — RSA 私钥部分比特恢复攻击（双约束实现版）。

场景: 已知 RSA 素数 p, q 的随机若干比特（如冷启动内存残留 / 侧信道泄露）。
自低位向高位逐位分支定界, 每步检验:
  (1) p·q ≡ N (mod 2^{k+1})          — 乘法约束: 分支因子 4 → ~2
  (2) MSB 不等式: (p_partial+msb)·(q_partial+msb) ≤ N  — 高位剪枝
  (3) 泄露比特硬约束
剪枝评分: p+q 距 2√N 的偏差（真解最平衡）。

适用边界（重要）:
- 双约束版在 leak(p,q) ≥ ~50% 时高效收敛（512-bit 秒级）
- 更低泄露率下候选数呈 2^{(1-2·leak)·k} 增长 → 指数爆炸
- Heninger-Shacham 原文 0.27% 结果依赖 5 个约束方程 (p·q=N, e·d 方程,
  d_p, d_q CRT 方程) 联立, 将增长率压到 2^{0.011k} — 完整版为后续工作
  (见 docs/experiment_log.md 复现笔记)
"""
import time
from math import isqrt


def heninger_shacham(N, e, known, n_bits, beam=20000):
    """
    N, e: 公钥
    known: dict of dicts: 'p','q' -> {bit_index: bit}
    n_bits: p 的位数
    返回 (p, q) 或 (None, None)
    """
    N = int(N)
    kp = {int(a): v for a, v in known.get('p', {}).items()}
    kq = {int(a): v for a, v in known.get('q', {}).items()}
    if kp.get(0, 1) != 1 or kq.get(0, 1) != 1:
        return None, None

    msb = 1 << (n_bits - 1)
    candidates = [(1, 1)]
    for k in range(1, n_bits):
        mod = 1 << (k + 1)
        Nk = N % mod
        new_cands = []
        for (p, q) in candidates:
            for pb in (0, 1):
                if k in kp and kp[k] != pb:
                    continue
                np_ = p | (pb << k)
                for qb in (0, 1):
                    if k in kq and kq[k] != qb:
                        continue
                    nq = q | (qb << k)
                    if (np_ * nq) % mod != Nk:
                        continue
                    if k < n_bits - 1 and (np_ + msb) * (nq + msb) > N:
                        continue
                    new_cands.append((np_, nq))
        if not new_cands:
            return None, None
        if len(new_cands) > beam:
            tgt = 2 * isqrt(N)
            new_cands.sort(key=lambda t: abs((t[0] + t[1]) - tgt))
            new_cands = new_cands[:beam]
        candidates = new_cands
    for (p, q) in candidates:
        if p * q == N and p > 1:
            return p, q
    return None, None


def gen_hs_case(n_bits_key=512, leak_rate=0.5, seed=1):
    import random
    rng = random.Random(seed)
    from gmpy2 import mpz, next_prime, invert
    half = n_bits_key // 2
    p = int(next_prime(mpz(rng.getrandbits(half)) | (1 << (half - 1))))
    q = int(next_prime(mpz(rng.getrandbits(half)) | (1 << (half - 1))))
    N = p * q
    e = 65537
    known_p, known_q = {}, {}
    for i in range(half):
        if rng.random() < leak_rate:
            known_p[i] = (p >> i) & 1
        if rng.random() < leak_rate:
            known_q[i] = (q >> i) & 1
    known_p[0] = 1
    known_q[0] = 1
    return N, e, p, q, dict(p=known_p, q=known_q), half


if __name__ == "__main__":
    for leak in [0.6, 0.5, 0.45]:
        for seed in (42, 43):
            t0 = time.time()
            N, e, p, q, known, nbits = gen_hs_case(512, leak, seed=seed)
            p_rec, q_rec = heninger_shacham(N, e, known, nbits)
            ok = (p_rec == p and q_rec == q) if p_rec else False
            print(f"leak={leak} seed={seed}: recovered={ok} time={time.time()-t0:.2f}s")
