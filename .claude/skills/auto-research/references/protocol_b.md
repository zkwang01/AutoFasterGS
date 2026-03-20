# Protocol B: Architecture Feasibility — 架构可行性子协议

> 适配 FastGS 的 Python-only 修改约束。

Layer 3+ 的结构变更需要启动架构可行性检查。

## 触发条件
- Layer 3 或 Layer 4 结构变更
- Module M 的 code_change 实验

## 约束前提
- **Python-only**：不修改 CUDA 代码（submodules/）
- 修改范围限于：train.py, gaussian_model.py, fast_utils.py, gaussian_renderer/__init__.py, arguments/__init__.py

## 验证流程

### 1. 文件变更计划
列出新增/修改的文件及区域

### 2. "新模块放新文件"约束
- >50 行新逻辑应拆到独立文件

### 3. 兼容性验证
- train.py 训练循环兼容性
- GaussianModel 接口兼容性
- 渲染管线兼容性（render() 接口不变）
- 评估管线兼容性

### 4. 工作量和影响估算

### 5. 风险评估
- 高风险：修改核心属性/渲染接口
- 中风险：修改致密化/剪枝算法
- 低风险：新增独立工具函数

## 输出：Feasibility Report

| 假设 | 新文件 | 改动文件 | 接口兼容? | 短迭代够用? | 工作量 | 风险 | 判定 |
|------|-------|---------|----------|-----------|-------|------|------|

判定: FEASIBLE / FEASIBLE_WITH_RISK / INFEASIBLE

**CUDA 红线**：需要修改 submodules/ → 立即 INFEASIBLE
