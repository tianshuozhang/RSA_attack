#!/usr/bin/env python3
"""
Coppersmith 单变量攻击（Howgrave-Graham）— 已知 p 的高位比特分解 N。
依赖: gmpy2, fpylll, sympy, mpmath（NCS 内部镜像可装）。

格（三角）: 行 i = N^{m-i} * f(x)^i (0<=i<m), 外加 f^m 的 x^j 移位 (0<=j<t=m)。
X^k 系数归一化 → LLL → 行多项式整数根提取 → p = P0 + root。
理论边界: 未知位 < N^{1/4}（需要足够的 m 弥补 epsilon 损失）。
"""
import time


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
    """整数多项式的整数根。poly 低次在前。
    策略: sympy ground_roots（常数项小时快）→ 二分兜底（根在 ±X 内孤立时）。"""
    def eval_at(v):
        r = 0
        for c in reversed(poly):
            r = r * v + int(c)
        return r

    out = []
    try:
        import sympy
        xs = sympy.Symbol('x')
        poly_hi = [int(c) for c in reversed(poly)]
        while poly_hi and poly_hi[-1] == 0:
            poly_hi.pop()
        if poly_hi:
            P = sympy.Poly(sum(int(c) * xs ** (len(poly_hi) - 1 - i) for i, c in enumerate(poly_hi)), xs)
            for rt, _ in sympy.Poly.ground_roots(P).items():
                if rt.is_integer:
                    out.append(int(rt))
    except Exception:
        pass
    if out:
        return list(set(out))
    # 二分兜底: 根在 [-X, X]
    if X:
        X = int(X)
        for lo_bound, hi_bound in ((0, X), (-X, 0)):
            lo, hi = lo_bound, hi_bound
            flo, fhi = eval_at(lo), eval_at(hi)
            if flo == 0:
                out.append(lo); continue
            if flo * fhi > 0:
                continue
            while hi - lo > 1:
                mid = (lo + hi) // 2
                fm = eval_at(mid)
                if fm == 0:
                    out.append(mid); break
                if flo * fm < 0:
                    hi, fhi = mid, fm
                else:
                    lo, flo = mid, fm
    return list(set(out))


def _build_lattice(N, P0, X, m):
    f = [int(P0), 1]
    t = m
    polys = []
    for i in range(m):
        fi = _poly_pow(f, i)
        polys.append([c * (N ** (m - i)) for c in fi])
    fm = _poly_pow(f, m)
    for j in range(t):
        polys.append([0] * j + fm)
    dim = len(polys)
    deg = max(len(pp) for pp in polys)
    for pp in polys:
        while len(pp) < deg:
            pp.append(0)
    for pp in polys:
        for k in range(deg):
            pp[k] *= X ** k
    return polys, dim, deg


def coppersmith_high_bits(N: int, P0: int, X: int, m: int = 12):
    """f(x) = P0 + x, 根 x0 = p - P0, |x0| < X. 返回 (p, q) 或 (None, None)."""
    N = int(N); P0 = int(P0); X = int(X)
    polys, dim, deg = _build_lattice(N, P0, X, m)
    from fpylll import IntegerMatrix, LLL
    B = IntegerMatrix(dim, deg)
    for r in range(dim):
        row = polys[r]
        for c in range(deg):
            B[r, c] = int(row[c])
    LLL.reduction(B)
    for r in range(dim):
        coeffs = [B[r, c] for c in range(deg)]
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
        if skip:
            continue
        if all(v == 0 for v in poly):
            continue
        roots = _int_roots(poly, X=X)
        for rt in roots:
            if rt >= 0:
                pp = P0 + int(rt)
                if pp > 1 and N % pp == 0:
                    return pp, N // pp
    return None, None


def coppersmith_high_bits_auto(N: int, P0: int, X: int, m_max: int = 16):
    """m 递增重试（理论边界 X < N^{1/4 - eps}，eps 由 m 补偿）。"""
    for m in range(4, m_max + 1, 2):
        res = coppersmith_high_bits(N, P0, X, m=m)
        if res[0]:
            return res, m
    return (None, None), None


def gen_case(n_bits: int, known_fraction: float = 0.5, seed: int = 1):
    import random
    rng = random.Random(seed)
    from gmpy2 import mpz, next_prime
    half = n_bits // 2
    p = int(next_prime(mpz(rng.getrandbits(half)) | (1 << (half - 1))))
    q = int(next_prime(mpz(rng.getrandbits(half)) | (1 << (half - 1))))
    N = p * q
    keep = int(half * known_fraction)
    P0 = (p >> (half - keep)) << (half - keep)
    unknown_bits = half - keep
    return N, p, q, P0, unknown_bits


if __name__ == "__main__":
    for bits in [256, 512, 1024]:
        for frac in [0.55, 0.5]:
            t0 = time.time()
            N, p, q, P0, ub = gen_case(bits, frac, seed=42)
            (p_rec, q_rec), m_used = coppersmith_high_bits_auto(N, P0, 1 << ub)
            ok = (p_rec == p or p_rec == q) if p_rec else False
            print(f"N={bits}b high={int(frac*100)}%: recovered={ok} m={m_used} time={time.time()-t0:.1f}s")
