# 实验日志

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
