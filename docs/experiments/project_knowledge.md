# Project Knowledge — FastGS

## §1 评估指标与分析方法

### 评估指标

| 指标 | 方向 | 说明 |
|------|------|------|
| Training Time (s) | ↓ 越低越好 | **主优化目标**，CUDA Event 精确计时（iter_time + optim_time） |
| PSNR (dB) | ↑ 越高越好 | 峰值信噪比，质量硬约束 |
| SSIM | ↑ 越高越好 | 结构相似度，质量硬约束 |
| LPIPS | ↓ 越低越好 | 感知距离，质量硬约束 |
| Gaussian Count | ↓ 越低越好 | 影响训练速度和渲染速度 |

### Quality Floor（严格模式）

每个场景必须满足：
- PSNR ≥ baseline_PSNR - 0.3 dB
- SSIM ≥ baseline_SSIM - 0.005
- LPIPS ≤ baseline_LPIPS + 0.005

任一场景违反 → quality_pass = false

### 分析方法

- Pareto 前沿分析：在 (speedup_ratio, psnr_mean) 空间中寻找最优解
- 分类标准：FASTER+BETTER / FASTER+ACCEPTABLE / NEUTRAL / SLOWER / QUALITY_FAIL

## §2 代码约束

### 硬编码值表

| 值 | 文件:行号 | 用途 | 失效条件（修改 iterations 时） |
|----|-----------|------|-------------------------------|
| `15000` | gaussian_model.py:227 | optimizer_step phase1 边界 | iterations < 15000 时 phase2/3 永不触发 |
| `20000` | gaussian_model.py:233 | optimizer_step phase2 边界 | iterations < 20000 时 phase3 永不触发 |
| `% 16` | gaussian_model.py:230 | SH optimizer 更新频率（phase1） | — |
| `% 32` | gaussian_model.py:234 | 全优化器更新频率（phase2） | — |
| `% 64` | gaussian_model.py:240 | 全优化器更新频率（phase3） | — |
| `importance_score > 5` | gaussian_model.py:494 | VCD 致密化阈值 τd | — |
| `pruning_score > 0.9` | gaussian_model.py:538 | VCP 最终剪枝阈值 τp | — |
| `0.005` | train.py:143（min_opacity参数） | 致密化阶段剪枝透明度阈值 | — |
| `0.1` | train.py:161（min_opacity参数） | 最终剪枝透明度阈值 | — |
| `0.8` | gaussian_model.py:520 | 致密化后透明度上限 cap | — |
| `0.5 * to_remove` | gaussian_model.py:507 | 剪枝预算（仅移除50%候选） | — |
| `num_cams = 8` | fast_utils.py:13 | 采样相机数 K | — |
| `size_threshold = 20` | train.py:136 | 屏幕空间最大半径剪枝 | — |
| `0.1 * extent` | gaussian_model.py:502 | 世界空间大小剪枝阈值 | — |
| `highfeature_lr / 20.0` | gaussian_model.py:205 | SH rest 有效学习率除数 | — |
| `0.8*N` | gaussian_model.py:443 | split 子代缩放因子 | — |
| `iteration % 3000 == 0 and > 15000 and < 30000` | train.py:156 | 最终剪枝调度 | iterations < 15000 时永不触发；iterations 非3000倍数时可能跳过 |
| `iteration % 1000 == 0` | train.py:82 | SH degree 升阶 | — |
| `λ = 0.2` | fast_utils.py:31 及 arguments:86 | SSIM loss 权重 | — |

### 关键约束

1. **修改 iterations 时必须同步调整**：optimizer_step 的 15000/20000 边界、final_prune 的 15000/30000 边界、opacity_reset_interval、position_lr_max_steps
2. **densification_interval 与 num_cams 联动**：每次致密化需要 2×8=16 次额外渲染（render + metric_map render per cam），致密化频率直接影响开销
3. **final_prune 同样需要额外渲染**：每次 8 次渲染（仅 pruning_score，DENSIFY=False）
4. **separate_sh = True**（pipeline默认）：rasterizer 分离 DC 和 rest SH 传入

## §3 默认配置快照

### OptimizationParams 默认值

