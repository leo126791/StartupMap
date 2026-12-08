#!/usr/bin/env bash
# =====================================================================
# AMD AUP Learning Cloud (VSCode Server GPU) 一鍵啟動腳本
# 適用硬體：
#   - AMD Radeon AI Pro R9700 (RDNA 4.0 gfx1201, 32GB GDDR6)
#   - AMD Radeon 8060S Strix Halo (RDNA 3.5 gfx1151, 64GB LPDDR5X)
# =====================================================================
set -e

echo "=== [1/4] 檢查 AMD ROCm GPU 狀態 ==="
if command -v rocm-smi &> /dev/null; then
    rocm-smi
else
    echo "提示：未偵測到 rocm-smi 指令，將繼續檢查本地模型服務"
fi

echo "=== [2/4] 安裝 Python 輕量依賴套件 ==="
pip install -q -r requirements.txt

echo "=== [3/4] 檢查並啟動 Ollama ROCm 本地開源大模型 (qwen2.5:7b) ==="
if ! command -v ollama &> /dev/null; then
    echo "正在安裝 Ollama (支援 AMD ROCm Linux)..."
    curl -fsSL https://ollama.com/install.sh | sh
fi

# 背景啟動 Ollama Server
if ! pgrep -x "ollama" > /dev/null; then
    nohup ollama serve > /tmp/ollama_aup.log 2>&1 &
    sleep 4
fi

MODEL_NAME="${AUP_OLLAMA_MODEL:-qwen2.5:7b}"
echo "正在載入繁體中文與工具呼叫模型：$MODEL_NAME ..."
ollama pull "$MODEL_NAME"

# 自動切換 .env 為 AMD AUP 本地 GPU 模式
cat > .env <<EOF
LLM_PROVIDER=aup_ollama
GEMINI_API_KEY=${GEMINI_API_KEY:-}
GEMINI_MODEL=gemini-2.5-flash
AUP_OLLAMA_BASE_URL=http://localhost:11434/v1
AUP_OLLAMA_MODEL=${MODEL_NAME}
AUP_VLLM_BASE_URL=http://localhost:8001/v1
AUP_VLLM_MODEL=Qwen/Qwen2.5-7B-Instruct
PORT=8000
EOF

echo "=== [4/4] 啟動 1+5 Multi-Agent FastAPI 伺服器 (Port 8000) ==="
echo "提示：在 VSCode Server GPU 中，點選彈出的『Open in Browser (Port 8000)』即可開啟完整儀表板！"
echo "若需讓外部組員的前端網頁跨網連線，可另開終端機執行：npx cloudflared tunnel --url http://localhost:8000"
python3 main.py
