cd "$(dirname "$0")"; export PYTHONPATH="$HOME/startup_compass/libs" HF_HUB_OFFLINE=1 USE_HUB_KERNELS=NO
M="$HOME/startup_compass/models/Qwen3-8B"
python3 evaluate.py --exam exam2.json --model "$M" --lora out/lora --name "Qwen3 8B 訓練後" --out results/after2.json
python3 evaluate.py --exam exam2.json --model "$M" --name "Qwen3 8B 訓練前" --out results/before2.json
python3 evaluate.py --exam exam2.json --model Qwen/Qwen2.5-7B-Instruct --name "Qwen2.5 7B" --out results/qwen252.json
echo ALLDONE2
