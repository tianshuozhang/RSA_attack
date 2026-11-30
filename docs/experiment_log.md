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
