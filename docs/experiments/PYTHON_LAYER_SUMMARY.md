# FastGS Python 层实验总结

> 实验周期: 2026-03-20
> 总实验数: 74 个实验配置 × 3 场景 = 222 次训练
> 硬件: Tesla V100-SXM2-32GB
> 数据集: MipNeRF360 (bicycle, bonsai, room)
> 质量标准: 平均 PSNR ≥ baseline - 0.3dB, SSIM ≥ baseline - 0.01, LPIPS ≤ baseline + 0.01

---

## 一、最终结论

### 1.1 最优成果

在纯 Python 层优化下，达到 **1.70x 加速**（264.7s → 156.4s），PSNR 仅下降 0.27dB。

| 配置 | 迭代 | 加速 | 时间 | PSNR | SSIM | LPIPS |
|------|------|------|------|------|------|-------|
| Baseline | 30K | 1.00x | 264.7s | 29.68 | 0.856 | 0.234 |
| PRv2-28K-d025 | 28K | 1.25x | 212.1s | 29.59 | 0.857 | 0.232 |
| I25K-c | 25K | 1.36x | 195.3s | 29.53 | 0.861 | 0.226 |
| I20K-d | 20K | 1.53x | 173.0s | 29.46 | 0.865 | 0.218 |
| **I15K-g** | **15K** | **1.70x** | **156.4s** | **29.41** | **0.867** | **0.213** |

### 1.2 Python 层加速上限

- **15K 迭代是质量达标的极限**，12K 最佳配置（I12K-c）平均 PSNR=29.31，差 0.07dB 无法通过
- 10K 迭代差距更大（~0.33dB），无论怎么调参均不达标
- **进一步加速必须依赖 CUDA 层减少每迭代耗时**，而非继续减少迭代数

### 1.3 关键发现

1. **迭代数是加速的核心杠杆**：30K→15K 贡献了绝大部分加速
2. **质量补偿策略有效**：lambda_dssim 提升 + 更密致密化 + 低梯度阈值可弥补减少迭代的质量损失
3. **VCD 是净收益的**：虽有额外渲染开销，但精确筛选控制了 Gaussian 数量，替换为标准梯度致密化反而更慢
4. **渐进分辨率有效但需配合 SSIM loss**：单独使用会导致 LPIPS 退化，加 lambda_dssim 后安全

---

## 二、实验迭代过程（含成功/失败分支树）

### Phase 0: Baseline 收集

```
baseline (30K, base preset)
├── bicycle: 263.5s, PSNR 24.45
├── bonsai:  260.6s, PSNR 32.04
└── room:    270.0s, PSNR 32.55
平均: 264.7s, PSNR 29.68
```

### Phase 1: L1 单因子消融（14 个实验）

```
baseline
├── H-L1-01: iterations 20K             → 1.42x, PSNR -0.53 ❌ 质量不达标
├── H-L1-02: iterations 15K             → 1.85x, PSNR -0.82 ❌ 质量不达标
├── H-L1-03: densification_interval 1000 → 1.06x, PSNR -0.48 ❌ bicycle 严重退化
├── H-L1-04: sh_degree 2               → 1.03x, PSNR -0.13 ❌ 加速太小不值得
├── H-L1-05: sh_degree 1               → 1.05x, PSNR -0.65 ❌ 加速太小+质量差
├── H-L1-06: sparse_adam                → ❌ 代码未实现 NameError
├── H-L1-07: position_lr_init ×2       → 0.97x, PSNR -0.10 ❌ 反而更慢
│
├── M_num_cams4: VCD cameras 8→4       → 1.07x, PSNR -0.13 ✅ 安全加速
├── M_num_cams2: VCD cameras 8→2       → 1.09x, PSNR -0.56 ❌ 质量不达标
├── M_pruning07: pruning thresh 0.9→0.7 → 1.00x, PSNR -0.01 ❌ 无加速
├── M_optstep_2x: optimizer间隔×2      → 1.01x, PSNR -0.08 ❌ 加速可忽略
│
├── R_mult04: mult 0.5→0.4             → 1.06x, PSNR -0.12 ✅ 安全加速
├── R_mult03: mult 0.5→0.3             → 1.12x, PSNR -0.23 ❌ bonsai 不达标
├── R_mult02: mult 0.5→0.2             → 1.23x, PSNR -0.49 ❌ 质量不达标
└── R_randbg: random_background         → 0.96x ❌ 无效果，反而更慢
```

