"""把訓練好的模型開成服務（OpenAI 相容），網站就能呼叫它。在 AMD 的 GPU 機器上跑：
   PYTHONPATH=~/startup_compass/libs python3 serve.py --model ~/startup_compass/models/Qwen3-8B --lora out/lora
   只聽本機 127.0.0.1:8001，外面連不到。"""
import os, argparse, json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import torch
from peft import PeftModel
from model_io import load, prompt_text
p = argparse.ArgumentParser()
p.add_argument("--model", required=True); p.add_argument("--lora"); p.add_argument("--port", type=int, default=8001)
a = p.parse_args()
tok, model = load(a.model)
if a.lora:
    model = PeftModel.from_pretrained(model, a.lora)
    # 訓練的力道只用七成：全力會死背標準句，七成分數最好
    S = float(os.environ.get("SCALE", "0.7"))
    for m in model.modules():
        if isinstance(getattr(m, "scaling", None), dict):
            m.scaling.update({k: v * S for k, v in m.scaling.items()})
    model = model.merge_and_unload()
model.eval()
LOCK = threading.Lock()   # 一次只答一題，避免顯卡記憶體爆掉

def answer(msgs, n):
    x = tok(prompt_text(tok, msgs), return_tensors="pt", add_special_tokens=False).to("cuda")
    with LOCK, torch.no_grad():
        y = model.generate(**x, max_new_tokens=n, do_sample=False, temperature=None, top_p=None, top_k=None, pad_token_id=tok.pad_token_id)
    return tok.decode(y[0, x["input_ids"].shape[1]:], skip_special_tokens=True).strip()

class H(BaseHTTPRequestHandler):
    def out(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        self.out(200, {"data": [{"id": "startup-compass-8b"}]})
    def do_POST(self):
        try:
            q = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            t = time.time(); txt = answer(q["messages"], min(int(q.get("max_tokens") or 1200), 1500))
            print(f"{time.time()-t:.1f} 秒：{txt[:60]!r}", flush=True)
            self.out(200, {"choices": [{"index": 0, "message": {"role": "assistant", "content": txt}, "finish_reason": "stop"}]})
        except Exception as e:
            self.out(500, {"error": str(e)})
    def log_message(self, *_): pass

print(f"模型開好了：http://127.0.0.1:{a.port}/v1", flush=True)
ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
