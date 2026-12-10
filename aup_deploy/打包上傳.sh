#!/usr/bin/env bash
# 打包要上傳到 AMD 的檔案（不含 .env、金鑰、使用者資料、虛擬環境）
cd "$(dirname "$0")/.." && OUT="${1:-/tmp/compass.tgz}"
COPYFILE_DISABLE=1 tar czf "$OUT" --exclude='__pycache__' --exclude='.DS_Store' --exclude='.env' --exclude='data/runtime_state.json' --exclude='data/kb_state.json' --exclude='data/kb_history' --exclude='aup_deploy/training/results' --exclude='training/train.jsonl' --exclude='training/train_v2.jsonl' --exclude='training/val.jsonl' --exclude='training/train_v3.jsonl' --exclude='training/exam.json' --exclude='training/exam2.json' --exclude='training/exam3.json' \
  agent_service web_app main.py data requirements.txt aup_deploy
ls -lh "$OUT"; tar tzf "$OUT" | grep -E '\.env|runtime_state|kb_state|\.git/' && echo "!!! 混進不該上傳的檔案" || echo "檢查通過"
