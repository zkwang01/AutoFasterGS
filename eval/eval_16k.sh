#!/bin/bash
# FastGS 16K Flash 版本评测 (C1-16K, SparseGaussianAdam)
# 代码已应用 patch: num_cams=4 + progressive resolution v2
# 用法: GPU=0 bash eval/eval_16k.sh
#   或: GPU=2 bash eval/eval_16k.sh  (指定其他GPU)

GPU=${GPU:-0}
DATA="/apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data"
SUFFIX="_16k"
ITER=16000

# 16K 共用参数 (SparseAdam + 更激进的致密化补偿)
COMMON="--eval --densification_interval 200 --optimizer_type sparse_adam --iterations ${ITER} --position_lr_max_steps ${ITER} --mult 0.45 --lambda_dssim 0.35 --densify_until_iter 10000 --grad_thresh 0.0001 --test_iterations ${ITER} --save_iterations ${ITER}"

echo "========== FastGS 16K Flash (GPU ${GPU}) =========="
echo "开始时间: $(date)"

# ===== MipNeRF360 =====
echo "[mip360] Training..."
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=bicycle${SUFFIX}   python train.py -s ${DATA}/bicycle -i images ${COMMON} --grad_abs_thresh 0.0012
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=garden${SUFFIX}    python train.py -s ${DATA}/garden -i images ${COMMON} --highfeature_lr 0.02 --loss_thresh 0.06 --grad_abs_thresh 0.0008
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=stump${SUFFIX}     python train.py -s ${DATA}/stump -i images ${COMMON} --dense 0.004 --grad_abs_thresh 0.0015
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=room${SUFFIX}      python train.py -s ${DATA}/room -i images ${COMMON} --highfeature_lr 0.02 --grad_abs_thresh 0.0008
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=counter${SUFFIX}   python train.py -s ${DATA}/counter -i images ${COMMON} --highfeature_lr 0.02 --grad_abs_thresh 0.0008
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=kitchen${SUFFIX}   python train.py -s ${DATA}/kitchen -i images ${COMMON} --highfeature_lr 0.02 --grad_abs_thresh 0.0006
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=bonsai${SUFFIX}    python train.py -s ${DATA}/bonsai -i images ${COMMON} --highfeature_lr 0.02 --grad_abs_thresh 0.0006

# ===== Tanks & Temples =====
echo "[tandt] Training..."
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=truck${SUFFIX}     python train.py -s ${DATA}/tandt/truck ${COMMON} --highfeature_lr 0.04 --grad_abs_thresh 0.0009 --mult 0.7
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=train${SUFFIX}     python train.py -s ${DATA}/tandt/train ${COMMON} --highfeature_lr 0.042 --grad_abs_thresh 0.0015 --dense 0.01 --mult 0.7

# ===== Deep Blending =====
echo "[db] Training..."
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=playroom${SUFFIX}  python train.py -s ${DATA}/db/playroom ${COMMON} --highfeature_lr 0.0015 --dense 0.003 --mult 0.7
CUDA_VISIBLE_DEVICES=${GPU} OAR_JOB_ID=drjohnson${SUFFIX} python train.py -s ${DATA}/db/drjohnson ${COMMON} --highfeature_lr 0.0025 --grad_abs_thresh 0.0012 --dense 0.013 --mult 0.7

# ===== Render =====
echo "Rendering..."
for scene in bicycle garden stump room counter kitchen bonsai; do
    CUDA_VISIBLE_DEVICES=${GPU} python render.py -m output/${scene}${SUFFIX} --skip_train --iteration ${ITER}
done
for scene in truck train playroom drjohnson; do
    CUDA_VISIBLE_DEVICES=${GPU} python render.py -m output/${scene}${SUFFIX} --skip_train --iteration ${ITER} --mult 0.7
done

# ===== Metrics =====
echo "Computing metrics..."
for scene in bicycle garden stump room counter kitchen bonsai truck train playroom drjohnson; do
    CUDA_VISIBLE_DEVICES=${GPU} python metrics.py -m output/${scene}${SUFFIX}
done

echo "========== 16K Flash 评测完成 =========="
echo "结束时间: $(date)"
