#!/bin/bash
cd /apdcephfs_cq10/share_1467498/home/zephyrkwang/code1/3drecon/FastGS
exec python docs/experiments/research_ops.py run_parallel --all-planned --gpus "0,1,2,3,4,5,6,7"
