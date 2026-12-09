"""期末考：python evaluate.py --model M [--lora out/lora] --name 名稱 --out results/x.json"""
import argparse, json, os, time
import torch
from model_io import load, prompt_text
from grade import report
p = argparse.ArgumentParser()
p.add_argument("--model", required=True); p.add_argument("--lora"); p.add_argument("--name", required=True)
p.add_argument("--out", required=True); p.add_argument("--limit", type=int, default=0); p.add_argument("--exam", default="exam.json"); p.add_argument("--bs", type=int, default=8)
a = p.parse_args()
here = os.path.dirname(os.path.abspath(__file__))
exam = json.load(open(os.path.join(here, a.exam), encoding="utf-8"))
if a.limit: exam = exam[:a.limit]
tok, model = load(a.model); tok.padding_side = "left"
if a.lora:
    from peft import PeftModel
    model = PeftModel.from_pretrained(model, a.lora)
    S = float(os.environ.get("SCALE", "1"))      # 訓練力道，0.7 分數最好
    for m in model.modules():
        if isinstance(getattr(m, "scaling", None), dict):
            m.scaling.update({k: v * S for k, v in m.scaling.items()})
    model = model.merge_and_unload()
model.eval(); t0 = time.time(); n_tok = 0
for i in range(0, len(exam), a.bs):
    part = exam[i:i+a.bs]
    x = tok([prompt_text(tok, e["messages"]) for e in part], return_tensors="pt", padding=True, add_special_tokens=False).to("cuda")
    with torch.no_grad():
        y = model.generate(**x, max_new_tokens=400, do_sample=False, temperature=None, top_p=None, top_k=None, pad_token_id=tok.pad_token_id)
    for e, row in zip(part, y[:, x["input_ids"].shape[1]:]):
        e["answer"] = tok.decode(row, skip_special_tokens=True).strip(); n_tok += int((row != tok.pad_token_id).sum())
    print(f"{a.name}：{min(i+a.bs, len(exam))}/{len(exam)}", flush=True)
sec = time.time() - t0
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
json.dump({"name": a.name, "model": a.model, "lora": a.lora, "gpu": torch.cuda.get_device_name(0), "sec_per_q": round(sec / len(exam), 2),
           "tok_per_s": round(n_tok / sec, 1), "items": exam}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(report(a.out)[0], ensure_ascii=False))
