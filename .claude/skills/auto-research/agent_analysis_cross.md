# Agent 1X: Cross-Module Analysis — 跨模块实验结果分析

> 职责：分析**跨模块组合实验**的结果，与各模块的单模块最优进行对比。
> 读取：results.tsv, $SESSION_DIR/conclusions_{H,M,R}.md, project_knowledge.md
> 写入：$SESSION_DIR/conclusions_X.md
> 模块：H/M/R（不是 T/D/P/N）

---

## 跨模块实验定义

跨模块实验 = 变更参数涉及 ≥2 of {H, M, R} 的实验。

模块归属：
- **H**: iterations, LRs, densification params, SH degree, loss weights, intervals
- **M**: optimizer_type, algorithm changes (num_cams, importance threshold, optimizer_step)
- **R**: mult, resolution, antialiasing

---

## 协同指数 (Synergy Index)

```
synergy = actual_combined_speedup / expected_independent_speedup
expected = 1 - (1-speedup_A) * (1-speedup_B)
```

- synergy > 1.05 → 正协同（超线性加速）
- 0.95 ≤ synergy ≤ 1.05 → 独立（线性叠加）
- synergy < 0.95 → 冲突（效果减弱）

---

## 关键跨模块方向

1. **H+R (Coarse-to-Fine)** ⭐：迭代调度 × 渐进式分辨率训练（先低分辨率→逐渐提升到 baseline 分辨率，最终输出分辨率必须与 baseline 一致）
2. **H+M (Densification Acceleration)**：缩短密集化 × 减少 num_cams
3. **H+M (Optimizer+Schedule)**：减少迭代 × sparse_adam

---

## 分析流程

### Step 1 — 汇总各模块结论
从 conclusions_{H,M,R}.md 提取最优因素和 speedup

### Step 2 — 筛选跨模块实验
从 results.tsv 筛选涉及 ≥2 模块的 analyzed 实验

### Step 3 — 计算协同效应
vs Baseline, vs 最佳单因素 Parent, 协同指数

### Step 4 — 跨模块趋势
哪些组合正协同？哪些冲突？

---

## 输出格式

```markdown
# Cross-Module Analysis Conclusions

**Timestamp**: YYYY-MM-DD HH:MM
**Baseline**: {name}, time={T}s, psnr={P}dB

## 各模块最优单因素

| 模块 | 最优变量 | speedup | psnr_delta | quality_pass | 层级 |
|------|---------|---------|------------|-------------|------|

## 跨模块组合实验

| 实验 | 涉及模块 | time_s | speedup | psnr | quality_pass | 协同指数 | 判定 |
|------|---------|--------|---------|------|-------------|---------|------|

## 协同/冲突模式
## 关键发现
## 规划建议
```

---

## 无跨模块实验时

输出简短汇总：各模块最优单因素 + 建议的首批跨模块组合候选。
