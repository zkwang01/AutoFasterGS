# FastGS 加速配置使用文档

> 基于 MipNeRF360 数据集（bicycle, bonsai, room）的系统化实验
> 硬件：Tesla V100-SXM2-32GB
> 质量标准：平均 PSNR ≥ baseline - 0.3dB, SSIM ≥ baseline - 0.01, LPIPS ≤ baseline + 0.01

---

## 第一章 Baseline（30K iterations）

### 1.1 改进内容

无任何修改，使用 FastGS 原始 base preset 配置。作为所有加速配置的对照基准。

### 1.2 实验结果

| 场景 | 训练时间 (s) | PSNR (dB) | SSIM | LPIPS | Gaussian 数量 |
|------|-------------|-----------|------|-------|--------------|
| bicycle | 263.5 | 24.452 | 0.697 | 0.313 | 523K |
| bonsai | 260.6 | 32.043 | 0.941 | 0.196 | 268K |
| room | 270.0 | 32.553 | 0.930 | 0.195 | 341K |
| **平均** | **264.7** | **29.683** | **0.856** | **0.234** | **377K** |

### 1.3 启动代码

无需修改代码。直接运行：

```bash
DATA_ROOT="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data"
cd /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS

# bicycle
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bicycle python train.py \
  -s ${DATA_ROOT}/bicycle -i images --eval \
  --densification_interval 500 --optimizer_type default \
  --grad_abs_thresh 0.0012 \
  --test_iterations 30000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/bicycle --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bicycle

# bonsai
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bonsai python train.py \
  -s ${DATA_ROOT}/bonsai -i images --eval \
  --densification_interval 500 --optimizer_type default \
  --highfeature_lr 0.02 --grad_abs_thresh 0.0006 \
  --test_iterations 30000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/bonsai --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bonsai

# room
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=room python train.py \
  -s ${DATA_ROOT}/room -i images --eval \
  --densification_interval 500 --optimizer_type default \
  --highfeature_lr 0.02 --grad_abs_thresh 0.0004 \
  --test_iterations 30000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/room --skip_train --mult 0.7
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/room
```

---

## 第二章 PRv2-28K（28K iterations, 1.25x 加速）

### 2.1 改进内容

在 baseline 基础上叠加 4 项改进：

| # | 改进 | 修改位置 | 说明 |
|---|------|---------|------|
| 1 | **VCD 采样相机减半** (8→4) | `utils/fast_utils.py` 第 13 行 | 每次致密化的额外渲染从 16 次减到 8 次，节省约 7% 训练时间 |
| 2 | **渐进式分辨率训练** | `train.py` 新增函数 | 前 40% 迭代用 0.5x 分辨率（1/4 像素量），之后恢复全分辨率。节省前期渲染计算 |
| 3 | **紧凑包围盒缩小** (mult 0.5→0.45) | CLI 参数 `--mult 0.45` | 减少每个 Gaussian 覆盖的 tile 数，加速光栅化 |
| 4 | **SSIM loss 权重提升** (0.2→0.25) | CLI 参数 `--lambda_dssim 0.25` | 补偿渐进分辨率带来的结构质量损失 |

总迭代从 30K 降到 28K，同步调整 `position_lr_max_steps`。

### 2.2 实验结果

| 场景 | 训练时间 (s) | PSNR (dB) | SSIM | LPIPS | Gaussian 数量 |
|------|-------------|-----------|------|-------|--------------|
| bicycle | 207.4 | 24.427 | 0.702 | 0.309 | 426K |
| bonsai | 216.9 | 31.848 | 0.940 | 0.193 | 272K |
| room | 212.0 | 32.497 | 0.929 | 0.195 | 319K |
| **平均** | **212.1** | **29.591** | **0.857** | **0.232** | **339K** |

**vs Baseline**: 加速 **1.25x** (264.7s → 212.1s)，PSNR -0.09dB，SSIM +0.001，LPIPS -0.002

### 2.3 启动代码

**Step 1: 应用代码补丁**

```bash
cd /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
git apply docs/experiments/diffs/progresv2_cams4_clean.patch
```

补丁修改了 2 个文件：
- `utils/fast_utils.py`: `num_cams = 8` → `num_cams = 4`
- `train.py`: 新增 `get_resolution_scale()` 函数及训练循环中的渐进分辨率逻辑

**Step 2: 训练**

