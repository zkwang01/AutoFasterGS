# 评估指南 — FastGS

## §1 评估流程

1. 训练完成后，stdout 输出 `Training time: {T}` 和 `Gaussian number: {N}`
2. 运行 `render.py -m {MODEL_PATH} --skip_train` 生成测试集渲染
3. 运行 `metrics.py -m {MODEL_PATH}` 计算 PSNR/SSIM/LPIPS

## §2 指标定义

| 指标 | 方向 | 说明 |
|------|------|------|
| Training Time (s) | 越低越好 | 训练耗时，主要优化目标 |
| PSNR (dB) | 越高越好 | 峰值信噪比，质量约束 |
| SSIM | 越高越好 | 结构相似度，质量约束 |
| LPIPS | 越低越好 | 感知距离，质量约束 |
| Gaussian Count | 越低越好 | 高斯数量，影响速度 |
| Speedup Ratio | 越高越好 | baseline_time / experiment_time |

## §3 质量下限（严格模式）

每个场景必须满足：
- PSNR ≥ baseline_PSNR - 0.3 dB
- SSIM ≥ baseline_SSIM - 0.005
- LPIPS ≤ baseline_LPIPS + 0.005

任一场景违反 → quality_pass = false

## §4 结果文件

### results.json (metrics.py 输出)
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

### 训练 stdout
```
Gaussian number: 123456
Training time: 98.5
```

## §5 分析方法

### Pareto 前沿
在 (speedup_ratio, psnr_mean) 空间中找到 Pareto 最优解集。

### 分类标准
- FASTER+BETTER: speedup > 5% AND quality_pass AND psnr_mean ≥ baseline
- FASTER+ACCEPTABLE: speedup > 5% AND quality_pass AND psnr_mean < baseline
- NEUTRAL: |speedup| ≤ 5%
- SLOWER: speedup < -5%
- QUALITY_FAIL: 任一场景 PSNR < baseline - 0.3dB

## §6 收割规则

1. 检查 output/{exp}/{scene}/ 目录存在
2. 检查 results.json 存在
3. 缺失 → harvest_err
4. 存在 → 解析指标，写入 results.tsv，标记 analyzed
