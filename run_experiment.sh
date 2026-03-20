#!/bin/bash
# Usage: run_experiment.sh <exp_name> <scene> <gpu_id> [extra_args...]
# Example: run_experiment.sh P1-500K-28K bicycle 0 --gs_budget 500000

set -e
EXP_NAME=$1
SCENE=$2
GPU_ID=$3
shift 3
EXTRA_ARGS="$@"

DATA_ROOT="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data"
FASTGS="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS"
OUTPUT_DIR="${FASTGS}/output/${EXP_NAME}_${SCENE}"

# Scene-specific parameters
case $SCENE in
    bicycle)
        SCENE_ARGS="--grad_abs_thresh 0.0012"
        RENDER_ARGS=""
        ;;
    bonsai)
        SCENE_ARGS="--highfeature_lr 0.02 --grad_abs_thresh 0.0006"
        RENDER_ARGS=""
        ;;
    room)
        SCENE_ARGS="--highfeature_lr 0.02 --grad_abs_thresh 0.0004"
        RENDER_ARGS="--mult 0.7"
        ;;
esac

echo "=== Running experiment: ${EXP_NAME} on ${SCENE} (GPU ${GPU_ID}) ==="
echo "Extra args: ${EXTRA_ARGS}"
echo "Output: ${OUTPUT_DIR}"

cd $FASTGS

# Train
CUDA_VISIBLE_DEVICES=$GPU_ID OAR_JOB_ID="${EXP_NAME}_${SCENE}" python train.py \
    -s ${DATA_ROOT}/${SCENE} -i images --eval \
    --optimizer_type default \
    ${SCENE_ARGS} \
    ${EXTRA_ARGS} \
    --test_iterations ${EXTRA_ARGS##*--iterations } 2>&1 | tail -5

# Get the test_iterations from the extra args (find --iterations value)
ITERS=$(echo "$EXTRA_ARGS" | grep -oP '(?<=--iterations )\d+' || echo "30000")

# Render
CUDA_VISIBLE_DEVICES=$GPU_ID python render.py -m ${OUTPUT_DIR} --skip_train ${RENDER_ARGS} 2>&1 | tail -3

# Metrics
CUDA_VISIBLE_DEVICES=$GPU_ID python metrics.py -m ${OUTPUT_DIR} 2>&1

echo "=== Experiment ${EXP_NAME}_${SCENE} completed ==="