| 参数 | 默认值 | 说明 |
|------|--------|------|
| iterations | 30000 | 总迭代次数 |
| position_lr_init | 0.00016 | 位置初始学习率 |
| position_lr_final | 0.0000016 | 位置最终学习率 |
| position_lr_delay_mult | 0.01 | 位置 LR 延迟乘数 |
| position_lr_max_steps | 30000 | 位置 LR 调度最大步数 |
| feature_lr | 0.0025 | 特征学习率（**实际未使用，被 lowfeature_lr 替代**） |
| shfeature_lr | 0.005 | SH 特征学习率（**实际未使用，被 highfeature_lr 替代**） |
| opacity_lr | 0.025 | 透明度学习率 |
| scaling_lr | 0.005 | 缩放学习率 |
| rotation_lr | 0.001 | 旋转学习率 |
| percent_dense | 0.001 | 致密化密度百分比（**注意：vanilla 3DGS 默认 0.01**） |
| lambda_dssim | 0.2 | SSIM loss 权重 |
| densification_interval | 100 | 致密化间隔（base preset 用 500） |
| opacity_reset_interval | 3000 | 透明度重置间隔 |
| densify_from_iter | 500 | 致密化开始迭代 |
| densify_until_iter | 15000 | 致密化结束迭代 |
| densify_grad_threshold | 0.0002 | 致密化梯度阈值（**实际未使用，被 grad_thresh 替代**） |
| loss_thresh | 0.1 | 二值 metric map 阈值 |
| grad_abs_thresh | 0.0012 | AbsGS 分裂梯度阈值（场景特异） |
| highfeature_lr | 0.005 | SH rest 学习率（实际 /20 = 0.00025） |
| lowfeature_lr | 0.0025 | DC 特征学习率 |
| grad_thresh | 0.0002 | 克隆梯度阈值 |
| dense | 0.001 | 克隆/分裂尺度阈值（×extent） |
| mult | 0.5 | 紧凑包围盒乘数 β |
| random_background | False | 随机背景 |
| optimizer_type | "default" | 优化器类型 |

### 场景特异参数表（base preset, densification_interval=500）

| 场景 | images | grad_abs_thresh | highfeature_lr | dense | mult | loss_thresh |
|------|--------|-----------------|---------------|-------|------|-------------|
| bicycle | images | 0.0012 | 0.005 | 0.001 | 0.5 | 0.1 |
| flowers | — | 0.0015 | 0.005 | 0.005 | 0.5 | 0.1 |
| garden | — | 0.0008 | 0.02 | 0.001 | 0.5 | 0.06 |
| stump | — | 0.0015 | 0.005 | 0.004 | 0.5 | 0.1 |
| treehill | — | 0.002 | 0.005 | 0.01 | 0.5 | 0.1 |
| room | images | 0.0008 | 0.02 | 0.001 | 0.5 | 0.1 |
| counter | — | 0.0008 | 0.02 | 0.001 | 0.5 | 0.1 |
| kitchen | — | 0.0006 | 0.02 | 0.001 | 0.5 | 0.1 |
| bonsai | images | 0.0006 | 0.02 | 0.001 | 0.5 | 0.1 |
| truck | — | 0.0009 | 0.04 | 0.001 | 0.7 | 0.1 |
| train | — | 0.0015 | 0.042 | 0.01 | 0.7 | 0.1 |
| playroom | — | 0.0012 | 0.0015 | 0.003 | 0.7 | 0.1 |
| drjohnson | — | 0.0012 | 0.0025 | 0.013 | 0.7 | 0.1 |

### 场景特异参数表（big preset, densification_interval=100）

| 场景 | images | grad_abs_thresh | highfeature_lr | mult |
|------|--------|-----------------|---------------|------|
| bicycle | images | 0.0008 | 0.005 | 0.5 |
| bonsai | images | 0.0002 | 0.02 | 0.5 |
| truck | — | 0.0004 | 0.04 | 0.7 |

## §4 已知无效参数

### 死参数（定义但未使用）

