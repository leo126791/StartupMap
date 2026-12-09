"""LoRA 微調。用法：python train.py --model models/Qwen3-8B --out out/lora [--limit 10]"""
import argparse, json, math, os, random, time
import torch
from peft import LoraConfig, PeftModel, get_peft_model
from model_io import load, prompt_text

p = argparse.ArgumentParser()
p.add_argument("--model", required=True); p.add_argument("--out", required=True)
p.add_argument("--data", default="train.jsonl"); p.add_argument("--epochs", type=int, default=3); p.add_argument("--limit", type=int, default=0)
p.add_argument("--bs", type=int, default=2); p.add_argument("--accum", type=int, default=4)
p.add_argument("--lr", type=float, default=1e-4); p.add_argument("--max_minutes", type=float, default=50)
a = p.parse_args()
random.seed(7); torch.manual_seed(7)
here = os.path.dirname(os.path.abspath(__file__))
read = lambda n: [json.loads(x) for x in open(os.path.join(here, n), encoding="utf-8")]
tok, model = load(a.model)
model.config.use_cache = False
INIT = os.environ.get("INIT")   # 從之前訓練好的接著學
model = PeftModel.from_pretrained(model, INIT, is_trainable=True) if INIT else get_peft_model(model, LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
model.enable_input_require_grads()
model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
for q in model.parameters():      # LoRA 用高精度比較穩
    if q.requires_grad: q.data = q.data.float()
model.print_trainable_parameters()

def enc(r):
    pre = tok(prompt_text(tok, r["messages"][:2]), add_special_tokens=False)["input_ids"]
    ans = tok(r["messages"][2]["content"] + "<|im_end|>\n", add_special_tokens=False)["input_ids"]
    return pre + ans, [-100] * len(pre) + ans      # 只學「回答」那一段

def batch(rows):
    n = max(len(x) for x, _ in rows)
    ids = torch.tensor([x + [tok.pad_token_id] * (n - len(x)) for x, _ in rows])
    lab = torch.tensor([y + [-100] * (n - len(y)) for _, y in rows])
    att = torch.tensor([[1] * len(x) + [0] * (n - len(x)) for x, _ in rows])
    return dict(input_ids=ids.cuda(), labels=lab.cuda(), attention_mask=att.cuda())

train, val = [enc(r) for r in read(a.data)], [enc(r) for r in read("val.jsonl")]
if a.limit: train, val = train[:a.limit], val[:4]
params = [q for q in model.parameters() if q.requires_grad]
opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.01)
total = a.epochs * math.ceil(len(train) / a.bs / a.accum)
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / 8) * max(0.05, 0.5 * (1 + math.cos(math.pi * min(1, s / total)))))

@torch.no_grad()
def evaluate():
    model.eval(); t = 0.0
    for i in range(0, len(val), 2):
        with torch.autocast("cuda", dtype=torch.bfloat16): t += model(**batch(val[i:i+2])).loss.item()
    model.train(); return t / math.ceil(len(val) / 2)

log = {"start_val": evaluate(), "steps": [], "epochs": []}
print("訓練前 val loss", round(log["start_val"], 4), "總步數", total, flush=True)
t0, step, best = time.time(), 0, 9e9
for ep in range(a.epochs):
    random.shuffle(train); run = 0.0; k = 0
    bs = [train[i:i+a.bs] for i in range(0, len(train), a.bs)]
    for j, b in enumerate(bs):
        with torch.autocast("cuda", dtype=torch.bfloat16): loss = model(**batch(b)).loss
        if not torch.isfinite(loss): raise SystemExit("loss 壞掉了（NaN），停止")
        (loss / a.accum).backward(); run += loss.item(); k += 1
        if (j + 1) % a.accum == 0 or j + 1 == len(bs):
            torch.nn.utils.clip_grad_norm_(params, 1.0); opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
            step += 1; mins = (time.time() - t0) / 60
            log["steps"].append([step, round(run / k, 4)])
            if step % 5 == 0 or a.limit:
                print(f"ep{ep+1} step {step}/{total} loss {run/k:.4f} {mins:.1f} 分 VRAM {torch.cuda.max_memory_allocated()/2**30:.1f}GB", flush=True)
            run, k = 0.0, 0
            if mins > a.max_minutes: break
    v = evaluate(); log["epochs"].append(v); print(f"第 {ep+1} 輪結束 val loss {v:.4f}", flush=True)
    if v < best: best = v; model.save_pretrained(a.out)
    if (time.time() - t0) / 60 > a.max_minutes: print("到時間上限，提早結束"); break
log.update(minutes=(time.time() - t0) / 60, gpu=torch.cuda.get_device_name(0), n_train=len(train),
           vram_gb=torch.cuda.max_memory_allocated() / 2**30, torch=torch.__version__)
os.makedirs(a.out, exist_ok=True)
json.dump(log, open(os.path.join(a.out, "train_log.json"), "w"), ensure_ascii=False, indent=1)
print("訓練完成", round(log["minutes"], 1), "分，最佳 val loss", round(best, 4))
