#!/usr/bin/env python3
"""
Partial Key Exposure (Boneh-Durfee-Frankel / Ernst et al.) — 纯 Python 复现。

场景 A (MSB of d, 小 e, 无格): 已知 d 高位 d0 = (d >> t) << t, 低 t 位未知。
  e*d = 1 + k*phi, k < e 且 true k 与 e 互素 (k*phi ≡ -1 mod e)。
  枚举 k; phi = (e*d_full - 1)/k, d_full ∈ [d0, d0+2^t) →
  phi ∈ [(e*d0-1)/k, (e*(d0+2^t)-1)/k] 且 phi ≡ -k^{-1} (mod e),
  同时 phi = N+1-s, s=p+q ∈ [2√N, 2^{n/2+1}] → 与 s 区间求交后按步长 e 枚举,
  每个候选做二次方程 x² - Sx + N 判别式完全平方检验。
  候选数 ≈ min(2^t, 2^{n/2}) / k → 实际可行界 t ≲ 22 位
  (即 known_frac ≈ 1 - 22/n)。重要负结果: 小 e 时 d 的高 n/2 位
  本质上由 (N, k) 决定 (d = (k·N + k + 1 - k·s)/e), 50% MSB 泄露
  除确定 k 外不含信息 — 无格路线在 50% 泄露下需 ~2^{n/2} 次检验, 不可行
  (Ernst et al. 的 50%/25% MSB 结果依赖格方法, 见文献)。

场景 B (LSB of d): 已知 d 低 t 位 dLSB。
  e*d ≡ 1 + k*phi (mod 2^t) → 枚举 k < e (含 e=65537, 错误 k 在分支
  2-3 层内灭绝, 代价低) → 解 k*phi ≡ e*dLSB-1 (mod 2^t) 得 phi mod 2^t →
  逐位分支: p*q ≡ N 且 (p-1)(q-1) ≡ phi (mod 2^j) 联立
  (等价于 p,q 为 x² - Sx + N ≡ 0 mod 2^j 的根, 幸存数 O(1)) →
  得 p mod 2^t → 高位未知时调 Coppersmith (Howgrave-Graham, fpylll LLL)
  f(x) = p_low + 2^t·x, x < 2^{half-t}, 完成 N 分解。
  理论界: 已知 d 位比例 ≥ ~0.27 即可行 (t ≥ half/2 + ε)。

依赖: gmpy2(生成), fpylll(Coppersmith), sympy(求根)。不用 Sage。
注意: fpylll IntegerMatrix 赋值必须 int() (NCS 大坑)。
"""
import time
from math import gcd, isqrt


# ============================================================
# 场景 A: MSB of d, 小 e — 无格枚举路线 (BDF 风格)
# ============================================================

