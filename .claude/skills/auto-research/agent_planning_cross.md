# Agent 2X: Cross-Module Planning — 跨模块实验规划

> 职责：在 ≥2 个模块 L1 完成后，规划**跨模块组合优化**实验。
> 读取：$SESSION_DIR/plan_{H,M,R}.jsonl, conclusions_X.md, project_knowledge.md, research_directions.md
> 写入：$SESSION_DIR/plan_X.jsonl

---

## 触发条件

≥2 of {H, M, R} 的 conclusions 报告层级为 L1-done 或更高。

---

## 优先级组合

### Priority 1: H(iter) + R(progressive resolution) — Coarse-to-Fine ⭐
减少迭代 × 渐进式分辨率训练（先低分辨率→逐渐提升到 baseline 分辨率）→ 双重加速，最终输出分辨率与 baseline 一致
```json
{"id": "X_iter20000_progressive_res", "modules": ["H", "R"], "override": "--iterations 20000", "note": "需配合代码修改实现渐进分辨率调度"}
```

### Priority 2: H(densification) + M(num_cams) — Densification Acceleration
缩短密集化窗口 × 减少视角计算
```json
{"id": "X_densify1000_numcams4", "modules": ["H", "M"], "method": "code_change"}
```

### Priority 3: H(iter) + M(sparse_adam) — Optimizer + Schedule
更少步数 × 每步更快
```json
{"id": "X_iter20000_sparse", "modules": ["H", "M"], "override": "--iterations 20000 --optimizer_type sparse_adam"}
```

---

## 组合原则

- 参与组合的因素**必须**在 L1 中独立验证且 quality_pass=true
- 预期 combined speedup > max(single_module_speedups)
- 质量下限仍须满足（PSNR ≥ baseline - 0.3dB）
- 两两组合优先，三模块组合仅在两两验证后
- 每轮最多 5-8 个跨模块实验

---

## JSONL 输出格式

### 元信息行

```json
{"_meta": true, "module": "X", "timestamp": "2026-03-19 10:00", "goal": "验证 H+R 组合加速效果", "module_summary": [{"module": "H", "level": "L1-done", "best_factor": "iter=20000", "speedup": "33%"}, {"module": "R", "level": "L1-done", "best_factor": "progressive_res", "speedup": "25%"}]}
```

### 实验行

```json
{"id": "X_iter20000_progressive_res", "modules": ["H", "R"], "parent": "H_iter20000", "hypothesis": "Progressive resolution with fewer iterations compounds speedup while maintaining final quality", "changes": "iterations=20000 + progressive resolution training", "method": "code_change", "override": "--iterations 20000 --position_lr_max_steps 20000 --save_iterations 20000 --test_iterations 20000", "scenes": ["bicycle","bonsai","truck"], "expected": "speedup ~45%, psnr > baseline - 0.3dB, final resolution matches baseline"}
```

---

## 无跨模块实验可规划时

输出只含元信息的空计划：
```json
{"_meta": true, "module": "X", "status": "blocked", "reason": "各模块 L1 尚未完成"}
```
