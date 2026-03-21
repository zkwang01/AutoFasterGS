#!/bin/bash
# ============================================================================
# FastGS 全量评测一键启动脚本
# ============================================================================
#
# 使用前:
#   1. 修改下方 [数据路径配置] 指向你的数据集
#   2. 安装 CUDA 扩展: pip install submodules/diff-gaussian-rasterization_fastgs/
#   3. 运行: bash eval/quickstart.sh [GPU_IDS...]
#
# 版本说明:
#   Baseline(30K) — 原始 FastGS 代码
#   Standard(28K) — num_cams=4 + progressive resolution + lambda_dssim=0.25
#   Flash(16K)    — 上述 + SparseGaussianAdam + aggressive densification
#
# 所有实验 seed=42, cudnn.deterministic=True
# 严格每 GPU 1 个进程，保证训练计时准确
#
# 用法:
#   bash eval/quickstart.sh                # 默认 GPU 0~7
#   bash eval/quickstart.sh 0 1 2 3        # 指定 4 张 GPU
# ============================================================================

# ======================== [用户配置] 修改这里 ============================
# GPU 型号 (结果文件将保存为 eval/comparison_results_{GPU_TYPE}.md)
GPU_TYPE="v100"

# MipNeRF360
BICYCLE="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/bicycle"
GARDEN="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/garden"
STUMP="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/stump"
ROOM="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/room"
COUNTER="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/counter"
KITCHEN="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/kitchen"
BONSAI="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/bonsai"
# Tanks & Temples
TRUCK="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/tandt/truck"
TRAIN="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/tandt/train"
# Deep Blending
PLAYROOM="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/db/playroom"
DRJOHNSON="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/db/drjohnson"
# ========================================================================

set -euo pipefail
FASTGS="$(cd "$(dirname "$0")/.." && pwd)"
cd "$FASTGS"

