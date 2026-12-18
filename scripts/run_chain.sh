#!/bin/bash
# The sequential experiments (swat_gym.experiments.chain): steps 0-4, then the ES policies.
#
#   perl -e 'use POSIX; setsid(); exec @ARGV' -- bash scripts/run_chain.sh   # detached
#   SMOKE=1 bash scripts/run_chain.sh                                          # tiny budgets
#   STEPS=fixed bash scripts/run_chain.sh                                      # no policies
#
# Log: runs/ltm_chain.log (ends "=== exit <code>"). Finished stages are reused on a rerun.
cd "$(dirname "$0")/.."
mkdir -p runs
{
  echo "=== start $(date)"
  code=0
  for steps in fixed ${STEPS:-es}; do
    [ "$steps" = fixed ] && [ "$done_fixed" = 1 ] && continue
    nice -n 10 caffeinate -i uv run python -m swat_gym.experiments.chain --steps "$steps" 2>&1
    code=$?; done_fixed=1
    [ $code = 0 ] || break
  done
  echo "=== exit $code $(date)"
} > runs/ltm_chain.log