def pke_msb(N: int, e: int, d0: int, t: int, max_candidates: int = 1 << 22):
    """
    已知 d 的 MSB: d = d0 + r, 0 <= r < 2^t (d0 低 t 位为零)。
    小 e (3,5,17,...)。返回 (p, q) 或 (None, None)。
    【2026-12-01 修正】e=65537 同样支持（t<=22 实测 0.1s 成功, 见 ernst.py）——
    实际限制是 t 的位数（候选数 ~ 2^t·e/k 与 s 区间的交）而非 e 本身。
    可行性: 候选数 ≈ min(2^t, 2^{n/2})/k — t ≲ 22 位时秒级。
    """
    N, e, d0, t = int(N), int(e), int(d0), int(t)
    two_t = 1 << t
    fourN = 4 * N
    n = N.bit_length()
    s_hi = 1 << (n // 2 + 2)          # p+q 上界 (安全余量)
    s_lo = 2 * isqrt(N)               # p+q 下界
    for k in range(1, e):
        if gcd(k, e) != 1:
            continue                   # 真实 k 必与 e 互素 (k*phi ≡ -1 mod e)
        inv_k = pow(k, -1, e)
        phi_r = (-inv_k) % e           # phi ≡ -k^{-1} (mod e)
        # d ∈ [d0, d0+2^t) → phi ∈ [(e*d0-1)/k, (e*(d0+2^t)-1)/k]
        phi_lo = (e * d0 - 1) // k
        phi_hi = (e * (d0 + two_t) - 1) // k
        # phi = N+1-s, s ∈ [s_lo, s_hi]
        lo = max(phi_lo, N + 1 - s_hi)
        hi = min(phi_hi, N + 1 - s_lo)
        if lo > hi:
            continue
        phi = lo + ((phi_r - lo) % e)  # 最小的 >= lo 且 ≡ phi_r (mod e)
        cnt = 0
        while phi <= hi:
            num = k * phi + 1
            if num % e == 0:
                d_full = num // e
                if d0 <= d_full < d0 + two_t:
                    S = N + 1 - phi    # p+q 候选
                    D = S * S - fourN
                    if D > 0:
                        r = isqrt(D)
                        if r * r == D and (S + r) % 2 == 0:
                            pp = (S + r) // 2
                            if 1 < pp < N and N % pp == 0:
                                return pp, N // pp
            phi += e
            cnt += 1
            if cnt > max_candidates:
                break
    return None, None


# ============================================================
# 场景 B: LSB of d — 逐位分支 + Coppersmith
# ============================================================

def _branch_p_low_bits(N: int, phi_mod: int, t: int):
    """已知 phi (mod 2^t), 求 (p mod 2^t, q mod 2^t) 全部候选。
    逐位: p*q ≡ N 且 (p-1)(q-1) ≡ phi (mod 2^{j}) 联立
    (p,q 即 x² - Sx + N ≡ 0 mod 2^j 的根, 幸存数 O(1))。"""
    mod_full = 1 << t
    Nm = N % mod_full
    phim = phi_mod % mod_full
    cands = [(1, 1)]                   # p, q 均为奇素数
    for j in range(1, t):
        mod = 1 << (j + 1)
        Nk = N % mod
        phk = phim % mod
        new = []
        for (p, q) in cands:
            for pb in (0, 1):
                np_ = p | (pb << j)
                for qb in (0, 1):
                    nq = q | (qb << j)
                    if (np_ * nq) % mod != Nk:
                        continue
                    if ((np_ - 1) * (nq - 1)) % mod != phk:
                        continue
                    new.append((np_, nq))
        cands = new
        if not cands:
            return []
        if len(cands) > 4096:          # 错误 phi 不会到这 — 数据异常保护
            return []
    return cands


def pke_lsb(N: int, e: int, dLSB: int, t: int, m_list=None):
    """
    已知 d 的低 t 位 dLSB (d ≡ dLSB mod 2^t)。返回 (p, q) 或 (None, None)。
    路线: 枚举 k < e → 解 k*phi ≡ e*dLSB-1 (mod 2^t) 得 phi mod 2^t
    → 逐位分支得 p mod 2^t → t ≥ half 时直接整除, 否则 Coppersmith。
    """
    N, e, dLSB, t = int(N), int(e), int(dLSB), int(t)
    n = N.bit_length()
    half = (n + 1) // 2                # p 的位数
    if t > half:
        t = half                       # p mod 2^t 只需到 half 位
    mod_t = 1 << t
    if m_list is None:
        m_list = (4, 6, 8)            # 成功集中在 m=4-6; 高 m 格代价大且罕见需要
    for k in range(1, e):
        # e*d ≡ 1 + k*phi (mod 2^t) → k*phi ≡ e*dLSB - 1 (mod 2^t)
        rhs = (e * dLSB - 1) % mod_t
        g = gcd(k, mod_t)
        if rhs % g != 0:
            continue
        mod_red = mod_t // g
        if mod_red == 1:
            continue                   # 该 k 下 phi 无约束 — 信息不足, 跳过
        kg = k // g                    # kg 与 2^{t-v2(k)} 互素 → 可逆
        inv = pow(kg % mod_red, -1, mod_red)
        phi0 = ((rhs // g) * inv) % mod_red
        # 浅层预筛 (e 大时关键): 只做 ~17 层的联立分支, 错误 phi 在浅层灭绝,
        # 65536 个 k 的预筛代价秒级; 幸存 k 再做 MSB 不等式一票剪枝,
        # 最后才做全深度 t 层分支
        if e > 1000:
            shallow = 17 if t > 17 else t
            alive = False
            for i in range(min(g, 2)):
                phi_sh = phi0 + i * mod_red
                if phi_sh >= mod_t:
                    continue
                pairs_sh = _branch_p_low_bits(N, phi_sh, shallow)
                if not pairs_sh:
                    continue
                # MSB 不等式: p ≥ p_low + 2^{half-1} → 最小乘积 ≤ N
                msb = 1 << (half - 1)
                for pair in pairs_sh:
                    if (pair[0] + msb) * (pair[1] + msb) <= N:
                        alive = True
                        break
                if alive:
                    break
            if not alive:
                continue
        for i in range(g):             # phi mod 2^t 的 g 个候选
            phi_mod = phi0 + i * mod_red
            if phi_mod >= mod_t:
                continue
            pairs = _branch_p_low_bits(N, phi_mod, t)
            # 阶段 1: 全部 pair 的廉价检验（整除 + 小未知枚举）
            for pair in pairs:
                for p_low in pair:
                    if p_low is None or p_low < 3:
                        continue
                    unknown = half - t
                    if unknown <= 0:
                        if N % p_low == 0:
                            return p_low, N // p_low
                        continue
                    if unknown <= 20:
                        step = 1 << t
                        for x in range(1 << unknown):
                            cand = p_low + step * x
                            if cand > 1 and N % cand == 0:
                                return cand, N // cand
            # 阶段 2: Coppersmith（假 pair 也会跑到这; m 序列 auto 重试）
            for pair in pairs:
                for p_low in pair:
                    if p_low is None or p_low < 3:
                        continue
                    unknown = half - t
                    if unknown <= 0 or unknown <= 20:
                        continue      # 已在阶段 1 处理
                    X = 1 << unknown
                    # X 超理论界时跳过（unknown ≥ n/4 时 Coppersmith 必败）
                    if X > isqrt(isqrt(N)) * 2:
                        continue
                    for m in m_list:
                        res = _coppersmith_arith(N, p_low, 1 << t, X, m)
                        if res[0]:
                            return res
    return None, None


# ============================================================
# 单变量 Coppersmith (Howgrave-Graham): f(x) = A + Y·x, 0 <= x0 < X
# 与 attacks/coppersmith_high_bits.py 同构 (那里 Y=1), 此处 Y = 2^t。
# ============================================================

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


def _poly_roots_nonneg(poly, X):
    """整数多项式(低次在前)在 [0, X] 内的整数根。
    sympy ground_roots 优先 → 变号二分兜底。"""
    def ev(v):
        acc = 0
        for c in reversed(poly):
            acc = acc * v + c
        return acc

    out = []
    try:
        import sympy
        xs = sympy.Symbol('x')
        hi = [int(c) for c in reversed(poly)]
        while hi and hi[-1] == 0:
            hi.pop()
        if hi:
            P = sympy.Poly(sum(int(c) * xs ** (len(hi) - 1 - i)
                               for i, c in enumerate(hi)), xs)
            for rt, _ in sympy.Poly.ground_roots(P).items():
                if rt.is_integer and 0 <= int(rt) <= int(X):
                    out.append(int(rt))
    except Exception:
        pass
    if out:
        return sorted(set(out))
    # 二分兜底: 根在 [0, X]
    X = int(X)
    lo, hi_ = 0, X
    flo, fhi = ev(lo), ev(hi_)
    if flo == 0:
        return [lo]
    if flo * fhi > 0:
        return []
    while hi_ - lo > 1:
        mid = (lo + hi_) // 2
        fm = ev(mid)
        if fm == 0:
            return [mid]
        if flo * fm < 0:
            hi_ = mid
        else:
            lo, flo = mid, fm
    return []


def _coppersmith_arith(N: int, A: int, Y: int, X: int, m: int = 12):
    """f(x) = A + Y*x, 根 x0 ∈ [0, X), p = A + Y*x0 | N。返回 (p, q) 或 (None, None)。
    格: 行 i = N^{m-i}·f^i (0<=i<m) + x^j·f^m (0<=j<m), X^k 列归一化 → LLL。
    关键: f 必须首一化 f' = x + A·Y^{-1} mod N（Y 非 1 时对角项多出 Y^{m(m+1)/2},
    行列式条件退化为 Y³ < N — ROCA 复现中踩过同坑）。"""
    from fpylll import IntegerMatrix, LLL
    N, A, Y, X, m = int(N), int(A), int(Y), int(X), int(m)
    if Y % 2 == 0 or Y == 1:
        # Y 与 N 需互素才可逆; Y=1 无需变换。Y 偶时 N 奇仍可逆 ✓ (2 与 N 互素)
        pass
    Yinv = pow(Y, -1, N)
    A_mono = (A * Yinv) % N          # f' = x + A_mono, 根不变 (同乘 Yinv·Y)
    f = [A_mono, 1]                   # f'(x) = x + A_mono; 原根 x0 满足 p | f'(x0)·Y
    polys = []
    for i in range(m):
        fi = _poly_pow(f, i)
        polys.append([c * (N ** (m - i)) for c in fi])
    fm = _poly_pow(f, m)
    for j in range(m):
        polys.append([0] * j + fm)
    dim = len(polys)
    deg = max(len(pp) for pp in polys)
    for pp in polys:
        while len(pp) < deg:
            pp.append(0)
    for pp in polys:
        for k in range(deg):
            pp[k] *= X ** k
    B = IntegerMatrix(dim, deg)
    for r in range(dim):
        row = polys[r]
        for c in range(deg):
            B[r, c] = int(row[c])      # fpylll 大坑: 必须 int()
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
        for rt in _poly_roots_nonneg(poly, X):
            pp = A + Y * rt
            if pp > 1 and N % pp == 0:
                return pp, N // pp
    return None, None


# ============================================================
# 测试用例生成
# ============================================================

def gen_pke_case(n_bits: int, e: int, known_frac: float, seed: int = 1,
                 mode: str = "msb"):
    """标准 RSA, 泄露 d 的 MSB 或 LSB 的 known_frac 比例位数。
    MSB 模式: 返回 (N, e, d, p, q, d0, t), d0 = d 高位对齐值, 低 t 位未知。
    LSB 模式: 返回 (N, e, d, p, q, dLSB, t), dLSB = d 低 t 位。"""
    import random
    rng = random.Random(seed)
    from gmpy2 import mpz, next_prime, invert, gcd
    half = n_bits // 2
    while True:
        p = int(next_prime(mpz(rng.getrandbits(half)) | (1 << (half - 1))))
        q = int(next_prime(mpz(rng.getrandbits(half)) | (1 << (half - 1))))
        phi = (p - 1) * (q - 1)
        if gcd(mpz(e), mpz(phi)) == 1:
            break
    N = p * q
    d = int(invert(mpz(e), mpz(phi)))
    n_d = d.bit_length()
    known_bits = int(n_d * known_frac)
    if mode == "msb":
        t = n_d - known_bits          # 低 t 位未知
        leaked = (d >> t) << t
    else:
        t = known_bits                 # 低 t 位已知
        leaked = d & ((1 << t) - 1)
    return N, e, d, p, q, leaked, t


if __name__ == "__main__":
    print("=== Scenario A: MSB of d (small e, no-lattice) ===")
    print("-- t=18 unknown LSBs (known_frac ~ 1-18/n): feasible regime --")
    for e in [3, 5, 17]:
        for bits in [512, 1024]:
            t0 = time.time()
            frac = 1 - 18.0 / bits
            N, e_v, d, p, q, d0, t = gen_pke_case(bits, e, frac, seed=42, mode="msb")
            p_rec, q_rec = pke_msb(N, e_v, d0, t)
            ok = p_rec in (p, q) if p_rec else False
            print(f"N={bits}b e={e} MSB t={t}: recovered={ok} time={time.time()-t0:.2f}s")
    print("-- known_frac=0.5 (48+ unknown bits): expected FAIL —")
    print("   small-e MSB leak of n/2 bits is a deterministic function of (N,k);")
    print("   no-lattice route needs ~2^{n/2} quadratic checks. Demo with cap:")
    N, e_v, d, p, q, d0, t = gen_pke_case(512, 3, 0.5, seed=42, mode="msb")
    t0 = time.time()
    p_rec, q_rec = pke_msb(N, e_v, d0, t, max_candidates=50000)
    ok = p_rec in (p, q) if p_rec else False
    print(f"N=512b e=3 MSB 50% (cap 5e4): recovered={ok} time={time.time()-t0:.2f}s")

    print("=== Scenario B: LSB of d (branch + Coppersmith) ===")
    for e in [3]:
        for bits in [512, 1024]:
            for frac in [0.5, 0.35]:
                t0 = time.time()
                N, e_v, d, p, q, dlsb, t = gen_pke_case(bits, e, frac, seed=42, mode="lsb")
                p_rec, q_rec = pke_lsb(N, e_v, dlsb, t)
                ok = p_rec in (p, q) if p_rec else False
                print(f"N={bits}b e={e} LSB {int(frac*100)}% (t={t}): "
                      f"recovered={ok} time={time.time()-t0:.2f}s")
    print("=== Scenario B2: LSB of d, e=65537 (shallow-prefilter k enumeration) ===")
    for bits in [512, 1024]:
        t0 = time.time()
        N, e_v, d, p, q, dlsb, t = gen_pke_case(bits, 65537, 0.5, seed=42, mode="lsb")
        p_rec, q_rec = pke_lsb(N, e_v, dlsb, t)
        ok = p_rec in (p, q) if p_rec else False
        print(f"N={bits}b e=65537 LSB 50% (t={t}): recovered={ok} "
              f"time={time.time()-t0:.1f}s")
    print("-- e=65537 LSB 35%: NOT YET — 浅层预筛后仍有 ~2734 假 k 幸存")
    print("   (联立约束对成对未知数半失效, 与 HS 完整版同根源),")
    print("   需 Ernst 多变量格方法 (future work).")
