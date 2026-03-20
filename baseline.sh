# big

CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bicycle_big python train.py -s /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/bicycle -i images --eval --densification_interval 100  --optimizer_type default --test_iterations 30000  --grad_abs_thresh 0.0008
CUDA_VISIBLE_DEVICES=0 python render.py -m output/bicycle_big --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bicycle_big

CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bonsai_big python train.py -s /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/bonsai -i images --eval --densification_interval 100  --optimizer_type default --test_iterations 30000  --highfeature_lr 0.02 --grad_abs_thresh 0.0002
CUDA_VISIBLE_DEVICES=0 python render.py -m output/bonsai_big --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bonsai_big

CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=room_big python train.py -s /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/room -i images --eval --densification_interval 100  --optimizer_type default --test_iterations 30000 --highfeature_lr 0.02 --grad_abs_thresh 0.0004 
CUDA_VISIBLE_DEVICES=0 python render.py -m output/room_big --skip_train --mult 0.7
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/room_big

# base

CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bicycle python train.py -s /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/bicycle -i images --eval --densification_interval 500  --optimizer_type default --test_iterations 30000  --grad_abs_thresh 0.0012
CUDA_VISIBLE_DEVICES=0 python render.py -m output/bicycle --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bicycle

CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=bonsai python train.py -s /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/bonsai -i images --eval --densification_interval 500  --optimizer_type default --test_iterations 30000  --highfeature_lr 0.02 --grad_abs_thresh 0.0006
CUDA_VISIBLE_DEVICES=0 python render.py -m output/bonsai --skip_train
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/bonsai

CUDA_VISIBLE_DEVICES=0 OAR_JOB_ID=room python train.py -s /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/auto-research/data/room -i images --eval --densification_interval 500  --optimizer_type default --test_iterations 30000 --highfeature_lr 0.02 --grad_abs_thresh 0.0004 
CUDA_VISIBLE_DEVICES=0 python render.py -m output/room --skip_train --mult 0.7
CUDA_VISIBLE_DEVICES=0 python metrics.py -m output/room
