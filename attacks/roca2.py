#!/usr/bin/env python3
"""
ROCA attack extension to 1024/2048-bit moduli (parameterized primorial M).

参数推导（决定成败的核心，512-bit 版本见 attacks/roca.py）:

  ROCA 素数 p = k*M + (65537^a mod M)，p 是 n/2 位，M 是 primorial。
  Coppersmith (Howgrave-Graham, beta=0.5) 可恢复的未知 k 上界 ~ N^(1/4) = 2^(n/4)。

  512-bit:  M ≈ 2^161 → k 空间 2^(256-161) = 2^95 << 2^128 ✓（m=4 秒解，已验证）
  1024-bit: 若沿用 M=2^161, k 空间 2^(512-161) = 2^351 >> 2^256 ✗ 必败。
            需 M ≈ 2^270 → k 空间 2^(512-270) = 2^242 < 2^256 ✓（余量 2^14）
  2048-bit: 需 M ≈ 2^535 → k 空间 2^(1024-535) = 2^489 < 2^512 ✓（余量 2^23）

  M 的位数选择: M_BITS = {512:161, 1024:270, 2048:535}（make_primorial 按位
  数累乘小素数，2^270 ≈ 前 54 个素数之积）。X（k 界）取 p_bits - M_bits 位（slack=0），
  仍 < N^(1/4)，靠 coppersmith_roca_auto 的 m 序列（4,6,...,m_max）补偿 ε 损失。

剪枝不变: N mod M = 65537^(a+b) mod M，仍用 {65537^c mod M} 集合快筛。
a 枚举量: M 变大后 65537^a mod M 的周期/碰撞结构改变，但 c=a+b 候选集合
机制不受影响（生成侧 a ∈ [0, 64)，攻击侧 a ∈ [0, 2^12) 覆盖真实 a）。

预期行为（未在本机验证——本机无 gmpy2/fpylll 执行环境，需在 NCS 验证）:
  - 512-bit 回归不劣化（相同参数走原路径逻辑）
  - 1024-bit: a 命中轮数 ~ 真实 a（<64），每轮 Coppersmith 因数值位宽 ×2
    预计 ~2× 于 512-bit 的 ~5s/轮 → 总时间 ~10 分钟量级可期
  - 2048-bit: 每轮再 ×2~4，若单轮 LLL 耗时超预期，调低 m_max 起点或收窄 X

风险点（主会话在 NCS 验证清单）:
  1. 512-bit 回归（seed 同 roca.py __main__ 的 42）
  2. 1024-bit 成功率（3-5 seeds）与单轮耗时——若 m 需 >12 才命中，注意格维度
     增长是主要耗时项（见 docs/experiment_log.md: 耗时随格维度而非 N 规模）
  3. X 余量: 1024-bit 下 X = 2^250 vs 理论界 2^256，若 LLL 启发式不达界，
     可尝试把 roca_attack2 的 X 余量从 +8 收到 +4（更小的 X 更易命中）
"""
import time

from roca import (
    make_primorial,
    coppersmith_roca_auto,
)

# 各位宽对应的 primorial 位数（见模块 docstring 推导）
M_BITS = {512: 161, 1024: 270, 2048: 535}


def make_primorial_for(n_bits: int):
    """按模数位宽选 primorial 位数。返回 (M, primes)。"""
    if n_bits not in M_BITS:
        # 通用推导: M ≈ 2^(n/4 + 11) 使 k = 2^(n/2 - n/4 - 11) = 2^(n/4-11) < N^(1/4)
        m_bits = n_bits // 4 + 11
    else:
        m_bits = M_BITS[n_bits]
    return make_primorial(m_bits)


def roca_attack2(N: int, M: int, a_max: int = 1 << 12, m_max: int = 12,
                X_slack: int = 0, verbose: bool = False):
    """X_slack: 1024-bit 实测 LLL 启发式不达理论界, slack=0 (X = 2^(p_bits-M_bits))
    才能命中 (NCS 验证 2026-12-01: slack=+8 全 miss, slack=0 m=10 命中)。"""
    """枚举 a 的参数化 ROCA 攻击。返回 (p, q, a, LLL次数, 耗时) 或 None。

    与 roca.roca_attack 相同结构；X 显式按 p_bits - M_bits + X_slack 计算。
    """
    N = int(N); M = int(M)
    p_bits = N.bit_length() // 2
    m_b = M.bit_length()
    x_bits = max(p_bits - m_b + X_slack, 16)
    X = 1 << x_bits
    e = 65537
    # 剪枝集合: c = a+b（N mod M 必须是 65537 的幂 mod M）
    seen = set()
    x = 1
    for _ in range(a_max * 2 + 8):
        seen.add(x)
        x = x * e % M
    Nm = N % M
    if Nm not in seen:
        if verbose:
            print(f"[prune] N mod M not a power of 65537 mod M -> fail fast")
        return None
    t0 = time.time()
    lll_calls = 0
    for a in range(a_max):
        c = pow(e, a, M)
        lll_calls += 1
        p, m_used = coppersmith_roca_auto(N, c, M, X, m_max=m_max)
        if p:
            dt = time.time() - t0
            if verbose:
                print(f"[hit] a={a} m={m_used}")
            return p, N // p, a, lll_calls, dt
        if verbose and a % 8 == 0:
            print(f"  a={a} no hit ({time.time()-t0:.1f}s)", flush=True)
    return None


def gen_roca_case2(n_bits: int, seed: int = 1, M_bits: int = None,
                   a_max_gen: int = 64):
    """按 Infineon 生成器生成 ROCA 用例（复用 roca.py 逻辑，含 k 重试素数坑）。

    M_bits=None 时按 M_BITS 表自动选择。
    """
    import random
    if M_bits is None:
        M, _ = make_primorial_for(n_bits)
    else:
        from roca import make_primorial as _mp
        M, _ = _mp(M_bits)
    rng = random.Random(seed)
    half = n_bits // 2
    k_len = half - M.bit_length()

    def gen_prime():
        from gmpy2 import is_prime, mpz
        a = rng.randrange(a_max_gen)
        c = pow(65537, a, M)
        while True:
            k = rng.getrandbits(k_len) | (1 << (k_len - 1))
            p = k * M + c
            if is_prime(mpz(p)):
                return p, a, k

    p, a_p, k_p = gen_prime()
    q, a_q, k_q = gen_prime()
    N = p * q
    return N, p, q, M, a_p, a_q, k_p, k_q


if __name__ == "__main__":
    for n_bits in (512, 1024):
        t0 = time.time()
        N, p, q, M, a_p, a_q, k_p, k_q = gen_roca_case2(n_bits, seed=42)
        print(f"case: N={n_bits}-bit M={M.bit_length()}b a_p={a_p} a_q={a_q}")
        res = roca_attack2(N, M, a_max=1 << 12, verbose=True)
        dt = time.time() - t0
        if res:
            p_rec, q_rec, a_rec, calls, atk_dt = res
            ok = p_rec in (p, q)
            print(f"recovered={ok} a_found={a_rec} (true a_p={a_p}) "
                  f"LLL_rounds={calls} attack_time={atk_dt:.1f}s total={dt:.1f}s")
        else:
            print(f"FAILED total={dt:.1f}s")
