# FastGS Auto-Research：多智能体自主实验系统

## 一、系统概述

Auto-Research 是一个基于多智能体协作的自主实验系统，为 FastGS（3D Gaussian Splatting 加速训练项目）设计。系统通过 12 个专职 Agent 协作，自动完成"分析→规划→校验→执行→收割"的完整实验闭环，无需人工介入即可系统化地探索训练加速方案。

### 核心目标

**在维持重建质量下限的前提下，最大化 3DGS 训练速度。**

| 维度 | 说明 |
|------|------|
| **优化目标** | 最大化 `speedup_ratio = baseline_time / experiment_time` |
| **质量约束** | 每场景 PSNR ≥ baseline - 0.3dB, SSIM ≥ baseline - 0.005, LPIPS ≤ baseline + 0.005 |
| **消融场景** | bicycle (室外大场景) + bonsai (室内) + truck (T&T)，共 3 场景 |
| **Baseline** | 30000 iterations，约 15-20 分钟/场景 |
| **执行环境** | 本地 GPU 直接执行（无集群） |

### 与 HYMotion 的根本差异

本系统从 HYMotion_V2M 的 auto-research 移植而来，但核心逻辑**完全反转**：

| 维度 | HYMotion | FastGS |
|------|----------|--------|
| 目标 | 固定算力，提升质量 | **固定质量下限，最大化速度** |
| 迭代次数 | 禁止修改（铁律） | **核心研究变量**（减少迭代 = 最直接的加速） |
| 评估 | 单指标（质量） | **Pareto 前沿**（速度 vs 质量） |
| 模块 | T/D/P/N（4 模块） | **H/M/R**（3 模块） |
| 执行 | Taiji 集群远程提交 | **本地 GPU 直接执行** |
| 配置 | YAML 文件 | **argparse CLI 参数** |

---

## 二、系统架构

> 📊 架构图见 `docs/experiments/auto_research_architecture.drawio`

### 文件结构

```
FastGS/
├── .claude/skills/auto-research/          # Skill 定义 (14 files)
│   ├── SKILL.md                           # 编排器（551 行）
│   ├── agent_init.md                      # 初始化 Agent
│   ├── agent_harvest.md                   # 收割 Agent
│   ├── agent_analysis.md                  # 单模块分析 Agent
│   ├── agent_analysis_cross.md            # 跨模块分析 Agent
│   ├── agent_planning.md                  # 单模块规划 Agent
│   ├── agent_planning_cross.md            # 跨模块规划 Agent
│   ├── agent_direction_validator.md       # 方向校验 Agent
│   ├── agent_code_validator.md            # 代码校验 Agent
│   ├── agent_execution.md                 # 执行 Agent
│   ├── agent_param_auditor.md             # 参数审计 Agent
│   ├── agent_knowledge_researcher.md      # 知识库研究员 Agent（通用）
│   └── references/
│       ├── protocol_a.md                  # 变量验证协议
│       └── protocol_b.md                  # 架构可行性协议
│
├── docs/experiments/                       # 实验数据和配置 (9 files)
│   ├── research_ops.py                    # OPS 脚本（816 行，7 个子命令）
│   ├── project_knowledge.md               # 项目知识（§1-§6）
│   ├── research_directions.md             # 研究方向
│   ├── results.tsv                        # 实验结果（12 列）
│   ├── registry.jsonl                     # 实验注册表
│   ├── research_log.md                    # 决策日志
│   ├── research_config.yml                # 项目配置
│   ├── train.md                           # 训练指南
│   ├── val.md                             # 评估指南
│   └── logs/                              # Session 日志目录
│       └── {YYYYMMDD_HHMMSS}/            # 每次运行的 session 文件
```

### 三模块划分

实验空间按三个正交维度拆分，支持并行独立推进：

| Module | 名称 | 范围 | 实验方式 |
|--------|------|------|---------|
| **H** | Hyperparameters | 迭代次数、学习率(6种)、致密化参数(interval/threshold/from/until)、SH degree、loss 权重 | CLI `--param value` |
| **M** | Model/Pipeline | 优化器(default/sparse_adam)、致密化算法、多视角评分(num_cams)、剪枝策略(importance/pruning score) | Python 代码修改(可逆 patch) |
| **R** | Rendering | mult 值、antialiasing、**渐进式多分辨率训练**（先低分辨率→逐渐提升到 baseline 分辨率） | CLI + 代码修改 |

