# FastGS Auto-Research 实验总结报告

> 生成时间: 2026-03-20
> 总实验数: 70+ 实验 × 3 场景 = 210+ 次训练
> 硬件: 8× Tesla V100-SXM2-32GB
> 数据集: MipNeRF360 (bicycle, bonsai, room)
> 质量标准: 平均 PSNR ≥ baseline - 0.3dB, 平均 SSIM ≥ baseline - 0.01, 平均 LPIPS ≤ baseline + 0.01

---

## 一、最佳配置表（30K → 15K 递减）

### Baseline (30K iterations)
```
加速: 1.00x | 时间: 264.7s | PSNR: 29.68 | SSIM: 0.856 | LPIPS: 0.234
代码修改: 无
CLI: (默认 base preset 参数)
场景参数: bicycle(grad_abs_thresh=0.0012), bonsai(highfeature_lr=0.02, grad_abs_thresh=0.0006), room(highfeature_lr=0.02, grad_abs_thresh=0.0004, mult=0.7)
```

### 28K iterations — PRv2-28K-d025
```
加速: 1.25x | 时间: 212.1s | PSNR: 29.59 | SSIM: 0.857 | LPIPS: 0.232
代码修改: num_cams 8→4 (fast_utils.py:13) + 渐进分辨率 v2 (train.py)
CLI override: --iterations 28000 --position_lr_max_steps 28000 --mult 0.45 --lambda_dssim 0.25
渐进分辨率调度: 0-40% → 0.5x分辨率, 40%+ → 1.0x全分辨率
```

### 25K iterations — I25K-c
```
加速: 1.36x | 时间: 195.3s | PSNR: 29.53 | SSIM: 0.861 | LPIPS: 0.226
代码修改: 同上 (num_cams=4 + 渐进分辨率 v2)
CLI override: --iterations 25000 --position_lr_max_steps 25000 --mult 0.45 --lambda_dssim 0.3
关键变化: lambda_dssim 从 0.25 提升到 0.3 补偿质量
```

### 20K iterations — I20K-d
```
加速: 1.53x | 时间: 173.0s | PSNR: 29.46 | SSIM: 0.865 | LPIPS: 0.218
代码修改: 同上 (num_cams=4 + 渐进分辨率 v2)
CLI override: --iterations 20000 --position_lr_max_steps 20000 --mult 0.45 --lambda_dssim 0.35 --densification_interval 400
关键变化: lambda_dssim 提升到 0.35 + 致密化间隔从 500 降到 400（更密致密化补偿少迭代）
```

### 15K iterations — I15K-g（当前最优）
```
加速: 1.70x | 时间: 156.4s | PSNR: 29.41 | SSIM: 0.867 | LPIPS: 0.213
代码修改: 同上 (num_cams=4 + 渐进分辨率 v2)
CLI override: --iterations 15000 --position_lr_max_steps 15000 --mult 0.45 --lambda_dssim 0.35 --densification_interval 200 --densify_until_iter 10000 --grad_thresh 0.0001
关键变化:
  - densification_interval 200（更密致密化）
  - densify_until_iter 10000（提前在 10K 停止致密化，节省后 5K 迭代的致密化开销）
  - grad_thresh 0.0001（降低克隆阈值，更多 Gaussian 被致密化，更快达到足够点数）
```

### 各配置关键参数变化趋势

| 参数 | 30K | 28K | 25K | 20K | 15K |
|------|-----|-----|-----|-----|-----|
| iterations | 30000 | 28000 | 25000 | 20000 | **15000** |
| position_lr_max_steps | 30000 | 28000 | 25000 | 20000 | 15000 |
| num_cams | 8 | **4** | 4 | 4 | 4 |
| 渐进分辨率 | 无 | **0.5x@40%→1.0x** | 同 | 同 | 同 |
| mult | 0.5/0.7 | **0.45** | 0.45 | 0.45 | 0.45 |
| lambda_dssim | 0.2 | **0.25** | **0.3** | **0.35** | 0.35 |
| densification_interval | 500 | 500 | 500 | **400** | **200** |
| densify_until_iter | 15000 | 15000 | 15000 | 15000 | **10000** |
| grad_thresh | 0.0002 | 0.0002 | 0.0002 | 0.0002 | **0.0001** |

---

## 二、实验过程总结

### Phase 0: 初始化
1. 扫描知识库（DashGaussian, TamingGs, MiniSplatting, SpeedySplat, FastGS 共 5 个仓库）
2. 探索 FastGS 代码结构，识别速度瓶颈（VCD 多视角评分、optimizer_step 分段调度）
3. 提出 14 个候选加速方向（C1-C4, M1-M5, A1-A5），用户全部确认
4. 跑 baseline：bicycle(24.45dB/263s), bonsai(32.04dB/261s), room(32.55dB/270s)

### Phase 1: L1 单因子消融（14 个实验）
- ✅ **num_cams 8→4**: 1.07x 加速，质量无损 → 纳入后续所有配置
- ✅ **mult 0.5→0.4**: 1.06x 加速，质量无损
- ✅ **sparse_adam**: 代码未实现，失败
- ⚠️ **iterations 20K/15K**: 加速显著但质量不达标
- ❌ **SH degree 2/1**: 加速太小（~3%）不值得
- ❌ **optimizer step ×2**: 加速 1%，可忽略

### Phase 2: L2 组合实验（6 个实验）
- ✅ **L2-01 (30K+cams4+mult0.4)**: 1.13x — 首个有效组合
- ❌ 降到 25K/20K 组合全部 quality_fail

