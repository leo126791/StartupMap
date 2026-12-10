"""LoRA 微調。用法：python train.py --model models/Qwen3-8B --out out/lora [--limit 10]"""
import argparse, hashlib, json, math, os, random, shutil, sys, time
import torch
from peft import LoraConfig, PeftModel, get_peft_model
from model_io import load, prompt_text

p = argparse.ArgumentParser()
p.add_argument("--model", required=True); p.add_argument("--out", required=True)
p.add_argument("--data", default="train.jsonl"); p.add_argument("--epochs", type=int, default=3); p.add_argument("--limit", type=int, default=0)
p.add_argument("--bs", type=int, default=2); p.add_argument("--accum", type=int, default=4)
p.add_argument("--lr", type=float, default=1e-4); p.add_argument("--max_minutes", type=float, default=50)
a = p.parse_args()
# 接著練：每 10 步存檔到 PART；當機重跑時從存檔繼續，並跳過當機的那一題
PART = a.out.rstrip("/") + "_part"; NOW = PART + ".now"
KEY = hashlib.md5("|".join([open(os.path.join(os.path.dirname(os.path.abspath(__file__)), a.data), encoding="utf-8").read(), str((a.epochs, a.bs, a.accum, a.lr, a.limit))]).encode()).hexdigest()
def load_part():
    try:
        st = torch.load(os.path.join(PART, "state.pt"), weights_only=False)
        return st if st["key"] == KEY else None
    except FileNotFoundError: return None
random.seed(7); torch.manual_seed(7)
here = os.path.dirname(os.path.abspath(__file__))
read = lambda n: [json.loads(x) for x in open(os.path.join(here, n), encoding="utf-8")]
tok, model = load(a.model)
model.config.use_cache = False
ST = load_part()
INIT = PART if ST else os.environ.get("INIT")   # 從之前訓練好的接著學；有存檔就從存檔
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

train, val = [enc(r) for r in read(a.data)], [enc(r) for r in read(os.environ.get("VAL", "val.jsonl"))]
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

if ST:
    opt.load_state_dict(ST["opt"]); sched.load_state_dict(ST["sched"])
    log, step, best, done, ep0, j0, skip = ST["log"], ST["step"], ST["best"], ST["done"], ST["ep"], ST["j"], set(map(tuple, ST["skip"]))
else:
    log, step, best, done, ep0, j0, skip = {"start_val": evaluate(), "steps": [], "epochs": []}, 0, 9e9, 0.0, 0, 0, set()
try:      # 上次當機時正在練哪一題：這次跳過
    n = json.load(open(NOW))
    if n["key"] == KEY: skip |= set(map(tuple, n["skip"]))
    if n["key"] == KEY and n["at"]: skip.add(tuple(n["at"])); print("跳過上次當機的題目（第幾輪, 第幾批）", sorted(skip), flush=True)
except (FileNotFoundError, ValueError): pass
def now(at):
    with open(NOW, "w") as fh: json.dump({"key": KEY, "at": at, "skip": sorted(skip)}, fh); fh.flush(); os.fsync(fh.fileno())
def save_part(ep, j):      # 先存到暫存資料夾再換名字，存到一半當機也不會壞掉
    tmp = PART + "_tmp"; shutil.rmtree(tmp, ignore_errors=True); model.save_pretrained(tmp)
    torch.save(dict(key=KEY, opt=opt.state_dict(), sched=sched.state_dict(), log=log, step=step, best=best, done=mins_now(), ep=ep, j=j, skip=sorted(skip)), os.path.join(tmp, "state.pt"))
    shutil.rmtree(PART, ignore_errors=True); os.rename(tmp, PART); print("已存檔，第", step, "步", flush=True)
t0 = time.time(); mins_now = lambda: done + (time.time() - t0) / 60
print("從第", step, "步接著練" if ST else "步開始", "，總步數", total, "，訓練前 val loss", round(log["start_val"], 4), flush=True)
for ep in range(ep0, a.epochs):
    order = list(range(len(train))); random.Random(100 + ep).shuffle(order)      # 固定順序，接著練才接得上
    bs = [order[i:i+a.bs] for i in range(0, len(order), a.bs)]; run = 0.0; k = 0; timeup = False
    for j, b in enumerate(bs):
        if ep == ep0 and j < j0: continue
        end = (j + 1) % a.accum == 0 or j + 1 == len(bs)
        if (ep, j) not in skip:
            now([ep, j])
            with torch.autocast("cuda", dtype=torch.bfloat16): loss = model(**batch([train[x] for x in b])).loss
            if not torch.isfinite(loss): raise SystemExit("loss 壞掉了（NaN），停止")
            (loss / a.accum).backward(); run += loss.item(); k += 1
            torch.cuda.synchronize()      # 等顯卡真的算完，才知道是不是這一題當機
        if end and k:
            torch.nn.utils.clip_grad_norm_(params, 1.0); opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
            torch.cuda.synchronize(); now(None)
            step += 1; log["steps"].append([step, round(run / k, 4)])
            if step % 5 == 0 or a.limit: print(f"ep{ep+1} step {step}/{total} loss {run/k:.4f} {mins_now():.1f} 分 VRAM {torch.cuda.max_memory_allocated()/2**30:.1f}GB", flush=True)
            run, k = 0.0, 0
            if step % 10 == 0: save_part(ep, j + 1)
            if mins_now() > a.max_minutes: timeup = True; break
    now(None); v = evaluate(); log["epochs"].append(v); print(f"第 {ep+1} 輪結束 val loss {v:.4f}", flush=True)
    if v < best: best = v; model.save_pretrained(a.out)
    if timeup or mins_now() > a.max_minutes: print("到時間上限，提早結束"); break
    save_part(ep + 1, 0)
log.update(minutes=mins_now(), skipped=sorted(skip), gpu=torch.cuda.get_device_name(0), n_train=len(train),
           vram_gb=torch.cuda.max_memory_allocated() / 2**30, torch=torch.__version__)
os.makedirs(a.out, exist_ok=True)
json.dump(log, open(os.path.join(a.out, "train_log.json"), "w"), ensure_ascii=False, indent=1)
print("訓練完成", round(log["minutes"], 1), "分，最佳 val loss", round(best, 4))
shutil.rmtree(PART, ignore_errors=True)
if os.path.exists(NOW): os.remove(NOW)
