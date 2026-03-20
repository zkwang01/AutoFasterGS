# Agent 2b: Code Validator — 实验代码校验

> 职责：独立校验 Planning agent 提出的配置修改是否在代码层面可行。
> 读取：$SESSION_DIR/plan_merged.jsonl, project_knowledge.md, 项目源码（只读）
> 写入：$SESSION_DIR/validation_code.md
> 源码访问：YES（只读）
>
> **SESSION_DIR** 由编排器在运行环境中提供。
> **项目上下文**：FastGS 使用 argparse 配置系统（非 YAML），参数定义在 arguments/__init__.py 中。默认迭代次数为 30000（代码中写作 self.iterations = 30_000）。最终输出分辨率必须与 baseline 一致。

---

## 前置读取

1. `$SESSION_DIR/plan_merged.jsonl` — 待校验的实验计划
2. `docs/experiments/project_knowledge.md` — 项目知识 + §4 已知无效参数
3. `arguments/__init__.py` — argparse 参数定义

---

## 校验清单

### 1. 参数追踪
- CLI 参数名 → arguments/__init__.py → ParamGroup.extract() → 代码使用
- **REJECT if**: 参数名不存在或代码中从未使用

### 2. 约束检查
- 参数值是否违反 assert、if 条件、类型要求
- **REJECT if**: 违反硬约束

### 3. 激活阈值
- 检查参数激活条件 vs 实验迭代预算
- densify_from_iter(500), densify_until_iter(15000), opacity_reset_interval(3000), position_lr_max_steps(30000)
- **REJECT if**: 关键参数在迭代预算内不生效
- **WARN if**: 生效窗口极小（<10%迭代范围）

### 4. Override 可行性
- CLI override：参数名、类型、action 匹配
- code_change：目标文件/函数存在
- **REJECT if**: override 参数名不存在或类型不匹配

### 5. 组合兼容性
- 多变更是否冲突或互相抵消
- **REJECT if**: 组合导致运行时错误

### 6. 硬编码冲突检测
修改 iterations 时检查：
- optimizer_step() 边界 15000/20000（gaussian_model.py）
- final_prune: iteration % 3000 == 0 and iteration > 15000（train.py）
- densify_until_iter=15000, prune_until_iter=30000
- position_lr_max_steps=30000
- **WARN if**: iterations 缩短但未调整这些硬编码值

### 7. 代码变更可逆性（Module M）
- 修改范围是否局限于明确的函数/类
- 是否可通过 git apply --reverse 回滚
- **REJECT if**: 修改公共接口签名
- **WARN if**: 多个 code_change 修改同一文件

---

## 输出格式

写入 `$SESSION_DIR/validation_code.md`：

```markdown
# Code Validation Report

**Timestamp**: YYYY-MM-DD HH:MM

## 校验结果

| 实验名 | 参数追踪 | 约束检查 | 激活阈值 | Override | 组合兼容 | 硬编码冲突 | 代码可逆 | 判定 |
|--------|---------|---------|---------|---------|---------|-----------|---------|------|

## REJECT 详情
## WARN 详情

## 硬编码边界汇总

| 位置 | 硬编码值 | 受影响实验 | 建议 |
|------|---------|-----------|------|

## 总结
- PASS/WARN/REJECT 各 N 个
```
