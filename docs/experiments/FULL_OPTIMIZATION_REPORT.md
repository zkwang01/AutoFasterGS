# FastGS 全面优化最终报告（Python + CUDA）

> 生成时间: 2026-03-21
> 实验周期: 2026-03-20 ~ 2026-03-21
> 总实验数: ~110+ 个实验配置 × 3 场景
> 硬件: 8× Tesla V100-SXM2-32GB
> 数据集: MipNeRF360 (bicycle, bonsai, room)
> 质量标准: **平均 PSNR** 模式

---

## 一、最终最优配置

### Baseline 参考
```
加速: 1.00x | 时间: 264.7s | 平均 PSNR: 29.68 | SSIM: 0.856 | LPIPS: 0.234
```

### Standard 版本 (28K) — PRv2-28K-d025
**质量约束: 平均 PSNR ≥ baseline - 0.15dB = 29.533**

```
加速: 1.25x | 时间: 212.1s | 平均 PSNR: 29.59 (-0.09dB) ✅
优化器: default (PyTorch Adam)
代码修改: num_cams 8→4 + 渐进分辨率 v2
CLI: --iterations 28000 --position_lr_max_steps 28000 --mult 0.45 --lambda_dssim 0.25
```

| 场景 | 时间 | PSNR | SSIM | LPIPS | GS |
|------|------|------|------|-------|-----|
| bicycle | 207.4s | 24.427 | 0.702 | 0.309 | 426K |
| bonsai | 216.9s | 31.848 | 0.940 | 0.193 | 272K |
| room | 212.0s | 32.497 | 0.929 | 0.195 | 319K |

> 注: SparseAdam 在 28K 上无法通过平均 PSNR -0.15dB 约束。

### ★ Flash 版本 (16K) — C1-16K （新！SparseAdam 加速）
**质量约束: 平均 PSNR ≥ baseline - 0.30dB = 29.383**

```
加速: 1.90x | 时间: 139.4s | 平均 PSNR: 29.46 (-0.22dB) ✅
优化器: sparse_adam (CUDA SparseGaussianAdam)
代码修改: num_cams 8→4 + 渐进分辨率 v2
CLI: --iterations 16000 --position_lr_max_steps 16000 --mult 0.45 --lambda_dssim 0.35
     --densification_interval 200 --densify_until_iter 10000 --grad_thresh 0.0001
     --optimizer_type sparse_adam
```

| 场景 | 时间 | PSNR | SSIM | LPIPS | GS |
|------|------|------|------|-------|-----|
| bicycle | 136.7s | 24.534 | 0.719 | 0.281 | ~1050K |
| bonsai | 147.0s | 31.944 | 0.944 | 0.183 | ~620K |
| room | 134.5s | 31.888 | 0.932 | 0.184 | ~730K |

**vs 之前 Flash 版本 I15K-g (1.70x)**: +12% 加速提升，得益于 SparseAdam + 16K（多 1K 迭代补偿质量）

---

## 二、Flash 版本 SparseAdam 扫描结果

| 配置 | 迭代 | 平均时间 | 加速比 | 平均 PSNR | 通过 |
|------|------|---------|--------|----------|------|
| I15K-g (default Adam) | 15K | 156.4s | 1.70x | 29.411 | ✅ |
| C1-15K (sparse_adam) | 15K | 134.9s | 1.96x | 29.373 | ❌ 差0.01 |
| **C1-16K (sparse_adam)** | **16K** | **139.4s** | **1.90x** | **29.455** | **✅** |
| C1-17K (sparse_adam) | 17K | 149.6s | 1.77x | 29.497 | ✅ |
| C1-18K (sparse_adam) | 18K | 144.3s | 1.83x | 29.451 | ✅ |
| C1-20K (sparse_adam) | 20K | 162.9s | 1.62x | 29.364 | ❌ |

**C1-16K 是最优平衡点**: 比 15K 多 1K 迭代足以补偿 SparseAdam 质量损失，同时保持 1.90x 加速。

---

## 三、Standard 版本 SparseAdam 扫描结果

| 配置 | 迭代 | 平均时间 | 加速比 | 平均 PSNR | 通过(-0.15dB) |
|------|------|---------|--------|----------|------|
| **PRv2-28K-d025 (default)** | **28K** | **212.1s** | **1.25x** | **29.591** | **✅** |
| C1-28K (sparse_adam) | 28K | 195.8s | 1.35x | 29.418 | ❌ |
| C1-28K-d04 | 28K | 218.9s | 1.21x | 29.487 | ❌ |
| C1-30K (sparse_adam) | 30K | 209.7s | 1.26x | 29.460 | ❌ |

**SparseAdam 在 Standard 版本上无法通过 -0.15dB 约束。** PRv2-28K-d025 保持最优。

---

## 四、CUDA 层发现

### Per-Splat Backward 已在 FastGS 中实现
**重大发现**: FastGS 的 backward.cu 已经包含 per-splat 并行化（warp-level cooperative groups），与 TamingGs rasterizer 分支的实现几乎完全一致。FastGS 基于 SpeedySplat，已集成了这一优化。

### FastGS 已有的 CUDA 优化（无需额外实现）
| 优化 | 状态 | 说明 |
|------|------|------|
| Per-splat backward | ✅ 已有 | warp-level 并行，register 累加 + 单次 atomicAdd |
| `__expf` fast exp (forward) | ✅ 已有 | alpha blending 已使用快速近似 |
| AccuTile 精确 tile 计算 | ✅ 已有 | SpeedySplat 核心技术 |
| SparseGaussianAdam | ✅ 已有 | CUDA kernel 存在，本轮修复 import 并启用 |
| Fused SSIM | ✅ 已有 | 使用 fused_ssim 包 |
| Separate SH optimizer | ✅ 已有 | SH rest 按频率分段更新 |

### 已证明无效的 CUDA 优化
| 方向 | 结果 |
|------|------|
| backward.cu `__expf` | 无加速效果 |
| 额外 warp reduction | 已有 register 累加模式 |

---

## 五、总结

### 加速达成

| 版本 | 基准 | 最终配置 | 加速比 | 提升来源 |
|------|------|---------|--------|---------|
| **Standard (28K)** | 1.00x | PRv2-28K-d025 | **1.25x** | Python 层优化 |
| **Flash (16K)** | 1.00x | C1-16K | **1.90x** | Python 层 + SparseAdam |

### 各优化贡献分解 (Flash 版本)

| 优化 | 单独贡献 | 累积加速 |
|------|---------|---------|
| 迭代 30K→16K | ~47% 时间节省 | ~1.89x |
| VCD 相机减半 | ~7% | — |
| 渐进分辨率 | ~10-15% | — |
| SparseGaussianAdam | ~12% | 1.70x → 1.90x |
| lambda_dssim 补偿 | 质量恢复 | — |
| 低梯度阈值 | 质量恢复 | — |
| 更密致密化间隔 | 质量恢复 | — |

### 启动命令

**Standard 版本**:
```bash
git apply docs/experiments/diffs/progresv2_cams4_clean.patch
# 然后运行 (参考 USAGE.md 第二章)
python train.py ... --iterations 28000 --position_lr_max_steps 28000 --mult 0.45 --lambda_dssim 0.25
```

**Flash 版本**:
```bash
git apply docs/experiments/diffs/progresv2_cams4_clean.patch
# 然后运行
python train.py ... --iterations 16000 --position_lr_max_steps 16000 --mult 0.45 --lambda_dssim 0.35 \
  --densification_interval 200 --densify_until_iter 10000 --grad_thresh 0.0001 \
  --optimizer_type sparse_adam
```
