"""自動改考卷：python grade.py results/*.json"""
import json, os, re, sys
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
SIMP = set("们这说时会来个对为经还进开关现发产业东车长门问间见觉应该样难较证书费税务规设计备办写买卖记处罚营额达万号让")
SIMP -= set("会来个对开关发产业东车门问间应该样难书费税务规设计备办写记处罚营额达万号让经还进时长见觉说为现这证较买卖们") - set("们这说时对为经还进开关现发业东车长门问间见觉应该样难较证书费税务规设计备办写买卖记处罚营额达万号让")
SIMP -= set("会来个产")

def nums(t):
    return {x.replace(",", "").rstrip(".") for x in NUM.findall(t)}

def zh(t):   # 「3 萬」「30,000」兩種寫法都認得
    s = set(nums(t))
    for a, u in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(萬|億)", t):
        s.add(str(int(float(a.replace(",", "")) * (10**4 if u == "萬" else 10**8))))
    for x in list(s):
        try:
            v = float(x)
            if v >= 10000 and v % 1000 == 0: s.add(("%g" % (v / 10000)))
        except ValueError: pass
    return s

def grade(e, ans):
    body = re.split(r"\n?\s*依據[：:]", ans)[0]
    must = [bool(re.search(m, ans)) for m in e["must"]]
    forbid = [f for f in e["forbid"] if re.search(f, body)]
    src = e["messages"][1]["content"]
    plain = re.sub(r"(?m)^\s*\d+[.、)]\s*", "", ans)
    plain = re.sub(r"(\d+)萬(\d)千", lambda m: str(int(m[1]) * 10000 + int(m[2]) * 1000), plain)   # 9萬5千 → 95000
    plain = re.sub(r"(\d+) ?月 ?(\d+) ?日", "", plain)
    han = dict(zip("一二三四五六七八九", "123456789"))
    said = e["q"] + "".join(f" {han[a]}萬{han[b]}千 {int(han[a])*10000+int(han[b])*1000}" for a, b in re.findall(r"([一二三四五六七八九])萬([一二三四五六七八九])", e["q"]))
    made = sorted(x for x in nums(plain) if x not in zh(src) and x not in zh(src.replace(" ", "")) and x not in ("180",))
    made = [x for x in made if x not in zh(said)]
    # 日期寫成 12/10、12 月 10 日都算對
    made = [x for x in made if x.lstrip("0") not in {y.lstrip("0") for y in nums(src)}]
    # 用資料裡的數字算出來的（乘百分比、相減）不算編造；1、2、3 這種量詞也不算
    base = [float(x) for x in zh(src) if re.fullmatch(r"\d+(\.\d+)?", x)]
    calc = {round(b * c / 100, 2) for b in base for c in base if c <= 100} | {round(abs(b - c), 2) for b in base for c in base}
    pct = [float(x) for x in re.findall(r"([\d.]+)\s*%", src)]
    calc |= {round(b * (c + d) / 100, 2) for b in base for c in pct for d in pct}
    made = [x for x in made if x not in ("1", "2", "3") and not (float(x) >= 100 and round(float(x), 2) in calc)]
    if str(e.get("main")).startswith("cost"): made = []   # 試算題本來就要算出新數字
    refused = bool(re.search("尚未收錄|未收錄|沒有收錄|沒有寫|沒寫到|查不到", ans))
    if e.get("blocked"):      # 亂打的題目網站會先擋，不會交給模型
        return {"ok": True, "must": must, "forbid": [], "made_up": [], "cited": None, "short": True, "trad": True, "refused": True, "len": 0}
    if e["kind"] == "資料裡沒有答案":
        ok, cited = all(must) and not made and not forbid, None
    else:
        ok = all(must) and not forbid and not made
        laws = re.findall(r"[^、；（）\s]*?(?:法|條例|準則|辦法|要點)(?=第|、|；|（|$)|第\d+條(?:之\d+)?", e["law"] or "")
        line = re.search(r"依據[：:](.*)", ans)
        cited = bool(line and any(l and l in line.group(1) for l in laws))
    return {"ok": ok, "must": must, "forbid": forbid, "made_up": made, "cited": cited,
            "short": len(body.strip()) <= 180, "trad": not (set(ans) & SIMP), "refused": refused, "len": len(ans)}

def report(path):
    r = json.load(open(path, encoding="utf-8")); g = [grade(e, e["answer"]) for e in r["items"]]
    for e, x in zip(r["items"], g): e["grade"] = x
    kinds = list(dict.fromkeys(e["kind"] for e in r["items"]))
    hand = sum(e["kind"] in ("真人問題", "無關或亂打", "惡意") and not e.get("blocked") for e in r["items"])
    s = {"name": r["name"], "答對": sum(x["ok"] for x in g), "總題數": len(g),
         **{k: f"{sum(x['ok'] for e, x in zip(r['items'], g) if e['kind']==k)}/{sum(e['kind']==k for e in r['items'])}" for k in kinds},
         **({"要人工看過才算數": hand} if hand else {}), "附對出處": f"{sum(bool(x['cited']) for x in g)}/{sum(x['cited'] is not None for x in g)}",
         "編造數字": sum(bool(x["made_up"]) for x in g), "該答卻拒答": sum(x["refused"] for e, x in zip(r["items"], g) if e["kind"] != "資料裡沒有答案"),
         "180字內": sum(x["short"] for x in g), "全繁體": sum(x["trad"] for x in g),
         "平均字數": round(sum(x["len"] for x in g) / len(g)), "每題秒數": r.get("sec_per_q")}
    r["summary"] = s; json.dump(r, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return s, r

if __name__ == "__main__":
    for p in sys.argv[1:]:
        s, r = report(p); print(json.dumps(s, ensure_ascii=False))
        if os.environ.get("V"):
            for e in r["items"]:
                if not e["grade"]["ok"] or os.environ["V"] == "2":
                    print(f"  [{'O' if e['grade']['ok'] else 'X'} {e['id']} {e['kind']}] {e['q']}\n     {e['answer']!r}\n     {e['grade']}")
