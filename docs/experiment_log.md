# 实验日志

## 统一测试环境（所有 benchmark 数据的运行配置）

- CPU: 海思鲲鹏 920 (aarch64), 2 路 × 80 核, 最高 2.9 GHz（单进程单线程计时，未并行化）
- 内存: 502 GB
- OS: Huawei Cloud EulerOS 2.0 (aarch64), glibc 2.34
- Python 3.9.9 + gmpy2 2.2.2 + fpylll 0.6.4 + sympy 1.14.0
- 网络: 无（离线）

---

## 2026-11-30: Coppersmith high-bits 攻击复现（首个可跑实现）

**实现**: `attacks/coppersmith_high_bits.py`（纯 Python: fpylll LLL + sympy ground_roots + 二分兜底，无 Sage 依赖）
**环境**: NCS (160 core / 502G, aarch64, python3.9 + gmpy2 2.2.2 + fpylll 0.6.4 + sympy 1.14)

### 结果（3 seeds/组）

| N | 已知 p 高位比例 | 成功率 | 中位耗时 | 备注 |
|---|---|---|---|---|
| 256b | 60% | 3/3 | 0.01s | m=4 |
| 256b | 55% | 3/3 | 0.08s | |
| 256b | 52% | 2/3 | 6.9s | 接近边界，失败 case 是 LLL 启发式未达理论界 |
| 512b | 60% | 3/3 | 0.01s | |
| 512b | 55% | 3/3 | 0.10s | |
| 512b | 52% | 3/3 | 6.1s | |
| 1024b | 60% | 3/3 | 0.01s | |
| 1024b | 55% | 3/3 | 0.13s | |
| 1024b | 52% | 3/3 | 13.2s | |

### 观察

- **理论边界验证**: 已知 55% 高位（> N^(1/4) 所需）秒解；恰好 50%（理论边界 N^(1/4)·素数一半）失败——Howgrave-Graham 界的 ε 损失真实存在，m 增大只渐进逼近不跨越。
- 时间随 m 增大主导（LLL 24×24 格约几秒），而非 N 大小——1024-bit 与 256-bit 同 m 下耗时几乎相同，体现"格攻击复杂度只依赖格维度不依赖模数大小"的特征。
- 调试教训（记录给未来复现工作）：fpylll 的 `IntegerMatrix` 构建后 `B[r,c]=int(v)` 必须显式 int()，mpz/大数直接赋值行为异常导致行内容错乱，症状是"所有行 skip 整除检查"。

### 下一步

1. Boneh-Durfee（已有 sage 旧实现，迁移到 fpylll 纯 Python 并 benchmark）
2. Heninger-Shacham RSA 密钥比特恢复
3. RsaCtfTool baseline 对标（覆盖度 + 速度）

## 2026-11-30 (续): Boneh-Durfee 攻击复现（Herrmann-May 变体，纯 Python）

**实现**: `attacks/boneh_durfee.py`（fpylll + sympy，无 Sage）— 从旧 sage 实现迁移
**Benchmark**: `bench/bench_bd.py`（子进程隔离，避免跨组状态污染）

### 结果（3 seeds/组，子进程隔离）

| N | delta (d < N^delta) | 格参数 (m,t) | 成功率 | 中位耗时 |
|---|---|---|---|---|
| 512 b | 0.20 | (3,1) | 3/3 | 0.41 s |
| 512 b | 0.25 | (3,1) | 3/3 | 0.41 s |
| 512 b | 0.27 | (6,3) | 3/3 | 5.97 s |
| 1024 b | 0.20 | (3,1) | 3/3 | 0.46 s |
| 1024 b | 0.25 | (3,1) | 3/3 | 0.47 s |
| 1024 b | 0.27 | (6,3) | 3/3 | 9.75 s |

### 关键实现要点（复现坑，写给未来）

