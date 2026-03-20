# FastGS CUDA 层优化指南 — 给下一阶段 Agent 的交接文档

> 前置阅读: `docs/experiments/PYTHON_LAYER_SUMMARY.md`（Python 层实验完整总结）
> 前置阅读: `docs/experiments/USAGE.md`（当前最优配置的使用方法）

---

## 一、当前状态

### 1.1 Python 层已达到的极限

| 指标 | Baseline | 当前最优 (I15K-g) | 理论极限 |
|------|----------|-------------------|---------|
| 迭代次数 | 30,000 | 15,000 | ~12,000（差 0.02-0.07dB 无法通过） |
| 训练时间 | 264.7s | 156.4s | — |
| 加速比 | 1.00x | **1.70x** | — |
| 平均 PSNR | 29.68 | 29.41 (-0.27dB) | 质量下限 29.38 |
| 每迭代耗时 | ~8.8ms | ~10.4ms | — |

**关键问题**：15K 的每迭代耗时 (10.4ms) 反而**高于** baseline (8.8ms)。原因是 15K 配置的 Gaussian 数量更多（755K vs 377K）、致密化更频繁（interval 200 vs 500）。

**结论**：进一步加速有两条路径：
1. **降低每迭代的 CUDA 计算耗时**（CUDA kernel 优化）
2. **控制 Gaussian 数量**（Python 层未完成的高潜力方向，见第六章）

### 1.2 Python 层已应用的代码修改

当前最优配置使用的补丁 (`docs/experiments/diffs/progresv2_cams4_clean.patch`)：
1. `utils/fast_utils.py`: `num_cams = 8` → `4`
2. `train.py`: 渐进分辨率（前 40% 用 0.5x 分辨率）

CLI 参数覆盖：
```
--iterations 15000 --position_lr_max_steps 15000 --mult 0.45
--lambda_dssim 0.35 --densification_interval 200
--densify_until_iter 10000 --grad_thresh 0.0001
```

### 1.3 训练时间分解（估算）

基于 30K baseline 的时间分解（每迭代 ~8.8ms）：

| 阶段 | 估算占比 | 说明 |
|------|---------|------|
| **前向渲染** (forward rasterization) | ~35% | 包括预处理、tile 分配、排序、alpha blending |
| **反向传播** (backward) | ~30% | 梯度计算，atomic 梯度累积 |
| **优化器步** (optimizer step) | ~15% | Adam 参数更新（含 SH 分段更新） |
| **VCD 致密化渲染** | ~10% | 每 densification_interval 步的多视角评分 |
| **Loss 计算** (L1 + SSIM) | ~5% | 含 fused_ssim |
| **其他** (数据加载、Python 开销) | ~5% | — |

---

## 二、FastGS CUDA 代码结构

### 2.1 文件清单

```
submodules/diff-gaussian-rasterization-fastgs/
├── cuda_rasterizer/
│   ├── rasterizer_impl.cu   (650行) — 管线编排：preprocessCUDA → duplicateWithKeys → sortPairs → identifyTileRanges → renderCUDA
│   ├── forward.cu           (500行) — 前向：预处理(投影/SH/协方差) + alpha blending
│   ├── backward.cu          (750行) — 反向：per-pixel 梯度回传 + atomicAdd 累积到 per-Gaussian
│   ├── adam.cu              (67行)  — SparseGaussianAdam CUDA kernel（已存在但 Python 层未完全集成）
│   ├── auxiliary.h          (393行) — AccuTile 算法 + 数学工具
│   ├── config.h                     — 常量定义
│   └── rasterizer.h                 — 接口声明
├── diff_gaussian_rasterization_fastgs/
│   └── __init__.py          (272行) — PyTorch 绑定，含 SparseGaussianAdam Python wrapper
├── rasterize_points.cu              — CUDA ↔ PyTorch 桥接
├── ext.cpp                          — pybind11 模块注册
└── setup.py                         — 编译配置
```

### 2.2 渲染管线 5 阶段

```
1. preprocessCUDA()
   - 视锥剔除、3D→2D 投影、协方差计算
   - SH 评估（degree 3 = 16 个系数 × 3 通道）
   - AccuTile: 精确计算每个 Gaussian 覆盖的 tile 集合
   → 输出: conic_opacity, tiles_touched, 2D means

2. CUB InclusiveSum
   - 前缀和计算总实例数（Gaussian × tile 对）

3. duplicateWithKeys() + CUB RadixSort
   - 为每个 Gaussian-tile 对生成 sort key = (tile_id << 32 | depth)
   - 全局基数排序

4. identifyTileRanges()
   - 标记每个 tile 的 Gaussian 起止索引

5. renderCUDA()
   - 16×16 pixel tile，256 线程协作
   - 前到后 alpha blending: C += T * alpha * color; T *= (1-alpha)
   - 早退: T < 0.0001 时停止
```

