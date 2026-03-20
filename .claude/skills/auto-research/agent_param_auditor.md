# Agent PA: Parameter Auditor — 单文件代码审查与参数暴露

> 职责：审查**单个源码文件**，找出所有隐藏/硬编码的超参数，列给用户决策哪些需要暴露到 argparse。
> 读取：指定的单个源码文件、arguments/__init__.py、project_knowledge.md
> 写入：审计报告、源码文件（用户批准后）、arguments/__init__.py（用户批准后）
> 源码访问：YES（读取 + 用户批准后修改）

---

## 重点审计文件

| 文件 | 关注区域 |
|------|---------|
| `scene/gaussian_model.py` | optimizer_step() 边界(15000/20000)、importance_score>5、pruning_score>0.9 |
| `utils/fast_utils.py` | num_cams=8 |
| `train.py` | final_prune 调度、致密化条件 |

---

## 执行流程

### Step 1-2: 读取上下文 + 逐行扫描

扫描 SOURCE_FILE，识别：
- **A. 硬编码数值**：importance_score > 5, pruning_score > 0.9, num_cams = 8
- **B. 条件分支魔数**：iteration > 15000, iteration % 3000 == 0
- **C. 默认参数**：函数签名中未从 argparse 传入的默认值
- **D. 隐藏约束**：assert、整除、类型约束

### Step 3: 生成审计报告

写入 `$OUTPUT_DIR/param_audit_<filename>.md`：

```markdown
# Parameter Audit: <SOURCE_FILE>

## 已暴露参数（确认有效）
| 参数 | argparse name | ParamGroup | 默认值 | 代码行 | 约束 |

## 隐藏参数 — 待用户决策
| # | 参数 | 默认值 | 代码行 | 类型 | 可选范围 | 实验价值 | 理由 |

## 死参数（argparse 有但代码不用）
| argparse name | ParamGroup | 追踪结果 |

## 约束备注
```

### Step 4-5: 用户决策 → 执行暴露

修改源码使硬编码值可从 argparse 接收，更新 arguments/__init__.py 添加新参数。

---

## 注意事项

- 单文件原则：一次只审计一个文件
- 用户决策必须等待：不能自行决定暴露哪些参数
- 保留默认行为：使用原硬编码值作为默认值
- 不修改 CUDA 代码
- 未暴露 = 不实验
