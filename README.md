<div align="center">

# 🔓 RSA Attack Lab

**A reproduction & benchmark lab for lattice-based attacks on RSA**
**基于格方法的 RSA 攻击复现与性能对标实验室**

![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=flat-square&logo=python&logoColor=white)
![fpylll](https://img.shields.io/badge/fpylll-0.6-8A2BE2?style=flat-square)
![gmpy2](https://img.shields.io/badge/gmpy2-2.2-00B894?style=flat-square)
![Topic](https://img.shields.io/badge/Topic-Cryptanalysis-red?style=flat-square)
![Status](https://img.shields.io/badge/Status-Coppersmith%20attack%20reproduced-brightgreen?style=flat-square)

</div>

---

## 📖 About · 项目简介

**English** — This repository is a working lab for **classical attacks on RSA**. We survey the state of the art (including the 2026 "RSA is broken" rumor trail), reproduce attacks whose theory is well known but whose code is not public, verify the theoretical bounds empirically, and benchmark our implementations against existing tools such as RsaCtfTool.

**中文** — 本仓库是一个 **RSA 经典攻击**的复现与测试实验室。我们调研最新进展（含 2026 年“RSA 被攻破”传闻的完整溯源），复现那些理论成熟但缺乏公开实现的攻击方法，用实验验证理论边界，并与 RsaCtfTool 等现有工具做性能对标。

📖 Survey (Nov 2026): **"RSA-2048 has NOT been broken.** The rumor traces to three real-but-overhyped events — the GPU factorizations of RSA-896 / RSA-260 (engineering, no new algorithm) and two DeepMind working papers on *legacy 1024-bit* signature forgery cost. Full analysis in [docs/survey_2026-11.md](docs/survey_2026-11.md)（中文版调研报告）.

## 🗺️ Roadmap · 攻击路线图

| Attack | Type | Status | Entry |
|---|---|---|---|
| **Coppersmith high-bits** · 已知素数高位 | Known MSB of p | ✅ reproduced & benchmarked | `attacks/coppersmith_high_bits.py` |
| **Boneh–Durfee** · 小私钥指数 | Small private exponent (d < N^0.292) | 🔄 porting from Sage | `attacks/boneh_durfee.sage` |
| **Howgrave-Graham univariate** | Known bits of p (Sage ref) | 📝 reference | `attacks/coppersmith_howgrave_univariate.sage` |
| **Heninger–Shacham** | Random key-bit recovery | ⬜ planned | — |
| **Partial key exposure** (MSB/LSB of d) | Side-channel post-processing | ⬜ planned | — |
| **ROCA** | Structured primes | ⬜ planned | — |

## 🔬 Verified Results · 已验证结论

`attacks/coppersmith_high_bits.py` — pure Python (fpylll + gmpy2 + sympy), no Sage required:

| N size | Known MSB of p | Success | Median time |
|---|---|---|---|
| 256 b | 55% | 3/3 | 0.08 s |
| 512 b | 55% | 3/3 | 0.10 s |
| 1024 b | 55% | 3/3 | 0.13 s |
| any | 50% (= N^¼ theoretical bound) | fails | — confirms the ε-gap of the Howgrave–Graham bound |

Runtime scales with lattice dimension, **not** with N: 1024-bit costs the same as 256-bit at equal m. Full log: [docs/experiment_log.md](docs/experiment_log.md).

## 📁 Structure · 目录结构

```text
RSA_attack
├── attacks/    # attack implementations (self-contained, runnable)
├── bench/      # benchmark scripts + results (vs. RsaCtfTool baseline)
├── docs/       # survey, experiment log
└── archive/    # 2023 CTF-era notebooks (kept for reference only)
```

## 🚀 Usage · 使用方法

Attacks are self-contained Python and run on any machine with `fpylll`, `gmpy2`, `sympy`:

```bash
python3 attacks/coppersmith_high_bits.py
python3 bench/bench_coppersmith.py     # writes bench_results.json
```

## 🧭 Benchmark Principles · Benchmark 原则

- Fixed seeds and parameter grids; measure generate → attack → verify p·q = N
- Metrics: **success rate, time-to-boundary, LLL cost vs. lattice dimension**
- Baseline: [RsaCtfTool](https://github.com/RsaCtfTool/RsaCtfTool) (coverage & speed)

---

📄 中文版介绍见 [README_zh.md](README_zh.md) · English version is this page.
