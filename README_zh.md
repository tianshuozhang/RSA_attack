<div align="center">

# 🔓 RSA Attack Lab（中文版）

**基于格方法的 RSA 攻击复现与性能对标实验室**

![Python](https://img.shields.io/badge/Python-3.9+-3776AB?style=flat-square&logo=python&logoColor=white)
![fpylll](https://img.shields.io/badge/fpylll-0.6-8A2BE2?style=flat-square)
![gmpy2](https://img.shields.io/badge/gmpy2-2.2-00B894?style=flat-square)
![Topic](https://img.shields.io/badge/Topic-密码分析-red?style=flat-square)

</div>

---

## 📖 项目简介

本仓库是一个 **RSA 经典攻击**的复现与测试实验室，目标是：

1. **系统性调研** RSA 攻击方法的最新进展；
2. **复现**那些理论成熟但缺乏公开代码的前沿攻击（论文复现工作）；
3. **建立可复跑的 benchmark**，与 RsaCtfTool 等现有工具做性能对标，力争超越。

### 关于“RSA 被攻破”的传闻（2026-11 调研结论）

**RSA-2048 并没有被攻破。** 近期传闻源自三件真实但被夸大的事件：

- **RSA-896 被分解**（2026-09-19）：Anthropic 员工 Stephen Weis 让 Claude 将 CADO-NFS 移植到 GPU，2048 张卡跑约 10 天（约 30 GPU 年）分解了 270 位挑战数。**没有新算法**，纯属工程化并行实现，作者本人明确表示 2048-bit 不受影响。
- **RSA-260 被分解**（2026-09-03）：Cognition 的 Eric Lu 用 Devin agents 重写 CADO-NFS，约 4900 GPU 天（约 $400k）。
- **Google DeepMind 两个 working papers**（2026-11-06）：AI agents 针对的是 **过时的 1024-bit RSA** —— 一个把签名伪造成本降低约 1600 倍（需 raw signing 接口的强假设），另一个降低平均分解成本。

Scott Aaronson 的 "factoring in P" 说法是无证据的口头猜测，多位密码学家公开反驳。完整溯源见 [docs/survey_2026-11.md](docs/survey_2026-11.md)。

## 🗺️ 攻击路线图

| 攻击 | 类型 | 状态 | 入口 |
|---|---|---|---|
| **Coppersmith 高位攻击** | 已知 p 的高位比特 | ✅ 已复现 + benchmark | `attacks/coppersmith_high_bits.py` |
| **Boneh–Durfee** | 小私钥指数（d < N^0.292） | 🔄 从 Sage 迁移中 | `attacks/boneh_durfee.sage` |
| **Howgrave-Graham 单变量** | 已知 p 的比特（Sage 参考实现） | 📝 参考实现 | `attacks/coppersmith_howgrave_univariate.sage` |
| **Heninger–Shacham** | 随机比特恢复私钥 | ⬜ 计划中 | — |
| **部分私钥暴露**（d 的 MSB/LSB） | 边信道后处理 | ⬜ 计划中 | — |
| **ROCA** | 结构化素数 | ⬜ 计划中 | — |

## 🔬 已验证结论

`attacks/coppersmith_high_bits.py` —— 纯 Python 实现（fpylll + gmpy2 + sympy），**不依赖 SageMath**：

| N 规模 | 已知 p 高位比例 | 成功率 | 中位耗时 |
|---|---|---|---|
| 256 b | 55% | 3/3 | 0.08 s |
| 512 b | 55% | 3/3 | 0.10 s |
| 1024 b | 55% | 3/3 | 0.13 s |
| 任意 | 50%（N^¼ 理论边界） | 失败 | 印证 Howgrave–Graham 界的 ε 损失 |

**运行时间随格维度增长而非 N 的规模**：同等 m 下 1024-bit 与 256-bit 耗时几乎相同——这正是格攻击复杂度的本质特征。完整实验日志：[docs/experiment_log.md](docs/experiment_log.md)。

## 📁 目录结构

```text
RSA_attack
├── attacks/    # 攻击实现（自包含，可直接运行）
├── bench/      # benchmark 脚本与结果（对标 RsaCtfTool 等 baseline）
├── docs/       # 调研报告、实验日志
└── archive/    # 2023 年密码大赛旧内容（仅存档）
```

## 🚀 使用方法

攻击代码自包含，任何装有 `fpylll`、`gmpy2`、`sympy` 的机器均可运行：

```bash
python3 attacks/coppersmith_high_bits.py
python3 bench/bench_coppersmith.py     # 输出 bench_results.json
```

## 🧭 Benchmark 原则

- 固定种子与参数网格；流程为 生成 → 攻击 → 验证 p·q = N
- 指标：**成功率、达到理论边界所需时间、LLL 耗时随格维度增长曲线**
- Baseline：[RsaCtfTool](https://github.com/RsaCtfTool/RsaCtfTool)（覆盖度与速度对标）

## 🛠️ 实验环境

远程服务器 **NCS**（160 核 CPU / 502 GiB 内存 / 无 GPU / aarch64），无外网，Python 3.9 + gmpy2 2.2.2 + fpylll 0.6.4 + sympy 1.14。

---

📄 English version: [README.md](README.md) · 本页为中文版。
