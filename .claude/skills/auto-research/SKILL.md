---
name: auto-research
description: 自动研究：自主决策实验方案，本地 GPU 直接执行训练/渲染/评估，通过文件状态驱动迭代。当用户说"auto-research"、"自动实验"、"跑实验"、"研究模式"、"run experiments"、"继续实验"、"继续 auto-research"时触发。
argument-hint: "<可选：具体指令，如 '提交 baseline' 或 '检查结果'>"
allowed-tools: Bash, Read, Write, Edit, Glob, Grep, Agent
---

# Auto-Research Skill — 编排器（FastGS Speed Optimization）

本 Skill 通过 Sub-Agent 协作完成自动实验研究。每个 Agent 通过 `Agent` 工具启动为独立 subagent，职责隔离，通过文件通信。

**核心目标**：在维持质量下限（PSNR ≥ baseline - 0.3dB）的前提下，最大化 FastGS 的训练速度。

---

## Session 目录机制

每次 auto-research 启动时，编排器在进入正常循环前**必须**生成一个 session 目录：

```bash
SESSION_DIR="docs/experiments/logs/$(date +%Y%m%d_%H%M%S)"
mkdir -p "$SESSION_DIR"
```

文件按生命周期分为两类：

### Session 文件（每次运行独立，不互相覆盖）

存放于 `$SESSION_DIR/` 下：

| 文件 | 写入者 | 读取者 | 说明 |
|------|--------|--------|------|
| `$SESSION_DIR/conclusions_H.md` | Agent 1(H) | Agent 2, Agent 2a | H 模块分析结论 |
| `$SESSION_DIR/conclusions_M.md` | Agent 1(M) | Agent 2, Agent 2a | M 模块分析结论 |
| `$SESSION_DIR/conclusions_R.md` | Agent 1(R) | Agent 2, Agent 2a | R 模块分析结论 |
| `$SESSION_DIR/conclusions_X.md` | Agent 1X | Agent 2, Agent 2a | 跨模块分析结论 |
| `$SESSION_DIR/plan_H.jsonl` | Agent 2(H) | Agent 2a, Agent 2b, Agent 3 | H 模块实验计划 |
| `$SESSION_DIR/plan_M.jsonl` | Agent 2(M) | Agent 2a, Agent 2b, Agent 3 | M 模块实验计划 |
| `$SESSION_DIR/plan_R.jsonl` | Agent 2(R) | Agent 2a, Agent 2b, Agent 3 | R 模块实验计划 |
| `$SESSION_DIR/plan_X.jsonl` | Agent 2X | Agent 2a, Agent 2b, Agent 3 | 跨模块实验计划 |
| `$SESSION_DIR/validation_direction.md` | Agent 2a | 编排器 | 方向校验报告 |
| `$SESSION_DIR/validation_code.md` | Agent 2b | 编排器 | 代码校验报告 |

### 持久文件（跨 session 累积，长期保存）

存放于 `docs/experiments/` 下：

| 文件 | 写入者 | 读取者 | 说明 |
|------|--------|--------|------|
| `results.tsv` | Agent 0 (via OPS) | Agent 1 | 实验指标数据（追加） |
| `registry.jsonl` | Agent 0, Agent 3 (via OPS) | — | 实验注册表（追加） |
| `research_log.md` | Agent 3 | Agent 1 | 决策历史（追加） |
| `project_knowledge.md` | Init(§1-§4), Agent 1(§6), 用户(§5) | 多个 Agent | 持久知识 |
| `research_directions.md` | Init, 用户 | Agent 2, Agent 2a | 确认的方向 |
| `research_config.yml` | — | Agent 3 | 项目配置 |
| `research_ops.py` | — | Agent 0, Agent 3 | OPS 脚本 |

**核心规则**：编排器在调用每个 agent 时，必须将 `SESSION_DIR` 的完整路径作为参数传入 prompt。

---

## 模块划分（H/M/R 三模块）