**关键约束**：最终输出分辨率必须与 baseline 一致。Module R 鼓励的是"训练过程中动态分辨率"而非"降低最终分辨率"。

---

## 三、Agent 总表

### 12 个 Agent 职责分工

```
┌──────────────────────────────────────────────────────────────────┐
│  初始化层                                                        │
│  ┌─────────┐  ┌──────────────┐  ┌─────────────────────┐        │
│  │ Agent KB │  │  Agent Init  │  │  Agent PA (可选)    │        │
│  │ 知识库   │→│  初始化探索  │  │  参数审计          │        │
│  │ 研究员   │  │  方向提案    │  │  暴露硬编码参数    │        │
│  └─────────┘  └──────────────┘  └─────────────────────┘        │
├──────────────────────────────────────────────────────────────────┤
│  主循环层                                                        │
│                                                                  │
│  ┌──────────┐   ┌───────────┐   ┌───────────┐   ┌──────────┐  │
│  │ Agent 0  │ → │ Agent 1×3 │ → │ Agent 2×3 │ → │ Agent 2a │  │
│  │ Harvest  │   │ Analysis  │   │ Planning  │   │ Dir.Valid │  │
│  │ 收割结果 │   │ H/M/R并行 │   │ H/M/R并行 │   │ 方向校验 │  │
│  └──────────┘   └───────────┘   └───────────┘   └──────────┘  │
│       ↑              ↓               ↓               ↓         │
│       │         ┌───────────┐   ┌───────────┐   ┌──────────┐  │
│       │         │ Agent 1X  │   │ Agent 2X  │   │ Agent 2b │  │
│       │         │ Cross-Mod │   │ Cross-Mod │   │ Code.Val │  │
│       │         └───────────┘   └───────────┘   └──────────┘  │
│       │                                              ↓         │
│       │                                        ┌──────────┐    │
│       └────────────────────────────────────────│ Agent 3  │    │
│                                                │ Execution│    │
│                                                │ 本地GPU  │    │
│                                                └──────────┘    │
└──────────────────────────────────────────────────────────────────┘
```

| Agent | 职责 | 输入 | 输出 |
|-------|------|------|------|
| **KB** | 通用仓库代码/论文分析，生成结构化AI总结 | 仓库源码 + PDF论文 | `AI_SUMMARY.md` |
| **Init** | 探索项目代码库，学习知识库，提出研究方向 | 源码 + AI_SUMMARY.md | `project_knowledge.md`, `research_directions.md` |
| **PA** | 单文件审计隐藏/硬编码参数，用户决策后暴露 | 指定源码文件 | 审计报告 + 代码修改 |
| **0: Harvest** | 解析本地实验结果，写入 results.tsv | 输出目录 + 日志 | `results.tsv` 更新 |
| **1: Analysis** | 单模块速度-质量双目标分析 | `results.tsv` | `conclusions_{H/M/R}.md` |
| **1X: Cross-Module** | 跨模块协同/冲突分析，计算协同指数 | 各模块结论 | `conclusions_X.md` |
| **2: Planning** | 单模块实验规划，JSONL 格式输出 | 模块结论 | `plan_{H/M/R}.jsonl` |
| **2X: Cross-Module** | 跨模块组合实验规划 (≥2模块L1-done触发) | 各模块计划 | `plan_X.jsonl` |
| **2a: Direction** | 方向合理性校验（假设质量、单变量、黑名单） | plan_merged.jsonl | validation_direction.md |
| **2b: Code** | 代码可行性校验（参数追踪、硬编码冲突） | plan_merged.jsonl | validation_code.md |
| **3: Execution** | 本地 GPU 执行：train→render→metrics | plan_merged.jsonl | 实验输出 + registry 更新 |

---

## 四、运行流程

### Phase 0: 首次初始化

```
用户启动 auto-research
    │
    ├─ 检查 project_knowledge.md §5 和 research_directions.md §1
    │  └─ 已有内容 → 跳过初始化，直接进入主循环
    │
    ├─ Phase KB: 知识库扫描（可选）
    │  └─ 用户提供知识库路径 → 扫描子目录
    │     └─ 对缺失 AI_SUMMARY.md 的仓库 → 并行启动 Agent KB
    │        ├─ DashGaussian → AI_SUMMARY.md (674行)
    │        ├─ MiniSplatting → AI_SUMMARY.md (527行)
    │        ├─ SpeedySplat  → AI_SUMMARY.md (415行)
    │        └─ TamingGs     → AI_SUMMARY.md (488行)
    │
    ├─ Agent Init: 项目探索 + 知识库学习 + 方向提案
    │  ├─ Phase 0.5: 读取知识库总结，提取可迁移技术
    │  ├─ Phase 1: 探索 FastGS 代码库
    │  └─ Phase 2: 分两类来源提出候选方向（代码分析 / 知识库）
    │
    └─ 用户讨论: 确认/否决/补充方向 → 进入主循环
```

