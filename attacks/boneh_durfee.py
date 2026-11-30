#!/usr/bin/env python3
"""
Boneh-Durfee 攻击（Herrmann-May 优化变体）— 小私钥指数 d < N^0.292。
从 attacks/boneh_durfee.sage 迁移到纯 Python（fpylll + sympy + gmpy2）。

原理: e*d = 1 + k*(p+q-1) ≈ 1 + k*(-q)  (mod e 的关系式)
关键方程: x(A + y) + 1 ≡ 0 (mod e), x = 2k < e^delta, |y| < e^0.5
Herrmann-May 代换 u = xy + 1, 格构造 + LLL + resultant 提取根。

依赖: fpylll, sympy, gmpy2
"""
import time
from math import isqrt


# ---------- 多项式工具: 三变量 u,x,y 用 dict 表示 {(i,j,k): coeff} ----------
# monomial u^i x^j y^k -> (i,j,k)

def _mono_mul(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _poly_mul(p, q):
    r = {}
    for ma, ca in p.items():
        for mb, cb in q.items():
            m = _mono_mul(ma, mb)
            r[m] = r.get(m, 0) + ca * cb
    return {m: c for m, c in r.items() if c != 0}


def _poly_pow(p, n):
    r = {(0, 0, 0): 1}
    b = dict(p)
    while n:
        if n & 1:
            r = _poly_mul(r, b)
        b = _poly_mul(b, b)
        n >>= 1
    return r


def _poly_scale(p, s):
    return {m: c * s for m, c in p.items()}


def _poly_shift(p, mono):
    return {_mono_mul(m, mono): c for m, c in p.items()}


def _poly_subst_xy(p):
    """代换 u = xy + 1 (模理想 xy+1-u, 即 u^k -> (xy+1)^k 展开, 然后合并 xy 幂次的等价类).
    Herrmann-May: 计算 pol(u,x,y) 在 u=xy+1 下的像, 并利用 x*y ≡ u-1 关系化简。
    sage 的 Q(pol).lift() 是模 x*y+1-u 的正规化: 把多项式写成 u,x,y 的组合使各项
    只含 u^k x^j 或 u^k y^j (消除 x*y 乘积项)。等价实现: 对每个 monomial u^i x^j y^k:
      若 j>0 且 k>0: x^j y^k = (xy)^min(j,k) * 剩余 -> (u-1)^min(j,k) * ...
    递归展开直到没有项同时含 x 和 y。"""
    # 实现: 迭代重写 x*y -> u-1
    changed = True
    while changed:
        changed = False
        out = {}
        for m, c in p.items():
            i, j, k = m
            if j > 0 and k > 0:
                # 重写 (x*y) -> u - 1
                t = min(j, k)
                # x^j y^k = (xy)^t * x^(j-t) y^(k-t) = (u-1)^t * x^(j-t) y^(k-t)
                # 展开 (u-1)^t
                from math import comb
                for a in range(t + 1):
                    nm = (i + a, j - t, k - t)
                    out[nm] = out.get(nm, 0) + c * comb(t, a) * ((-1) ** (t - a))
                changed = True
            else:
                out[m] = out.get(m, 0) + c
        p = {m: c for m, c in out.items() if c != 0}
    return p


def _poly_eval(p, u, x, y):
    s = 0
    for (i, j, k), c in p.items():
        s += c * (u ** i) * (x ** j) * (y ** k)
    return s


def boneh_durfee(e: int, N: int, delta: float, mm: int = 3, tt: int = 1):
    """
    e: 公钥指数; N: 模数; delta: d < N^delta 的界 (需 delta < 0.292)
    mm: x-shift 参数; tt: y-shift 参数
    返回 (x, y) = (2k, p+q) 的近似解, 或 (0, 0) 失败。
    """
    e, N = int(e), int(N)
    # A = (N+1)/2 的整数近似 (Herrmann-May)
    A = (N + 1) // 2
    # XX = 2*e^delta (x=2k 界), YY 覆盖 |y|=-(p+q)/2 ≈ N^0.5 的上界
    # 注意 e ≈ phi 可能小于 N, 而 (p+q)/2 ≤ N^0.5+1 → YY 取 2*sqrt(N) 保险
    XX = int(2 * e ** delta) + 1
    YY = 2 * isqrt(N) + 2
    UU = XX * YY + 1

    # 主多项式 pol = x*(A+y) + 1（原式）。在商环 xy+1-u 下正规化:
    # x*(A+y) + 1 = xA + xy + 1 = xA + (u-1) + 1 = xA + u
    polZ = {(0, 1, 0): A, (1, 0, 0): 1}

    # x-shifts: x^i * e^(m-k) * polZ^k, 0<=k<=m, 0<=i<=m-k
    gg = []
    for kk in range(mm + 1):
        for ii in range(mm - kk + 1):
            xp = _poly_shift(_poly_scale(_poly_pow(polZ, kk), e ** (mm - kk)), (0, ii, 0))
            gg.append(xp)

    # y-shifts: y^j * polZ^k * e^(m-k) (k >= floor(m/t)*j), 随后正规化 xy → u-1
    for jj in range(1, tt + 1):
        for kk in range((mm // tt) * jj, mm + 1):
            yp = _poly_shift(_poly_scale(_poly_pow(polZ, kk), e ** (mm - kk)), (0, 0, jj))
            yp = _poly_subst_xy(yp)
            gg.append(yp)

    # 统一收集所有出现的 monomial（保证格列与多项式完全一致，不丢系数）
    monomials = []
    for p in gg:
        for m in p:
            if m not in monomials:
                monomials.append(m)
    monomials.sort()
    nn = len(monomials)
    assert len(gg) == nn, f"gg={len(gg)} monomials={nn} — 格非方阵"

    nn = len(monomials)
    # 构建三角格
    from fpylll import IntegerMatrix, LLL
    BB = IntegerMatrix(nn, nn)
    mono_index = {m: idx for idx, m in enumerate(monomials)}
    for ii, g in enumerate(gg):
        for m, c in g.items():
            # 对 u^i x^j y^k 归一化系数: c * UU^i XX^j YY^k
            val = c * (UU ** m[0]) * (XX ** m[1]) * (YY ** m[2])
            BB[ii, mono_index[m]] = int(val)

    LLL.reduction(BB)

    # 从约化基取两个多项式, 反归一化, 求 resultant
    import sympy
    w, z = sympy.symbols('w z')

    def row_to_poly(row_idx):
        expr = 0
        for jj, m in enumerate(monomials):
            v = BB[row_idx, jj]
            if v == 0:
                continue
            den = (UU ** m[0]) * (XX ** m[1]) * (YY ** m[2])
            c = v // den
            # 代回 u = w*z + 1, x = w, y = z
            expr = expr + c * ((w * z + 1) ** m[0]) * (w ** m[1]) * (z ** m[2])
        return expr  # 不 expand — 保持未展开形式, resultant 用高效路径

    found = None
    for i1 in range(nn - 1):
        pol1 = row_to_poly(i1)
        for i2 in range(i1 + 1, nn):
            pol2 = row_to_poly(i2)
            if pol1 == 0 or pol2 == 0:
                continue
            rr = sympy.resultant(pol1, pol2, gens=[w])
            if rr == 0:
                continue
            try:
                Pz = sympy.Poly(rr, z)
            except sympy.PolynomialError:
                continue
            if Pz.length() <= 1:
                continue
            found = (pol1, pol2, rr)
            break
        if found:
            break
    if not found:
        return 0, 0

    pol1, pol2, rr = found
    # resultant → z 的多项式（各阶段均快: raw resultant ~0.1s, Poly 转换 ~0s）
    Pz = sympy.Poly(rr, z)
    coefs = [int(Pz.coeff_monomial(z ** i)) for i in range(Pz.degree() + 1)]

    def ev(v):
        acc = 0
        for c in reversed(coefs):
            acc = acc * v + c
        return acc

    # 多段扫描 + 变号二分; 偶重根(两侧同号)兜底: 对 |f| 最小网格点邻域整数枚举
    y_cands = []
    n_seg = 32
    step = (2 * YY) // n_seg if YY > n_seg else 1
    pts = [-2 * YY + i * step for i in range(n_seg + 1)]
    vals = [ev(v) for v in pts]
    for i in range(n_seg):
        if vals[i] == 0:
            y_cands.append(pts[i])
        elif (vals[i] > 0) != (vals[i + 1] > 0):
            lo, hi, flo = pts[i], pts[i + 1], vals[i]
            while hi - lo > 1:
                mid = (lo + hi) // 2
                fm = ev(mid)
                if fm == 0:
                    y_cands.append(mid); break
                if (flo > 0) == (fm > 0):
                    lo, flo = mid, fm
                else:
                    hi = mid
    # 偶重根兜底: 平方自由分解 gcd(f, f') 降次（sympy 的多项式 gcd 不需大数分解, 快）
    try:
        dz = sympy.Poly(rr, z).diff(z)
        gf = sympy.gcd(sympy.Poly(rr, z), dz)
        if gf.degree() >= 1:
            coefs2 = [int(gf.coeff_monomial(z ** i)) for i in range(gf.degree() + 1)]

            def ev2(v):
                acc = 0
                for c in reversed(coefs2):
                    acc = acc * v + c
                return acc

            # 对降次多项式重跑变号扫描（此时偶重根变奇重根, 二分可靠）
            vals2 = [ev2(v) for v in pts]
            for i in range(n_seg):
                if vals2[i] == 0:
                    y_cands.append(pts[i])
                elif (vals2[i] > 0) != (vals2[i + 1] > 0):
                    lo, hi, flo = pts[i], pts[i + 1], vals2[i]
                    while hi - lo > 1:
                        mid = (lo + hi) // 2
                        fm = ev2(mid)
                        if fm == 0:
                            y_cands.append(mid); break
                        if (flo > 0) == (fm > 0):
                            lo, flo = mid, fm
                        else:
                            hi = mid
    except Exception:
        pass
    y_cands = list(set(y_cands))
    for y0 in y_cands:
        # phi = 2*(A+y0) → p+q = N+1-phi = N+1-2*(A+y0) = 1 - 2*y0  (因 2A = N+1)
        S_cand = 1 - 2 * y0
        for S in (S_cand, S_cand + 1, S_cand - 1, S_cand + 2, S_cand - 2):
            D = S * S - 4 * N
            if D > 0:
                r = isqrt(D)
                if r * r == D and (S + r) % 2 == 0:
                    p_c = (S + r) // 2
                    q_c = (S - r) // 2
                    if p_c * q_c == N:
                        return p_c, q_c
    return 0, 0


def _poly_int_roots_numeric(coefs, bound):
    """单变量多项式(低次在前)的整数根。
    用 sympy.nroots 高精度数值求根(不分解大数) → 取整候选 → Horner 精确验证。"""
    import sympy
    # 数值精度: 根量级 ~ bound, 需要 ~ bit_length + guard 位
    bitlen = int(bound).bit_length() + 64
    prec = max(53, bitlen)
    z = sympy.Symbol('x')
    P = sympy.Poly(sum(int(c) * z ** i for i, c in enumerate(coefs)), z)
    try:
        roots = sympy.nroots(P, n=prec, maxsteps=500)
    except Exception:
        return []
    out = []
    for rt in roots:
        re = rt[0] if hasattr(rt, '__len__') else rt
        if abs(complex(re).imag) < 1e-10 * max(1, abs(complex(re).real)):
            v = int(round(float(re.real))) if abs(complex(re).real) < 1e30 else None
            if v is None:
                # 大根: 用 sympy 取整
                try:
                    v = int(sympy.floor(sympy.re(rt)))
                except Exception:
                    continue
            for cand in (v, v + 1, v - 1):
                r = 0
                for c in reversed(coefs):
                    r = r * cand + c
                if r == 0:
                    out.append(cand)
                    break
    return sorted(set(out))


def gen_bd_case(n_bits: int, delta: float, seed: int = 1):
    """生成 d < N^delta 的 RSA 实例。"""
    import random
    rng = random.Random(seed)
    from gmpy2 import mpz, next_prime, invert
    half = n_bits // 2
    p = int(next_prime(mpz(rng.getrandbits(half)) | (1 << (half - 1))))
    q = int(next_prime(mpz(rng.getrandbits(half)) | (1 << (half - 1))))
    N = p * q
    phi = (p - 1) * (q - 1)
    # 生成小 d: d ~ N^delta
    d = int(next_prime(mpz(2) ** int(n_bits * delta)))  # ~N^delta
    # d 必须与 phi 互素且 e = d^{-1} mod phi 存在 → e 大
    e = int(invert(mpz(d), mpz(phi)))
    return N, e, d, p, q


if __name__ == "__main__":
    for bits, delta in [(512, 0.26), (1024, 0.26)]:
        t0 = time.time()
        N, e, d_true, p, q = gen_bd_case(bits, delta, seed=7)
        m = 3 if delta < 0.25 else 4
        t = 1 if delta < 0.25 else 2
        p_rec, q_rec = boneh_durfee(e, N, delta, mm=m, tt=t)
        ok = p_rec in (p, q) if p_rec else False
        print(f"N={bits}b delta={delta}: recovered={ok} time={time.time()-t0:.1f}s")