**L1 结论**：安全因子仅有 num_cams=4（+7%）和 mult=0.4（+6%），单独不足以达到目标。

### Phase 2: L2 组合实验（6 个实验）

```
baseline + num_cams4
├── L2-01: 30K+cams4+mult0.4           → 1.13x ✅ 首个有效组合
├── L2-02: 30K+cams4+mult0.4+全safe    → 1.11x ✅ 叠加无额外收益
├── L2-03: 25K+cams4+mult0.4           → 1.31x ❌ 质量不达标（严格模式）
├── L2-04: 20K+cams4+mult0.4+LR×2     → 1.55x ❌ 质量不达标
├── L2-05: 20K+全safe                  → 1.59x ❌ 质量不达标
└── L2-06: 15K+cams4+mult0.4+LR×2     → 2.03x ❌ 质量不达标
```

**L2 结论**：30K 下组合最多 1.13x；降迭代必须配合更多补偿。

### Phase 3: L3 迭代精细扫描（6 个实验）

```
L2-01 配置 + 微调迭代
├── L3-01: 28K+cams4+mult0.4           → 1.17x ❌ bonsai 差 0.03dB
├── L3-02: 27K+cams4+mult0.4           → 1.20x ❌ bonsai 不达标
├── L3-03: 25K+cams4+mult0.4+LR×2     → 1.31x ❌ 不达标
├── L3-04: 20K+cams4+mult0.4+interval300 → 1.49x ❌ bonsai 不达标
├── L3-05: 15K+cams4+mult0.4+interval300+LR×3 → 1.89x ❌ 不达标
└── L3-06: 10K+cams4+极端参数           → 2.95x ❌ 严重不达标
```

**L3 结论**：bonsai 是 PSNR 瓶颈场景，mult=0.4 对 bonsai 过于激进。

### Phase 4: 突破 bonsai 瓶颈（6 个实验）

```
解决 bonsai 瓶颈
├── L4-01: 28K+cams4+mult0.45          → 1.13x ✅ mult 从 0.4 提到 0.45 解决 bonsai
├── L4-02: 28K+cams4+mult0.4+dssim0.3  → 1.09x ✅ dssim 提升也能补偿
├── L4-03: 28K+cams4+mult0.4+opacity_lr×2 → 1.27x ❌ 三场景全部质量下降
├── L4-04: 27K+cams4+mult0.45          → 1.18x ❌ bonsai 仍差一点
├── L4-05: 20K+cams4+mult0.45+dssim0.3+interval300 → 1.35x ❌ bonsai 不达标
└── L4-06: 15K+cams4+mult0.45+dssim0.3+interval200 → 1.63x ❌ 不达标
```

**L4 结论**：mult=0.45 是 bonsai 安全值；lambda_dssim 提升是有效补偿手段。

### Phase 5: 渐进分辨率训练（12 个实验）

