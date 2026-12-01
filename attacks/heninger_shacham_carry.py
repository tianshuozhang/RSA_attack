#!/usr/bin/env python3
"""
Heninger-Shacham (2009) 完整版 — 进位链/导出位实现。

核心修正（相对 heninger_shacham_full.py 的失败版）:
  d, dp, dq 的位**不是自由猜测量**——由约束 (2)(3)(4) 从 (p,q,K,Kp,Kq)
  的低位唯一导出。分支只发生在 (p, q) 的 bit 上（4 组合/步, mod 2^{k+1}
  乘法约束过滤 → 平均 2 幸存）。K/Kp/Kq 在 k > log2(e) 后固定为 0（上界）,
  此前各保留 2 分支（e=65537 → 前 17 步 ×8, 之后 ×1）。

导出位数学（以约束 (3) e·dp ≡ 1 + Kp·(p-1) (mod 2^{k+1}) 为例）:
  已知: Kp, p 的低 k 位（p-1 低位已知）, dp 的低 k 位
  未知: dp 的 bit k（记 db）, Kp 的 bit k（记 kb）
  方程 mod 2^{k+1}: 左边 e·(dpP + db·2^k), 右边 1 + (KpP + kb·2^k)·(pP-1)
  → e·dpP + e·db·2^k ≡ 1 + KpP·(pP-1) + kb·2^k·(pP-1)  (mod 2^{k+1})
  两个未知 (db, kb) 一个 bit 约束 → 2 组解中泄露比特锁定 db。
  【关键】泄露的 dp 位直接校验 db——错误 (p,q) 分支导出的 dp 位与泄露
  冲突的概率 1/2, 这是泄露压制分支的真正位置。

状态: (p, q, dp, dq, d, K, Kp, Kq) 八元低位前缀。
每步: 4 (p,q) 组合 × K 系数组合（前 17 步 8 种, 之后 1 种）→
对每个组合解出 (dp, dq, d) 的新位并校验泄露。
预期增长率: 每 (p,q) 组合 2 幸存 × 泄露压制 → 论文的 2^{0.011n}。
"""
import time