```bash
DATA_ROOT="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data"

# bicycle
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bicycle_28k python train.py \
  -s ${DATA_ROOT}/bicycle -i images --eval \
  --densification_interval 500 --optimizer_type default \
  --grad_abs_thresh 0.0012 \
  --iterations 28000 --position_lr_max_steps 28000 \
  --mult 0.45 --lambda_dssim 0.25 \
  --test_iterations 28000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/bicycle_28k --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bicycle_28k

# bonsai
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bonsai_28k python train.py \
  -s ${DATA_ROOT}/bonsai -i images --eval \
  --densification_interval 500 --optimizer_type default \
  --highfeature_lr 0.02 --grad_abs_thresh 0.0006 \
  --iterations 28000 --position_lr_max_steps 28000 \
  --mult 0.45 --lambda_dssim 0.25 \
  --test_iterations 28000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/bonsai_28k --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bonsai_28k

# room
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=room_28k python train.py \
  -s ${DATA_ROOT}/room -i images --eval \
  --densification_interval 500 --optimizer_type default \
  --highfeature_lr 0.02 --grad_abs_thresh 0.0004 \
  --iterations 28000 --position_lr_max_steps 28000 \
  --mult 0.45 --lambda_dssim 0.25 \
  --test_iterations 28000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/room_28k --skip_train --mult 0.7
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/room_28k
```

**Step 3: 恢复代码（实验结束后）**

```bash
git apply --reverse docs/experiments/diffs/progresv2_cams4_clean.patch
```

---

## 第三章 I25K-c（25K iterations, 1.36x 加速）

### 3.1 改进内容

在 28K 配置基础上：

| # | 变化 | 参数 | 说明 |
|---|------|------|------|
| 1 | 迭代次数进一步减少 | `--iterations 25000` | 从 28K 降到 25K |
| 2 | **SSIM loss 权重继续提升** | `--lambda_dssim 0.3` | 从 0.25 提升到 0.3，补偿更少迭代带来的质量损失 |

其余与第二章相同（num_cams=4、渐进分辨率、mult=0.45）。

### 3.2 实验结果

| 场景 | 训练时间 (s) | PSNR (dB) | SSIM | LPIPS | Gaussian 数量 |
|------|-------------|-----------|------|-------|--------------|
| bicycle | 193.0 | 24.493 | 0.711 | 0.295 | 499K |
| bonsai | 198.1 | 31.658 | 0.941 | 0.191 | 294K |
| room | 194.9 | 32.425 | 0.931 | 0.191 | 355K |
| **平均** | **195.3** | **29.525** | **0.861** | **0.226** | **383K** |

**vs Baseline**: 加速 **1.36x** (264.7s → 195.3s)，PSNR -0.16dB，SSIM +0.005，LPIPS -0.008

### 3.3 启动代码

**Step 1: 应用代码补丁**（同第二章）

```bash
git apply docs/experiments/diffs/progresv2_cams4_clean.patch
```

**Step 2: 训练**

```bash
DATA_ROOT="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data"

# bicycle
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bicycle_25k python train.py \
  -s ${DATA_ROOT}/bicycle -i images --eval \
  --densification_interval 500 --optimizer_type default \
  --grad_abs_thresh 0.0012 \
  --iterations 25000 --position_lr_max_steps 25000 \
  --mult 0.45 --lambda_dssim 0.3 \
  --test_iterations 25000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/bicycle_25k --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bicycle_25k

# bonsai
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bonsai_25k python train.py \
  -s ${DATA_ROOT}/bonsai -i images --eval \
  --densification_interval 500 --optimizer_type default \
  --highfeature_lr 0.02 --grad_abs_thresh 0.0006 \
  --iterations 25000 --position_lr_max_steps 25000 \
  --mult 0.45 --lambda_dssim 0.3 \
  --test_iterations 25000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/bonsai_25k --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bonsai_25k

# room
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=room_25k python train.py \
  -s ${DATA_ROOT}/room -i images --eval \
  --densification_interval 500 --optimizer_type default \
  --highfeature_lr 0.02 --grad_abs_thresh 0.0004 \
  --iterations 25000 --position_lr_max_steps 25000 \
  --mult 0.45 --lambda_dssim 0.3 \
  --test_iterations 25000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/room_25k --skip_train --mult 0.7
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/room_25k
```

**Step 3: 恢复代码**

```bash
git apply --reverse docs/experiments/diffs/progresv2_cams4_clean.patch
```

---

## 第四章 I20K-d（20K iterations, 1.53x 加速）

### 4.1 改进内容

在 25K 配置基础上：

| # | 变化 | 参数 | 说明 |
|---|------|------|------|
| 1 | 迭代次数继续减少 | `--iterations 20000` | 从 25K 降到 20K |
| 2 | **SSIM loss 权重再提升** | `--lambda_dssim 0.35` | 从 0.3 提升到 0.35 |
| 3 | **致密化间隔缩短** | `--densification_interval 400` | 从默认 500 降到 400，更频繁致密化以补偿迭代减少 |

