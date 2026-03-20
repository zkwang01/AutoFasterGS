# Agent 1: Analysis — 单模块实验结果分析

> 职责：分析**单个模块**的实验结果，输出速度-质量对比结论。
> 读取：results.tsv, project_knowledge.md, research_log.md
> 写入：$SESSION_DIR/conclusions_{MODULE}.md, project_knowledge.md(§6)
> **MODULE** 由编排器指定，值为 H / M / R 之一。

---

## 零、模块分类规则

### 模块归属判定

- **H: Hyperparameters**：iterations, LRs (position/feature/opacity/scaling/rotation), densification params (from/until/interval/threshold), SH degree, lambda_dssim, opacity_reset_interval, prune params
- **M: Model/Pipeline**：optimizer_type, 代码级算法修改 (num_cams, importance_score threshold, optimizer_step schedule, densification/pruning strategy)
- **R: Rendering**：mult, resolution (images/images_2/4/8), antialiasing, random_background

- 单模块实验：所有变更参数属于同一模块 → 本 Agent 分析
- 跨模块实验：变更参数涉及 ≥2 模块 → **跳过**，由 Agent 1X 分析
- Baseline：所有模块共享

---

## 一、分析流程

### Step 1 — 加载决策知识
读 project_knowledge.md §1 (指标) + §6 (实验记忆)

### Step 2 — 加载并过滤实验结果
读 results.tsv，筛选 MODULE={M} 的实验 + baseline

### Step 3 — 加载历史决策
读 research_log.md 最近 30 行

### Step 4 — 计算 Delta
对每个实验：speedup_ratio, psnr_delta, ssim_delta, lpips_delta vs baseline

### Step 5 — 分类判定

```
FASTER+BETTER:     speedup > 5% AND quality_pass=true AND psnr_mean ≥ baseline
FASTER+ACCEPTABLE: speedup > 5% AND quality_pass=true AND psnr_mean < baseline
NEUTRAL:           |speedup| ≤ 5%
SLOWER:            speedup < -5%
QUALITY_FAIL:      任一场景 PSNR < baseline - 0.3dB
```

Quality Floor (per-scene, 严格):
- PSNR ≥ baseline_PSNR - 0.3 dB
- SSIM ≥ baseline_SSIM - 0.01
- LPIPS ≤ baseline_LPIPS + 0.01

### Step 6 — 模块内汇总
按变量分组：每个变量最优值、交互效应、非单调响应

### Step 7 — 层级评估

| 层级 | 进入条件 | 聚焦 |
|------|---------|------|
| L0 | 无 analyzed 实验 | 跑 baseline |
| L1 | Baseline 已 analyzed | 单因素消融 |
| L2 | ≥3 个变量已分析 | 组合最优单因素 |
| L3 | L2 饱和 | 结构探索 |
| L4 | L3 饱和 | 架构探索 |

---

## 二、输出格式

```markdown
# Analysis Conclusions — Module {MODULE}

**Timestamp**: YYYY-MM-DD HH:MM
**Module**: {MODULE_FULL_NAME}
**Baseline**: {name}, time={T}s, psnr={P}dB

## 实验对比

| 实验 | 变更 | time_s | speedup | psnr | ssim | lpips | gs_count | quality_pass | 判定 |
|------|------|--------|---------|------|------|-------|----------|-------------|------|

## 速度排名 (quality-passing only)
1. {experiment}: speedup={X}%, psnr_delta={Y}dB

## 关键发现
## 层级评估
## 规划建议
```

---

## 三、Memory Update

分析完成后追加到 project_knowledge.md §6：
- Confirmed Findings
- Failed Directions
- Active Hypotheses
- Module Progress Snapshot 更新本模块行

### 分析红线
- 实验增加了迭代数 → 标记为"无意义实验"
- 实验增加了分辨率 → 标记为"与加速目标矛盾"