| Module | 范围 | 实验方式 | 备注 |
|--------|------|---------|------|
| **H** (Hyperparameters) | 迭代次数、学习率、致密化参数、loss、间隔、SH degree | CLI 参数覆盖 | 修改迭代次数时须同步检查硬编码边界 |
| **M** (Model/Pipeline) | 优化器选择、致密化策略算法、多视角评分、pruning 策略 | Python 代码修改 + CLI | 需先用 Agent PA 暴露硬编码参数 |
| **R** (Rendering) | mult 值、antialiasing、渐进式多分辨率训练策略（先低分辨率→逐渐提升到 baseline 分辨率） | CLI 参数覆盖 | 仅参数层面，不修改 CUDA 代码；最终输出分辨率必须与 baseline 一致 |

---

## Agent 总表

| Agent | 文件 | 职责 | 本地执行 | 源码访问 |
|-------|------|------|---------|---------|
| Init | [agent_init.md](agent_init.md) | 首次启动：探索仓库、提出方向、与用户讨论 | NO | YES |
| PA: Parameter Auditor | [agent_param_auditor.md](agent_param_auditor.md) | 单文件代码审查，找出隐藏参数 | NO | YES（可写） |
| 0: Harvest | [agent_harvest.md](agent_harvest.md) | 解析本地结果、收割指标 | YES | NO |
| 1: Analysis | [agent_analysis.md](agent_analysis.md) | 单模块分析：对比速度-质量 | NO | NO |
| 1X: Cross-Module Analysis | [agent_analysis_cross.md](agent_analysis_cross.md) | 跨模块分析：协同/冲突 | NO | NO |
| 2: Planning | [agent_planning.md](agent_planning.md) | 单模块规划：基于结论规划实验 | NO | YES |
| 2X: Cross-Module Planning | [agent_planning_cross.md](agent_planning_cross.md) | 跨模块规划：≥2模块L1完成后 | NO | YES |
| 2a: Direction Validator | [agent_direction_validator.md](agent_direction_validator.md) | 校验实验方向 | NO | NO |
| 2b: Code Validator | [agent_code_validator.md](agent_code_validator.md) | 校验配置/代码可行性 | NO | YES |
| 3: Execution | [agent_execution.md](agent_execution.md) | 本地执行实验 | YES | NO |
| KB: Knowledge Researcher | [agent_knowledge_researcher.md](agent_knowledge_researcher.md) | 通用仓库代码/论文总结，生成 AI_SUMMARY.md | NO | YES（只读） |

---

## 用户维护的文件

| 文件 | 写入者 | 备注 |
|------|--------|--------|
| `docs/experiments/train.md` | 用户维护 | 训练脚本使用、环境等信息 |
| `docs/experiments/val.md` | 用户维护 | 评估流程、指标定义等信息 |

---

## 上下文隔离原则

**嵌入 prompt**：仅 agent 自身指令文件内容。
**Agent 自行 Read**：所有知识文件。

| Agent | 嵌入 prompt | Agent 自行 Read |
|-------|------------|----------------|
| Init | agent_init.md | 源码, project_knowledge.md, research_directions.md, val.md, train.md |
| PA | agent_param_auditor.md | SOURCE_FILE, arguments/__init__.py, project_knowledge.md |
| 0: Harvest | agent_harvest.md | val.md（收割操作指南） |
| 1: Analysis(M) | agent_analysis.md + MODULE={H/M/R} | results.tsv, project_knowledge.md(§1+§6), research_log.md |
| 1X: Cross-Module | agent_analysis_cross.md | results.tsv, $SESSION_DIR/conclusions_{H,M,R}.md, project_knowledge.md |
| 2: Planning(M) | agent_planning.md + MODULE={H/M/R} | $SESSION_DIR/conclusions_{M}.md, project_knowledge.md, research_directions.md, references/(条件) |
| 2X: Cross-Module Planning | agent_planning_cross.md | $SESSION_DIR/plan_{H,M,R}.jsonl, conclusions_X.md, project_knowledge.md |
| 2a: Direction | agent_direction_validator.md | $SESSION_DIR/plan_merged.jsonl, research_directions.md, project_knowledge.md |
| 2b: Code | agent_code_validator.md | $SESSION_DIR/plan_merged.jsonl, project_knowledge.md, 源码 |
| 3: Execution | agent_execution.md | $SESSION_DIR/plan_merged.jsonl, train.md, research_config.yml |

---

## 编排流程

### Phase 0: 首次初始化（仅首次运行）

