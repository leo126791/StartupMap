#!/usr/bin/env bash
# 第二次上 AMD 用。每一步跑完會停下來，等看過結果再跑下一步。
#   bash night2.sh weak    # 把訓練的影響調弱再考，約 1.5 分鐘
#   bash night2.sh exam    # 考現在的模型（和沒訓練的），約 3 分鐘
#   bash night2.sh train   # 訓練新版，最多 15 分鐘
#   bash night2.sh again   # 重考新版
#   bash night2.sh serve   # 開模型 + 網站
#   SCALE=0.4 ADAPTER=v4 bash night2.sh serve   # 指定版本
# 同一個錯誤發生 2 次就會停，不會一直重試。
set -u; export TZ=Asia/Taipei   # 時間顯示台北
cd "$(dirname "$0")"; export PYTHONPATH="$HOME/startup_compass/libs" HF_HUB_OFFLINE=1 USE_HUB_KERNELS=NO
M="$HOME/startup_compass/models/Qwen3-8B"; OUT="$HOME/startup_compass/train/out"; mkdir -p results
try(){ for i in 1 2; do "$@" && return 0; echo "!! 第 $i 次失敗"; done; echo "!!! 同一個錯誤 2 次，停止。請關機。"; exit 1; }
ev(){ SCALE=$3 try python3 evaluate.py --exam "${EXAM:-exam4.json}" --model "$M" ${2:+--lora "$2"} --name "$4" --out "results/$1.json"; }
echo "=== $(TZ=Asia/Taipei date +%H:%M:%S) 開始 ${1:-}"
case "${1:-}" in
  exam)  ev e4_v2 "$OUT/lora_v2" 0.7 "現在版 v2×0.7"; ev e4_base "" 1 "沒訓練過" ;;
  train) export INIT="$OUT/lora_v2" VAL=val_v3.jsonl
         try python3 train.py --model "$M" --data train_v4.jsonl --epochs 2 --lr 5e-5 --max_minutes 15 --out "$OUT/lora_v4" ;;
  weak)  ev e4_v2w "$OUT/lora_v2" 0.4 "現在版調弱 v2×0.4" ;;
  again) ev e4_v4 "$OUT/lora_v4" 0.7 "新版 v4×0.7"; ev e4_v4w "$OUT/lora_v4" 0.4 "新版調弱 v4×0.4" ;;
  serve) # 只關自己上次開的程式，不碰別人的
         for p in model site; do [ -f $p.pid ] && kill "$(cat $p.pid)" 2>/dev/null; rm -f $p.pid; done; sleep 2
         for port in 8000 8001; do (exec 3<>/dev/tcp/127.0.0.1/$port) 2>/dev/null && { echo "!!! port $port 已有別的程式在用，停止，不去關它"; exit 1; }; done
         SCALE=${SCALE:-0.7} nohup python3 serve.py --model "$M" --lora "$OUT/lora_${ADAPTER:-v4}" > serve.log 2>&1 & echo $! > model.pid
         cd ../.. && { [ -d .site_libs/openpyxl ] || python3 -m pip install -q --target .site_libs -r requirements.txt; } || exit 1
         PYTHONPATH="$PWD/.site_libs" LLM_PROVIDER=aup_tuned KB_AUTO_UPDATE=0 nohup python3 -m uvicorn main:app --host 127.0.0.1 --port 8000 > site.log 2>&1 & echo $! > aup_deploy/training/site.pid
         cd - >/dev/null
         UP=; for i in $(seq 60); do sleep 3; curl -sf localhost:8001/v1/models >/dev/null && curl -sf -o /dev/null localhost:8000/ && { UP=1; break; }; done; [ "$UP" ] || { echo "!!! 沒開起來，看 serve.log 和 site.log"; exit 1; }
         curl -s localhost:8001/v1/models; curl -s -o /dev/null -w ' 網站狀態 %{http_code}\n' localhost:8000/ ;;
  *) echo "用法：weak / exam / train / again / serve"; exit 2 ;;
esac
echo "=== $(TZ=Asia/Taipei date +%H:%M:%S) 完成 $1"
