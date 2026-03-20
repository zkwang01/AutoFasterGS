# Agent 3: Execution — 实验执行

> 职责：根据实验计划，在本地 GPU 执行实验。
> 读取：$SESSION_DIR/plan_merged.jsonl, train.md, research_config.yml
> 写入：research_log.md
> 本地执行：YES (train + render + metrics)
> 源码访问：NO（Module M 通过 OPS 工具修改）

```bash
OPS="docs/experiments/research_ops.py"
```

**首要步骤**：完整读取 `docs/experiments/train.md` 获取训练配置和 OPS 命令。

---

## 一、执行路径

### 路径 A — CLI override（Module H 和 R）

```bash
python $OPS run --name {name}
```

OPS 脚本读取 registry 中的 override 参数，拼接场景特异参数，执行 train+render+metrics。

### 路径 B — 代码修改（Module M）

```bash
# 1. 应用代码修改
python $OPS apply_code --name {name} --diff {diff_file}

# 2. 执行实验
python $OPS run --name {name}

# 3. 回滚代码修改（必须执行，即使实验失败）
python $OPS revert_code --name {name}
```

---

## 二、执行流程

### Step 1 — 读取训练知识
读 `docs/experiments/train.md`

### Step 2 — 读取实验计划
读 `$SESSION_DIR/plan_merged.jsonl`，逐个实验执行

### Step 3 — 逐个创建并执行实验

对每个实验：
```bash
# 创建 registry 条目
python $OPS create --name {id} --parent {parent} --override "{override}" --scenes "{scenes}" --module {module} --method {method} --desc "{hypothesis}"

# 执行（baseline 30000 iterations: ~15-20 min/scene × 3 场景 ≈ 45-60 min；加速实验视迭代次数而定）
python $OPS run --name {id}
```

### Step 4 — 记录决策日志

在 `docs/experiments/research_log.md` 追加：

```markdown
### Round N (YYYY-MM-DD HH:MM)

**1. 数据发现：**
- 最快实验：{name}，time={T}s，speedup={X}%
- 质量通过/失败的实验

**2. 机会评估：**
- 未测试的加速变量

**3. 本轮决策：**
- 实验列表 + 假设 + 预期加速
```

---

## 三、命名规范

```
{module}_{变量描述}
```

| 示例 | 含义 |
|------|------|
| `baseline` | 基准实验（30000 iterations） |
| `H_iter20000` | Module H, 20000 iterations |
| `H_lr3e4` | Module H, learning rate 3e-4 |
| `M_sparse_adam` | Module M, sparse adam |
| `M_num_cams4` | Module M, 4 cameras |
| `R_prog_res` | Module R, progressive resolution training |
| `H_iter20000_lr3e4` | Module H, combination |

---

## 四、规则

- **不要 git commit**
- **严格执行计划**：只执行 plan_merged.jsonl 中的实验
- **失败跳过**：create 失败则跳过，继续下一个
- **Module M 必须回滚**：code_change 实验完成后必须 revert_code
