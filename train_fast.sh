#!/bin/bash
# ============================================================
# FastGS Accelerated Training Scripts
# 生成时间: 2026-03-20
# ============================================================
#
# 使用方法:
#   1. 先应用代码补丁:  git apply docs/experiments/diffs/progresv2_cams4_clean.patch
#   2. 运行本脚本:       bash train_fast.sh <TIER> [GPU_ID]
#   3. 恢复原始代码:     git apply --reverse docs/experiments/diffs/progresv2_cams4_clean.patch
#
# TIER 选项:
#   baseline  — 30K iter, 1.00x, ~265s  (不需要代码补丁)
#   28k       — 28K iter, 1.25x, ~212s
#   25k       — 25K iter, 1.36x, ~195s
#   20k       — 20K iter, 1.53x, ~173s
#   15k       — 15K iter, 1.70x, ~156s  (当前最优)
#
# 示例:
#   bash train_fast.sh 15k 0        # 在 GPU 0 上跑 15K 最优配置
#   bash train_fast.sh baseline 1   # 在 GPU 1 上跑 baseline
# ============================================================

set -euo pipefail

TIER="${1:?Usage: bash train_fast.sh <baseline|28k|25k|20k|15k> [GPU_ID]}"
GPU="${2:-0}"

DATA_ROOT="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data"

# ---- 场景特异参数 (base preset) ----
declare -A SCENE_ARGS
SCENE_ARGS[bicycle]="-s ${DATA_ROOT}/bicycle -i images --densification_interval 500 --optimizer_type default --grad_abs_thresh 0.0012"
SCENE_ARGS[bonsai]="-s ${DATA_ROOT}/bonsai -i images --densification_interval 500 --optimizer_type default --highfeature_lr 0.02 --grad_abs_thresh 0.0006"
SCENE_ARGS[room]="-s ${DATA_ROOT}/room -i images --densification_interval 500 --optimizer_type default --highfeature_lr 0.02 --grad_abs_thresh 0.0004"

# room 的 render mult 特殊处理
declare -A RENDER_MULT
RENDER_MULT[bicycle]=""
RENDER_MULT[bonsai]=""
RENDER_MULT[room]="--mult 0.7"

# ---- Tier 配置 ----
# 格式: "ITERATIONS EXTRA_TRAIN_ARGS DENSIFICATION_INTERVAL_OVERRIDE"
# 注意: 28K/25K/20K/15K 都需要先应用代码补丁

case "$TIER" in
  baseline)
    ITER=30000
    EXTRA_ARGS=""
    NEEDS_PATCH=false
    ;;
  28k)
    ITER=28000
    EXTRA_ARGS="--iterations 28000 --position_lr_max_steps 28000 --mult 0.45 --lambda_dssim 0.25"
    NEEDS_PATCH=true
    ;;
  25k)
    ITER=25000
    EXTRA_ARGS="--iterations 25000 --position_lr_max_steps 25000 --mult 0.45 --lambda_dssim 0.3"
    NEEDS_PATCH=true
    ;;
  20k)
    ITER=20000
    EXTRA_ARGS="--iterations 20000 --position_lr_max_steps 20000 --mult 0.45 --lambda_dssim 0.35 --densification_interval 400"
    NEEDS_PATCH=true
    ;;
  15k)
    ITER=15000
    EXTRA_ARGS="--iterations 15000 --position_lr_max_steps 15000 --mult 0.45 --lambda_dssim 0.35 --densification_interval 200 --densify_until_iter 10000 --grad_thresh 0.0001"
    NEEDS_PATCH=true
    ;;
  *)
    echo "ERROR: Unknown tier '$TIER'. Use: baseline|28k|25k|20k|15k"
    exit 1
    ;;
esac

# ---- 检查补丁状态 ----
if $NEEDS_PATCH; then
  # 简单检查: fast_utils.py 中 num_cams 是否为 4
  if grep -q "num_cams = 8" utils/fast_utils.py 2>/dev/null; then
    echo "WARNING: 代码补丁未应用! 请先运行:"
    echo "  git apply docs/experiments/diffs/progresv2_cams4_clean.patch"
    echo ""
    read -p "是否自动应用补丁? (y/N) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
      git apply docs/experiments/diffs/progresv2_cams4_clean.patch
      echo "补丁已应用."
    else
      echo "中止."
      exit 1
    fi
  fi
fi

echo "========================================"
echo " FastGS Training — Tier: $TIER"
echo " GPU: $GPU | Iterations: $ITER"
echo " Extra args: $EXTRA_ARGS"
echo " Patch required: $NEEDS_PATCH"
echo "========================================"

# ---- 训练 + 渲染 + 评估 ----
for SCENE in bicycle bonsai room; do
  echo ""
  echo "---- Scene: $SCENE ----"

  JOB_ID="${SCENE}_fast_${TIER}"

  # 训练
  CUDA_VISIBLE_DEVICES=$GPU OAR_JOB_ID=$JOB_ID \
    python train.py ${SCENE_ARGS[$SCENE]} --eval \
    --test_iterations $ITER \
    $EXTRA_ARGS

  # 渲染
  CUDA_VISIBLE_DEVICES=$GPU \
    python render.py -m output/$JOB_ID --skip_train ${RENDER_MULT[$SCENE]}

  # 评估
  CUDA_VISIBLE_DEVICES=$GPU \
    python metrics.py -m output/$JOB_ID

  echo "---- $SCENE done ----"
done

echo ""
echo "========================================"
echo " All scenes done for tier: $TIER"
echo " Results in: output/*_fast_${TIER}/"
echo "========================================"