### Normal Loop: 实验迭代

每轮迭代经过 5 个阶段，通过文件通信，流水线执行：

```
① 收割 ─── Agent 0 解析已完成实验的结果
    ↓         └─ python research_ops.py harvest --all
② 分析 ─── Agent 1(H) + 1(M) + 1(R) 并行分析
    ↓         └─ Agent 1X 跨模块分析
③ 规划 ─── Agent 2(H) + 2(M) + 2(R) 并行规划
    ↓         └─ Agent 2X 跨模块规划（条件触发）
    ↓         └─ 合并为 plan_merged.jsonl
④ 校验 ─── Agent 2a(方向) + 2b(代码) 并行校验
    ↓         └─ 双重 REJECT 过滤
⑤ 执行 ─── Agent 3 本地 GPU 逐实验执行
    ↓         └─ python research_ops.py run --name {name}
    └─────── 回到 ① 开始下一轮
```

---

## 五、层级递进系统 (L0→L4)

每个模块独立按层级推进，从简单参数扫描到架构级探索：

| Level | H (Hyperparameters) | M (Model/Pipeline) | R (Rendering) |
|-------|---------------------|---------------------|---------------|
| **L0** | Baseline (30000 iter, 3场景) | 共享 baseline | 共享 baseline |
| **L1** | 单因子消融: iterations, LRs, densify params, SH degree | 单因子: sparse_adam, num_cams, importance 阈值 | 单因子: mult, antialiasing, 渐进分辨率 |
| **L2** | 组合最优 H 因子 | 组合最优 M 因子 | 组合最优 R 因子 |
| **L3** | LR schedule 重设计 (cosine等) | 新致密化/剪枝算法 | 高级渐进式分辨率策略 |
| **L4** | 渐进训练范式 | 全新优化方法 | — |

**跨模块阶段**：≥2 个模块达到 L1-done 时，启动 Agent 2X 规划跨模块组合实验。

---

## 六、实验分类与评估

### 双目标分类标准

| 分类 | 条件 |
|------|------|
| **FASTER+BETTER** | speedup > 5% AND quality_pass=true AND psnr_mean ≥ baseline |
| **FASTER+ACCEPTABLE** | speedup > 5% AND quality_pass=true AND psnr_mean < baseline |
| **NEUTRAL** | \|speedup\| ≤ 5% |
| **SLOWER** | speedup < -5% |
| **QUALITY_FAIL** | 任一场景 PSNR < baseline - 0.3dB |

### 跨模块协同指数

```
synergy = actual_combined_speedup / expected_independent_speedup
expected = 1 - (1 - speedup_A) × (1 - speedup_B)

> 1.05 → 正协同（超线性加速）
= 0.95~1.05 → 独立（线性叠加）
< 0.95 → 冲突（效果减弱）
```

---

## 七、黑名单与鼓励方向

### 🚫 黑名单（禁止出现在实验计划中）

| 禁止变更 | 原因 |
|----------|------|
| 增加迭代次数 (>30000) | Trivially 提升质量，与加速目标矛盾 |
| 增加分辨率 | 更高分辨率 = 更慢训练 |
| 降低最终评估分辨率 | 最终输出必须与 baseline 一致 |
| 盲目增加 Gaussian 数量 | 更多 Gaussian = 更慢的渲染和优化 |

### ✅ 鼓励的加速方向

| 方向 | 机制 |
|------|------|
| 减少迭代次数 | 最直接的加速 |
| 渐进式分辨率训练 | 先低分辨率→逐渐提升，减少平均每迭代耗时 |
| 减少每迭代计算量 | 更高效的致密化、更少的视角计算 |
| 减少 Gaussian 数量 | 更少 Gaussian = 更快渲染和优化 |

---

## 八、关键基础设施

### research_ops.py（816 行，7 个子命令）