```
渐进分辨率 v1 (0.25→0.5→1.0 三阶段)
├── ProgRes-01: 28K+v1                  → 1.49x ❌ bicycle LPIPS 严重退化 0.343
├── ProgRes-02: 20K+v1                  → 1.91x ❌ 质量不达标
├── ProgRes-03: 15K+v1                  → 2.42x ❌ 质量不达标
└── ProgRes-04: 10K+v1                  → 4.12x ❌ 质量严重不达标

渐进分辨率 v2 (0.5→1.0 两阶段, 40% cutoff)
├── ProgResV2-28K: 28K+v2               → 1.33x ❌ bicycle LPIPS 退化
├── ProgResV3-28K: 28K+v3(0.5→0.75→1.0) → 1.35x ❌ bicycle 不达标
├── ProgResV4-28K: 28K+v4(0.25→...→1.0) → 1.37x ❌ 不达标
├── ProgResV2-20K: 20K+v2               → 1.82x ❌ 不达标
├── ProgResV3-15K: 15K+v3               → 2.10x ❌ 不达标
└── ProgResV2-10K: 10K+v2               → 3.19x ❌ 不达标

渐进分辨率 v2 + lambda_dssim 补偿 ← 关键突破
├── PRv2-28K-d03:  28K+v2+dssim0.3      → 1.17x ✅ 全部达标但加速小
└── PRv2-28K-d025: 28K+v2+dssim0.25     → 1.25x ✅✅ 全部达标，最优 28K 配置
```

**Phase 5 结论**：渐进分辨率单独使用 LPIPS 退化；加 lambda_dssim=0.25 后安全。v2（两阶段 40% cutoff）优于多阶段。

### Phase 6: 替换 VCD 为标准梯度致密化（5 个实验）

```
GradDensify（移除 VCD，使用 vanilla 3DGS 梯度致密化）
├── GradDensify-01: 30K                 → 0.78x ❌ 反而更慢！bicycle GS 爆炸到 1.2M
├── GradDensify-02: 28K                 → 0.90x ❌ 更慢
├── GradDensify-03: 20K                 → 1.34x ❌ 质量不达标
├── GradDensify-04: 28K+interval1000    → 1.18x ❌ 质量不达标
└── GradDensify-05: 15K                 → 1.81x ❌ 质量不达标
```

**Phase 6 结论**：VCD 虽有额外渲染开销，但精确筛选控制了 Gaussian 数量。替换后 GS 数量失控，渲染反而更慢。

### Phase 7: 迭代次数递减系列（25K→20K→15K→12K→10K）

```
从 PRv2-28K-d025 (1.25x) 逐步降低迭代次数

25K 系列 (4 个实验):
├── I25K-a: dssim0.25 直接降           → 1.36x ❌ bonsai 差 0.04dB
├── I25K-b: 30% cutoff                 → 1.29x ❌ bonsai 不达标
├── I25K-c: dssim0.3 ✅✅              → 1.36x ✅ 最优 25K
└── I25K-d: interval400                → 1.31x ✅ 达标但稍慢

20K 系列 (4 个实验):
├── I20K-a: dssim0.3 直接降            → 1.58x ❌ 差 0.04dB
├── I20K-b: 20% cutoff                 → 1.46x ❌ 不达标
├── I20K-c: dssim0.3+interval300       → 1.46x ❌ 差 0.02dB
└── I20K-d: dssim0.35+interval400 ✅✅ → 1.53x ✅ 最优 20K

15K 系列 (8 个实验):
├── I15K-a: 直接从 20K-d 降            → 1.94x ❌ 差 0.10dB
├── I15K-b: dssim0.4+interval300       → 1.70x ❌ 差 0.08dB
├── I15K-c: 20% cutoff                 → 1.78x ❌ 差 0.10dB
├── I15K-d: 20%+dssim0.4+interval200   → 1.53x ❌ 差 0.08dB（GS 爆炸到 1.5M）
├── I15K-e: grad_thresh0.0001+interval300 → 1.75x ❌ 差 0.04dB
├── I15K-f: 极端低阈值                  → 0.79x ❌ GS 爆炸到 4.3M 反而更慢！
├── I15K-g: grad0.0001+interval200+early_stop10K ✅✅ → 1.70x ✅ 最优 15K ★
└── I15K-h: 20%+极端低阈值             → 0.90x ❌ GS 爆炸

12K 系列 (4 个实验):
├── I12K-a: 从 15K-g 直接降            → 2.13x ❌ 差 0.07dB
├── I12K-b: dssim0.4+interval150       → 1.94x ❌ 差 0.02dB（最接近！）
├── I12K-c: interval100                → 1.78x ❌ PSNR OK 但时间反增
└── I12K-d: 20% cutoff                 → 1.87x ❌ 差 0.03dB

10K 系列 (4 个实验):
├── I10K-a: 从 15K-g 直接降            → 2.79x ❌ 差 0.33dB
├── I10K-b: dssim0.4+interval150       → 2.55x ❌ 差 0.23dB
├── I10K-c: 20%+interval100            → 2.12x ❌ 差 0.13dB
└── I10K-d: very early densify stop    → 2.29x ❌ 差 0.15dB
```

