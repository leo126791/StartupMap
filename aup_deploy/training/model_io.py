"""載入模型、把對話變成模型看得懂的格式"""
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

def load(path):
    tok = AutoTokenizer.from_pretrained(path)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(path, dtype=torch.bfloat16, attn_implementation="sdpa")
    with torch.no_grad():          # 先整份搬進記憶體，否則從網路硬碟搬到顯卡會慢十幾倍
        for q in model.parameters(): q.data = q.data.clone()
    return tok, model.to("cuda")

def prompt_text(tok, msgs):
    # Qwen3 關掉「先想再答」，Qwen2.5 沒這個選項也不影響
    return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