GPUS=("${@:-0 1 2 3 4 5 6 7}")
if [ $# -eq 0 ]; then GPUS=(0 1 2 3 4 5 6 7); fi
N_GPUS=${#GPUS[@]}

BASELINE_COMMIT="3acb4c4"
BL_DIR="/tmp/fastgs_baseline"
OUTPUT_ROOT="${FASTGS}/output"
mkdir -p eval/logs

# ─── Config common args ───
BL_COMMON="--eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000"
S28_COMMON="--eval --densification_interval 500 --optimizer_type default --iterations 28000 --position_lr_max_steps 28000 --lambda_dssim 0.25 --test_iterations 28000 --save_iterations 28000"
F16_COMMON="--eval --densification_interval 200 --optimizer_type sparse_adam --iterations 16000 --position_lr_max_steps 16000 --lambda_dssim 0.35 --densify_until_iter 10000 --grad_thresh 0.0001 --test_iterations 16000 --save_iterations 16000"

# ─── Scene table: "scene|data_path|img_flag|scene_args|bl_mult|opt_mult|render_mult" ───
SDEFS=(
  "bicycle|${BICYCLE}|-i images|--grad_abs_thresh 0.0012|0.5|0.45|0.5"
  "garden|${GARDEN}|-i images|--highfeature_lr 0.02 --loss_thresh 0.06 --grad_abs_thresh 0.0008|0.5|0.45|0.5"
  "stump|${STUMP}|-i images|--dense 0.004 --grad_abs_thresh 0.0015|0.5|0.45|0.5"
  "room|${ROOM}|-i images|--highfeature_lr 0.02 --grad_abs_thresh 0.0008|0.5|0.45|0.5"
  "counter|${COUNTER}|-i images|--highfeature_lr 0.02 --grad_abs_thresh 0.0008|0.5|0.45|0.5"
  "kitchen|${KITCHEN}|-i images|--highfeature_lr 0.02 --grad_abs_thresh 0.0006|0.5|0.45|0.5"
  "bonsai|${BONSAI}|-i images|--highfeature_lr 0.02 --grad_abs_thresh 0.0006|0.5|0.45|0.5"
  "truck|${TRUCK}||--highfeature_lr 0.04 --grad_abs_thresh 0.0009|0.7|0.7|0.7"
  "train|${TRAIN}||--highfeature_lr 0.042 --grad_abs_thresh 0.0015 --dense 0.01|0.7|0.7|0.7"
  "playroom|${PLAYROOM}||--highfeature_lr 0.0015 --dense 0.003|0.7|0.7|0.7"
  "drjohnson|${DRJOHNSON}||--highfeature_lr 0.0025 --grad_abs_thresh 0.0012 --dense 0.013|0.7|0.7|0.7"
)

# ─── Step 1: Check data ───
echo "============================================"
echo " FastGS Full Evaluation (seed=42)"
echo "============================================"
echo "[1/4] Checking datasets..."
MISSING=0
for sdef in "${SDEFS[@]}"; do
    IFS='|' read -r sc dp _ <<< "$sdef"
    [ -d "$dp" ] || { echo "  MISSING: $sc → $dp"; MISSING=1; }
done
if [ $MISSING -eq 1 ]; then echo "ERROR: Fix data paths at top of this script."; exit 1; fi
echo "  All 11 scenes found ✓"

# ─── Step 2: Prepare baseline worktree ───
echo "[2/4] Preparing baseline worktree..."
git worktree remove "${BL_DIR}" 2>/dev/null || true
git worktree add "${BL_DIR}" "${BASELINE_COMMIT}" 2>&1 | tail -1

# Patch seed=42 into baseline
python3 -c "
import re
path = '${BL_DIR}/utils/general_utils.py'
with open(path) as f: txt = f.read()
txt = txt.replace('random.seed(0)', 'random.seed(42)')
txt = txt.replace('np.random.seed(0)', 'np.random.seed(42)')
txt = txt.replace('torch.manual_seed(0)',
    'torch.manual_seed(42)\n    torch.cuda.manual_seed_all(42)\n    torch.backends.cudnn.deterministic = True\n    torch.backends.cudnn.benchmark = False')
with open(path, 'w') as f: f.write(txt)
"
echo "  Baseline @ $(cd ${BL_DIR} && git log --oneline -1)"
echo "  Optimized @ $(git log --oneline -1)"

# ─── Step 3: Check CUDA extension ───
echo "[3/4] Checking CUDA extension..."
python -c "import diff_gaussian_rasterization_fastgs" 2>/dev/null && echo "  OK ✓" || {
    echo "  Not found. Installing..."
    pip install submodules/diff-gaussian-rasterization_fastgs/ 2>&1 | tail -3
}

# ─── Step 4: Build & run tasks ───
echo "[4/4] Launching ${N_GPUS}-GPU evaluation..."

# Build task list: "cfg|scene|suffix|workdir|iter|common|extra|render_mult|data_path"
TASKS=()
for sdef in "${SDEFS[@]}"; do
  IFS='|' read -r sc dp imgf sargs blm optm rdm <<< "$sdef"
  TASKS+=("baseline|${sc}||${BL_DIR}|30000|${BL_COMMON}|${imgf} ${sargs} --mult ${blm}|${rdm}|${dp}")
  TASKS+=("28k|${sc}|_28k|${FASTGS}|28000|${S28_COMMON}|${imgf} ${sargs} --mult ${optm}|${rdm}|${dp}")
  TASKS+=("16k|${sc}|_16k|${FASTGS}|16000|${F16_COMMON}|${imgf} ${sargs} --mult ${optm}|${rdm}|${dp}")
done
N_TASKS=${#TASKS[@]}

# Round-robin assignment
declare -a QS
for ((i=0; i<N_GPUS; i++)); do QS[$i]=""; done
for ((i=0; i<N_TASKS; i++)); do
    gi=$((i % N_GPUS))
    QS[$gi]="${QS[$gi]} $i"
done

echo "  ${N_TASKS} tasks on ${N_GPUS} GPUs"
for ((gi=0; gi<N_GPUS; gi++)); do
    gpu=${GPUS[$gi]}; info=""
    for idx in ${QS[$gi]}; do
        IFS='|' read -r c s _ <<< "${TASKS[$idx]}"; info="$info $c/$s"
    done
    echo "    GPU ${gpu}:${info}"
done
echo "  Started: $(date)"
echo ""

# ─── Run one task ───
run_one_task() {
    local GPU=$1 IDX=$2
    IFS='|' read -r cfg sc suf wdir iter common extra rdm dp <<< "${TASKS[$IDX]}"
    local OUTDIR="${OUTPUT_ROOT}/${sc}${suf}"
    local LOG="${FASTGS}/eval/logs/${cfg}_${sc}.log"

    if [ -f "${OUTDIR}/results.json" ]; then
        echo "  ⏭ [GPU ${GPU}] ${cfg}/${sc} (done)"; return 0
    fi
    echo "  ▶ [GPU ${GPU}] ${cfg}/${sc} (${iter} iters)..."

    ( cd "${wdir}" && CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID="${sc}${suf}" \
        python train.py -s "${dp}" ${extra} -m "${OUTDIR}" ${common} ) > "${LOG}" 2>&1
    [ $? -ne 0 ] && { echo "  ✗ [GPU ${GPU}] ${cfg}/${sc} TRAIN FAILED"; return 1; }

    ( cd "${wdir}" && CUDA_VISIBLE_DEVICES=${GPU} \
        python render.py -m "${OUTDIR}" --skip_train --iteration ${iter} --mult ${rdm} --quiet ) >> "${LOG}" 2>&1

    ( cd "${wdir}" && CUDA_VISIBLE_DEVICES=${GPU} \
        python metrics.py -m "${OUTDIR}" ) >> "${LOG}" 2>&1

    echo "  ✓ [GPU ${GPU}] ${cfg}/${sc} done"
}

# ─── GPU worker ───
gpu_worker() {
    local GPU=$1; shift
    for idx in "$@"; do run_one_task ${GPU} ${idx}; done
}

# ─── Launch ───
PIDS=()
for ((gi=0; gi<N_GPUS; gi++)); do
    gpu=${GPUS[$gi]}
    gpu_worker ${gpu} ${QS[$gi]} &
    PIDS+=($!)
done
for pid in "${PIDS[@]}"; do wait $pid; done

# ─── Generate results ───
echo ""
echo "============================================"
echo " All done: $(date)"
echo " Generating comparison table..."
echo "============================================"

python3 "${FASTGS}/eval/gen_table.py" --gpu-type "${GPU_TYPE}"

echo ""
echo "Results saved to: eval/comparison_results_${GPU_TYPE}.md"