**Phase 7 结论**：
- 每降一级迭代需要更多补偿：dssim↑, interval↓, grad_thresh↓
- 15K 是极限，12K 差 0.02-0.07dB 始终无法突破
- grad_thresh 过低（0.0001 + grad_abs_thresh 0.0003）会导致 GS 数量爆炸到 400 万+，反而更慢

---

## 三、有效改进总结

| # | 改进方向 | 贡献 | 最优值 | 原理 |
|---|---------|------|--------|------|
| 1 | **减少迭代次数** | 核心加速来源 | 30K→15K | 直接减少总计算量 |
| 2 | **VCD 采样相机减半** | +7% | num_cams=4 | 每次致密化少 8 次渲染 |
| 3 | **渐进式分辨率训练** | +10-20% | 0.5x@40%→1.0x | 前期 1/4 像素量 |
| 4 | **lambda_dssim 提升** | 质量补偿 | 0.25-0.35 | SSIM loss 补偿结构质量 |
| 5 | **紧凑包围盒缩小** | +5% | mult=0.45 | 减少 tile 覆盖数 |
| 6 | **低梯度阈值** | 质量补偿 | grad_thresh=0.0001 | 更快建立 Gaussian 几何 |
| 7 | **更密致密化间隔** | 质量补偿 | interval=200 | 更频繁致密化 |
| 8 | **提前结束致密化** | +5% | densify_until=10K@15K | 节省后段致密化开销 |

### 关键洞察：补偿机制随迭代递减的演进

```
30K: 无需补偿
28K: +lambda_dssim 0.25（轻度 SSIM 补偿）
25K: +lambda_dssim 0.3（中度补偿）
20K: +lambda_dssim 0.35 + interval 400（结构补偿+频率补偿）
15K: +lambda_dssim 0.35 + interval 200 + grad_thresh 0.0001 + early_stop（全面补偿）
```

---

## 四、无效改进总结

| # | 尝试方向 | 实验数 | 结果 | 原因 |
|---|---------|--------|------|------|
| 1 | **替换 VCD 为标准梯度致密化** | 5 | 反而更慢 (0.78x) | VCD 控制 GS 数量，标准致密化导致 GS 爆炸 |
| 2 | **SH degree 降低 (3→2/1)** | 2 | 加速仅 3-5% | 不值得质量损失 |
| 3 | **SparseGaussianAdam** | 1 | 运行失败 | Python 层未暴露接口（CUDA kernel 存在但未集成到训练循环） |
| 4 | **opacity_lr ×2** | 1 | 质量下降 | 三场景全部退化 |
| 5 | **random_background** | 1 | 无效果 | 反而更慢 0.96x |
| 6 | **optimizer_step 间隔×2** | 1 | 仅 1% 加速 | 可忽略 |
| 7 | **position_lr_init ×2** | 1 | 反而更慢 | 无正面效果 |
| 8 | **pruning_score 阈值 0.9→0.7** | 1 | 无加速 | 对速度无影响 |
| 9 | **极端低 grad_abs_thresh** | 2 | GS 爆炸到 400万+ | 训练反而更慢（I15K-f: 0.79x） |
| 10 | **多阶段渐进分辨率 (v3/v4)** | 2 | 不优于两阶段 v2 | 复杂度增加但无额外收益 |
| 11 | **densification_interval 1000** | 1 | 质量退化 | 致密化不足，bicycle 严重退化 |
| 12 | **12K/10K 迭代** | 8 | 始终差 0.02-0.33dB | 收敛不足，无法用参数补偿 |
