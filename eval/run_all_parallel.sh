#!/bin/bash
# run_all_parallel.sh — 全量评测 baseline(原始代码) + 28k/16k(优化代码)
#
# baseline: /tmp/fastgs_baseline (git worktree @ 3acb4c4, 原始 FastGS)
# 28k/16k: 当前代码 (num_cams=4 + progressive resolution + SparseAdam)
# seed=42, cudnn.deterministic=True (已 patch 到两份代码的 general_utils.py)
#
# 严格保证每 GPU 同一时刻仅 1 个任务。
# 用法:
#   bash eval/run_all_parallel.sh                # 默认 8 GPU
#   bash eval/run_all_parallel.sh 0 1 2 3        # 指定 4 GPU

set -euo pipefail
FASTGS="$(cd "$(dirname "$0")/.." && pwd)"

GPUS=("${@:-0 1 2 3 4 5 6 7}")
if [ $# -eq 0 ]; then GPUS=(0 1 2 3 4 5 6 7); fi
N_GPUS=${#GPUS[@]}

DATA="${DATA:-/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data}"
BL_DIR="/tmp/fastgs_baseline"
OUTPUT_ROOT="${FASTGS}/output"

mkdir -p eval/logs

# ─── Config common args ───
BL_COMMON="--eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000"
S28_COMMON="--eval --densification_interval 500 --optimizer_type default --iterations 28000 --position_lr_max_steps 28000 --lambda_dssim 0.25 --test_iterations 28000 --save_iterations 28000"
F16_COMMON="--eval --densification_interval 200 --optimizer_type sparse_adam --iterations 16000 --position_lr_max_steps 16000 --lambda_dssim 0.35 --densify_until_iter 10000 --grad_thresh 0.0001 --test_iterations 16000 --save_iterations 16000"

# ─── Scene definitions ───
# scene|data_path|img_flag|scene_args|bl_mult|opt_mult|render_mult
SDEFS=(
  "bicycle|${DATA}/bicycle|-i images|--grad_abs_thresh 0.0012|0.5|0.45|0.5"
  "garden|${DATA}/garden|-i images|--highfeature_lr 0.02 --loss_thresh 0.06 --grad_abs_thresh 0.0008|0.5|0.45|0.5"
  "stump|${DATA}/stump|-i images|--dense 0.004 --grad_abs_thresh 0.0015|0.5|0.45|0.5"
  "room|${DATA}/room|-i images|--highfeature_lr 0.02 --grad_abs_thresh 0.0008|0.5|0.45|0.5"
  "counter|${DATA}/counter|-i images|--highfeature_lr 0.02 --grad_abs_thresh 0.0008|0.5|0.45|0.5"
  "kitchen|${DATA}/kitchen|-i images|--highfeature_lr 0.02 --grad_abs_thresh 0.0006|0.5|0.45|0.5"
  "bonsai|${DATA}/bonsai|-i images|--highfeature_lr 0.02 --grad_abs_thresh 0.0006|0.5|0.45|0.5"
  "truck|${DATA}/tandt/truck||--highfeature_lr 0.04 --grad_abs_thresh 0.0009|0.7|0.7|0.7"
  "train|${DATA}/tandt/train||--highfeature_lr 0.042 --grad_abs_thresh 0.0015 --dense 0.01|0.7|0.7|0.7"
  "playroom|${DATA}/db/playroom||--highfeature_lr 0.0015 --dense 0.003|0.7|0.7|0.7"
  "drjohnson|${DATA}/db/drjohnson||--highfeature_lr 0.0025 --grad_abs_thresh 0.0012 --dense 0.013|0.7|0.7|0.7"
)

# ─── Build task list ───
# "cfg|scene|suffix|workdir|iter|common|extra|render_mult"
TASKS=()
for sdef in "${SDEFS[@]}"; do
  IFS='|' read -r sc dp imgf sargs blm optm rdm <<< "$sdef"
  # Baseline: original code, original mult, no --mult override (code has defaults)
  TASKS+=("baseline|${sc}||${BL_DIR}|30000|${BL_COMMON}|${imgf} ${sargs} --mult ${blm}|${rdm}|${dp}")
  # 28K: optimized code
  TASKS+=("28k|${sc}|_28k|${FASTGS}|28000|${S28_COMMON}|${imgf} ${sargs} --mult ${optm}|${rdm}|${dp}")
  # 16K: optimized code + sparse_adam
  TASKS+=("16k|${sc}|_16k|${FASTGS}|16000|${F16_COMMON}|${imgf} ${sargs} --mult ${optm}|${rdm}|${dp}")
done

N_TASKS=${#TASKS[@]}

echo "============================================"
echo " FastGS Full Evaluation (seed=42)"
echo " ${N_TASKS} tasks on ${N_GPUS} GPUs"
echo " Baseline: original code @ ${BL_DIR}"
echo " 28K/16K:  optimized code @ ${FASTGS}"
echo " Started: $(date)"
echo "============================================"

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

    # Train: cd to workdir so relative imports work
    (
        cd "${wdir}"
        CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID="${sc}${suf}" \
            python train.py -s "${dp}" ${extra} -m "${OUTDIR}" ${common}
    ) > "${LOG}" 2>&1

    if [ $? -ne 0 ]; then
        echo "  ✗ [GPU ${GPU}] ${cfg}/${sc} TRAIN FAILED"; return 1
    fi

    # Render
    (
        cd "${wdir}"
        CUDA_VISIBLE_DEVICES=${GPU} python render.py -m "${OUTDIR}" \
            --skip_train --iteration ${iter} --mult ${rdm} --quiet
    ) >> "${LOG}" 2>&1

    # Metrics
    (
        cd "${wdir}"
        CUDA_VISIBLE_DEVICES=${GPU} python metrics.py -m "${OUTDIR}"
    ) >> "${LOG}" 2>&1

    echo "  ✓ [GPU ${GPU}] ${cfg}/${sc} done"
}

# ─── Assign tasks round-robin ───
declare -a QS
for ((i=0; i<N_GPUS; i++)); do QS[$i]=""; done
for ((i=0; i<N_TASKS; i++)); do
    gi=$((i % N_GPUS))
    QS[$gi]="${QS[$gi]} $i"
done

for ((gi=0; gi<N_GPUS; gi++)); do
    gpu=${GPUS[$gi]}; info=""
    for idx in ${QS[$gi]}; do
        IFS='|' read -r c s _ <<< "${TASKS[$idx]}"; info="$info $c/$s"
    done
    echo "  GPU ${gpu}:${info}"
done
echo ""

# ─── GPU worker ───
gpu_worker() {
    local GPU=$1; shift
    for idx in "$@"; do
        run_one_task ${GPU} ${idx}
    done
}

# ─── Launch ───
PIDS=()
for ((gi=0; gi<N_GPUS; gi++)); do
    gpu=${GPUS[$gi]}
    gpu_worker ${gpu} ${QS[$gi]} &
    PIDS+=($!)
done

for pid in "${PIDS[@]}"; do wait $pid; done

echo ""
echo "============================================"
echo " All done: $(date)"
echo " Generating comparison table..."
echo "============================================"

python3 "${FASTGS}/eval/collect_results.py"

echo ""
echo "Restarting GPU placeholder..."
nohup python /tmp/gpu_placeholder.py > /tmp/gpu_placeholder.log 2>&1 &
echo "Placeholder PID: $!"
