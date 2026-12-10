"""市場題（行情、家數、人潮、攤位費…）只用 data/market_docs.json 裡的數字回答，不讓 AI 編。

answer()：是市場題就回 (答案, 用到的資料)，沒收錄的就直說；不是市場題回 None。
cite() / fallback()：讓每一則回覆都附得出參考來源。
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "market_docs.json")
with open(_PATH, encoding="utf-8") as _f:
    DOCS: Dict[str, Dict[str, Any]] = {d["id"]: d for d in json.load(_f)}
STATS = DOCS["market-001"]["stats"]

# 使用者的說法 → 財政部的店種；順序有差，先比到的先算
_TYPES = [
    ("冰品、豆花店", r"冰品|冰店|剉冰|刨冰(?!機)|冰淇淋|霜淇淋|雪花冰|豆花"), ("西點麵包店", r"甜點|(?<!雞)蛋糕|烘焙|麵包|餅乾"),
    ("咖啡館", r"咖啡|拿鐵"), ("手搖飲店", r"手搖|珍奶|珍珠奶茶|奶茶|紅茶|綠茶|飲料店|茶飲|飲料"), ("早餐店", r"早餐|早午餐|蛋餅"),
    ("便當店、自助餐", r"便當|自助餐|餐盒"), ("吃到飽餐廳", r"吃到飽"), ("連鎖速食店", r"速食|漢堡"), ("茶館", r"茶館"), ("飲酒店", r"酒吧|居酒|餐酒館"),
    ("麵店、小吃店", r"麵店|小吃|滷肉飯|牛肉麵|滷味|鹽酥雞|鹹酥雞|雞排|水餃|鍋貼|臭豆腐|蚵仔煎|炸物"), ("餐廳", r"餐廳|火鍋|燒烤|鍋物|餐館"),
]
# 財政部沒有單獨列出來的店種：要直說沒收錄，不能拿別的店種頂替
_NO_STATS = r"雞蛋糕|可麗餅|車輪餅|寵物|素食|蔬食|健康餐|異國|韓式|泰式|日式"
_STALL = r"攤車|擺攤|攤販|夜市|市集|餐車|路邊攤"
_LEGAL_PLACE = r"(傳統|公有|零售|批發|菜|超級|黃昏|花市?)市場|市場(攤位|擺攤|自治會|處|裡面|內)"
_MARKET = (r"市場(研究|調查|分析|規模|現況|狀況|趨勢|行情|飽和|有多大|大不大|好不好|怎麼樣|如何|概況|資料|數據|報告|競爭|大嗎|前景|需求)|市占|市佔"
           r"|產業(研究|分析|趨勢|現況|規模|報告)|商機|前景|飽和|紅海|流行趨勢|趨勢(如何|怎麼樣|分析)?|大數據|競爭(多|大|激烈|對手|者|分析|程度)|同業(多|有幾|家數)|對手(多|有幾)"
           r"|(多少|幾)家.{0,6}店|有(多少|幾)(家|間|攤)|家數|(咖啡|飲料|手搖|早餐|便當|小吃|餐飲|餐廳).{0,4}(市場|產業)$|^.{2,8}市場$|^(的)?市場$")
_STALL_FEE = r"(攤位|攤位費|攤租|擺攤|夜市|市集).{0,8}(費用|租金|行情|多少錢|要多少|多貴|貴嗎|貴不貴)|攤位費.{0,4}(多少|行情)"
_RENT = r"(店面|店租|房租|租金|月租).{0,8}(行情|多少錢|要多少|多貴|貴嗎|貴不貴|大概多少)"
_FLOW = r"人流|人潮|商圈(分析|選|人|怎麼|哪|好)|選址|哪(裡|邊|一區).{0,6}(人多|生意好|適合開|適合擺)"
_PEER = r"(攤販|擺攤|夜市|同行|同業|別人|一般).{0,8}(賺多少|收入|營收|利潤|能賺)|(開|賣).{0,8}(一般|平均).{0,4}(賺|收入)"


def _pct(a: float, b: float) -> float:
    return (a - b) / b * 100


def _type_of(text: str) -> Optional[str]:
    return next((name for name, rx in _TYPES if re.search(rx, text)), None)


def _stats_text(name: str) -> str:
    s = STATS[name]
    dn, ds = _pct(s["n"], s["n0"]), _pct(s["sales"], s["sales0"])
    lines = [
        f"**{name}的市場（114 年，財政部資料）**\n",
        f"- 全台有 **{s['n']:,} 家**，比前一年{'多' if dn >= 0 else '少'} {abs(dn):.1f}%",
        f"- 整年賣了 **{s['sales'] / 1e5:,.0f} 億元**，比前一年{'多' if ds >= 0 else '少'} {abs(ds):.1f}%",
        f"- 平均一家一個月約賣 {s['sales'] * 1000 / s['n'] / 12 / 1e4:,.0f} 萬元（會被大型連鎖拉高，小店通常沒這麼多）",
    ]
    if s.get("note"):
        lines.append(f"- 提醒：{s['note']}")
    if abs(dn - ds) < 1 and dn > 0:
        lines.append("\n**看得出來**：生意變多，但店也差不多一樣快地變多，平均每家分到的沒有比較多，競爭不會變輕鬆。")
    elif dn < 0 <= ds:
        lines.append("\n**看得出來**：店變少、生意變多，客人可能正往幾家強的店集中，新店要有清楚的特色。")
    elif dn > ds:
        lines.append("\n**看得出來**：店增加得比生意快，平均每家分到的變少，競爭更擠了。")
    elif dn > 0:
        lines.append("\n**看得出來**：店和生意都在增加，生意長得比店快一些，市場還在長大，但新對手也一直進來。")
    return "\n".join(lines)


def _where_next(*ids: str) -> str:
    return "\n\n**資料庫沒收錄**，但可以自己查：\n" + "\n".join(f"- {DOCS[i]['title']}：{DOCS[i]['law_article']}。{DOCS[i]['content']}" for i in ids)


SHEET = "\n\n最準的還是自己去數：[打開踩點紀錄表](/static/site_check.html)，可以印出來帶去現場。"

_STREETS: Dict[str, Any] = {}
_ROAD = re.compile(r"[\u4e00-\u9fff]{1,8}?(?:大道|路|街)(?:[一二三四五六七八九十]段)?")
_LABEL = {"餐食攤": "餐食攤販", "冰品豆花": "冰品豆花（含其他飲品）", "麵店小吃": "麵店、小吃", "手搖": "手搖飲", "飲料攤": "飲料攤", "速食": "連鎖速食", "飲酒": "酒吧餐酒館"}
_PLACE_ASK = r"人流|人潮|幾(家|間|攤)|多少(家|間|攤|人|競爭)|競爭|對手|同業|適合(開|擺|賣|做)|好不好|生意|商圈|熱鬧|飽和|人多"
_PLACE_NOT = r"罰|登記|許可|申請|合法|違法|可以擺|能擺|稅|檢舉|路權|取締"


def _streets() -> Dict[str, Any]:
    if not _STREETS:
        with open(os.path.join(os.path.dirname(_PATH), "street_shops.json"), encoding="utf-8") as f:
            _STREETS.update(json.load(f))
    return _STREETS


def _city(q: str) -> str:
    t = q.replace("台", "臺")
    return next((c for c in _streets()["streets"] if c in t), None) or next((c for c in _streets()["streets"] if c[:-1] in t and c[:-1] not in ("新竹", "嘉義")), "")


def _find_road(q: str, profile: Dict[str, Any]):
    """→ (縣市, 路名, {區: 家數}) ；路名可以不寫段，會把各段加起來"""
    data = _streets()
    t = q.replace("台", "臺")
    t = re.sub(r"([1-9])段", lambda m: "一二三四五六七八九"[int(m.group(1)) - 1] + "段", t)
    city = _city(q) or (_city(str(profile.get("city") or "")) if profile.get("city") else "")
    other = None
    ends = [m.end() for m in re.finditer(r"(?:大道|路|街)(?:[一二三四五六七八九十]段)?", t)]
    for e in ends:
        for size in range(9, 1, -1):
            w = t[max(0, e - size):e]
            if len(w) != size and size > e:
                continue
            hit: Dict[str, Dict[str, List[int]]] = {}
            for c, ds in data["streets"].items():
                for d, rs in ds.items():
                    for name, v in rs.items():
                        if name == w or (name.startswith(w) and re.fullmatch(r"[一二三四五六七八九十]段", name[len(w):])):
                            cur = hit.setdefault(c, {}).setdefault(d, [0] * len(v))
                            hit[c][d] = [x + y for x, y in zip(cur, v)]
            if hit:
                if city in hit:
                    ds = hit[city]
                    said = {d: v for d, v in ds.items() if d in t or (len(d) > 2 and d[:-1] in t.replace(w, ""))}
                    return city, w, said or ds, []
                if len(hit) == 1 and not city:
                    c = next(iter(hit))
                    return c, w, hit[c], []
                order = sorted(hit, key=lambda c: -sum(v[-1] for v in hit[c].values()))
                other = other or (city, w, {}, order)
    return other


def _place(q: str, profile: Dict[str, Any]):
    if not re.search(_PLACE_ASK, q) or re.search(_PLACE_NOT, q):
        return None
    st = DOCS["metro"]["stations"]
    station = next((n for n in sorted(st, key=len, reverse=True) if re.search(n.replace("台", "[台臺]") + r"(捷運)?站", q) or re.search("捷運" + n.replace("台", "[台臺]"), q)), None)
    road = _find_road(q, profile)
    if not road and not station:
        return None
    from agent_service import type_answer
    out, use = [], []
    if road:
        city, name, ds, others = road
        if not ds:
            where = "、".join(others[:5]) + ("等" if len(others) > 5 else "")
            return (f"叫「{name}」的路有好幾個地方有（{where}）。" if not city else f"我在{city}的登記資料裡找不到「{name}」有餐飲店，{where}倒是有。") + f"\n\n請連縣市一起告訴我，例如「{others[0]}{name}有幾家飲料店」。", [DOCS["street-shops"]]
        kinds = _streets()["kinds"]
        total = [sum(v[i] for v in ds.values()) for i in range(len(kinds) + 1)]
        if len(ds) > 3:
            spots = "、".join(list(ds)[:5])
            out.append(f"{city}的「{name}」分在好幾區（{spots}{'…' if len(ds) > 5 else ''}），下面是加起來的數字；說出哪一區會更準。")
        out.append(f"**{city}{next(iter(ds)) if len(ds) == 1 else ''}{name}：登記了 {total[-1]} 家餐飲店**")
        ts = type_answer.types_of(q, profile)
        for t in ts:
            n = sum(total[kinds.index(k)] for k in t["street"])
            out.append(f"- 「{t['name']}」這一類（登記為{'、'.join(_LABEL.get(k, k) for k in t['street'])}）：**{n} 家**" + ("，這條街還沒有登記的同類店。可能是機會，也可能是這裡沒有這種客人，要去現場看。" if n == 0 else ""))
        top = sorted(((n, k) for n, k in zip(total, kinds) if n), reverse=True)[:4]
        out.append("- 這條街最多的是：" + "、".join(f"{_LABEL.get(k, k)} {n} 家" for n, k in top))
        out.append("\n提醒：這是營業登記資料（115/12/10）。沒登記的小攤算不到；登記了沒在營業的、只登記地址的也會算進來。")
        use.append(DOCS["street-shops"])
    if station:
        out.append(f"\n**捷運{station}站**：2026 年 7 月平均每天 **{st[station]:,} 人次**進出（進站加出站）。這是車站的人，不是走到你店門口的人。")
        use.append(DOCS["metro"])
    out.append("\n**街上有多少人走過，資料庫沒有收錄**。" + SHEET.strip())
    return "\n".join(out).strip(), use


def _stall_fee(q: str, profile: Dict[str, Any]):
    city = _city(q) or (_city(str(profile.get("city") or "")) if profile.get("city") else "")
    fees = [d for d in DOCS.values() if d.get("group") == "fee"]
    mine, rest = [d for d in fees if d.get("city") == city], [d for d in fees if d.get("city") != city]
    guide = [d for d in DOCS.values() if d.get("city") == city and d.get("kind") == "guide"]
    txt = ""
    if mine:
        txt += f"**{city}我查到的公告價**：\n" + "\n".join(f"- {d['content']}" for d in mine)
    else:
        txt += f"**{city or '你問的這個地方'}的攤位費，資料庫沒有收錄**，我不亂猜。"
    for d in guide:
        txt += f"\n- {d['content']}"
    txt += "\n\n**其他地方公告過的價格，給你參考**：\n" + "\n".join(f"- {d['content']}" for d in (rest[:3] if mine else rest[:4]))
    txt += ("\n\n**注意**：這些是政府場地或活動的價格。民營夜市（像士林、饒河、逢甲）大多不公開，通常會貴很多，要直接問夜市自治會或房東。"
            "\n\n問價時記得問清楚：月租還是日租、押金、清潔費、電費怎麼算、能不能用瓦斯、下雨沒擺要不要付。[打開詢價紀錄表](/static/site_check.html)可以印出來用。")
    return txt, (mine + guide + (rest[:3] if mine else rest[:4]))


def answer(question: str, profile: Optional[Dict[str, Any]] = None) -> Optional[Tuple[str, List[Dict[str, Any]]]]:
    q = re.sub(r"\s+", "", question or "")
    profile = profile or {}
    idea = f"{profile.get('idea') or ''}{profile.get('industry') or ''}"
    pick = lambda *ids: [DOCS[i] for i in ids]

    if re.search(_STALL_FEE, q) and not re.search(r"\d", q):
        return _stall_fee(q, profile)
    place = _place(q, profile)
    if place:
        return place
    if re.search(_RENT, q) and not re.search(r"\d|漲|降", q):
        return "**店租行情資料庫沒有收錄**，同一條街也可能差很多，我不亂猜。" + _where_next("guide-rent").replace("**資料庫沒收錄**，但可以", "可以"), pick("guide-rent")
    if re.search(_PEER, q):
        return f"我手上有的是政府對小吃、飲料攤的調查（111 年 7 月～112 年 6 月）：\n\n{DOCS['market-004']['content']}\n\n這是全台平均，每攤差很多，只能當參考。", pick("market-004")
    if re.search(_FLOW, q):
        return "**單一條街或單一個店面的人潮，資料庫沒有收錄**。" + _where_next("guide-people", "guide-rent").replace("**資料庫沒收錄**，但可以", "可以") + "\n\n**我查得到的**：告訴我路名，我可以查那條街登記了幾家餐飲店；臺北、新北的捷運站，可以查每天多少人進出。" + SHEET, pick("guide-people", "guide-rent")

    if not re.search(_MARKET, q) or re.search(_LEGAL_PLACE, q):
        return None

    tail = _where_next("guide-people", "guide-rent").replace("**資料庫沒收錄**，但可以自己查", "**你那一帶**：告訴我路名，我可以查那條街登記了幾家（例如「師大路有幾家飲料店」）。有多少人走過，資料庫沒有收錄，可以自己查")
    none = re.search(_NO_STATS, q)
    kind = _type_of(q)
    if none and not kind:
        s = _stats_text("餐飲業整體")
        return f"**「{none.group(0)}」的市場數字，資料庫沒有收錄**（政府統計沒有單獨列這一種），我不亂猜。\n\n先給你整個餐飲業當背景：\n\n{s}" + tail, pick("market-001", "guide-people", "guide-rent")
    if not kind and not re.search(r"餐飲", q):
        named = re.sub(_MARKET + r"|我|想|要|知道|了解|幫|請問|問|做|看|的|一下|現在|台灣|臺灣|目前|怎麼樣|如何|嗎|呢|？|\?|這個|這種|開店|關於|詢問", "", q)
        kind = _type_of(idea) if len(named) < 2 else None      # 沒說是哪一種店，就看健檢填的
        if not kind and len(named) >= 2:
            return f"**「{named[:12]}」的市場數字，資料庫沒有收錄**，我不亂猜。\n\n先給你整個餐飲業當背景：\n\n{_stats_text('餐飲業整體')}" + tail, pick("market-001", "guide-people", "guide-rent")
    use = ["market-001"]
    txt = _stats_text(kind or "餐飲業整體")
    if kind == "咖啡館":
        txt += f"\n\n**另外**：{DOCS['market-007']['content']}（民間研究，不是官方數字）"
        use.append("market-007")
    elif not kind:
        txt += f"\n\n**最近**：{DOCS['market-002']['content']}"
        use.append("market-002")
    if re.search(_STALL, q) or (profile.get("store_type") == "攤車" and kind != "咖啡館"):
        txt += f"\n\n**如果是擺攤**：{DOCS['market-004']['content']}"
        use.append("market-004")
    txt += f"\n\n**同業最頭痛的事**：{DOCS['market-003']['content'].split('：', 1)[1].split('。')[0]}。"
    use.append("market-003")
    return txt + tail, pick(*use, "guide-people", "guide-rent")


# ------------------------------------------------------------------ 參考來源

_TAG = {"stat": ("ok", "官方統計，2026/12/10 查過"), "private": ("experience", "民間研究，不是官方"), "guide": ("experience", "官方查詢管道"),
        "exp": ("experience", "經驗整理，不是官方數據"), "you": ("experience", "你自己提供的"), "none": ("stale", "資料庫沒收錄，請到這裡確認"), "ai": ("stale", "AI 草稿，沒有官方資料佐證")}


def cite(doc: Dict[str, Any], tag: str = "") -> Dict[str, Any]:
    v, t = _TAG[tag or doc.get("kind", "guide")]
    return {"title": doc["title"], "agency": doc["agency"], "law_article": doc["law_article"], "official_url": doc["official_url"], "verify": v, "verify_text": t}


def yours() -> Dict[str, Any]:
    return cite({"title": "你在創業健檢填的數字", "agency": "你自己", "law_article": "可以在「重新執行創業健檢」修改", "official_url": ""}, "you")


def from_todo(t: Dict[str, Any]) -> Dict[str, Any]:
    return cite({"title": t.get("source_label") or t.get("title", "待辦清單"), "agency": t.get("agency") or "創途",
                 "law_article": "你的待辦清單", "official_url": t.get("source_url") or ""}, "guide") | {"verify": "ok", "verify_text": "待辦清單裡的依據"}


def fallback(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    """這則回覆沒有查到資料：老實標示，並給一個可以確認的地方"""
    mk = "marketing" in (result.get("routed_agents") or [])
    return [cite(DOCS["guide-mkt" if mk else "guide-sme"], "ai" if mk else "none")]
