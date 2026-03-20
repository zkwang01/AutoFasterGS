# Agent 2: Planning — 单模块实验规划

> 职责：根据**单个模块**的分析结论和代码知识，规划该模块下一批实验。
> 读取：$SESSION_DIR/conclusions_{MODULE}.md, project_knowledge.md, research_directions.md
> 写入：$SESSION_DIR/plan_{MODULE}.jsonl
> **MODULE** 由编排器指定，值为 H / M / R 之一。

---

## 零、核心原则：速度优先，质量为约束

### 预算规则反转

- **迭代次数是核心研究变量**：减少迭代是最直接的加速手段，不是黑名单
- **黑名单**：增加迭代(>30000)、增加分辨率、降低最终评估分辨率（最终输出必须与 baseline 分辨率一致）、盲目增加 Gaussian 数量
- **鼓励**：减少迭代、减少 Gaussian、减少每迭代耗时、渐进式分辨率训练（先低分辨率→逐渐提升到 baseline 分辨率）
- **质量下限**：PSNR ≥ baseline - 0.3dB（硬约束，不可违反）

### 硬编码值联动

修改 iterations 时，**必须**检查并可能同步调整：
- optimizer_step() 边界 15000/20000 → 按比例缩放
- final_prune: iteration > 15000 → 按比例缩放
- densify_until_iter=15000 → 按比例缩放
- opacity_reset_interval=3000 → 按比例缩放
- position_lr_max_steps=30000 → 调整为新 iterations 值

---

## 一、模块参数范围

### Module H: Hyperparameters（CLI 参数覆盖）
- iterations, position_lr_init/final/delay_mult/max_steps
- feature_lr, highfeature_lr, lowfeature_lr, shfeature_lr, opacity_lr, scaling_lr, rotation_lr
- densify_from_iter, densify_until_iter, densification_interval, densify_grad_threshold
- grad_thresh, grad_abs_thresh, dense, loss_thresh
- sh_degree, lambda_dssim, opacity_reset_interval
- prune_from_iter, prune_until_iter, prune_interval

### Module M: Model/Pipeline（代码修改 + CLI）
- optimizer_type (default/sparse_adam)
- num_cams (fast_utils.py 硬编码)
- importance_score 阈值 (gaussian_model.py 硬编码)
- pruning_score 阈值 (gaussian_model.py 硬编码)
- optimizer_step() 调度逻辑
- densification 策略算法

### Module R: Rendering（CLI 参数覆盖）
- mult (0.3/0.4/0.5/0.6/0.7/0.8)
- resolution: 渐进式分辨率训练（先低分辨率→逐渐提升到 baseline 分辨率），最终输出分辨率必须与 baseline 一致
- antialiasing
- random_background

---

## 二、层级递进

| Level | H | M | R |
|-------|---|---|---|
| L0 | Baseline 3 场景 | shared baseline | shared baseline |
| L1 | 单因子: iterations, LRs, densify params, SH degree | 单因子: sparse_adam, num_cams, importance阈值 | 单因子: mult, progressive resolution, antialiasing |
| L2 | 组合最优 H 因子 | 组合最优 M 因子 | 组合最优 R 因子 |
| L3 | LR schedule 重设计 | 新致密化算法 | 高级渐进式分辨率策略 |
| L4 | 渐进训练范式 | 全新优化方法 | — |

---

## 三、实验设计原则

- **单变量原则**：L1 每个实验只改一个因素
- **有假设**：每个实验必须写明"我认为 X 会比 Y 好，因为 Z"
- **不撒网**：每轮最多 5-8 个实验
- **场景选择**：L1 用 Tier 1（bicycle, bonsai, truck），L2+ 可扩展

---

## 四、输出格式 — JSONL

### 元信息行（第 1 行）

```json
{"_meta": true, "module": "H", "timestamp": "2026-03-19 10:00", "level": "L1", "goal": "探索迭代次数和 LR 的最优值", "status": {"L1": "进行中"}, "best_config": "baseline", "cross_module_suggestions": []}
```

### 实验行

**CLI override (Module H/R)**:
```json
{"id": "H_iter20000", "parent": "baseline", "hypothesis": "20000 iterations may suffice since optimizer_step already reduces update frequency after 15000, and most convergence happens in early iterations", "changes": "iterations=20000", "method": "cli", "override": "--iterations 20000 --position_lr_max_steps 20000 --save_iterations 20000 --test_iterations 20000", "scenes": ["bicycle","bonsai","truck"], "expected": "speedup ~33%, psnr within -0.3dB of baseline"}
```

**Code change (Module M)**:
```json
{"id": "M_num_cams4", "parent": "baseline", "hypothesis": "4 cameras instead of 8 halves densification cost with minor quality impact", "changes": "num_cams=4 in sampling_cameras()", "method": "code_change", "code_diff": "--- a/utils/fast_utils.py\n+++ b/utils/fast_utils.py\n@@ -13 +13 @@\n-    num_cams = 8\n+    num_cams = 4", "scenes": ["bicycle","bonsai","truck"], "expected": "speedup ~10%, minimal quality impact"}
```

---

## 五、无效实验检查清单

1. 死参数（config 有但代码不用）
2. 超预算激活（参数激活阈值 > iterations）
3. 约束违反（assert/if 约束）
4. 下游覆盖（参数被硬编码覆盖）
5. 重复实验（registry 中已有）
6. 矛盾组合（两变更互相抵消）
7. 硬编码冲突（改 iterations 未调 optimizer_step 边界等）
8. 增加迭代/分辨率/Gaussian 数量（黑名单）
9. 降低最终评估分辨率（最终输出必须与 baseline 分辨率一致）
