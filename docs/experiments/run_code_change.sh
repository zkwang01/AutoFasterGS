#!/bin/bash
cd ./FastGS
exec python docs/experiments/research_ops.py run_parallel --names "M_num_cams4,M_num_cams2,M_pruning07,M_optstep_2x" --gpus "0,1,2,3,4,5,6,7"
