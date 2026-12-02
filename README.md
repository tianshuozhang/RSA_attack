<div align="center">

# RSA Lattice Lab

**Pure-Python reproduction & benchmarking of lattice and bit-level attacks on RSA**

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)]()
[![fpylll](https://img.shields.io/badge/fpylll-0.6%2B-8A2BE2?style=flat-square)]()
[![gmpy2](https://img.shields.io/badge/gmpy2-2.2%2B-00B894?style=flat-square)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)](LICENSE)
[![Attacks](https://img.shields.io/badge/attacks-7%20implemented-red?style=flat-square)](attacks/)

[English](README.md) · [中文](README_zh.md)

</div>

---

## Positioning

This is a working laboratory for **classical cryptanalytic attacks on RSA**, built around three goals:

1. **Reproduction** — attack methods whose theory is mature but whose reference code is not public (e.g. the full-constraint Heninger–Shacham, Ernst et al. partial key exposure) are re-implemented from the papers and their bounds verified empirically.
2. **No-SageMath dependency** — every attack runs in pure Python (`fpylll` + `gmpy2` + `sympy`), making them portable to no-Sage, no-internet HPC environments where Sage-script-based tools cannot run.
3. **Benchmarks, not anecdotes** — every attack ships with a subprocess-isolated benchmark grid (fixed seeds, generate → attack → verify p·q = N).

## Attacks implemented

| Attack | Paper | Requires | Status |
|---|---|---|---|
| Coppersmith high-bits | Coppersmith '96 / Howgrave-Graham | known MSB of p | ✅ verified to N^¼ boundary |
| Boneh–Durfee (Herrmann–May) | Boneh–Durfee '99 / H-M '08 | d < N^0.292 | ✅ 0.27 verified, (m,t)=(6,3) at boundary |
| Heninger–Shacham (dual-constraint) | H–S '09 | ≥50% random bit leak of p,q | ✅ seconds at 512/1024-bit |
| Heninger–Shacham (carry-chain) | H–S '09 Algorithm 1 | bit leak of p,q,d,dp,dq | ✅ derived-bit algorithm proven: 80%→60% leak in 0–677 s; 50%+ blocked by pure-Python throughput (numpy vectorization is the mapped path to 0.27%) |
| Heninger–Shacham (naive full) | H–S '09 | — | ⚠️ negative result + root cause (paired-unknown semi-degenerate constraints) |
| Partial key exposure — MSB | B–D–Frankel '98 / Ernst et al. | MSB of d, any e (incl. 65537) | ✅ t≤22 any e; 50% MSB needs trivariate lattice (w-recovery insight documented) |
| Partial key exposure — LSB | Ernst et al. | bit leak of d | ✅ e=3: 50%/35%; e=65537: 50% |
| ROCA (512-bit) | Nemec et al. '17 | Infineon-style primes | ✅ 5/5 |
| ROCA (1024-bit) | Nemec et al. '17 | parameterized primorial M≈2^272 | ✅ 3/3, X-slack=0 lesson |

Each attack documents its own honest boundary: what works, what doesn't, and *why* — see `docs/experiment_log.md` for the full reproduction log (including the shared "paired-unknown semi-degenerate constraint" analysis and the monic-normalization pitfall `f=[A,Y] → f'=x+A·Y⁻¹`, which independently surfaced in both the ROCA and PKE implementations).

## Usage

Any machine with `fpylll`, `gmpy2`, `sympy` (Python ≥3.9; no Sage, no GPU, no internet needed):

```bash
# self-tests
python3 attacks/coppersmith_high_bits.py
python3 attacks/boneh_durfee.py
python3 attacks/heninger_shacham.py
python3 attacks/heninger_shacham_carry.py
python3 attacks/partial_key_exposure.py
python3 attacks/ernst.py
python3 attacks/roca.py
python3 attacks/roca2.py

# benchmark grids (subprocess-isolated, writes bench_*_results.json)
python3 bench/bench_coppersmith.py
python3 bench/bench_bd.py
python3 bench/bench_hs.py
python3 bench/bench_pke.py
python3 bench/bench_roca.py
```

## Benchmark highlights

**Test environment** (all timings below were measured on this exact configuration):

| Item | Value |
|---|---|
| CPU | HiSilicon Kunpeng 920 (aarch64), 2 sockets × 80 cores, max 2.9 GHz |
| RAM | 502 GB |
| OS | Huawei Cloud EulerOS 2.0 (aarch64), glibc 2.34 |
| Python | 3.9.9 |
| Libraries | gmpy2 2.2.2, fpylll 0.6.4 (fplll), sympy 1.14.0 |
| Execution | single process, single thread — each attack instance is subprocess-isolated but runs sequentially; timings are not parallelized and are directly comparable / reproducible on similar hardware |
| Network | none (offline host) |

| Attack | Case | Result |
|---|---|---|
| Coppersmith | 1024-bit N, 55% p known | 3/3, 0.13 s median |
| Coppersmith | exactly 50% p known (N^¼ bound) | fails — confirms the ε-gap empirically |
| Boneh–Durfee | 1024-bit, d < N^0.27 | 3/3, 9.8 s median (grid dim (6,3)) |
| Heninger–Shacham | 512-bit, 50% bit leak | 3/3, 0.10 s median |
| Heninger–Shacham (carry) | 512-bit, 60–80% 5-param leak | ✅ 0–677 s (derived-bit algorithm) |
| PKE (LSB) | 512-bit, e=3, 35% leak | 3/3, 14.4 s median |
| PKE (LSB) | 512-bit, e=65537, 50% leak | 3/3, 133 s median (shallow k-prefilter) |
| ROCA | 512-bit Infineon prime | 5/5, a-enum 8–33 rounds |
| ROCA | 1024-bit Infineon prime | 3/3, 91 s median |

Two structural observations from the data: runtime scales with **lattice dimension, not modulus size** (1024-bit ≈ 256-bit cost at equal m), and approaching theoretical boundaries costs lattice-dimension growth, not per-N work.

## Structure

```
attacks/    # 9 attack modules (7 fully working + 2 documented negative results),
            # self-contained, each with self-test
bench/      # 10 benchmark grids + results (JSON)
docs/       # survey (2026 "RSA broken" rumor analysis), experiment log
archive/    # 2023 CTF-era notebooks (kept for reference)
```

## Survey context

The 2026 "RSA is broken" rumor trail was traced and documented: RSA-2048 is unaffected; the real events were GPU engineering factorizations of RSA-896/260 (no new algorithm) and two DeepMind working papers on legacy 1024-bit signature forgery cost. Full analysis: `docs/survey_2026-11.md`.

## License

[MIT](LICENSE) — free for research and educational use. Misuse for attacking systems you do not own is your responsibility.