### 2.3 已有的 CUDA 优化

| 优化 | 状态 | 说明 |
|------|------|------|
| Tile-based rasterization (16×16) | ✅ 已有 | 标准 3DGS |
| AccuTile（精确椭圆-tile 交集） | ✅ 已有 | SpeedySplat 技术，优于包围盒 |
| Compact box mult | ✅ 已有 | 控制椭圆阈值缩小 tile 覆盖 |
| Early exit (T < 0.0001) | ✅ 已有 | 标准优化 |
| SparseGaussianAdam CUDA kernel | ⚠️ 存在但**未启用** | adam.cu 有实现，Python 层用 `--optimizer_type default` 走的是 PyTorch Adam |
| Fused SSIM | ✅ 已有 | 已用 fused_ssim 包 |
| Separate SH optimizer | ✅ 已有 | SH rest 按 %16/%32/%64 频率更新 |

---

## 三、推荐的 CUDA 层优化方向

### 方向 C1: 启用 SparseGaussianAdam（高优先级，低风险）

**现状**：`adam.cu` 已有 `adamUpdateCUDA` kernel，`__init__.py` 有 Python wrapper `SparseGaussianAdam`，但训练循环使用 `--optimizer_type default`（PyTorch Adam）。

**改进**：
- 在 `gaussian_model.py` 的 `optimizer_step()` 中集成 CUDA SparseAdam
- 利用 `tiles_touched` 作为可见性 mask，仅更新可见 Gaussian 参数
- 典型场景 70-90% Gaussian 不可见 → 跳过绝大部分 Adam 更新

**预期收益**：优化器步 **2x 加速**（占总时间 ~15% → 节省 ~7-8%）

**参考**：Taming 3DGS 已验证此技术有效，质量无损

**关键代码**：
```python
# diff_gaussian_rasterization_fastgs/__init__.py 已有:
class SparseGaussianAdam(torch.optim.Optimizer):
    # ... adamUpdateCUDA(p, p.grad, exp_avg, exp_avg_sq, tiles_touched, lr, b1, b2, eps)
```

**注意**：当前 kernel 不做 bias correction（无 step counter），可能需要验证长期训练的稳定性。

### 方向 C2: 反向传播 Per-Splat 并行化（高优先级，高风险）

**现状**：`backward.cu` 使用 per-pixel 并行，梯度通过 `atomicAdd` 累积到 per-Gaussian。当多个 pixel 同时写同一个 Gaussian 的梯度时产生 **原子操作竞争**。

**改进**：
- 将反向并行化从 per-pixel 改为 per-splat
- 每个 splat (Gaussian-tile pair) 线程自维护状态
- 使用 warp-level shuffle (`__shfl_down_sync()`) 交换 pixel 状态
- 前向 pass 每 32 个 splat 做一次 pixel 状态 checkpoint

**预期收益**：反向传播 **2x 加速**（占总时间 ~30% → 节省 ~15%）

**参考**：Taming 3DGS 已实现并提交到官方 Inria 3DGS 仓库

**风险**：实现复杂度高，需要重写 backward kernel

### 方向 C3: 前向渲染快速指数近似（中优先级，低风险）

**现状**：`forward.cu` 的 alpha blending 中大量调用 `exp(power)`（计算 Gaussian 权重），每个 GPU exp 约 40 cycle。

**改进**：
- 在有效域 [-0.5, 0) 内使用多项式近似：`exp(x) ≈ 1 + x + x²/2 + x³/6`
- 或使用 CUDA 内置 `__expf(x)` 快速近似（精度略低但速度快 2-3x）

**预期收益**：前向渲染 **5-10% 加速**

**风险**：近似误差可能影响质量，需实验验证

### 方向 C4: Backward 共享内存优化（中优先级，中风险）

**现状**：backward kernel 中 `sampled_T` 和 `sampled_ar` 等中间变量存在全局内存访问，代码中有 TODO 注释标记此处为优化点。

**改进**：
- 将 `sampled_T`, `sampled_ar` 等频繁访问的数据加载到 shared memory
- 减少全局内存延迟（~100 cycle/miss → ~5 cycle shared memory）

**预期收益**：反向传播 **10-20% 加速**

### 方向 C5: Warp-Level 原子归约（中优先级，低风险）

**现状**：backward.cu 中梯度累积使用 `atomicAdd`，多线程写同一 Gaussian 时有竞争。

**改进**：
- 同一 warp 内的线程先用 `__shfl_down_sync()` 做 warp-level reduction
- 仅 warp 内一个线程执行 atomicAdd