1. **polZ 正规化**: pol = x(A+y)+1 在商环 xy+1-u 下 = xA + u（推导易错）
2. **y 界**: |y| = (p+q)/2 ≈ N^0.5，YY 必须取 2·isqrt(N)+2 而非 isqrt(e)+1（e 可能比 N 小不少）
3. **p+q 恢复公式**: S = 1 - 2·y0（由 phi = 2(A+y0) 推出；最初写成 -2(A+y0) 浪费一轮调试）
4. **resultant 求根是最大坑**:
   - ground_roots 需分解 256bit 常数项 → 不可行
   - nroots/real_roots 在 15 次大系数多项式上卡死（>900s）
   - **可行方案**: 变号二分 + 偶重根兜底（平方自由分解 gcd(f, f') 降次后二分）
   - row_to_poly 保持未展开形式（expand 巨慢，raw resultant 0.1s）
5. **格参数与 delta 的关系**: delta 越接近 0.292 需要越大的 (m,t)；mm=5,tt=2 对 delta=0.27 是确定性失败，(6,3) 稳定成功——理论边界需要格维度补偿
6. **benchmark 必须子进程隔离**: 同进程跨组运行出现假阴性（疑似 sympy/fpylll 全局状态），子进程隔离后结果稳定

### 与 Coppersmith 对比

- BD 同样呈现"耗时随格维度而非 N 规模"特征（512b 与 1024b 同参数耗时几乎相同）
- delta=0.27 时格从 (3,1) 升到 (6,3)，耗时从 0.4s 跳到 6-10s——逼近 0.292 理论边界的代价是格维度增长

## 2026-12-01: Heninger-Shacham 比特级密钥恢复（双约束实现版）

**实现**: `attacks/heninger_shacham.py`（纯 Python int，无格）
**Benchmark**: `bench/bench_hs.py`（子进程隔离）

### 结果（3 seeds/组）

| N | p/q 泄露率 | 成功率 | 中位耗时 |
|---|---|---|---|
| 512 b | 60% | 3/3 | 0.01 s |
| 512 b | 50% | 3/3 | 0.10 s |
| 1024 b | 60% | 3/3 | 0.01 s |
| 1024 b | 50% | 2/3 | 1.4 s |

### 实现要点与边界（重要）

- 算法: 低位→高位逐位分支定界。每步约束: (1) p·q ≡ N mod 2^{k+1}（分支 4→~2）; (2) MSB 下界不等式; (3) 泄露比特硬约束。beam 评分: p+q 距 2√N 偏差。
- **有效工作区: leak ≥ 50%**。45% 及以下候选数呈 2^{(1-2·leak)·k} 指数增长（无剪枝时 leak=0.3 在 k=66 处爆到 5.6M），beam 评分在低 k 段无区分力, 真解会被挤出（k≈47 处 rank 36k > beam 20k）。
- **原文 0.27% 结论需要 5 约束方程联立**（p·q=N、e·d=1+kφ、d_p、d_q CRT 方程），增长率 2^{0.011k} → 候选峰值 ~2^13 可控。本实现尝试加入 e·d ≡ 1+K·φ 约束时发现 **K 的自由度使约束失效**（S=N+1-p-q 是偶数 → K·S mod 2^{k+1} 对任意 lhs 有解 → 无过滤力），必须像原文那样把 d_p/d_q 的 CRT 约束一起联立才有压制度。完整版列为后续工作。
- 耗时与 N 规模无关（逐位循环），与 n_bits 线性 × 候选峰值。

## 2026-12-01 (续): Partial Key Exposure 与 ROCA

### Partial Key Exposure（`attacks/partial_key_exposure.py`，bench 10/10 组全过）

| 场景 | N | e | 泄露 | 成功率 | 中位耗时 |
|---|---|---|---|---|---|
| MSB (无格枚举) | 512/1024b | 3/5/17 | t=18 未知位 | 3/3 each | 0.05-0.43s |
| LSB (分支+Coppersmith) | 512b | 3 | 50% | 3/3 | 0.01s |
| LSB | 512b | 3 | 35% | 3/3 | 14.4s |
| LSB | 1024b | 3 | 50% | 3/3 | 0.02s |
| LSB | 1024b | 3 | 35% | 3/3 | 22.4s |

- **MSB 负结果**（诚实记录）: 小 e 下 d 高 n/2 位本质由 (N,k) 决定，50% MSB 泄露不含信息——无格路线需 ~2^{n/2} 次二次方程检验；50% MSB 的理论结果（Ernst et al.）依赖格方法。
- **e=65537 LSB 未支持**: k 枚举 65536 × 每 k 全深度逐位分支太慢；需要 Ernst 格方法（后续工作）。
- **关键坑（与 ROCA 同源）**: Coppersmith f=[A, 2^t] 必须首一化 f'=x + A·2^{-t} mod N——非首一系数让行列式条件退化 Y³<N，真解也打不出。修复后 35% LSB 从失败变为 13-23s 成功。

### ROCA（子代理实现 + 主会话验证，`attacks/roca.py`）

- 512-bit ROCA 模数 5/5 成功；a 枚举次数 = 真实 a+1（17/7/30/30/32），每轮 ~5s，总 36-163s。
- **坑 1**: 首一化（同上，子代理独立发现同一条对角项退化规律）。
- **坑 2**: 测试用例生成器不能用 next_prime（破坏 p ≡ 65537^a mod M 结构被剪枝误杀），必须 k 重试直到 k·M+c 本身为素数。

## 2026-12-01 (续): RsaCtfTool baseline 对标

**环境**: NCS 无 SageMath。RsaCtfTool（master, zip 部署）+ z3 wheel（manylinux_2_38 不兼容 glibc 2.34——SAGE 依赖攻击之外的 z3 攻击也暂不可用，未影响本次对标的三类攻击）。其依赖（cryptography/requests/tqdm 等）经内部镜像装齐，内置自测 65/68 通过（3 个 sage 相关失败）。

### 相同用例、相同机器对比（3 seeds/组）

| 场景 | 我方 | RsaCtfTool | 备注 |
|---|---|---|---|
| 已知 p 高位 55%（512/1024b）| **6/6, 0.44-0.51s** | 0/6, 0.24s | baseline partial_p **SAGE-BLOCKED**（无 sage 二进制直接放弃）|
| 小 d（512b, d<N^0.2）| 3/3, 0.42s | 3/3, 0.26s | baseline 用 wiener（界 0.25）；我方 BD 覆盖到 0.292 |
| 已知 d 低位 50%（512b, e=3）| **3/3, 0.01-0.05s** | 0/3, 0.2s | baseline partial_d 同样 SAGE-BLOCKED |

### 结论

1. **核心格攻击上我方全面胜出**：RsaCtfTool 的 Coppersmith 族（partial_p/partial_d/boneh_durfee 等）全部把实际计算委托给 SageMath 脚本——无 Sage 环境下它只是攻击名目清单，不能实际执行。我方纯 Python（fpylll）实现在同机器同用例上全部成功。
2. 无 sage 依赖的攻击（wiener、fermat、pollard 族等）baseline 工作正常，wiener 与我方 BD 打平（其 0.26s vs 我方 0.4s 均可用），但 wiener 只覆盖 d<N^0.25，我方 BD 到 0.292。
3. RsaCtfTool 的定位是 CTF 工具聚合（68 攻击名目 + factordb 在线查询），本仓库定位是论文级复现 + 纯 Python 可移植实现——**差异化明确：在无 Sage/无外网的生产 HPC 环境，本仓库的攻击是可用的那部分**。

## 2026-12-01 (续): Ernst 主题深化 — e=65537 LSB 修复 + HS 完整版负结果

### e=65537 LSB 50% 场景（新增支持，之前"NOT SUPPORTED"）

**方法**: k 枚举（< 65537）加**浅层预筛**——每个 k 由 `k·φ ≡ e·dLSB-1 (mod 2^t)` 解出 φ 候选，只做 17 层联立 (p·q, (p-1)(q-1)) 浅分支（微秒级/k），幸存 k 才进入全深度分支。

| N | e | 泄露 | 成功率 | 中位耗时 |
|---|---|---|---|---|
| 512 b | 65537 | 50% LSB | 3/3 | 133 s |
| 1024 b | 65537 | 50% LSB | 单次 69s 可行（3-seed 网格偶发超时 worker 上限） | — |

**e=65537 LSB 35% 仍不可行**（诚实记录）：浅层预筛后仍有 ~2734/57344 个假 k 幸存——联立逐位约束对"成对未知数"半失效（2 自由 bit vs 1 bit 约束/变量，与 HS 完整版同一根源），深层不减。真解法是 Ernst 多变量格（future work）。

### HS 完整 5 约束版（负结果 + 根因，见 attacks/heninger_shacham_full.py）

数学正确的"每步全模重验"式实现渐近失败：50% 泄露下状态每步 ×2-4（k=11 处 1200 万）。**根因**: e·d ≡ 1+K·S 型约束（S 偶）在逐位展开中对 (d, K) 成对未知数半失效；K < e 上界剪枝只在 K 位数耗尽后（k>17）生效。论文原文用**进位链（Algorithm 1）**使 d 的位成为导出量而非自由量——分支只发生在 (p,q) 上。正确实现需 1-2 天专注工作，已留路线图。

### 50% MSB 大 e（Ernst 主体场景）—— 分析后判定未实现

数值分析: e=65537 时 k 真值仅 15 位但 φ 候选区间宽 2^257（逐点枚举不可行）；正确路线是三变量 (r,k,s) Coppersmith 格（Ernst 核心构造），实现量与 BD 同级但变量更多——留作后续。

## 2026-12-01 (终): 三项深化结果

### 1. ROCA 1024-bit（✅ 完成，`attacks/roca2.py`）

参数化 primorial：512→M≈2^161 / 1024→M≈2^272（k 空间 2^240 < N^¼=2^256）。
**关键坑**：X 界的 slack 必须为 0——1024-bit 下 LLL 启发式达不到理论界，+8 slack 导致真 a 全 miss（实测 slack=+8 全败、slack=0 时 m=10 命中）。

| N | 成功率 | 中位耗时 | a 枚举 |
|---|---|---|---|
| 512 b | 3/3 | 133 s | 8-31 轮 |
| 1024 b | 3/3 | 91 s | 8-18 轮 |

### 2. Ernst 格方法（部分完成 + 两个重要发现，`attacks/ernst.py`）

- **发现 A（修正错误文档）**：pke_msb 的 k 枚举路线**天然支持 e=65537**（t≤22 实测 0.1s）——此前"小 e only"的标注是错的，实际限制是 t 位数而非 e。
- **发现 B（免费信息）**：`k(s-1) + e·r ≡ 1 - e·d0 (mod N)` 的左端 w 是模 N 小数（50% 泄露时 272 位 < 512 位 N），**w 可直接计算**（已数值验证）——任何后续三变量格实现都应从 w 出发，根界收紧一半。
- **50% MSB 三变量格未实现**：BD 型格不可行（BD 界 XX < e^0.292 ≈ 2^5 装不下 2k~2^16）；需要 Ernst 的 unravel-linearization 三变量 Coppersmith，实现量 ~BD 的 2 倍，留作后续。

### 3. HS 进位链版（算法突破 + 性能边界，`attacks/heninger_shacham_carry.py`）

**导出位算法正确实现**（相对 full 版的实质突破）：
- d/dp/dq 的位是**导出量**（由约束 (2)(3)(4) 从 p,q,K 低位唯一解出），分支只发生在 (p,q) 上
- 修复初始状态 bug：K/Kp/Kq 的 bit 0 必须枚举 2 分支（真 K 可为奇数）
- 验证：真前缀下导出位与真值全部 match；泄露冲突在导出位上剪枝是压制力的正确位置

| 泄露率 | 结果 | 耗时 |
|---|---|---|
| 80% | ✅ | 0.0s |
| 70% | ✅ | 5.3s |
| 65% | ✅ | 581s |
| 60% | ✅ | 677s |
| 50% | 理论可行（真解存活已验证）但纯 Python 吞吐不足（状态峰值 25M，分钟/步） | — |

**剩余障碍是工程而非算法**：状态需 numpy 数组化（uint64 列存储 + 向量化导出位）预计提速 100×，之后 50% 乃至论文 0.27% 场景可达。留作后续。

---

# 项目收官总结（2026-12-02）

## 交付物清单

**9 个攻击模块**（attacks/）:
| 模块 | 类型 | 状态 |
|---|---|---|
| coppersmith_high_bits.py | 已知 p 高位 | ✅ 完整可用 |
| boneh_durfee.py | 小 d（Herrmann–May） | ✅ 完整可用 |
| heninger_shacham.py | 比特恢复（双约束） | ✅ 完整可用 |
| heninger_shacham_carry.py | 比特恢复（进位链/导出位） | ✅ 算法验证（60% 泄露内完整可用） |
| heninger_shacham_full.py | 朴素完整版 | ⚠️ 负结果文档 |
| partial_key_exposure.py | d 的 MSB/LSB | ✅ 完整可用 |
| ernst.py | Ernst 研究（含 w 恢复） | ✅ 部分实现 + 分析 |
| roca.py | ROCA 512-bit | ✅ 完整可用 |
| roca2.py | ROCA 1024-bit | ✅ 完整可用 |

**10 套 benchmark**（bench/）+ RsaCtfTool baseline 对标 + 调研报告 + 双语 README + MIT License。

## 跨攻击的三大可复用发现（本仓库最有长期价值的部分）

1. **首一化坑**: Coppersmith 泛化 f=[A,Y] 必须首一化（f'=x+A·Y⁻¹ mod N），否则行列式界退化到 Y³<N。ROCA 与 PKE 两个独立实现先后踩中同一条规律。
2. **成对未知数半失效**: e·d ≡ 1+K·S 型约束（S 偶）在逐位展开中对 (d,K) 成对自由度净 +1——朴素联立必爆炸。正确解法是导出位（进位链），已验证。
3. **LLL 启发式与理论界的差距是真实的**: 50% p 泄露（Coppersmith）、1024-bit ROCA 的 X-slack、BD 的 delta=0.27 需 (6,3)——三个独立场景都实测到"理论可行但 LLL 实际不达界"，m 增大是通用补偿手段。

## 后续工作（按价值排序）

1. HS 进位链的 numpy 向量化（预计 100×，通向论文 0.27% 声明）
2. Ernst 三变量格（从已验证的 w 恢复出发）
3. SageMath 装机后的 RsaCtfTool 全量对标
4. 2048-bit ROCA（M≈2^535，参数化已就绪）

## 2026-12-02: RsaCtfTool + Sage 完整对标 — 环境不可行结论

尝试在 NCS 上安装 SageMath 以完成 RsaCtfTool 全量（含 Coppersmith 族）对标：
- 内部镜像 conda-forge 渠道路径 301/302 重定向到华为内网登录页（`login.huawei.com`）——**conda-forge 在内部镜像不可用**，仅 pypi 镜像可用
- SageMath 的现实安装途径只有 conda-forge（源码编译需数小时且依赖同样无源）
- **结论：Sage 版完整对标在本环境不可搭建**（除非人工从外网搬运完整 conda 依赖树，不现实）

按用户决定：README 不再以 baseline 对标为卖点。`bench/bench_vs_rsactftool.py` 与 `bench_vs_base_results.json`（无 Sage 环境下的真实实测数据：我方 9/9 vs baseline 0/9 Sage-blocked）保留在仓库作为附录数据，供有 Sage 环境的读者复跑参考。