```bash
python docs/experiments/research_ops.py create   --name {N} --override "{ARGS}" --scenes "bicycle,bonsai,truck"
python docs/experiments/research_ops.py run      --name {N}       # train + render + metrics
python docs/experiments/research_ops.py harvest  --name {N}       # 解析结果 → results.tsv
python docs/experiments/research_ops.py status                     # 实验状态表
python docs/experiments/research_ops.py summary                    # Pareto 前沿 + 排行榜
python docs/experiments/research_ops.py apply_code  --name {N} --diff {F}   # Module M 代码修改
python docs/experiments/research_ops.py revert_code --name {N}              # 回滚代码
```

### results.tsv 结构

```
name | module | status | scene | time_s | psnr | ssim | lpips | gaussian_count | iterations | speedup_ratio | quality_pass
```

### 硬编码值联动表

修改 `iterations` 时必须同步检查：

| 位置 | 硬编码值 | 文件 |
|------|---------|------|
| `optimizer_step()` | 15000 / 20000 边界 | gaussian_model.py |
| `final_prune` | iteration % 3000 == 0 and iteration > 15000 | train.py |
| `densify_until_iter` | 默认 15000 | arguments/__init__.py |
| `opacity_reset_interval` | 默认 3000 | arguments/__init__.py |
| `position_lr_max_steps` | 默认 30000 | arguments/__init__.py |

---

## 九、知识库系统

### 通用仓库研究员 (Agent KB)

Agent KB 是一个**不绑定特定项目**的通用代码/论文分析 Agent。首次初始化时：

1. 用户提供知识库路径
2. 自动扫描子目录，检测论文 PDF 和代码目录
3. 对每个仓库**并行启动独立 subagent**（避免上下文污染）
4. 生成结构化的 `AI_SUMMARY.md`，面向 AI 消费

### 已总结的知识库

| 仓库 | 论文 | 核心技术 | AI_SUMMARY |
|------|------|---------|------------|
| **DashGaussian** | ✅ | 频率感知分辨率调度、Top-K 致密化、Primitive 预算 | 674 行 |
| **MiniSplatting** | ✅ | CDF 尾部剪枝、重要性采样精简、模糊感知分裂 | 527 行 |
| **SpeedySplat** | ✅ | AccuTile 精确 tile 覆盖、dL/dG² 梯度敏感度剪枝 | 415 行 |
| **TamingGs** | ✅ | SparseGaussianAdam、Score-based 致密化预算 | 488 行 |

### AI_SUMMARY.md 结构

```
META → PAPER_INNOVATIONS → CODE_ARCHITECTURE → KEY_TECHNIQUES (含代码片段)
→ PARAMETERS → TRAINING_PIPELINE_DIFF → APPLICABILITY_ANALYSIS → SEARCH_KEYWORDS
```

---

## 十、文件通信机制

系统通过**文件即状态**的设计实现 Agent 间通信。文件分两类：

### Session 文件（每次运行独立）

```
docs/experiments/logs/{YYYYMMDD_HHMMSS}/
├── conclusions_{H,M,R,X}.md      # Agent 1/1X 写入 → Agent 2 读取
├── plan_{H,M,R,X}.jsonl          # Agent 2/2X 写入 → 合并后供校验
├── plan_merged.jsonl              # 编排器合并 → Agent 2a/2b/3 读取
├── validation_direction.md        # Agent 2a 写入 → 编排器过滤
└── validation_code.md             # Agent 2b 写入 → 编排器过滤
```

### 持久文件（跨 session 累积）

```
docs/experiments/
├── results.tsv                    # 实验指标（追加）
├── registry.jsonl                 # 实验注册表（追加）
├── research_log.md                # 决策历史（追加）
├── project_knowledge.md           # §1-§6 项目知识（累积更新）
└── research_directions.md         # 方向管理（用户维护）
```

---

## 十一、快速启动

```bash
# 1. 启动 auto-research（说"auto-research"或"自动实验"）
# 2. 首次运行会触发 Phase 0:
#    - 提供知识库路径（可选）
#    - 系统探索 FastGS 代码库
#    - 提出候选加速方向
#    - 与用户讨论确认方向
# 3. 之后每次运行自动进入 Normal Loop:
#    收割 → 分析 → 规划 → 校验 → 执行 → 收割 ...
```

**总代码量**：14 个 Skill 文件 (约 1825 行) + 9 个实验文件 (约 1049 行) + 4 个知识库总结 (约 2104 行) = **约 4978 行**
