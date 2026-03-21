#!/bin/bash
# FastGS Baseline (30K) 评测
# 用法: GPU=0 bash eval/baseline.sh
#   或: GPU=2 bash eval/baseline.sh

GPU=${GPU:-0}
DATA="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data"

echo "========== FastGS Baseline 30K (GPU ${GPU}) =========="
echo "开始时间: $(date)"

# ===== MipNeRF360 =====
echo "[mip360] Training..."
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=bicycle   python train.py -s ${DATA}/bicycle -i images --eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000 --grad_abs_thresh 0.0012
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=garden    python train.py -s ${DATA}/garden -i images --eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000 --highfeature_lr 0.02 --loss_thresh 0.06 --grad_abs_thresh 0.0008
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=stump     python train.py -s ${DATA}/stump -i images --eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000 --dense 0.004 --grad_abs_thresh 0.0015
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=room      python train.py -s ${DATA}/room -i images --eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000 --highfeature_lr 0.02 --grad_abs_thresh 0.0008
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=counter    python train.py -s ${DATA}/counter -i images --eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000 --highfeature_lr 0.02 --grad_abs_thresh 0.0008
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=kitchen    python train.py -s ${DATA}/kitchen -i images --eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000 --highfeature_lr 0.02 --grad_abs_thresh 0.0006
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=bonsai     python train.py -s ${DATA}/bonsai -i images --eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000 --highfeature_lr 0.02 --grad_abs_thresh 0.0006

# ===== Tanks & Temples =====
echo "[tandt] Training..."
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=truck      python train.py -s ${DATA}/tandt/truck --eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000 --highfeature_lr 0.04 --grad_abs_thresh 0.0009 --mult 0.7
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=train      python train.py -s ${DATA}/tandt/train --eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000 --highfeature_lr 0.042 --grad_abs_thresh 0.0015 --dense 0.01 --mult 0.7

# ===== Deep Blending =====
echo "[db] Training..."
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=playroom   python train.py -s ${DATA}/db/playroom --eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000 --highfeature_lr 0.0015 --dense 0.003 --mult 0.7
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=drjohnson  python train.py -s ${DATA}/db/drjohnson --eval --densification_interval 500 --optimizer_type default --test_iterations 30000 --save_iterations 30000 --highfeature_lr 0.0025 --grad_abs_thresh 0.0012 --dense 0.013 --mult 0.7

# ===== Render =====
echo "Rendering..."
for scene in bicycle garden stump room counter kitchen bonsai; do
    CUDA_VISIBLE_DEVICES=${GPU} python render.py -m output/${scene} --skip_train
done
for scene in truck train playroom drjohnson; do
    CUDA_VISIBLE_DEVICES=${GPU} python render.py -m output/${scene} --skip_train --mult 0.7
done

# ===== Metrics =====
echo "Computing metrics..."
for scene in bicycle garden stump room counter kitchen bonsai truck train playroom drjohnson; do
    CUDA_VISIBLE_DEVICES=${GPU} python metrics.py -m output/${scene}
done

echo "========== Baseline 评测完成 =========="
echo "结束时间: $(date)"
