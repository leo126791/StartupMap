cd "$(dirname "$0")"; export PYTHONPATH="$HOME/startup_compass/libs" HF_HUB_OFFLINE=1 USE_HUB_KERNELS=NO
M="$HOME/startup_compass/models/Qwen3-8B"
export INIT="$PWD/out/lora"
for i in 1 2; do python3 train.py --model "$M" --data train_v2.jsonl --epochs 2 --lr 5e-5 --out out/lora_v2 && break; done
tar czf out/lora_v2.tgz out/lora_v2
ev(){ python3 evaluate.py --exam "$1" --model "$2" ${3:+--lora $3} --name "$4" --out "results/$5.json"; }
ev exam3.json "$M" out/lora_v2 "訓練後 v2" v2_3
ev exam3.json "$M" "" "訓練前" before3
ev exam3.json "$M" out/lora "訓練後 v1" after3
ev exam.json "$M" out/lora_v2 "訓練後 v2" v2_1
ev exam2.json "$M" out/lora_v2 "訓練後 v2" v2_2
ev exam3.json Qwen/Qwen2.5-7B-Instruct "" "Qwen2.5 7B" qwen253
echo ALLDONE3
