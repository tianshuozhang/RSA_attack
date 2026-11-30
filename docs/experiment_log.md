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