def heninger_shacham_carry(N, e, known, n_bits, beam=40_000_000):
    """
    N, e: 公钥; known: dict 'p','q','d','dp','dq' -> {bit: bit}
    n_bits: p 的位数。返回 (p, q, d, dp, dq) 或全 None。
    """
    N, e = int(N), int(e)
    kp = {int(a): v for a, v in known.get('p', {}).items()}
    kq = {int(a): v for a, v in known.get('q', {}).items()}
    kd = {int(a): v for a, v in known.get('d', {}).items()}
    kdp = {int(a): v for a, v in known.get('dp', {}).items()}
    kdq = {int(a): v for a, v in known.get('dq', {}).items()}
    N1 = N + 1
    e_inv2 = pow(e, -1, 1 << 62)  # e 模 2^62 逆（用于导出 d 位; 窗口内足够）

    if any(d.get(0, 1) != 1 for d in (kp, kq, kd, kdp, kdq)):
        return None, None, None, None, None

    # 状态: (p, q, d, dp, dq, K, Kp, Kq)
    # bit 0: p=q=d=dp=dq=1（奇）; K/Kp/Kq 的 bit 0 未知 → 8 个初始分支
    # （真 K 可能奇: K=(ed-1)/φ, e·d-1 偶 φ 偶 → K 奇偶不定）
    states = []
    for kb in (0, 1):
        for kpb in (0, 1):
            for kqb in (0, 1):
                states.append((1, 1, 1, 1, 1, kb, kpb, kqb))

    K_active_bits = e.bit_length()  # K/Kp/Kq < e → 位数上界

    for k in range(1, n_bits):
        mod = 1 << (k + 1)
        half_mod = 1 << k
        Nk = N % mod
        # K 系数的 bit k 组合: k < K_active_bits 时 2 种, 否则只有 0
        k_bits = (0, 1) if k < K_active_bits else (0,)
        new_states = []
        for (pP, qP, dP, dpP, dqP, KP, KpP, KqP) in states:
            for pb in (0, 1):
                if k in kp and kp[k] != pb:
                    continue
                np_ = pP | (pb << k)
                for qb in (0, 1):
                    if k in kq and kq[k] != qb:
                        continue
                    nq = qP | (qb << k)
                    # 约束(1): p·q ≡ N (mod 2^{k+1})
                    if (np_ * nq) % mod != Nk:
                        continue
                    # 常量低位缓存
                    pm1 = (np_ - 1) % mod
                    qm1 = (nq - 1) % mod
                    S = (N1 - np_ - nq) % mod  # φ 低位
                    for kpb in k_bits:
                        nKp = KpP | (kpb << k)
                        # 导出 dp 的 bit k: e·dp ≡ 1 + nKp·(p-1) (mod 2^{k+1})
                        # e·dpP + e·dpb·2^k ≡ 1 + nKp·pm1 (mod 2^{k+1})
                        rhs3 = (1 + nKp * pm1) % mod
                        lhs3_known = (e * dpP) % mod
                        diff3 = (rhs3 - lhs3_known) % mod
                        # e·dpb·2^k ≡ diff3 (mod 2^{k+1}) → dpb = (diff3/2^k)·e^{-1} mod 2
                        dpb = ((diff3 >> k) & 1) * 1 if diff3 % half_mod == 0 else None
                        if dpb is None:
                            # diff3 低 k 位非零 → 无解, 此 (p,q,Kp) 组合死亡
                            continue
                        # 精确解: e·dpb ≡ diff3>>k (mod 2) → dpb = (diff3>>k)·e^{-1} mod 2
                        dpb = ((diff3 >> k) * e_inv2) & 1 if e % 2 == 1 else (diff3 >> k) & 1
                        if k in kdp and kdp[k] != dpb:
                            continue  # 泄露冲突 → 剪枝（压制力的来源!）
                        ndp = dpP | (dpb << k)
                        for kqb in k_bits:
                            nKq = KqP | (kqb << k)
                            rhs4 = (1 + nKq * qm1) % mod
                            lhs4_known = (e * dqP) % mod
                            diff4 = (rhs4 - lhs4_known) % mod
                            if diff4 % half_mod != 0:
                                continue
                            dqb = ((diff4 >> k) * e_inv2) & 1 if e % 2 == 1 else (diff4 >> k) & 1
                            if k in kdq and kdq[k] != dqb:
                                continue
                            ndq = dqP | (dqb << k)
                            for kb in k_bits:
                                nK = KP | (kb << k)
                                # 导出 d 的 bit k: e·d ≡ 1 + nK·S (mod 2^{k+1})
                                rhs2 = (1 + nK * S) % mod
                                lhs2_known = (e * dP) % mod
                                diff2 = (rhs2 - lhs2_known) % mod
                                if diff2 % half_mod != 0:
                                    continue
                                db = ((diff2 >> k) * e_inv2) & 1 if e % 2 == 1 else (diff2 >> k) & 1
                                if k in kd and kd[k] != db:
                                    continue
                                nd = dP | (db << k)
                                new_states.append((np_, nq, nd, ndp, ndq, nK, nKp, nKq))
        if not new_states:
            return None, None, None, None, None
        new_states = list(dict.fromkeys(new_states))
        if len(new_states) > beam:
            from math import isqrt
            tgt = 2 * isqrt(N)
            new_states.sort(key=lambda s: abs((s[0] + s[1]) - tgt))
            new_states = new_states[:beam]
        states = new_states

    for (p, q, d, dp, dq, K, Kp, Kq) in states:
        if p * q == N and p > 1:
            return p, q, d, dp, dq
    return None, None, None, None, None


def gen_case(n_bits_key=512, leak_rate=0.05, seed=1):
    import random
    rng = random.Random(seed)
    from gmpy2 import mpz, next_prime, invert, gcd as ggcd
    half = n_bits_key // 2
    while True:
        p = int(next_prime(mpz(rng.getrandbits(half)) | (1 << (half - 1))))
        q = int(next_prime(mpz(rng.getrandbits(half)) | (1 << (half - 1))))
        phi = (p - 1) * (q - 1)
        if ggcd(mpz(65537), mpz(phi)) == 1:
            break
    N = p * q
    e = 65537
    d = int(invert(mpz(e), mpz(phi)))
    dp = int(invert(mpz(e), mpz(p - 1)))
    dq = int(invert(mpz(e), mpz(q - 1)))
    known = {}
    for name, val in (('p', p), ('q', q), ('d', d), ('dp', dp), ('dq', dq)):
        d_ = {}
        for i in range(val.bit_length()):
            if rng.random() < leak_rate:
                d_[i] = (val >> i) & 1
        d_[0] = val & 1
        known[name] = d_
    return N, e, p, q, d, dp, dq, known, half


if __name__ == "__main__":
    # 50% 泄露: 状态峰值 ~25M（前 17 步 K 自由期 ×8 乘子）, 纯 Python
    # 吞吐 ~分钟/步 — 不可行, 需数组化重写（见模块尾注释）。
    # 60%+ 泄露: 峰值可控, 验证导出位算法正确性。
    for leak in [0.8, 0.6]:
        t0 = time.time()
        N, e, p, q, d, dp, dq, known, nbits = gen_case(512, leak, seed=42)
        r = heninger_shacham_carry(N, e, known, nbits, beam=40_000_000)
        ok = (r[0] == p) if r[0] else False
        print(f"leak={leak*100:.0f}%: recovered={ok} time={time.time()-t0:.1f}s",
              flush=True)
