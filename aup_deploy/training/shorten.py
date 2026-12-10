"""把太長的練習題縮短：只留最相關的 1 份資料（12/10 訓練當機疑似和題目太長有關）。"""
import difflib, json, re, sys
LIMIT = 1150      # 整題字數；成功訓練過的兩批最長是 1196
size = lambda x: sum(len(m["content"]) for m in x["messages"])
def blocks(u):
    head, rest = u.split("官方知識庫：\n", 1); body, tail = rest.rsplit("\n\n最新提問：", 1)
    return head, re.split(r"\n\n(?=【參考出處 \d+】)", body), tail
def shorten(x, titles):
    u = x["messages"][1]["content"]; head, b, tail = blocks(u)
    if size(x) <= LIMIT or len(b) < 2: return False
    if x["doc"]:
        name = lambda t: re.sub(r"【參考出處 \d+】", "", t.split("\n")[0])
        keep = max(b, key=lambda t: difflib.SequenceMatcher(None, name(t), titles[x["doc"]]).ratio())
    else: keep = min(b, key=len)
    x["messages"][1]["content"] = head + "官方知識庫：\n" + re.sub(r"^【參考出處 \d+】", "【參考出處 1】", keep) + "\n\n最新提問：" + tail
    return True
if __name__ == "__main__":
    titles = {d["id"]: d["title"] for d in json.load(open("../../data/knowledge_docs.json", encoding="utf-8"))}
    for f in sys.argv[1:]:
        rows = [json.loads(l) for l in open(f, encoding="utf-8")]
        before = max(map(size, rows)); n = sum(shorten(x, titles) for x in rows)
        for x in rows:      # 答案寫的法條一定要在留下的資料裡
            m = re.search(r"依據：(.*?)（", x["messages"][2]["content"])
            if m and x["doc"]: assert m[1].split("、")[0] in re.sub(r"（[^）]*）", "", x["messages"][1]["content"]), x["messages"][2]["content"]
        with open(f, "w", encoding="utf-8") as fh: fh.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
        print(f, "題數", len(rows), "縮短", n, "題；最長", before, "→", max(map(size, rows)))
