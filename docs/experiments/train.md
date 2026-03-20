# 训练指南 — FastGS

## §1 训练入口

```bash
python train.py -s {SOURCE_PATH} [-i {IMAGES}] -m {MODEL_PATH} --eval --quiet [OPTIONS]
```

## §2 关键 CLI 参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| --iterations | 30000 | 训练迭代次数（代码中 self.iterations = 30_000） |
| --test_iterations | [30000] | 测试迭代（training_report 已被注释，此参数实际不触发测试） |
| --save_iterations | [3000,10000,30000] | 保存迭代（**实验时设为仅最终 iteration，避免中间保存浪费时间**） |
| --checkpoint_iterations | [30000] | Checkpoint 迭代 |
| --optimizer_type | default | 优化器类型：default / sparse_adam |
| --mult | 0.5 | Compact box multiplier |
| --densification_interval | 100 | 致密化间隔（big 模式） |
| --densify_from_iter | 500 | 致密化开始迭代 |
| --densify_until_iter | 15000 | 致密化结束迭代 |
| --grad_abs_thresh | 0.0012 | 绝对梯度阈值（场景特异） |
| --highfeature_lr | 0.005 | 高频特征学习率（场景特异） |
| --dense | 0.001 | 致密化密度参数（场景特异） |

## §3 Baseline 配置（两套 preset）

Baseline 来自 `baseline.sh`，分 **big** 和 **base** 两套配置：

### big preset（densification_interval=100，更多 Gaussian，更高质量）

| 场景 | images | densification_interval | grad_abs_thresh | highfeature_lr | mult |
|------|--------|----------------------|-----------------|---------------|------|
| bicycle | images | 100 | 0.0008 | (default) | 0.5 |
| bonsai | images | 100 | 0.0002 | 0.02 | 0.5 |
| truck | (default) | 100 | 0.0004 | 0.04 | 0.7 |

### base preset（densification_interval=500，更少 Gaussian，更快）

| 场景 | images | densification_interval | grad_abs_thresh | highfeature_lr | dense | mult |
|------|--------|----------------------|-----------------|---------------|-------|------|
| bicycle | images | 500 | 0.0012 | (default) | (default) | 0.5 |
| bonsai | images | 500 | 0.0006 | 0.02 | (default) | 0.5 |
| truck | (default) | 500 | 0.0009 | 0.04 | (default) | 0.7 |
| train | (default) | 500 | 0.0015 | 0.042 | 0.01 | 0.7 |
| playroom | (default) | 500 | (default) | 0.0015 | 0.003 | 0.7 |

## §4 训练时间精确度

### 计时方式
train.py 使用 CUDA Event 精确计时，累加 `iter_time + optim_time`：
- `iter_time`：前向传播 + loss + backward（L77-L109）
- `optim_time`：densification + optimizer step（L127-L175）
- `total_time` **不包含** scene.save() 的 I/O 时间

### 关闭中间保存确保时间准确
虽然 `total_time` 不计 save 时间，但中间保存会导致：
1. 磁盘 I/O 可能干扰 GPU 执行
2. 额外的 CPU-GPU 同步开销
3. 浪费磁盘空间（每次 save 约数百 MB）

**实验运行时 OPS 脚本自动设置**：
```
--save_iterations {final_iter}      # 仅在最终迭代保存
--checkpoint_iterations {final_iter} # 仅在最终迭代 checkpoint
--test_iterations {final_iter}       # training_report 已注释，此项无实际效果
```

### training_report 状态
`train.py` L122: `training_report(...)` 已被**注释掉**，因此 `--test_iterations` 不会触发中间评估。无需担心测试影响训练时间。

## §5 渲染和评估

```bash
# 渲染（跳过训练集，仅测试集）
python render.py -m {MODEL_PATH} --skip_train --iteration {ITER} --mult {MULT}

# 计算指标 → 输出 results.json + per_view.json
python metrics.py -m {MODEL_PATH}
```

render.py 的 --mult 需要与训练时一致（truck=0.7，其余=0.5）。
render.py 从 `point_cloud/iteration_{ITER}/point_cloud.ply` 加载模型。

## §6 输出结构

```
output/{exp_name}/{scene}/
├── cfg_args                                    # 训练参数记录
├── point_cloud/iteration_{N}/point_cloud.ply   # 模型文件
├── test/ours_{N}/renders/                      # 渲染结果
├── test/ours_{N}/gt/                           # Ground truth
├── results.json                                # metrics.py 输出（PSNR/SSIM/LPIPS）
└── per_view.json                               # per-view 指标
```

### results.json 格式
```json
{
  "output/{exp}/{scene}": {
    "ours_{iter}": {
      "SSIM": 0.xxx,
      "PSNR": xx.xxx,
      "LPIPS": 0.xxx
    }
  }
}
```

### 训练 stdout（保存在 logs/{exp}_{scene}.log）
```
Gaussian number: 123456
Training time: 98.5
```

## §7 OPS 命令

```bash
OPS="docs/experiments/research_ops.py"

# 创建实验（默认 big preset）
python $OPS create --name {N} --parent {P} --override "{ARGS}" --scenes "bicycle,bonsai,truck" --preset big

# 单 GPU 运行
python $OPS run --name {N} --gpu 0

# 多 GPU 并行运行（8卡并行，自动分配场景到不同GPU）
python $OPS run_parallel --names "exp1,exp2,exp3" --gpus "0,1,2,3,4,5,6,7"
python $OPS run_parallel --all-planned --gpus "0,1,2,3,4,5,6,7"

# 收割结果
python $OPS harvest --name {N}
python $OPS harvest --all

# 查看状态
python $OPS status

# 排行榜
python $OPS summary

# Module M: 代码修改实验
python $OPS apply_code --name {N} --diff {F}
python $OPS revert_code --name {N}
```

### 多 GPU 并行策略
- 8 卡机器，每个 (experiment, scene) 是一个独立 task
- tasks 按 round-robin 分配到各 GPU
- 例：3 个实验 × 3 个场景 = 9 tasks → 分配到 8 GPU 上并行执行
- 训练进程互不干扰（每个进程 CUDA_VISIBLE_DEVICES 独立设置）

## §8 硬编码注意事项

默认迭代次数为 30000。Baseline 训练约 15-20 分钟/场景。

修改 iterations 时必须注意以下硬编码值可能失效：
- gaussian_model.py optimizer_step(): 15000/20000 边界
- train.py final_prune: iteration % 3000 == 0 and iteration > 15000
- 默认 densify_until_iter=15000, prune_until_iter=30000
- 默认 opacity_reset_interval=3000, position_lr_max_steps=30000

**重要**：最终输出分辨率必须与 baseline 一致。鼓励渐进式分辨率训练。