少迭代意味着建立几何的时间更短，通过更频繁的致密化来弥补。

### 4.2 实验结果

| 场景 | 训练时间 (s) | PSNR (dB) | SSIM | LPIPS | Gaussian 数量 |
|------|-------------|-----------|------|-------|--------------|
| bicycle | 174.7 | 24.533 | 0.719 | 0.283 | 695K |
| bonsai | 172.2 | 31.568 | 0.943 | 0.187 | 348K |
| room | 172.1 | 32.291 | 0.933 | 0.185 | 449K |
| **平均** | **173.0** | **29.464** | **0.865** | **0.218** | **497K** |

**vs Baseline**: 加速 **1.53x** (264.7s → 173.0s)，PSNR -0.22dB，SSIM +0.009，LPIPS -0.016

### 4.3 启动代码

**Step 1: 应用代码补丁**（同第二章）

```bash
git apply docs/experiments/diffs/progresv2_cams4_clean.patch
```

**Step 2: 训练**

```bash
DATA_ROOT="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data"

# bicycle
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bicycle_20k python train.py \
  -s ${DATA_ROOT}/bicycle -i images --eval \
  --densification_interval 400 --optimizer_type default \
  --grad_abs_thresh 0.0012 \
  --iterations 20000 --position_lr_max_steps 20000 \
  --mult 0.45 --lambda_dssim 0.35 \
  --test_iterations 20000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/bicycle_20k --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bicycle_20k

# bonsai
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bonsai_20k python train.py \
  -s ${DATA_ROOT}/bonsai -i images --eval \
  --densification_interval 400 --optimizer_type default \
  --highfeature_lr 0.02 --grad_abs_thresh 0.0006 \
  --iterations 20000 --position_lr_max_steps 20000 \
  --mult 0.45 --lambda_dssim 0.35 \
  --test_iterations 20000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/bonsai_20k --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bonsai_20k

# room
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=room_20k python train.py \
  -s ${DATA_ROOT}/room -i images --eval \
  --densification_interval 400 --optimizer_type default \
  --highfeature_lr 0.02 --grad_abs_thresh 0.0004 \
  --iterations 20000 --position_lr_max_steps 20000 \
  --mult 0.45 --lambda_dssim 0.35 \
  --test_iterations 20000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/room_20k --skip_train --mult 0.7
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/room_20k
```

**Step 3: 恢复代码**

```bash
git apply --reverse docs/experiments/diffs/progresv2_cams4_clean.patch
```

---

## 第五章 I15K-g（15K iterations, 1.70x 加速）— 当前最优

### 5.1 改进内容

在 20K 配置基础上进一步激进优化：

| # | 变化 | 参数 | 说明 |
|---|------|------|------|
| 1 | 迭代次数降至极限 | `--iterations 15000` | 从 20K 降到 15K（实验证明 12K 无法通过质量门槛） |
| 2 | **致密化间隔大幅缩短** | `--densification_interval 200` | 从 400 降到 200，大幅增加致密化频率 |
| 3 | **提前结束致密化** | `--densify_until_iter 10000` | 在第 10K 步停止致密化（默认 15K），节省后 5K 步的致密化开销 |
| 4 | **降低克隆梯度阈值** | `--grad_thresh 0.0001` | 从 0.0002 降到 0.0001，更多 Gaussian 被克隆，更快达到足够点数 |

核心思路：迭代更少 → 每步致密化更密、阈值更低 → 更快建立几何 → 留出后段纯优化时间。

### 5.2 实验结果

| 场景 | 训练时间 (s) | PSNR (dB) | SSIM | LPIPS | Gaussian 数量 |
|------|-------------|-----------|------|-------|--------------|
| bicycle | 160.1 | 24.569 | 0.724 | 0.274 | 1039K |
| bonsai | 161.2 | 31.647 | 0.944 | 0.182 | 584K |
| room | 147.9 | 32.015 | 0.933 | 0.184 | 642K |
| **平均** | **156.4** | **29.410** | **0.867** | **0.213** | **755K** |

**vs Baseline**: 加速 **1.70x** (264.7s → 156.4s)，PSNR -0.27dB，SSIM +0.011，LPIPS -0.021

> 注：PSNR 下降 0.27dB 接近质量门槛（-0.3dB），但 SSIM 和 LPIPS 均优于 baseline。
> Gaussian 数量增加到 755K（baseline 377K），这是低阈值快速致密化的代价。

### 5.3 启动代码

**Step 1: 应用代码补丁**（同第二章）

```bash
cd /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
git apply docs/experiments/diffs/progresv2_cams4_clean.patch
```

**Step 2: 训练**

