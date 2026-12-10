"""在專案根目錄執行：KB_AUTO_UPDATE=0 python -m aup_deploy.training.make_exam8"""
import json, os
from aup_deploy.training import make_exam4 as M
from aup_deploy.training.exam8_questions import QA
if __name__ == "__main__":
    E = [M.item("第八份", q, note=k) for q, k in QA]
    for i, e in enumerate(E, 1):
        e["id"] = i
        print(i, e["q"], e["doc_ids"], "網站先擋" if e["blocked"] else "")
    json.dump(E, open(os.path.join(M.HERE, "exam8.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
