<div align="center">

# RSA Lattice Lab（中文版）

**纯 Python 的 RSA 格攻击与比特级攻击复现及性能对标实验室**

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)]()
[![fpylll](https://img.shields.io/badge/fpylll-0.6%2B-8A2BE2?style=flat-square)]()
[![gmpy2](https://img.shields.io/badge/gmpy2-2.2%2B-00B894?style=flat-square)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)](LICENSE)
[![Attacks](https://img.shields.io/badge/攻击-7%20个已实现-red?style=flat-square)](attacks/)

[English](README.md) · [中文](README_zh.md)

</div>

---

## 项目定位

本项目是一个 **RSA 经典密码分析攻击**的工作实验室，围绕三个目标：

1. **复现** —— 理论成熟但缺乏公开参考代码的攻击方法（如完整约束的 Heninger–Shacham、Ernst 等人的部分密钥暴露），从论文出发重新实现，并用实验验证理论边界。
2. **零 SageMath 依赖** —— 每个攻击都是纯 Python（`fpylll` + `gmpy2` + `sympy`）。这是与现有工具的核心差异：RsaCtfTool 等工具的整个 Coppersmith 攻击族都委托给 Sage 脚本，在无 Sage 机器上静默失效——在我们的无 Sage、无外网 HPC 服务器上它们只是一份攻击名目清单，而本项目的实现能真正跑通并成功。
3. **Benchmark 而非轶事** —— 每个攻击附带子进程隔离的 benchmark 网格（固定种子，生成 → 攻击 → 验证 p·q = N），存在可比 baseline 时做同用例同机器的正面对标。

## 已实现的攻击

| 攻击 | 论文 | 前提条件 | 状态 |
|---|---|---|---|
| Coppersmith 高位攻击 | Coppersmith '96 / Howgrave-Graham | 已知 p 的高位 | ✅ 验证到 N^¼ 理论边界 |
| Boneh–Durfee（Herrmann–May） | Boneh–Durfee '99 / H-M '08 | d < N^0.292 | ✅ 0.27 验证通过，边界处需格参数 (6,3) |
| Heninger–Shacham（双约束版） | H–S '09 | p,q 随机比特泄露 ≥50% | ✅ 512/1024-bit 秒级 |
| Heninger–Shacham（进位链版） | H–S '09 Algorithm 1 | p,q,d,dp,dq 比特泄露 | ✅ 导出位算法验证成功：80%→60% 泄露 0–677s；50% 以下受纯 Python 吞吐限制（numpy 向量化是通往 0.27% 的已识别路径） |
| Heninger–Shacham（朴素完整版） | H–S '09 | — | ⚠️ 负结果 + 根因（成对未知数半失效约束） |
| 部分密钥暴露 — MSB | B–D–Frankel '98 / Ernst et al. | d 的 MSB，任意 e（含 65537） | ✅ t≤22 任意 e；50% 需三变量格（w 可直接恢复的洞见已记录） |
| 部分密钥暴露 — LSB | Ernst et al. | d 的比特泄露 | ✅ e=3: 50%/35%；e=65537: 50% |
| ROCA（512-bit） | Nemec et al. '17 | Infineon 式结构素数 | ✅ 5/5 |
| ROCA（1024-bit） | Nemec et al. '17 | 参数化 primorial M≈2^272 | ✅ 3/3，X-slack=0 教训 |

每个攻击都如实记录自己的边界：什么可行、什么不可行、**为什么**——完整复现日志见 `docs/experiment_log.md`（含"成对未知数半失效约束"的统一分析，以及首一化坑 `f=[A,Y] → f'=x+A·Y⁻¹`——该坑在 ROCA 与 PKE 两个实现中被独立发现）。

## 用法

任何装有 `fpylll`、`gmpy2`、`sympy` 的机器（Python ≥3.9；无需 Sage、无需 GPU、无需外网）：

```bash
# 自测
python3 attacks/coppersmith_high_bits.py
python3 attacks/boneh_durfee.py
python3 attacks/heninger_shacham.py
python3 attacks/heninger_shacham_carry.py
python3 attacks/partial_key_exposure.py
python3 attacks/ernst.py
python3 attacks/roca.py
python3 attacks/roca2.py

# benchmark 网格（子进程隔离，输出 bench_*_results.json）
python3 bench/bench_coppersmith.py
python3 bench/bench_bd.py
python3 bench/bench_hs.py
python3 bench/bench_pke.py
python3 bench/bench_roca.py

# 与 RsaCtfTool 正面对标（同用例、同机器）
python3 bench/bench_vs_rsactftool.py
```

## Benchmark 亮点

**环境**：160 核 aarch64 服务器，502 GB 内存，无 GPU，无外网。

| 攻击 | 场景 | 结果 |
|---|---|---|
| Coppersmith | 1024-bit N，已知 p 高位 55% | 3/3，中位 0.13 s |
| Coppersmith | 恰好 50%（N^¼ 理论界） | 失败——实证 ε 缺口存在 |
| Boneh–Durfee | 1024-bit，d < N^0.27 | 3/3，中位 9.8 s（格参数 (6,3)） |
| Heninger–Shacham | 512-bit，50% 比特泄露 | 3/3，中位 0.10 s |
| Heninger–Shacham（进位链） | 512-bit，60–80% 五参数泄露 | ✅ 0–677 s（导出位算法） |
| PKE（LSB） | 512-bit，e=3，35% 泄露 | 3/3，中位 14.4 s |
| PKE（LSB） | 512-bit，e=65537，50% 泄露 | 3/3，中位 133 s（浅层 k 预筛） |
| ROCA | 512-bit Infineon 素数 | 5/5，a 枚举 8–33 轮 |
| ROCA | 1024-bit Infineon 素数 | 3/3，中位 91 s |
| vs RsaCtfTool | 已知 p 高位 / d 低位场景 | **我方 9/9，baseline 0/9（被 Sage 阻断）**；wiener 级攻击打平 |

数据中的两个结构性观察：耗时随**格维度**增长而非模数大小（同 m 下 1024-bit ≈ 256-bit），逼近理论边界的代价是格维度增长而非按 N 的规模。

## 目录结构

```
attacks/    # 9 个攻击模块（7 个完整可用 + 2 个带根因分析的负结果记录），
            # 自包含，各带自测
bench/      # 10 套 benchmark 网格 + 结果（JSON）+ RsaCtfTool 对标
docs/       # 调研报告（2026 "RSA 被攻破"传闻分析）、实验日志
archive/    # 2023 年密码大赛旧内容（仅存档）
```

## 调研背景

对 2026 年 "RSA 被攻破" 传闻链做了完整溯源：RSA-2048 不受影响；真实事件是 RSA-896/260 的 GPU 工程化分解（无新算法）与 DeepMind 关于过时 1024-bit 签名伪造成本的两篇工作论文。完整分析见 `docs/survey_2026-11.md`。

## 许可证

[MIT](LICENSE)——研究与教育用途自由使用。将本仓库用于攻击非自有系统，责任自负。
