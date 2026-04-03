#!/bin/bash
cd ./FastGS
exec python docs/experiments/research_ops.py run_parallel --all-planned --gpus "0,1,2,3,4,5,6,7"
