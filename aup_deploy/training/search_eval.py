"""檢查網站有沒有把對的資料交給創途 8B。在專案根目錄執行：
  KB_AUTO_UPDATE=0 python -m aup_deploy.training.search_eval exam   # 原本 120 題考卷
  KB_AUTO_UPDATE=0 python -m aup_deploy.training.search_eval new    # 80 題（寫口語對照表時看過）
  KB_AUTO_UPDATE=0 python -m aup_deploy.training.search_eval real   # 網路上真人問的 40 題（沒看過，最可信）
"""
import inspect
import json
import os
import sys

from agent_service import agents as A
from agent_service.knowledge_base import knowledge_base as K

HERE = os.path.dirname(os.path.abspath(__file__))
O = next(v for v in vars(A).values() if hasattr(v, "_ask_tuned") and not inspect.isclass(v))
NORMAL = ("cost", "marketing")          # 這些題目本來就走原本的流程


def pick(q):
    """網站會不會交給創途 8B、給它哪些資料"""
    if hasattr(O, "pick_tuned_docs"):
        return O.pick_tuned_docs(q, "")
    ids = O.route_question(q)
    if not set(ids) <= {"tax", "legal"}:
        return None
    cats = [c for i in ids for c in getattr(O, i + "_agent").kb_categories]
    return K.search(q, categories=cats, top_k=2)


def load(which):
    if which == "new":
        from aup_deploy.training.search_test import Q
        return [(q, ids.split()) for q, ids in Q]
    if which == "real":
        from aup_deploy.training.search_test_real import Q
        return [(q, ids.split()) for q, ids in Q]
    out = []
    for f in ("exam", "exam2", "exam3"):
        for x in json.load(open(os.path.join(HERE, f + ".json"), encoding="utf-8")):
            out.append((x["q"], [] if x["kind"] == "資料裡沒有答案" else [x["main"]]))
    return out


def main(which):
    ok = wrong = missed = n = first = no_tuned = no = empty = 0
    for q, ids in load(which):
        if ids and all(i.split("-")[0] in NORMAL for i in ids):
            continue
        docs = pick(q)
        if not ids:
            no += 1
            no_tuned += docs is not None
            empty += docs == []
            continue
        n += 1
        if docs is None:
            missed += 1
            print("沒交給模型", q, ids)
        elif any(d["id"] in ids for d in docs):
            ok += 1
            first += docs[0]["id"] in ids
        else:
            wrong += 1
            print("資料找錯", q, ids, [d["id"] for d in docs])
    print(f"有答案的 {n} 題：資料交對 {ok}（排第一 {first}）、資料找錯 {wrong}、沒交給模型 {missed}")
    print(f"沒答案的 {no} 題：交給模型 {no_tuned}（其中沒附任何資料 {empty}）")


main(sys.argv[1])