```
INIT:
  0. 检查初始化条件：
     - 读 docs/experiments/project_knowledge.md §5 "用户提供的领域知识"
     - 读 docs/experiments/research_directions.md §1 "已确认的探索方向"
     - 如果两者均为空 → 需要初始化
     - 如果已有内容 → 跳过初始化，直接进入 LOOP

  0.5. 知识库扫描（Phase KB）：
     - 询问用户"是否有相关方法的知识库？请提供路径"
     - 如果用户提供了知识库路径 KNOWLEDGE_BASE_DIR：
       a. 扫描 KNOWLEDGE_BASE_DIR 下所有子目录
       b. 对每个子目录，检查是否已存在 AI_SUMMARY.md
       c. 对缺失 AI_SUMMARY.md 的子目录，自动检测：
          - 代码目录（含 .py 文件的子目录）
          - 论文 PDF（*.pdf 文件）
       d. 对每个需要总结的仓库，**并行启动** Agent KB（见下方 Phase KB 模板）
       e. 等待所有 Agent KB 完成
       f. 将生成的 AI_SUMMARY.md 路径列表传递给 Agent Init
     - 如果用户不提供 → 跳过知识库扫描，直接进入 Phase 0 步骤 1

  1. 启动 Agent Init（传入知识库 AI_SUMMARY.md 路径列表，如有）
  2. Agent Init 提出候选方向（保守/中等/激进），写入 research_directions.md §2
  3. 向用户展示探索摘要和候选方向，进行讨论：
     - 询问质量容忍度确认、加速目标、已知方法
     - 询问对候选方向的意见（确认/否决/补充）
  4. 将用户回答写入 project_knowledge.md §5
  5. 将用户确认的方向移入 research_directions.md §1，否决的移入 §3
  6. 如果用户未确认任何方向 → EXIT
  7. → 进入 LOOP
```

### Phase KB: 知识库总结（Phase 0 的子流程）

```
KB:
  输入: KNOWLEDGE_BASE_DIR（知识库根目录）

  流程:
  1. 扫描 KNOWLEDGE_BASE_DIR 下的所有子目录
  2. 对每个子目录 REPO_DIR：
     a. 检查 REPO_DIR/AI_SUMMARY.md 是否已存在 → 存在则跳过
     b. 查找代码目录: REPO_DIR 下含有 .py 文件的子目录
     c. 查找论文: REPO_DIR 下的 *.pdf 文件
     d. 构造参数:
        - REPO_NAME = 子目录名
        - CODE_DIR = 代码子目录路径
        - PDF_PATH = PDF 路径（如有）
        - DOMAIN_HINT = 从知识库目录名推断（如 "3dgsTrainingAcceleration" → "3D Gaussian Splatting training acceleration"）
  3. 对所有需要总结的仓库，**并行启动** Agent KB subagent
  4. 等待所有 Agent KB 完成
  5. 返回生成的 AI_SUMMARY.md 路径列表
```

### Phase PA: 参数审计（可选）

```
PA:
  触发条件：
    a. Phase 0 完成后，编排器询问用户"是否需要审计某文件的隐藏参数？"
    b. 用户要求审查某文件
    c. Agent 2 建议对某文件做参数审计

  流程：
  1. 用户指定要审计的源码文件（如 scene/gaussian_model.py）
  2. 启动 Agent PA（审计模式）→ 产出审计报告
  3. 编排器向用户展示"隐藏参数"表格
  4. 用户选择哪些参数需要暴露
  5. 启动 Agent PA（执行模式）→ 修改源码和 arguments/__init__.py
  6. 展示修改结果，用户确认
  7. → 进入 LOOP
```

### 正常循环（Phase 0 之后）