### Phase 3: L3 精细化（6 个实验）
- 发现 bonsai 是 PSNR 瓶颈场景
- 28K 迭代时 bonsai 差 0.03dB 无法通过

### Phase 4: 突破 bonsai 瓶颈（6 个实验）
- ✅ **L4-01 (28K+cams4+mult0.45)**: 1.13x — mult 从 0.4 提到 0.45 解决 bonsai
- ✅ **L4-02 (28K+cams4+mult0.4+dssim0.3)**: 1.09x — dssim 提升也能补偿

### Phase 5-6: 渐进分辨率训练（16 个实验）
- 实现 DashGaussian 风格渐进分辨率：前期低分辨率训练→后期恢复全分辨率
- ❌ 所有调度方案在严格模式下 bicycle 场景 LPIPS 超标
- ✅ **PRv2-28K-d025**: 加 lambda_dssim=0.25 成功补偿 LPIPS → **1.25x 加速**

### Phase 7: 梯度致密化替代 VCD（5 个实验）
- ❌ 标准梯度致密化反而更慢（0.94x @30K）— VCD 实际控制了 GS 数量

### Phase 8: 迭代次数递减系列（20 个实验）
- 质量标准放宽为平均模式后，系统化从 28K 降到 10K
- **关键发现**：随迭代降低，需要逐步增强 lambda_dssim、减小致密化间隔、降低梯度阈值
- 15K 是质量达标极限（I15K-g = **1.70x**）
- 12K 最接近但差 0.07 dB 未达标

---

## 三、有效改进方向（已验证）

### 1. 减少迭代次数（核心杠杆）
- **效果**: 30K→15K 可省 50% 迭代，但需配合其他优化补偿质量
- **限制**: <12K 迭代时质量急剧下降，收敛不足

### 2. 减少 VCD 采样相机数 (num_cams 8→4)
- **效果**: ~7% 加速，质量几乎无损
- **原理**: 每次致密化的额外渲染从 16 次减到 8 次
- **限制**: num_cams=2 质量开始下降

### 3. 渐进式分辨率训练
- **效果**: 约 10-20% 额外加速（前期 0.5x 分辨率节省像素计算）
- **原理**: 前期几何粗调用低分辨率，后期精调用全分辨率
- **最佳调度**: 0-40% 迭代用 0.5x，40%+ 用 1.0x
- **限制**: 更激进的调度（0.25x 起步）质量损失大

### 4. 提高 lambda_dssim（SSIM loss 权重）
- **效果**: 显著改善 SSIM/LPIPS 指标，代价是 L1 loss 略增
- **最佳范围**: 0.25-0.35（默认 0.2）
- **用途**: 补偿渐进分辨率和低迭代带来的结构质量损失

### 5. 降低 compact box mult
- **效果**: ~5% 加速，减少每个 Gaussian 覆盖的 tile 数
- **最佳值**: 0.45（默认 0.5/0.7）
- **限制**: <0.3 质量下降明显

### 6. 降低致密化梯度阈值 + 提前结束致密化
- **效果**: 在低迭代时特别有效，更快建立足够的 Gaussian 几何
- **grad_thresh**: 0.0001（默认 0.0002）→ 更多 Gaussian 被克隆
- **densify_until_iter**: 可提前到总迭代的 60-70%
- **注意**: 阈值过低会导致 GS 数量爆炸（>2M），反而更慢

### 7. 缩短致密化间隔
- **效果**: 更频繁致密化 → 更快达到足够 Gaussian 数量
- **interval**: 从默认 500 降到 200-400
- **代价**: 更多 VCD 渲染开销，但在低迭代下净收益为正

---

## 四、已证明无效的方向

| 方向 | 原因 |
|------|------|
| **替换 VCD 为标准梯度致密化** | VCD 虽有额外渲染开销，但精确筛选控制了 GS 数量；标准致密化导致 GS 爆炸反而更慢 |
| **SH degree 降低 (3→2/1)** | 加速仅 3-5%，不值得质量损失 |
| **SparseGaussianAdam** | FastGS 代码中未实现 CUDA kernel |
| **Opacity LR ×2** | 三场景全部质量下降 |
| **Random background** | 无加速效果 |
| **Optimizer step 间隔 ×2** | 仅 1% 加速 |
| **过低的 grad_abs_thresh** | GS 数量爆炸到 200 万+，训练反而更慢 |

---

## 五、未探索/可继续的方向

### 高潜力
1. **实现 SparseGaussianAdam CUDA kernel** — TamingGs 已验证有效（~2x optimizer 加速），FastGS 缺少实现
2. **自适应分辨率调度** — 基于 loss 变化动态决定何时切换分辨率，而非固定比例
3. **Gaussian 预算控制** — DashGaussian 的 momentum-based Pfin，限制 Gaussian 总数上限
4. **中间大规模剪枝** — MiniSplatting 的 importance-weighted sampling，训练中期剪掉 50% Gaussian

### 中等潜力
5. **13K 迭代精调** — 12K 差 0.07dB，13K 可能刚好通过
6. **场景自适应配置** — 不同场景用不同的 grad_abs_thresh/densify 参数
7. **三阶段分辨率** — 0.25→0.5→1.0 但每阶段更短
8. **混合精度训练** — FP16 可能加速但需验证质量

### 低潜力
9. **更激进的 mult** — 0.3 以下质量下降过快
10. **梯度累积** — optimizer_step 已经在做稀疏更新
