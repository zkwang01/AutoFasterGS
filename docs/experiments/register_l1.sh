#!/bin/bash
set -e
cd /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
OPS=docs/experiments/research_ops.py

# H-L1 CLI experiments
python $OPS create --name H-L1-02 --parent baseline --preset base --scenes "bicycle,bonsai,room" --module H --method cli \
  --override "--iterations 15000 --position_lr_max_steps 15000 --save_iterations 15000 --test_iterations 15000" \
  --desc "减少50%迭代(30K→15K)可获得~45%加速"

python $OPS create --name H-L1-03 --parent baseline --preset base --scenes "bicycle,bonsai,room" --module H --method cli \
  --override "--densification_interval 1000 --save_iterations 30000 --test_iterations 30000" \
  --desc "densification间隔从500增至1000"

python $OPS create --name H-L1-04 --parent baseline --preset base --scenes "bicycle,bonsai,room" --module H --method cli \
  --override "--sh_degree 2 --save_iterations 30000 --test_iterations 30000" \
  --desc "降低SH degree从3到2"

python $OPS create --name H-L1-05 --parent baseline --preset base --scenes "bicycle,bonsai,room" --module H --method cli \
  --override "--sh_degree 1 --save_iterations 30000 --test_iterations 30000" \
  --desc "SH degree从3降至1"

python $OPS create --name H-L1-06 --parent baseline --preset base --scenes "bicycle,bonsai,room" --module H --method cli \
  --override "--optimizer_type sparse_adam --save_iterations 30000 --test_iterations 30000" \
  --desc "sparse_adam仅对可见Gaussian更新参数"

python $OPS create --name H-L1-07 --parent baseline --preset base --scenes "bicycle,bonsai,room" --module H --method cli \
  --override "--position_lr_init 0.00032 --save_iterations 30000 --test_iterations 30000" \
  --desc "position初始LR提高2倍"

# M code_change experiments
python $OPS create --name M_num_cams4 --parent baseline --preset base --scenes "bicycle,bonsai,room" --module M --method code_change \
  --code-diff "docs/experiments/diffs/M_num_cams4.patch" \
  --desc "VCD/VCP sampling cameras从8降至4"

python $OPS create --name M_num_cams2 --parent baseline --preset base --scenes "bicycle,bonsai,room" --module M --method code_change \
  --code-diff "docs/experiments/diffs/M_num_cams2.patch" \
  --desc "VCD/VCP cameras从8降至2"

python $OPS create --name M_pruning07 --parent baseline --preset base --scenes "bicycle,bonsai,room" --module M --method code_change \
  --code-diff "docs/experiments/diffs/M_pruning07.patch" \
  --desc "final pruning threshold从0.9降至0.7"

python $OPS create --name M_optstep_2x --parent baseline --preset base --scenes "bicycle,bonsai,room" --module M --method code_change \
  --code-diff "docs/experiments/diffs/M_optstep_2x.patch" \
  --desc "optimizer step intervals加倍"

# R CLI experiments
python $OPS create --name R_mult04 --parent baseline --preset base --scenes "bicycle,bonsai,room" --module R --method cli \
  --override "--mult 0.4 --save_iterations 30000 --test_iterations 30000" \
  --desc "compact box multiplier从0.5/0.7降至0.4"

python $OPS create --name R_mult03 --parent baseline --preset base --scenes "bicycle,bonsai,room" --module R --method cli \
  --override "--mult 0.3 --save_iterations 30000 --test_iterations 30000" \
  --desc "mult降至0.3，更激进tile culling"

python $OPS create --name R_mult02 --parent baseline --preset base --scenes "bicycle,bonsai,room" --module R --method cli \
  --override "--mult 0.2 --save_iterations 30000 --test_iterations 30000" \
  --desc "极端mult=0.2，测试compact box multiplier下界"

python $OPS create --name R_randbg --parent baseline --preset base --scenes "bicycle,bonsai,room" --module R --method cli \
  --override "--random_background --save_iterations 30000 --test_iterations 30000" \
  --desc "random_background正则化，零速度成本"

echo "=== All experiments registered ==="
python $OPS status
