#!/bin/bash
#SBATCH --partition=small
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --time=00:10:00
#SBATCH --mem=2G
set -eu
cd "$SLURM_SUBMIT_DIR"
srun python3 tool.py study --threads 1 2 4 8