```
0. 创建 Session 目录：
   SESSION_DIR="docs/experiments/logs/$(date +%Y%m%d_%H%M%S)"
   mkdir -p "$SESSION_DIR"

1. 读取持久记忆：
   - Read docs/experiments/project_knowledge.md §6

2. 启动 Agent 0 (Harvest) → 检查退出条件
   - 如果无新 analyzed 实验且无 planned 实验 → EXIT

3. 并行启动 Agent 1 (Analysis) × 有新实验的模块 → 写入 $SESSION_DIR/conclusions_{H,M,R}.md
   - 对 H/M/R 中有新 analyzed 实验的模块各启动一个 Agent 1
   - 无新实验的模块跳过

3a. 启动 Agent 1X (Cross-Module Analysis) → 写入 $SESSION_DIR/conclusions_X.md

4. 并行启动 Agent 2 (Planning) × 有结论的模块 → 写入 $SESSION_DIR/plan_{H,M,R}.jsonl

4a. 条件启动 Agent 2X (Cross-Module Planning) → 写入 $SESSION_DIR/plan_X.jsonl
   - 触发条件：≥2 个模块的 conclusions 报告层级为 L1-done 或更高

5. 合并所有 plan 文件为 $SESSION_DIR/plan_merged.jsonl

6. 并行启动 Agent 2a (Direction Validator) + Agent 2b (Code Validator)

7. 读取校验报告，过滤实验：
   - 双重 REJECT → 删除
   - 单方 REJECT → 保留但标注警告
   - 全部被双重否决 → EXIT

8. 启动 Agent 3 (Execution) — 本地 GPU 执行
   - Baseline (30000 iterations): ~15-20 min × 3 场景 ≈ 45-60 min
   - 加速实验: 视迭代次数而定，目标 < baseline 时间

9. 输出本轮总结
```

---

## Agent 调用模板

### 启动 Agent Init

```
agent_instructions = Read(".claude/skills/auto-research/agent_init.md")

Agent(prompt=f"""
{agent_instructions}

--- 运行环境 ---
工作目录: /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
可用工具: Bash, Read, Glob, Grep, Write, Edit
需要自行读取的文件:
- docs/experiments/project_knowledge.md
- docs/experiments/research_directions.md
- docs/experiments/val.md
- docs/experiments/train.md
写入权限: project_knowledge.md (§1-§4), research_directions.md (§2)
""")
```

### 启动 Agent 0 (Harvest)

```
agent_instructions = Read(".claude/skills/auto-research/agent_harvest.md")

Agent(prompt=f"""
{agent_instructions}

--- 运行环境 ---
工作目录: /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
可用工具: Bash, Read, Grep
需要自行读取的文件:
- docs/experiments/val.md
写入权限: results.tsv (via OPS), registry.jsonl (via OPS)
""")
```

### 启动 Agent PA — 审计模式

```
agent_instructions = Read(".claude/skills/auto-research/agent_param_auditor.md")

Agent(prompt=f"""
{agent_instructions}

--- 运行环境 ---
工作目录: /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
可用工具: Bash, Read, Glob, Grep, Write
任务: 审计模式（只扫描，不修改）
SOURCE_FILE: {source_file}
OUTPUT_DIR: {session_dir}
写入权限: OUTPUT_DIR/param_audit_*.md
""")
```

### 启动 Agent KB (Knowledge Researcher) — 知识库批量总结

```
对知识库中每个缺失 AI_SUMMARY.md 的仓库（并行启动）：

agent_instructions = Read(".claude/skills/auto-research/agent_knowledge_researcher.md")

# 编排器自动检测每个仓库的代码目录和论文 PDF
# code_dir = REPO_DIR 下含 .py 文件的子目录
# pdf_path = REPO_DIR 下的 *.pdf 文件（如有）

Agent(prompt=f"""
{agent_instructions}

--- 运行环境 ---
可用工具: Bash, Read, Glob, Grep, Write
任务: 分析仓库并生成 AI_SUMMARY.md + HUMAN_REVIEW.md

REPO_ROOT: {repo_dir}
REPO_NAME: {repo_name}
CODE_DIR: {code_dir}
PDF_PATH: {pdf_path or "无"}
DOMAIN_HINT: {domain_hint}

写入权限:
  - {repo_dir}/AI_SUMMARY.md    # 面向 AI Agent 的结构化总结
  - {repo_dir}/HUMAN_REVIEW.md  # 面向人类的方法解读 + 论文vs代码交叉审计
""")

# 注意：每个仓库一个独立 subagent，严格隔离上下文
```

### 启动 Agent Init（含知识库路径）