| 参数 | 文件:行号 | 原因 |
|------|-----------|------|
| `feature_lr` (0.0025) | arguments/__init__.py:80 | 被 `lowfeature_lr` (0.0025) 替代，training_setup 中 f_dc 使用 lowfeature_lr |
| `shfeature_lr` (0.005) | arguments/__init__.py:81 | 被 `highfeature_lr` (0.005) 替代，training_setup 中 f_rest 使用 highfeature_lr/20 |
| `densify_grad_threshold` (0.0002) | arguments/__init__.py:91 | 被 `grad_thresh` (0.0002) 替代，densify_and_prune_fastgs 使用 args.grad_thresh |
| `percent_dense` (0.001) | arguments/__init__.py:85 | 被 `dense` (0.001) 替代，densify_and_prune_fastgs 使用 args.dense*extent |
| `prune_until_iter` (25000, 第一次定义) | arguments/__init__.py:93 | 被下方 prune_until_iter (30000) 覆盖 |
| `min_weight` (0.7) | arguments/__init__.py:94 | 在整个代码中未被引用 |
| `prune_from_iter` (6000) | arguments/__init__.py:96 | 在 train.py 中未被引用（FastGS 使用硬编码 final_prune 调度） |
| `prune_until_iter` (30000) | arguments/__init__.py:97 | 在 train.py 中未被引用 |
| `prune_interval` (3000) | arguments/__init__.py:98 | 在 train.py 中未被引用（硬编码 % 3000） |
| `densify_prune_ratio` (0.45) | arguments/__init__.py:99 | 在 train.py 中未被引用 |
| `after_densify_prune_ratio` (0.01) | arguments/__init__.py:100 | 在 train.py 中未被引用 |

### 不可暴露参数

| 参数 | 原因 |
|------|------|
| `separate_sh` | 硬编码 True，改为 False 需要修改 rasterizer 接口 |
| `antialiasing` | 硬编码 False，启用需要额外 CUDA 支持 |

## §5 用户提供的领域知识

- **Preset**: base preset (densification_interval=500)
- **加速目标**: 5x+（激进目标，需要组合多种方向）
- **质量标准**: 严格模式（每场景 PSNR ≥ baseline - 0.3dB, SSIM ≥ baseline - 0.005, LPIPS ≤ baseline + 0.005）
- **方向偏好**: 全部 14 个方向均可尝试（C1-C4, M1-M5, A1-A5）
- **已知有效/无效方法**: 无特别说明
- **Baseline 状态**: 尚未跑，需要先收集 baseline 数据

## §6 实验记忆

### Confirmed Findings
- **num_cams 8→4**: 安全加速 1.07x，质量几乎无损
- **mult 0.45**: 安全加速 ~5%，所有配置中稳定使用
- **渐进分辨率 v2 (0.5x@40%→1.0x)**: 额外 10-20% 加速，需配合 dssim 补偿 LPIPS
- **lambda_dssim 提升**: 0.25-0.35 有效补偿渐进分辨率和低迭代的质量损失
- **低 grad_thresh (0.0001)**: 在 ≤15K 迭代时有效，更快建立 Gaussian 几何
- **提前结束致密化 (densify_until_iter)**: 可设为总迭代的 60-70%，节省后期致密化开销
- **更密致密化间隔**: 低迭代时 interval 200-400 优于默认 500

### Best Configs by Iteration Count (平均质量模式)
- 30K: baseline (1.00x, PSNR 29.68)
- 28K: PRv2-28K-d025 (1.25x, PSNR 29.59) — +cams4+ProgRes+mult0.45+dssim0.25
- 25K: I25K-c (1.36x, PSNR 29.53) — +dssim0.3
- 20K: I20K-d (1.53x, PSNR 29.46) — +dssim0.35+interval400
- 15K: I15K-g (1.70x, PSNR 29.41) — +interval200+densify_until10K+grad_thresh0.0001

### Failed Directions
- **SH degree 2/1**: 加速太小(~3%)
- **sparse_adam**: 代码未实现
- **标准梯度致密化替代 VCD**: 反而更慢，GS 数量失控
- **opacity_lr ×2**: 三场景全部质量下降
- **random_background**: 无效果
- **grad_abs_thresh 过低 (0.0003)**: GS 爆炸到 200 万+反而更慢
- **12K 迭代**: 差 0.07dB 未达标；10K 差 0.33dB 严重不足

### Active Hypotheses
- 13K 迭代可能刚好通过质量门槛
- 实现 SparseGaussianAdam CUDA kernel 可能带来额外 10-20% 加速
- 自适应分辨率调度（基于 loss 动态切换）可能优于固定比例
- Gaussian 预算控制可能帮助控制低迭代时的 GS 数量

### Module Progress Snapshot

| Module | Level | Best Config | Best Speedup | Notes |
|--------|-------|-------------|-------------|-------|
| H | L4 | 15K iter + grad_thresh 0.0001 + interval200 + densify_until 10K | 1.70x (combined) | 15K 是迭代极限 |
| M | L3 | num_cams=4 + 渐进分辨率 v2 | 1.25x (combined @28K) | VCD 替换失败 |
| R | L2 | mult=0.45 | ~1.05x | 稳定因子 |
| X | L8 | I15K-g (全组合) | **1.70x** | 当前全局最优 |
