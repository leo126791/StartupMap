"""第五份考卷（20 題）：題目和評分標準在補資料庫之前就鎖定（exam5.sha256）。資料用網站現在真正會找到的內容。
在專案根目錄執行：KB_AUTO_UPDATE=0 python -m aup_deploy.training.make_exam5"""
import json, os
from agent_service import agents as A
from aup_deploy.training import make_exam4 as M
from aup_deploy.training.exam5_key import KEY
from aup_deploy.training.exam5_questions import Q
if __name__ == "__main__":
    E = [M.item("真人新題", q, note=k) for q, k in zip(Q, KEY)]
    for i, e in enumerate(E, 1):
        e["id"] = i
    json.dump(E, open(os.path.join(M.HERE, "exam5.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for e in E:
        print(e["id"], e["q"], e["doc_ids"], "網站先擋" if e["blocked"] else "")
