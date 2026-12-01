#!/usr/bin/env python3
"""
ROCA attack (Return of Coppersmith's Attack, 2017) — Infineon RSALib weak keys.

Infineon 素数: p = k*M + (65537^a mod M), M = primorial, k 小。
攻击: 枚举 a -> c = 65537^a mod M -> f(x) = c + M*x 模未知因子 p,
Coppersmith (Howgrave-Graham, beta=0.5) 恢复 k, p = c + M*k。

与 coppersmith_high_bits.py 的区别: f = [c, M]（非常数+1），幂运算同法泛化。
剪枝: N mod M 必须 ∈ {65537^c mod M}（c = a+b 合并枚举）。

依赖: gmpy2, fpylll, sympy。
"""
import time
from gmpy2 import mpz, next_prime


def _small_primes(count):
    out = []
    n = 2
    while len(out) < count:
        out.append(int(next_prime(mpz(n)) if n == 2 else n))
        n = out[-1] + 1
    return out


def make_primorial(target_bits: int):
    """取前若干素数乘积, 使 M ≈ 2^target_bits 量级。返回 (M, primes)."""
    M = 1
    pr = []
    n = 2
    while M.bit_length() < target_bits:
        p = int(next_prime(mpz(n)))
        pr.append(p)
        M *= p
        n = p + 1
    return M, pr


# ---------------- Coppersmith 泛化: f(x) = c + M*x ----------------

def _poly_mul(a, b):
    r = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            r[i + j] += x * y
    return r


def _poly_pow(a, n):
    r = [1]
    b = list(a)
    while n:
        if n & 1:
            r = _poly_mul(r, b)
        b = _poly_mul(b, b)
        n >>= 1
    return r


def _int_roots(poly, X=None):
    """整数多项式整数根（低次在前）。sympy ground_roots → 变号二分兜底。"""
    def eval_at(v):
        r = 0
        for c in reversed(poly):
            r = r * v + int(c)
        return r

    out = []
    try:
        import sympy
        xs = sympy.Symbol('x')
        ph = [int(c) for c in reversed(poly)]
        while ph and ph[-1] == 0:
            ph.pop()
        if ph:
            P = sympy.Poly(sum(int(c) * xs ** (len(ph) - 1 - i) for i, c in enumerate(ph)), xs)
            for rt, _ in sympy.Poly.ground_roots(P).items():
                if rt.is_integer:
                    out.append(int(rt))
    except Exception:
        pass
    if out:
        return list(set(out))
    if X:
        X = int(X)
        for lo_b, hi_b in ((0, X), (-X, 0)):
            lo, hi = lo_b, hi_b
            flo, fhi = eval_at(lo), eval_at(hi)
            if flo == 0:
                out.append(lo)
                continue
            if flo * fhi > 0:
                continue
            while hi - lo > 1:
                mid = (lo + hi) // 2
                fm = eval_at(mid)
                if fm == 0:
                    out.append(mid)
                    break
                if flo * fm < 0:
                    hi, fhi = mid, fm
                else:
                    lo, flo = mid, fm
    return list(set(out))


