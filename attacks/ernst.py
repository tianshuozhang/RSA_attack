#!/usr/bin/env python3
"""
Ernst et al. 格方法 — 大 e 场景 MSB of d 泄露攻击的复现研究。

【2026-12-01 复现结论（诚实记录）】

场景: e = 65537, 已知 d 的 MSB（d = d0 + r, r < 2^t）。

1. **t <= ~22（高泄露率, 已知 ~1-22/n）**: 无需格。pke_msb 的 k 枚举 +
   φ 区间交集路线天然支持任意 e（包括 65537）——实测 512/1024-bit 均 0.1s
   成功（此前 partial_key_exposure.py 文档写"小 e only"是错的, 实际限制
   是 t 的位数而非 e; 已修正文档）。本模块的 ernst_msb 直接委托该路线。

2. **t = n/2（50% 泄露, Ernst 论文主场景）**: 需要格。数值推导:
      e·d - 1 = k·φ,  φ = N+1-s
      → k·(s-1) + e·r ≡ 1 - e·d0 (mod N)   [N+1 ≡ 1 mod N]
      左侧 w = k(s-1) + e·r 是模 N 小数（50% 泄露时 < 2^{n/2+20} << N）
      → w = (1 - e·d0) mod N 可直接算出!
   但 w 的三元分解 (k, s, r) 是**三元线性小根问题**——Ernst 论文用
   "unravel linearization" 的三变量 Coppersmith 格求解。BD 型格不可行
   （BD 界要求 XX < e^0.292 ≈ 2^5, 但 2k ~ 2^16 装不下）。
   该三变量格实现量 ~ BD 的 2 倍（y-shift 结构更复杂）, 未在本时间盒完成。

   【已验证的洞察】w 可直接计算这一步是攻击的"免费信息"——任何后续
   实现（含三变量格）都应从 w 出发而非从 d0 出发, 格的根界因此收紧一半。
"""
from math import gcd, isqrt


def ernst_msb(N: int, e: int, d0: int, t: int):
    """已知 d 的 MSB（d = d0 + r, r < 2^t）。任意 e。
    t <= 22: k 枚举快速路径（委托 pke_msb 逻辑）。
    t > 22: 需三变量格（未实现, 返回 (0,0)）——见模块 docstring。"""
    if t <= 22:
        from partial_key_exposure import pke_msb
        return pke_msb(N, e, d0, t)
    return 0, 0


def ernst_w_recovery(N: int, e: int, d0: int):
    """Ernst 场景的"免费信息"演示: 返回 w = k(s-1) + e·r (mod N)。
    w 是三元小根载体——三变量格的输入。验证用（真值检验见 __main__）。"""
    return (1 - e * d0) % N


def gen_ernst_case(n_bits: int, e: int = 65537, frac: float = 0.5, seed: int = 1):
    import random
    rng = random.Random(seed)
    from gmpy2 import mpz, next_prime, invert, gcd as ggcd
    half = n_bits // 2
    while True:
        p = int(next_prime(mpz(rng.getrandbits(half)) | (1 << (half - 1))))
        q = int(next_prime(mpz(rng.getrandbits(half)) | (1 << (half - 1))))
        phi = (p - 1) * (q - 1)
        if ggcd(mpz(e), mpz(phi)) == 1:
            break
    N = p * q
    d = int(invert(mpz(e), mpz(phi)))
    n_d = d.bit_length()
    known = int(n_d * frac)
    t = n_d - known
    d0 = (d >> t) << t
    return N, e, d, p, q, d0, t


if __name__ == "__main__":
    print("=== 场景 1: t<=22 快速路径 (任意 e, 委托 pke_msb) ===")
    import time
    for bits in [512, 1024]:
        for t_fixed in [18, 20]:
            N, e, d, p, q, d0, t = gen_ernst_case(bits, e=65537, frac=0.999, seed=42)
            d0_f = (d >> t_fixed) << t_fixed
            t0 = time.time()
            p_rec, q_rec = ernst_msb(N, e, d0_f, t_fixed)
            ok = p_rec in (p, q) if p_rec else False
            print(f"N={bits}b e=65537 t={t_fixed}: recovered={ok} "
                  f"time={time.time()-t0:.1f}s")
    print("=== 场景 2: w 恢复验证（三变量格的输入, 免费信息演示）===")
    N, e, d, p, q, d0, t = gen_ernst_case(512, e=65537, frac=0.5, seed=42)
    w = ernst_w_recovery(N, e, d0)
    phi = (p - 1) * (q - 1)
    k = (e * d - 1) // phi
    r = d - d0
    s = p + q
    w_true = k * (s - 1) + e * r
    print(f"w == k(s-1)+e·r: {w == w_true}  (k={k.bit_length()}b, "
          f"s={s.bit_length()}b, r={r.bit_length()}b, w={w.bit_length()}b)")
    print("=== 场景 3: 50% MSB 三变量格 — 未实现（见模块 docstring 分析）===")
