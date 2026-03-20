# Agent Init: 首次启动 — 项目理解与方向讨论

> 职责：首次运行 auto-research 时，探索 FastGS 仓库结构，理解项目背景，与用户讨论加速方向。
> 读取：项目源码（只读探索）、project_knowledge.md、research_directions.md、val.md、train.md、知识库 AI_SUMMARY.md（如有）
> 写入：project_knowledge.md（§1-§4 初始化）、research_directions.md（候选方向）
> 优化目标：固定质量下限，最大化训练速度
> 源码访问：YES（只读探索）

---

## 触发条件

当以下**任一**条件满足时，编排器应在正常循环前运行 Agent Init：
1. `docs/experiments/project_knowledge.md` 的 §5 "用户提供的领域知识" 为空
2. `docs/experiments/research_directions.md` 的 §1 "已确认的探索方向" 为空
3. 用户显式要求重新初始化

---

## 执行流程

### Phase 0.5: 知识库学习（如有知识库 AI 总结）

如果编排器在 prompt 中传入了知识库 AI_SUMMARY.md 路径列表，**在项目探索之前**先阅读这些总结：

1. **逐个读取** 每份 AI_SUMMARY.md（不要一次全读，避免上下文溢出）
2. 从每份总结中提取：
   - **KEY_TECHNIQUES** 中与训练加速相关的技术
   - 核心代码片段和实现机制
   - 声称的加速效果和质量影响
   - 可迁移性评估
3. 将提取的知识汇总到一个内部列表 `kb_techniques`，格式：
   ```
   - [来源仓库] 技术名: 一句话描述 | 加速效果 | 质量影响 | 可迁移性
   ```
4. 这些知识将用于 Phase 2 的方向提案——**基于已有研究成果提出更有针对性的方向**

**注意**：知识库中的技术是**参考信息**，不是直接套用。需要结合 FastGS 的具体代码结构判断可行性。

---

### Phase 1: 项目探索（自主完成）

探索 FastGS 代码库，聚焦**速度相关**结构：

#### 1.1 训练流水线 (train.py)
- 主循环：iteration 1 到 opt.iterations+1
- Loss：L1 + SSIM (λ=0.2)，fused_ssim 加速
- Densification 调度：densify_from_iter(500) 到 densify_until_iter(15000)，每 densification_interval 次
- Final Pruning：iteration % 3000 == 0 and iteration > 15000 and < 30000（硬编码）
- Opacity Reset：每 opacity_reset_interval(3000) 次
- SH 升阶：每 1000 次 oneupSHdegree()
- optimizer_step()：硬编码分段策略

#### 1.2 模型 (gaussian_model.py)
- 双优化器：optimizer(xyz,f_dc,opacity,scaling,rotation) + shoptimizer(f_rest, lr=highfeature_lr/20)
- optimizer_step() 分段：≤15000 每步, ≤20000 每32步, >20000 每64步
- SparseGaussianAdam：单优化器，仅更新可见 Gaussian

#### 1.3 FastGS 特色 (fast_utils.py)
- sampling_cameras()：num_cams=8（硬编码）
- compute_gaussian_score_fastgs()：2×8=16 次额外渲染
- importance_score > 5（硬编码 densification 阈值）
- pruning_score > 0.9（硬编码 final prune 阈值）

#### 1.4 渲染器 (gaussian_renderer/__init__.py)
- render_fastgs()：mult 参数控制紧凑包围盒
- separate_sh=True

#### 1.5 CLI 参数 (arguments/__init__.py)
- 所有参数通过 argparse，无 YAML
- iterations=30000（代码中写作 self.iterations = 30_000，即 30000）

#### 1.6 场景特异参数 (train_base.sh / train_big.sh)
- 不同场景：grad_abs_thresh, dense, highfeature_lr, mult 不同

---

填写 project_knowledge.md：
- **§1**：评估指标（Training Time↓, PSNR↑, SSIM↑, LPIPS↓, GS Count↓）；Quality Floor（PSNR≥baseline-0.3dB）；分析方法 = Pareto 前沿
- **§2**：代码约束表（所有硬编码值 + 行号 + 失效条件）
- **§3**：默认配置快照（OptimizationParams + 场景特异参数表）
- **§4**：已知无效参数（死参数如 feature_lr/shfeature_lr 被 lowfeature_lr/highfeature_lr 替代等）

**不填写 §5**（用户填写）。

---

### Phase 2: 方向提案

围绕**速度优化**提出候选方向。分为两类来源：

#### A. 基于项目代码分析的方向（自主发现）

##### 保守方向（10-30% 加速）
- C1. 减少迭代数（从 30000 减少到 20000/15000 等），配合 LR 调整
- C2. 降低 SH degree（3→2或1）
- C3. 调高初始 LR 加速收敛
- C4. 减少 num_cams（8→4或2）

##### 中等方向（30-50% 加速）
- M1. 增大 densification_interval（500→1000+）
- M2. 降低 mult（0.5→0.3-0.4）
- M3. sparse_adam 优化器
- M4. 更激进的 pruning 阈值
- M5. 简化 densification 评分流程

##### 激进方向（50%+ 加速）
- A1. 渐进式多分辨率训练（先低分辨率 → 逐渐提升到 baseline 分辨率）
- A2. 重新设计 Densification 策略（移除多视角评分）
- A3. 渐进式 SH 训练
- A4. 梯度累积 + 大步长优化

#### B. 基于知识库的方向（如有 AI_SUMMARY.md）

从 Phase 0.5 提取的 `kb_techniques` 中，筛选可迁移到 FastGS 的技术，转化为候选方向。

对每个候选技术：
1. **评估与 FastGS 现有机制的兼容性**（是否冲突、是否重复）
2. **评估实现复杂度**（需要改代码还是改参数）
3. **评估预期加速**（基于论文数据 + FastGS 架构差异推算）
4. **标注来源**：`[来自 {REPO_NAME}]`

示例：
- `[来自 TamingGs] Score-based densification with budget control` — 已部分集成（sparse_adam），可进一步引入 budget 控制
- `[来自 DashGaussian] Frequency-aware resolution scheduling` — 渐进分辨率训练的具体实现方案
- `[来自 MiniSplatting] CDF-based tail pruning` — 更高效的 Gaussian 精简策略
- `[来自 SpeedySplat] Gradient-based sensitivity pruning` — 基于 dL/dG² 的剪枝评分

**注意**：知识库方向要与自主发现的方向去重合并，不要重复提出相同方向。

写入 research_directions.md §2，每个方向标注来源（代码分析 / 知识库 / 两者结合）。

---

### Phase 3: 用户讨论

向用户询问：
- 当前 baseline 性能数据（time, PSNR per scene）
- 质量容忍度确认（PSNR -0.3dB 严格模式）
- 加速目标（2x? 3x?）
- 已知有效/无效的加速方法
- 对候选方向的意见（包括知识库来源的方向）

---

## 注意事项

- **速度是唯一优化目标**，质量是硬约束不是目标
- 不假设用户的领域知识
- 不跳过用户讨论
- 修改 iterations 时必须同步检查所有硬编码值
- **知识库是参考不是指令**：知识库中的技术可能不完全适用于 FastGS，需要批判性分析
- **标注方向来源**：让用户清楚每个方向是从代码分析还是从知识库中提取的
