# AutoFasterGS

[English](README.md) | [中文](README_zh.md)

> **AI 驱动的 3D Gaussian Splatting 训练迭代加速**

AutoFasterGS 使用 AI Agent 系统性地探索、组合和验证 3DGS 训练的加速策略。以 [FastGS](https://github.com/fastgs/FastGS) 为基线，系统通过 100+ 次实验自动发现最优参数配置和代码级优化。

## 结果

在 11 个场景（MipNeRF360 + Tanks&Temples + DeepBlending）上实现 **1.75 倍整体加速**，质量基本持平：

| 配置 | PSNR↑ | SSIM↑ | LPIPS↓ | 平均时间↓ | 加速比 |
|--------|------:|------:|-------:|----------:|--------:|
| Baseline (30K) | 28.39 | 0.864 | 0.225 | 251.0s | 1.00x |
| **Standard (28K)** | 28.17 | 0.860 | 0.227 | 203.3s | **1.23x** |
| **Flash (16K)** | 28.09 | 0.866 | 0.213 | 143.3s | **1.75x** |

> 硬件：Tesla V100-SXM2-32GB。完整逐场景结果见 [eval/comparison_results_v100.md](eval/comparison_results_v100.md)。

### 优化内容

| 优化项 | Standard (28K) | Flash (16K) | 来源 |
|-------------|:-:|:-:|--------|
| 减少迭代次数 (30K→28K/16K) | ✓ | ✓ | 自动搜索 |
| VCD 相机采样 10→4 | ✓ | ✓ | 自动搜索 |
| 渐进分辨率 (0.5x@40%→1.0x) | ✓ | ✓ | [DashGaussian](https://arxiv.org/abs/2503.18402) |
| 紧凑包围盒系数 0.5→0.45 | ✓ | ✓ | 自动搜索 |
| SSIM 损失权重 ↑ (0.2→0.25/0.35) | ✓ | ✓ | 自动搜索 |
| SparseGaussianAdam (CUDA) | | ✓ | [Taming 3DGS](https://arxiv.org/abs/2406.15643) |
| 激进致密化策略 | | ✓ | 自动搜索 |

## 快速开始

### 1. 克隆

```bash
git clone https://github.com/zkwang01/AutoFasterGS.git --recursive
cd AutoFasterGS
```

### 2. 环境配置

```bash
# 创建 conda 环境
conda create -n autofastergs python=3.10 -y
conda activate autofastergs

# 安装 PyTorch（以 CUDA 11.8 为例，请根据你的 CUDA 版本调整）
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118

# 安装 CUDA 扩展（必需）
pip install submodules/diff-gaussian-rasterization_fastgs/
pip install submodules/simple-knn/
pip install submodules/fused-ssim/

# 安装其余依赖
pip install plyfile tqdm lpips
```

### 3. 数据集

下载数据集：
- [MipNeRF360](https://jonbarron.info/mipnerf360/) (bicycle, garden, stump, room, counter, kitchen, bonsai)
- [Tanks&Temples + DeepBlending](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/datasets/input/tandt_db.zip) (truck, train, playroom, drjohnson)

### 4. 评估

编辑 `eval/quickstart.sh` 设置你的数据路径（文件顶部每个场景单独设置），然后：

```bash
# 在 8 张 GPU 上运行 3 个版本 × 11 个场景（约 1.5 小时）
bash eval/quickstart.sh

# 或指定 GPU
bash eval/quickstart.sh 0 1 2 3
```

自动完成以下操作：
1. 创建 baseline worktree（原始 FastGS 代码）
2. 并行运行 Baseline(30K) / Standard(28K) / Flash(16K)
3. 确保每张 GPU 只运行一个进程以保证计时准确
4. 在 `eval/comparison_results.md` 生成对比表格

### 5. 训练单个场景

**Standard (28K, 1.23 倍加速):**
```bash
python train.py \
  -s /path/to/scene -i images -m output/scene_28k --eval \
  --iterations 28000 --position_lr_max_steps 28000 \
  --densification_interval 500 --optimizer_type default \
  --mult 0.45 --lambda_dssim 0.25 \
  --save_iterations 28000 --test_iterations 28000
```

**Flash (16K, 1.75 倍加速):**
```bash
python train.py \
  -s /path/to/scene -i images -m output/scene_16k --eval \
  --iterations 16000 --position_lr_max_steps 16000 \
  --densification_interval 200 --optimizer_type sparse_adam \
  --mult 0.45 --lambda_dssim 0.35 \
  --densify_until_iter 10000 --grad_thresh 0.0001 \
  --save_iterations 16000 --test_iterations 16000
```

> 注意：对于 Tanks&Temples 和 DeepBlending 场景，使用 `--mult 0.7` 而非 `0.45`。场景特定参数请参考 `eval/quickstart.sh`。

**渲染与评估：**
```bash
python render.py -m output/scene_16k --skip_train
python metrics.py -m output/scene_16k
```

## 工作原理

AutoFasterGS 基于这样的理念：**AI Agent 能够比手动调参更系统地探索加速设计空间**。流程如下：

1. **探索**：AI Agent 分析代码库，识别瓶颈，提出候选优化方案
2. **实验**：每个候选方案通过受控实验测试（固定种子、独占 GPU、自动化指标）
3. **分析**：与质量约束（PSNR/SSIM/LPIPS 阈值）对比结果
4. **组合**：成功的优化被增量组合，配合质量补偿策略（如增加 SSIM 损失权重以抵消迭代减少的影响）
5. **迭代**：基于前一轮结果，开启新一轮候选方案的搜索

经过 3 个数据集上 100+ 次实验，系统发现：
- **迭代次数减少**是首要加速杠杆（30K→16K = 减少 47% 计算量）
- **质量必须主动补偿**——通过 SSIM 损失、更密集的致密化和更低的梯度阈值
- **SparseGaussianAdam** 通过跳过不可见高斯体，提供额外 12% 免费加速
- 许多"显然"的优化（替换 VCD、激进剪枝、高斯预算）实际上**损害**了质量或速度

完整实验日志和分析：
- 📊 [完整优化报告](docs/experiments/FULL_OPTIMIZATION_REPORT.md) — 全部实验结论与分析
- 📈 [实验结果 (TSV)](docs/experiments/results.tsv) — 每轮实验数据

## 项目结构

```
AutoFasterGS/
├── train.py                    # 训练入口（修改：渐进分辨率）
├── scene/gaussian_model.py     # 高斯模型（修改：SparseAdam 集成）
├── utils/fast_utils.py         # VCD 工具（修改：num_cams 10→4）
├── eval/
│   ├── quickstart.sh           # 一键评估（在此编辑数据路径）
│   ├── gen_table.py            # 生成对比表格
│   └── comparison_results.md   # 最新结果（自动生成）
├── submodules/
│   └── diff-gaussian-rasterization_fastgs/  # CUDA 光栅化器
└── docs/experiments/           # 完整实验日志与分析
```

## 致谢

本项目基于以下工作：
- [FastGS](https://github.com/fastgs/FastGS) — 基础框架，含 VCD 致密化和 AccuTile 光栅化
- [3D Gaussian Splatting](https://github.com/graphdeco-inria/gaussian-splatting) — 原始 3DGS
- [Taming 3DGS](https://github.com/humansensinglab/taming-3dgs) — SparseGaussianAdam 优化器
- [DashGaussian](https://github.com/YouyuChen0207/DashGaussian) — 渐进分辨率训练思路

## 许可证

本项目遵循 [FastGS](https://github.com/fastgs/FastGS) 和 [3D Gaussian Splatting](https://github.com/graphdeco-inria/gaussian-splatting) 的许可证。