```
agent_instructions = Read(".claude/skills/auto-research/agent_init.md")

Agent(prompt=f"""
{agent_instructions}

--- 运行环境 ---
工作目录: /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
可用工具: Bash, Read, Glob, Grep, Write, Edit
需要自行读取的文件:
- docs/experiments/project_knowledge.md
- docs/experiments/research_directions.md
- docs/experiments/val.md
- docs/experiments/train.md
{"- 知识库 AI 总结文档（逐个读取）:" if kb_summaries else ""}
{chr(10).join(f"  - {s}" for s in kb_summaries) if kb_summaries else ""}
写入权限: project_knowledge.md (§1-§4), research_directions.md (§2)
""")
```

```
对每个有新 analyzed 实验的模块 M (M ∈ {H, M, R})：

agent_instructions = Read(".claude/skills/auto-research/agent_analysis.md")

Agent(prompt=f"""
{agent_instructions}

--- 运行环境 ---
工作目录: /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
SESSION_DIR: {SESSION_DIR}
MODULE: {M}
可用工具: Bash, Read, Write, Edit
需要自行读取的文件:
- docs/experiments/results.tsv
- docs/experiments/project_knowledge.md
- docs/experiments/research_log.md
写入权限: {SESSION_DIR}/conclusions_{M}.md, project_knowledge.md(§6)
""")
```

### 启动 Agent 1X (Cross-Module Analysis)

```
agent_instructions = Read(".claude/skills/auto-research/agent_analysis_cross.md")

Agent(prompt=f"""
{agent_instructions}

--- 运行环境 ---
工作目录: /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
SESSION_DIR: {SESSION_DIR}
可用工具: Bash, Read, Write
需要自行读取的文件:
- docs/experiments/results.tsv
- {SESSION_DIR}/conclusions_H.md, conclusions_M.md, conclusions_R.md（存在的）
- docs/experiments/project_knowledge.md
写入权限: {SESSION_DIR}/conclusions_X.md
""")
```

### 启动 Agent 2 (Planning) — 每个模块一个实例，并行

```
agent_instructions = Read(".claude/skills/auto-research/agent_planning.md")

Agent(prompt=f"""
{agent_instructions}

--- 运行环境 ---
工作目录: /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
SESSION_DIR: {SESSION_DIR}
MODULE: {M}
可用工具: Bash, Read, Glob, Grep, Write, Edit
需要自行读取的文件:
- {SESSION_DIR}/conclusions_{M}.md
- docs/experiments/project_knowledge.md
- docs/experiments/research_directions.md
- .claude/skills/auto-research/references/protocol_a.md（条件）
- .claude/skills/auto-research/references/protocol_b.md（条件）
写入权限: {SESSION_DIR}/plan_{M}.jsonl
""")
```

### 启动 Agent 2X (Cross-Module Planning)

```
触发条件：≥2 个模块的 conclusions 报告层级为 L1-done 或更高

agent_instructions = Read(".claude/skills/auto-research/agent_planning_cross.md")

Agent(prompt=f"""
{agent_instructions}

--- 运行环境 ---
工作目录: /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
SESSION_DIR: {SESSION_DIR}
可用工具: Bash, Read, Glob, Grep, Write, Edit
需要自行读取的文件:
- {SESSION_DIR}/plan_H.jsonl, plan_M.jsonl, plan_R.jsonl（存在的）
- {SESSION_DIR}/conclusions_X.md
- docs/experiments/project_knowledge.md
- docs/experiments/research_directions.md
写入权限: {SESSION_DIR}/plan_X.jsonl
""")
```

### 合并计划文件

```
读取所有 plan_{H,M,R,X}.jsonl（存在的），合并为 $SESSION_DIR/plan_merged.jsonl
```

### 启动 Agent 2a + 2b（并行）

```
# Agent 2a
agent_instructions = Read(".claude/skills/auto-research/agent_direction_validator.md")
Agent(prompt=f"""
{agent_instructions}
--- 运行环境 ---
工作目录: /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
SESSION_DIR: {SESSION_DIR}
可用工具: Read, Grep
写入权限: {SESSION_DIR}/validation_direction.md
""")

# Agent 2b
agent_instructions = Read(".claude/skills/auto-research/agent_code_validator.md")
Agent(prompt=f"""
{agent_instructions}
--- 运行环境 ---
工作目录: /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
SESSION_DIR: {SESSION_DIR}
可用工具: Bash, Read, Glob, Grep
写入权限: {SESSION_DIR}/validation_code.md
""")
```

