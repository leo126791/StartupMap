#!/usr/bin/env bash
# 一次跑完：訓練前考試 → 訓練 → 訓練後考試 → 對照組。斷線也會繼續跑。
cd "$(dirname "$0")"; export PYTHONPATH="$HOME/startup_compass/libs" HF_HUB_OFFLINE=1
M="$HOME/startup_compass/models/Qwen3-8B"; mkdir -p results out
say(){ echo "=== $(date +%H:%M:%S) $*"; }
say "1 訓練前考試"; [ -s results/before.json ] || python3 evaluate.py --model "$M" --name "Qwen3 8B 訓練前" --out results/before.json
say "2 訓練"; [ -s out/lora/train_log.json ] || python3 train.py --model "$M" --out out/lora || exit 1
tar czf out/lora.tgz out/lora
say "3 訓練後考試"; python3 evaluate.py --model "$M" --lora out/lora --name "Qwen3 8B 訓練後" --out results/after.json
say "4 對照組"; python3 evaluate.py --model Qwen/Qwen2.5-7B-Instruct --name "Qwen2.5 7B 原本設定" --out results/qwen25.json
say "全部完成"
