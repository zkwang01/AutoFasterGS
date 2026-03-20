# Protocol A: Variable Verification — 变量验证子协议

> 适配 FastGS 的 argparse CLI 配置系统。

每次设计实验前，**必须**启动 subagent 对候选变量执行验证。

## 触发条件
- 首次设计某个变量的实验
- 对已验证变量，如果 project_knowledge.md 中已有记录且标记为 VALID，可跳过

## 验证流程

### 1. 参数追踪
```
CLI: python train.py --param_name value
  → arguments/__init__.py: add_argument("--param_name", ...)
  → ParamGroup.extract(): namespace → 对象属性
  → 代码使用: train.py / gaussian_model.py / fast_utils.py
```

### 2. 约束检查
- assert 语句、if 条件、类型要求、隐式约束（整除、非零等）

### 3. 激活条件
检查迭代阈值 vs 实验预算：
- densify_from_iter(500), densify_until_iter(15000)
- opacity_reset_interval(3000), position_lr_max_steps(30000)

### 4. Override 能力
- CLI override: 确认 argparse 定义存在且类型兼容
- 代码修改: 确认目标文件/位置有效

## 输出：Variable Verification Table

| 变量 | argparse 名 | ParamGroup | 代码位置 | 约束 | 预算内有效? | Override 方式 | 判定 |
|------|-------------|------------|---------|------|-----------|-------------|------|

判定: VALID / INVALID / PARTIAL
- INVALID → 禁止用于实验
- PARTIAL → 可用但需注明限制
- 验证结果记录到 project_knowledge.md