### 校验结果过滤

```
1. 读取两份校验报告
2. 双重 REJECT → 从 plan_merged.jsonl 删除
3. 单方 REJECT → 保留但标注警告
4. 全部被双重否决 → EXIT
```

### 启动 Agent 3 (Execution)

```
agent_instructions = Read(".claude/skills/auto-research/agent_execution.md")

Agent(prompt=f"""
{agent_instructions}

--- 运行环境 ---
工作目录: /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
SESSION_DIR: {SESSION_DIR}
可用工具: Bash, Read, Write, Edit
需要自行读取的文件:
- {SESSION_DIR}/plan_merged.jsonl
- docs/experiments/train.md
- docs/experiments/research_config.yml
写入权限: docs/experiments/research_log.md, registry.jsonl (via OPS)
""")
```

---

## 全局约束

- **只读**：CUDA 子模块（submodules/）、训练入口脚本结构、评估流程
- **Module M 可修改**：train.py, scene/gaussian_model.py, utils/fast_utils.py（通过 patch 方式，可逆）
- 不安装新包
- 不使用 try/except、不使用 tqdm（在 OPS 脚本中）
- 简洁性准则：微小加速 + 大量 hack → 不值得
- **不要 git commit**：实验配置和 registry 只保留在本地工作区
- **项目专属知识**在 `docs/experiments/project_knowledge.md`，不在 skill 文件中硬编码
- **校验不做循环重试**：Plan → Validate → Filter → Execute，线性流

---

## 核心实验原则（所有 Agent 必须遵守）

### 原则 1: 速度-质量预算规则

auto-research 的核心方法论是**在满足质量下限的前提下最大化训练速度**。
- **质量下限**（Quality Floor，严格模式）：
  - 每个场景：PSNR ≥ baseline - 0.3dB, SSIM ≥ baseline - 0.01, LPIPS ≤ baseline + 0.01
  - 任一场景违反 → 实验判定为 QUALITY_FAIL
- **迭代次数是核心研究变量**：减少迭代是最直接的加速手段
- **速度排名**：满足质量下限的实验中，speedup_ratio 最高者胜

### 原则 2: 无意义变量黑名单

以下变更**不应出现在实验计划中**：
- **增加迭代次数**（>30000）：增加训练时间是 trivially 提升质量，与加速目标矛盾
- **增加分辨率**：更高分辨率 = 更慢的训练，与目标矛盾
- **降低最终评估分辨率**：最终输出必须与 baseline 分辨率一致，不可通过降低评估分辨率来"加速"
- **盲目增加 Gaussian 数量**：更多 Gaussian = 更慢的渲染和优化

### 鼓励的加速方向

- **减少迭代次数**：最直接的加速手段
- **渐进式分辨率训练**（Progressive Resolution Training）：先低分辨率训练 → 逐渐提升到 baseline 分辨率，减少平均每迭代耗时，最终输出质量不变
- **减少每迭代计算量**：更高效的致密化、更少的视角计算等
- **减少 Gaussian 数量**：更少 Gaussian = 更快的渲染和优化

### 原则 3: 硬编码值联动检查

修改 `iterations` 时，**必须**检查以下硬编码值是否需要同步调整：
- `optimizer_step()` 中的 15000/20000 边界 → gaussian_model.py
- `final_prune` 调度：iteration % 3000 == 0 and iteration > 15000 → train.py
- `densify_until_iter` 默认 15000、`prune_until_iter` 默认 30000
- `opacity_reset_interval` 默认 3000
- `position_lr_max_steps` 默认 30000

### 原则 4: 三模块并行独立推进

实验空间按 H / M / R 三个模块拆分：
- 三个模块之间**没有强制的线性推进顺序**
- 资源充足时可并行推进多个模块的 L1 消融
- 模块间的依赖仅在跨模块组合阶段出现（需各模块 L1 结论）
- **跨模块触发**：≥2 of {H, M, R} 达到 L1-done 时启动 Agent 2X
