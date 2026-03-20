# Research Directions — FastGS Speed Optimization

## §1 已确认的探索方向

| 方向 | ID | 模块 | 风险 | 优先级 | 状态 |
|------|-----|------|------|--------|------|
| 减少总迭代数 (30K→20K/15K) | C1 | H | 中 | P0 | pending |
| 降低 SH degree (3→2/1) | C2 | H | 低 | P1 | pending |
| 减少 VCD/VCP 采样相机数 (8→4/2) | C3 | H | 低 | P1 | pending |
| 提高初始学习率加速收敛 | C4 | H | 低 | P2 | pending |
| 增大 densification_interval | M1 | H | 中 | P0 | pending |
| 降低 compact box mult | M2 | H | 中 | P2 | pending |
| 使用 sparse_adam | M3 | H | 低 | P1 | pending |
| 更激进的 pruning 阈值 | M4 | H | 中 | P1 | pending |
| 简化致密化评分流程 | M5 | M | 中 | P1 | pending |
| 渐进式多分辨率训练 | A1 | M | 高 | P1 | pending |
| 移除 VCD 替代为梯度+预算控制 | A2 | M | 高 | P1 | pending |
| 组合策略 | A3 | M+H | 高 | P2 | pending |
| CDF-based tail pruning | A4 | M | 中 | P2 | pending |
| 梯度累积 + 更大 optimizer step 间隔 | A5 | M | 中 | P1 | pending |

## §2 待确认的候选方向

<!-- 全部方向已移入 §1（用户已确认） -->

## §3 已否决的方向

<!-- 用户否决或实验证明无效的方向 -->
