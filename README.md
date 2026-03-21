# AutoFasterGS

[English](README.md) | [中文](README_zh.md)

> **AI-driven iterative acceleration for 3D Gaussian Splatting training**

AutoFasterGS uses AI agents to systematically explore, combine, and validate acceleration strategies for 3DGS training. Starting from [FastGS](https://github.com/fastgs/FastGS) as the baseline, the system automatically discovers optimal parameter configurations and code-level optimizations through over 100+ experiments.

## Results

**1.75x overall speedup** with comparable quality across 11 scenes (MipNeRF360 + Tanks&Temples + DeepBlending):

| Config | PSNR↑ | SSIM↑ | LPIPS↓ | Avg Time↓ | Speedup |
|--------|------:|------:|-------:|----------:|--------:|
| Baseline (30K) | 28.39 | 0.864 | 0.225 | 251.0s | 1.00x |
| **Standard (28K)** | 28.17 | 0.860 | 0.227 | 203.3s | **1.23x** |
| **Flash (16K)** | 28.09 | 0.866 | 0.213 | 143.3s | **1.75x** |

> Hardware: Tesla V100-SXM2-32GB. Full per-scene results in [eval/comparison_results_v100.md](eval/comparison_results_v100.md).

### What's optimized

| Optimization | Standard (28K) | Flash (16K) | Source |
|-------------|:-:|:-:|--------|
| Reduced iterations (30K→28K/16K) | ✓ | ✓ | Auto-search |
| VCD camera sampling 10→4 | ✓ | ✓ | Auto-search |
| Progressive resolution (0.5x@40%→1.0x) | ✓ | ✓ | [DashGaussian](https://arxiv.org/abs/2503.18402) |
| Compact box mult 0.5→0.45 | ✓ | ✓ | Auto-search |
| SSIM loss weight ↑ (0.2→0.25/0.35) | ✓ | ✓ | Auto-search |
| SparseGaussianAdam (CUDA) | | ✓ | [Taming 3DGS](https://arxiv.org/abs/2406.15643) |
| Aggressive densification schedule | | ✓ | Auto-search |

## Quick Start

### 1. Clone

```bash
git clone https://github.com/zkwang01/AutoFasterGS.git --recursive
cd AutoFasterGS
```

### 2. Environment Setup

```bash
# Create conda environment
conda create -n autofastergs python=3.10 -y
conda activate autofastergs

# Install PyTorch (CUDA 11.8 example, adjust for your CUDA version)
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118

# Install CUDA extensions (required)
pip install submodules/diff-gaussian-rasterization_fastgs/
pip install submodules/simple-knn/
pip install submodules/fused-ssim/

# Install remaining dependencies
pip install plyfile tqdm lpips
```

### 3. Dataset

Download the datasets:
- [MipNeRF360](https://jonbarron.info/mipnerf360/) (bicycle, garden, stump, room, counter, kitchen, bonsai)
- [Tanks&Temples + DeepBlending](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/datasets/input/tandt_db.zip) (truck, train, playroom, drjohnson)

### 4. Evaluation

Edit `eval/quickstart.sh` to set your data paths (each scene separately at the top of the file), then:

```bash
# Run all 3 versions × 11 scenes on 8 GPUs (~1.5 hours)
bash eval/quickstart.sh

# Or specify GPUs
bash eval/quickstart.sh 0 1 2 3
```

This automatically:
1. Creates a baseline worktree (original FastGS code)
2. Runs Baseline(30K) / Standard(28K) / Flash(16K) in parallel
3. Ensures 1 process per GPU for accurate timing
4. Generates comparison table at `eval/comparison_results.md`

### 5. Train a single scene

**Standard (28K, 1.23x speedup):**
```bash
python train.py \
  -s /path/to/scene -i images -m output/scene_28k --eval \
  --iterations 28000 --position_lr_max_steps 28000 \
  --densification_interval 500 --optimizer_type default \
  --mult 0.45 --lambda_dssim 0.25 \
  --save_iterations 28000 --test_iterations 28000
```

**Flash (16K, 1.75x speedup):**
```bash
python train.py \
  -s /path/to/scene -i images -m output/scene_16k --eval \
  --iterations 16000 --position_lr_max_steps 16000 \
  --densification_interval 200 --optimizer_type sparse_adam \
  --mult 0.45 --lambda_dssim 0.35 \
  --densify_until_iter 10000 --grad_thresh 0.0001 \
  --save_iterations 16000 --test_iterations 16000
```

> Note: For Tanks&Temples and DeepBlending scenes, use `--mult 0.7` instead of `0.45`. Add scene-specific args (see `eval/quickstart.sh`).

**Render & Evaluate:**
```bash
python render.py -m output/scene_16k --skip_train
python metrics.py -m output/scene_16k
```

## How it works

AutoFasterGS is built on the idea that **AI agents can systematically explore the acceleration design space** better than manual tuning. The process:

1. **Explore**: AI agent analyzes the codebase, identifies bottlenecks, and proposes candidate optimizations
2. **Experiment**: Each candidate is tested with controlled experiments (fixed seed, isolated GPU, automated metrics)
3. **Analyze**: Results are compared against quality constraints (PSNR/SSIM/LPIPS thresholds)
4. **Combine**: Successful optimizations are incrementally combined, with quality compensation strategies (e.g., increasing SSIM loss weight to offset fewer iterations)
5. **Iterate**: The cycle repeats with new candidates informed by previous results

Over 100+ experiments across 3 datasets, the system discovered that:
- **Iteration reduction** is the primary speedup lever (30K→16K = 47% less compute)
- **Quality must be actively compensated** via SSIM loss, denser densification, and lower gradient thresholds
- **SparseGaussianAdam** provides free 12% speedup by skipping invisible Gaussians
- Many "obvious" optimizations (replacing VCD, aggressive pruning, Gaussian budgets) actually **hurt** quality or speed

Full experiment logs and analysis are in [docs/experiments/](docs/experiments/):
- 📊 [Full Optimization Report](docs/experiments/FULL_OPTIMIZATION_REPORT.md) — Complete experimental conclusions and analysis
- 📈 [Experiment Results (TSV)](docs/experiments/results.tsv) — Per-round experiment results

## Project Structure

```
AutoFasterGS/
├── train.py                    # Training entry (modified: progressive resolution)
├── scene/gaussian_model.py     # Gaussian model (modified: SparseAdam integration)
├── utils/fast_utils.py         # VCD utilities (modified: num_cams 10→4)
├── eval/
│   ├── quickstart.sh           # One-click evaluation (edit data paths here)
│   ├── gen_table.py            # Generate comparison table
│   └── comparison_results.md   # Latest results (generated)
├── submodules/
│   └── diff-gaussian-rasterization_fastgs/  # CUDA rasterizer
└── docs/experiments/           # Full experiment logs and analysis
```

## Acknowledgements

This project builds on:
- [FastGS](https://github.com/fastgs/FastGS) — Base framework with VCD densification and AccuTile rasterization
- [3D Gaussian Splatting](https://github.com/graphdeco-inria/gaussian-splatting) — Original 3DGS
- [Taming 3DGS](https://github.com/humansensinglab/taming-3dgs) — SparseGaussianAdam optimizer
- [DashGaussian](https://github.com/YouyuChen0207/DashGaussian) — Progressive resolution training idea

## License

This project follows the license of [FastGS](https://github.com/fastgs/FastGS) and [3D Gaussian Splatting](https://github.com/graphdeco-inria/gaussian-splatting).