**预期收益**：**减少 5-10x 原子操作次数**

### 方向 C6: CUB 排序优化或替代（低优先级，高风险）

**现状**：每帧的 CUB RadixSort 占 10-15% 时间。

**改进**：
- 使用 multi-split 或 histogram-based 排序替代全局基数排序
- 利用帧间相干性做增量排序（大部分 Gaussian 的 tile 分配不变）

**预期收益**：排序阶段 **2-3x 加速**

**风险**：实现复杂，帧间相干性利用需要额外簿记

### 方向 C7: 混合精度训练 (FP16/BF16)（低优先级，高风险）

**改进**：
- 前向/反向使用 FP16 计算（V100 支持 FP16 Tensor Core）
- 仅 Adam 更新保持 FP32
- 关键路径（alpha blending 累积）可能需要 FP32 以避免精度损失

**预期收益**：前向+反向 **1.5-2x 加速**（V100 FP16 吞吐是 FP32 的 2x）

**风险**：alpha blending 的连乘累积对精度敏感，可能导致质量退化

---

## 四、优先级排序与预期收益

### 推荐实施顺序

> ⚠️ **P1/P2（Python 层 Gaussian 数量控制）应优先于大部分 CUDA kernel 优化**，因为收益更大、风险更低。详见第六章。

| 优先级 | 方向 | 类型 | 预期加速 | 实现难度 | 风险 |
|--------|------|------|---------|---------|------|
| **★1** | P1: Gaussian 预算控制 | Python | **~30% 总体** | ⭐ 低 | 低 |
| **★2** | C1: 启用 SparseGaussianAdam | CUDA 集成 | 7-8% 总体 | ⭐ 低 | 低 |
| **★3** | P2: 中间大规模剪枝 | Python | ~20% 总体 | ⭐ 低 | 中 |
| 4 | C3: 快速指数近似 | CUDA | 5-10% 总体 | ⭐ 低 | 低 |
| 4 | C4: Backward 共享内存 | CUDA | 5-10% 总体 | ⭐⭐ 中 | 低 |
| 5 | C5: Warp-Level 归约 | CUDA | 3-5% 总体 | ⭐⭐ 中 | 低 |
| 6 | C2: Per-Splat 反向并行 | CUDA | 15% 总体 | ⭐⭐⭐ 高 | 中 |
| 7 | C6: 排序优化 | CUDA | 3-5% 总体 | ⭐⭐⭐ 高 | 高 |
| 7 | C7: 混合精度 | CUDA | 15-30% 总体 | ⭐⭐⭐ 高 | 高 |

### 组合预期

- **P1 + C1**（最小可行组合）：~1.40x → 总体从 1.70x 到 **~2.4x**
- **P1 + C1 + C3 + C5**（低风险全组合）：~1.55x → 总体 **~2.6x**
- **P1 + C1 + C2 + C3 + C4**（含 backward 重写）：~1.85x → 总体 **~3.1x**
- **全部成功**（理论上限）：~2.1x → 总体 **~3.6x**

---

## 五、实验约束与注意事项

### 5.1 质量标准

与 Python 层相同：
- 平均 PSNR ≥ baseline - 0.3dB = 29.383
- 平均 SSIM ≥ baseline - 0.01 = 0.846
- 平均 LPIPS ≤ baseline + 0.01 = 0.244

### 5.2 编译说明

```bash
cd submodules/diff-gaussian-rasterization-fastgs
pip install -e .   # 修改 CUDA 代码后需重新编译
```

V100 CUDA compute capability: 7.0，编译时需确保 `-arch=sm_70`。

### 5.3 必须保持的接口

CUDA 修改不能破坏以下 Python 接口：
- `render_fastgs()` 的输入输出格式
- `GaussianRasterizer` 的 forward/backward 签名
- `SparseGaussianAdam` 的参数格式（如果启用）

### 5.4 性能测量方法

使用 CUDA Event 计时（已在 train.py 中使用）：
```python
start_event = torch.cuda.Event(enable_timing=True)
end_event = torch.cuda.Event(enable_timing=True)
start_event.record()
# ... computation ...
end_event.record()
torch.cuda.synchronize()
elapsed = start_event.elapsed_time(end_event)
```

建议添加 per-kernel 细粒度计时以定位瓶颈。

### 5.5 与 Python 层配置的兼容性

CUDA 优化应与当前最优 Python 配置 (I15K-g) 兼容叠加：
- 15K 迭代，Gaussian 数量 ~755K（高于 baseline 的 377K）
- 渐进分辨率：前 40% 用 0.5x（此时像素少，CUDA kernel launch overhead 相对更大）
- mult=0.45（AccuTile 已使用此值）
- densification_interval=200（致密化更频繁，VCD 渲染开销更高）