def coppersmith_roca(N: int, c: int, M: int, X: int, m: int = 12):
    """f(x) = c + M*x, 根 x0 = k, 0 <= k < X, p = c + M*k 整除 N。返回 p 或 None。
    先首一化: f' = x + c·M^{-1} mod N（模 N 同解），用标准 Howgrave-Graham 格。"""
    N = int(N); c = int(c); M = int(M); X = int(X)
    c_prime = c * pow(M, -1, N) % N   # f' = x + c' ≡ M^{-1}·f (mod N)
    f = [c_prime, 1]
    polys = []
    for i in range(m):
        fi = _poly_pow(f, i)
        polys.append([int(cc) * (N ** (m - i)) for cc in fi])
    fm = _poly_pow(f, m)
    for j in range(m):
        polys.append([0] * j + list(fm))
    dim = len(polys)
    deg = max(len(pp) for pp in polys)
    for pp in polys:
        while len(pp) < deg:
            pp.append(0)
        for k in range(deg):
            pp[k] = int(pp[k] * (X ** k))
    from fpylll import IntegerMatrix, LLL
    B = IntegerMatrix(dim, deg)
    for r in range(dim):
        for cidx in range(deg):
            B[r, cidx] = int(polys[r][cidx])
    LLL.reduction(B)
    for r in range(dim):
        coeffs = [B[r, cidx] for cidx in range(deg)]
        poly = []
        skip = False
        for k in range(deg):
            den = X ** k
            if coeffs[k] == 0:
                poly.append(0)
            elif coeffs[k] % den == 0:
                poly.append(coeffs[k] // den)
            else:
                skip = True
                break
        if skip or all(v == 0 for v in poly):
            continue
        for rt in _int_roots(poly, X=X):
            if rt >= 0:
                pp = c + M * int(rt)
                if pp > 1 and N % pp == 0:
                    return pp
    return None


def coppersmith_roca_auto(N, c, M, X, m_max=16):
    for m in range(4, m_max + 1, 2):
        p = coppersmith_roca(N, c, M, X, m=m)
        if p:
            return p, m
    return None, None


# ---------------- ROCA 主攻击 ----------------

def roca_attack(N: int, M: int, a_max: int = 1 << 12, m_max: int = 12,
                k_bound: int = None, verbose: bool = False):
    """枚举 a, 剪枝用 N mod M ∈ {65537^c}。返回 (p, q, a, LLL次数, 耗时) 或 None。"""
    N = int(N); M = int(M)
    p_bits = N.bit_length() // 2
    if k_bound is None:
        k_bound = 1 << max(p_bits - M.bit_length() + 8, 16)
    e = 65537
    # 剪枝集合: c = a+b
    valid = {}
    x, seen = 1, set()
    for c_i in range(a_max * 2 + 8):
        seen.add(x)
        valid[c_i] = x
        x = x * e % M
    Nm = N % M
    if Nm not in seen:
        if verbose:
            print(f"[prune] N mod M = {Nm} not a power of 65537 mod M -> fail fast")
        return None
    t0 = time.time()
    lll_calls = 0
    for a in range(a_max):
        c = pow(e, a, M)
        lll_calls += 1
        p, m_used = coppersmith_roca_auto(N, c, M, 1 << min(p_bits - M.bit_length() + 8, p_bits), m_max=m_max)
        if p:
            dt = time.time() - t0
            return p, N // p, a, lll_calls, dt
        if verbose and a % 8 == 0:
            print(f"  a={a} no hit ({time.time()-t0:.1f}s)")
    return None


# ---------------- 用例生成 ----------------

def gen_roca_case(n_bits: int, seed: int = 1, M_bits: int = 160,
                  a_max_gen: int = 64):
    """按 Infineon 生成器: p = k*M + 65537^a mod M（k 随机撑满 p）。"""
    import random
    rng = random.Random(seed)
    M, _ = make_primorial(M_bits)
    half = n_bits // 2
    k_len = half - M.bit_length()

    def gen_prime():
        from gmpy2 import is_prime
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
    t0 = time.time()
    N, p, q, M, a_p, a_q, k_p, k_q = gen_roca_case(512, seed=42)
    print(f"case: N=512-bit M={M.bit_length()}b a_p={a_p} a_q={a_q}")
    res = roca_attack(N, M, a_max=1 << 12, verbose=True)
    dt = time.time() - t0
    if res:
        p_rec, q_rec, a_rec, calls, atk_dt = res
        ok = p_rec in (p, q)
        print(f"recovered={ok} a_found={a_rec} (true a_p={a_p}) "
              f"LLL_rounds={calls} attack_time={atk_dt:.1f}s total={dt:.1f}s")
    else:
        print(f"FAILED total={dt:.1f}s")