```bash
DATA_ROOT="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data"

# bicycle
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bicycle_15k python train.py \
  -s ${DATA_ROOT}/bicycle -i images --eval \
  --densification_interval 200 --optimizer_type default \
  --grad_abs_thresh 0.0012 \
  --iterations 15000 --position_lr_max_steps 15000 \
  --mult 0.45 --lambda_dssim 0.35 \
  --densify_until_iter 10000 --grad_thresh 0.0001 \
  --test_iterations 15000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/bicycle_15k --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bicycle_15k

# bonsai
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bonsai_15k python train.py \
  -s ${DATA_ROOT}/bonsai -i images --eval \
  --densification_interval 200 --optimizer_type default \
  --highfeature_lr 0.02 --grad_abs_thresh 0.0006 \
  --iterations 15000 --position_lr_max_steps 15000 \
  --mult 0.45 --lambda_dssim 0.35 \
  --densify_until_iter 10000 --grad_thresh 0.0001 \
  --test_iterations 15000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/bonsai_15k --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bonsai_15k

# room
CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=room_15k python train.py \
  -s ${DATA_ROOT}/room -i images --eval \
  --densification_interval 200 --optimizer_type default \
  --highfeature_lr 0.02 --grad_abs_thresh 0.0004 \
  --iterations 15000 --position_lr_max_steps 15000 \
  --mult 0.45 --lambda_dssim 0.35 \
  --densify_until_iter 10000 --grad_thresh 0.0001 \
  --test_iterations 15000

CUDA_VISIBLE_DEVICES=0 python render.py -m output/room_15k --skip_train --mult 0.7
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/room_15k
```

**Step 3: 恢复代码**

```bash
git apply --reverse docs/experiments/diffs/progresv2_cams4_clean.patch
```

---

## 附录：配置参数演进总览

| 参数 | Baseline (30K) | 28K | 25K | 20K | **15K** |
|------|:---:|:---:|:---:|:---:|:---:|
| iterations | 30000 | 28000 | 25000 | 20000 | **15000** |
| position_lr_max_steps | 30000 | 28000 | 25000 | 20000 | 15000 |
| num_cams | 8 | **4** | 4 | 4 | 4 |
| 渐进分辨率 | — | **0.5x@40%→1.0x** | 同左 | 同左 | 同左 |
| mult | 0.5/0.7 | **0.45** | 0.45 | 0.45 | 0.45 |
| lambda_dssim | 0.2 | **0.25** | **0.3** | **0.35** | 0.35 |
| densification_interval | 500 | 500 | 500 | **400** | **200** |
| densify_until_iter | 15000 | 15000 | 15000 | 15000 | **10000** |
| grad_thresh | 0.0002 | 0.0002 | 0.0002 | 0.0002 | **0.0001** |
| **平均加速** | **1.00x** | **1.25x** | **1.36x** | **1.53x** | **1.70x** |
| 平均 PSNR | 29.68 | 29.59 | 29.53 | 29.46 | 29.41 |
| 平均训练时间 | 264.7s | 212.1s | 195.3s | 173.0s | 156.4s |

> **趋势规律**：迭代越少 → lambda_dssim 越高（补偿质量）→ 致密化间隔越短（加速几何建立）→ 梯度阈值越低（更多克隆）。

## 附录：补丁内容说明

补丁文件 `docs/experiments/diffs/progresv2_cams4_clean.patch` 包含两处修改：

**1. `utils/fast_utils.py` — VCD 采样相机减半**

```python
# 修改前
num_cams = 8
# 修改后
num_cams = 4
```

每次 VCD 致密化需要 2×num_cams 次额外渲染（render + metric_map render），减半后节省约 7% 训练时间。

**2. `train.py` — 渐进式分辨率训练**

新增函数：
```python
def get_resolution_scale(iteration, total_iterations):
    progress = iteration / total_iterations
    if progress < 0.4:
        return 0.5   # 前40%: 0.5x分辨率 (1/4像素量)
    else:
        return 1.0   # 后60%: 全分辨率
```

训练循环中，前 40% 迭代临时将相机分辨率缩小到 0.5x，渲染后恢复原始尺寸，GT 图像同步下采样计算 loss。最终评估仍使用全分辨率。

## 附录：代码管理命令速查

```bash
# 应用补丁
git apply docs/experiments/diffs/progresv2_cams4_clean.patch

# 检查补丁状态
grep "num_cams = " utils/fast_utils.py   # 4=已应用, 8=未应用

# 恢复原始代码
git apply --reverse docs/experiments/diffs/progresv2_cams4_clean.patch

# 确认恢复干净
git diff   # 应无输出

# 一键脚本（可选）
bash train_fast.sh 15k 0   # 自动检测并提示应用补丁
```
