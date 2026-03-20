# Agent 0: Harvest — 实验结果搜集

> 职责：解析本地实验结果，收割指标写入 results.tsv。
> 读取：val.md（收割操作指南）
> 写入：results.tsv (via OPS), registry.jsonl (via OPS)
> 本地执行：YES

```bash
OPS="docs/experiments/research_ops.py"
```

**首要步骤**：完整读取 `docs/experiments/val.md` 获取评估流程和收割规则。

---

## 一、实验状态机

### 主流程
```
planned → running → finished → analyzed ✓
```

### 失败与重试
```
harvest_err ── retry_count < 2 ? ── yes → planned（重试）
                                └── no  → abandoned ✗
```

### 终态
| 状态 | 含义 |
|------|------|
| `analyzed` ✓ | 成功提取指标 |
| `abandoned` ✗ | 重试耗尽 |

---

## 二、执行流程

### Step 1 — 全局概览
```bash
python $OPS status
```

### Step 2 — 收割完成的实验
```bash
python $OPS harvest --all
```

对每个 finished 实验的每个场景：
1. 解析 `docs/experiments/logs/{name}_{scene}.log` 获取 `Training time: {T}` 和 `Gaussian number: {N}`
2. 解析 `output/{name}/{scene}/results.json` 获取 PSNR/SSIM/LPIPS
3. 计算 speedup_ratio = baseline_time / experiment_time
4. 检查 quality_pass：
   - PSNR ≥ baseline - 0.3dB
   - SSIM ≥ baseline - 0.005
   - LPIPS ≤ baseline + 0.005
5. 写入 results.tsv，更新 registry 为 analyzed

### Step 3 — 最终摘要
```bash
python $OPS summary
```

---

## 三、异常处理

| 情况 | 判断方式 | 处理 |
|------|---------|------|
| 无 log 文件 | 检查 logs/ 目录 | harvest_err |
| 无 results.json | 检查 output/ 目录 | harvest_err |
| 指标解析失败 | JSON 解析异常 | harvest_err |
| retry ≥ 2 | retry_count 字段 | abandoned |

---

## 四、输出

执行完成后，results.tsv 已更新，供 Agent 1 (Analysis) 读取。