### 5.6 知识库参考

相关论文的 AI 总结位于：
```
/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/KnowledgeBase/3dgsTrainingAcceleration/
├── TamingGs/AI_SUMMARY.md       — SparseAdam + per-splat backward + fused SSIM
├── SpeedySplat/AI_SUMMARY.md    — AccuTile + dL_dG² scoring
├── DashGaussian/AI_SUMMARY.md   — 渐进分辨率 + top-K 致密化 + 动量预算
└── MiniSplatting/AI_SUMMARY.md  — 重要性采样 + depth 重初始化
```

---

## 六、Python 层遗留高潜力方向（建议优先于 C2-C7 尝试）

Python 层实验集中在"减少迭代次数"，但遗留了一个关键问题未解决：**15K 配置的 Gaussian 数量失控**。

### 6.1 问题诊断

当前最优配置 I15K-g 使用激进致密化（`grad_thresh=0.0001` + `interval=200`）来弥补迭代减少，导致 Gaussian 数量翻倍：

```
配置           Gaussian数    每迭代耗时    加速比
Baseline(30K)  377K          8.8ms        1.00x
I15K-g(15K)    755K          10.4ms       1.70x  ← 仅靠迭代减半加速，每迭代反而更慢
I15K-f(15K)    4,302K        22.2ms       0.79x  ← GS 爆炸，比 baseline 还慢
```

**如果能将 15K 配置的 Gaussian 数量控制在 ~400K，每迭代耗时可从 10.4ms 降到 ~7ms，额外获得 ~30% 加速**，总体可从 1.70x 提升到 ~2.2x——收益可能超过大部分 CUDA kernel 优化。

### 6.2 方向 P1: Gaussian 预算控制（高优先级）

**思路**：在致密化阶段限制 Gaussian 总数上限，超出预算时用重要性评分选择性致密化。

**参考实现**：DashGaussian 的 momentum-based Pfin
- 动量公式：`Pfin(i) = max(Pfin(i-1), γ*Pfin(i-1) + η*Padd(i))`，γ=0.98
- 每次致密化仅允许 top-K 个 Gaussian 被 clone/split
- Gaussian 总数封顶（如 500K）

**实现位置**：`scene/gaussian_model.py` 的 `densify_and_prune_fastgs()` 方法
- 当前逻辑：所有 `importance_score > 5` 的 Gaussian 都被致密化
- 改为：importance_score 排序 → 取 top-K → K 由预算控制

**预期收益**：
- Gaussian 数量从 755K 控制到 ~400K
- 每迭代耗时从 10.4ms 降到 ~7ms
- 总体加速从 1.70x 提升到 **~2.2x**

**风险**：低。限制 Gaussian 数量可能导致欠拟合，但 15K 配置当前 Gaussian 数量远超 baseline，有大量冗余。

### 6.3 方向 P2: 中间大规模剪枝（高优先级）

**思路**：在训练中期（如 60% 迭代处）一次性剪掉 40-50% 低重要性 Gaussian，之后让留存 Gaussian 精细化。

**参考实现**：MiniSplatting 的 importance-weighted sampling
- 对每个 Gaussian 计算 importance score（基于 blending weight、像素覆盖等）
- 一次性保留 top-K%

**实现位置**：`train.py` 的训练循环
- 在 `densify_until_iter` 之后（如 iter 10000 处）
- 调用 VCD 评分 (`compute_gaussian_score_fastgs`)
- 按 pruning_score 排序，删除底部 50%

**与 P1 的区别**：
- P1 是"控制增长"（致密化时限流）
- P2 是"事后修剪"（长到足够后砍一半）
- 两者可以组合使用

**预期收益**：与 P1 类似，将 GS 数量降到合理范围

**风险**：中。剪太多可能导致质量退化，需要实验找到安全阈值。

### 6.4 实验建议

**推荐实施顺序**：

```
第一步: P1 (Gaussian 预算控制) — 最简单，改 densify 函数加个 cap 即可
  ├── 实验 P1-a: GS 上限 500K
  ├── 实验 P1-b: GS 上限 400K
  └── 实验 P1-c: GS 上限 300K

第二步: C1 (SparseGaussianAdam) — kernel 已存在，接线即可
  └── 在 P1 最优配置上叠加

第三步: P2 (中间大规模剪枝) — 如果 P1 效果不足则尝试
  ├── 实验 P2-a: 在 iter 8000 剪 40%
  └── 实验 P2-b: 在 iter 10000 剪 50%

第四步: C3-C5 (CUDA kernel 微优化) — 低风险叠加
```

**P1+C1 组合的保守预期**：总体从 1.70x 提升到 **~2.4x**（GS 控制 ~30% + SparseAdam ~8%）
