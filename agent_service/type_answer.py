"""店種卡：同一個問題，賣冰的和賣雞排的答案要不一樣。

answer()：成本／風險／淡旺季／設備／品牌題，照店種卡回答；不是這類題或不知道賣什麼就回 None。
context()：交給 AI 回答時，附上店種卡當參考。
tip()：創業地圖總評最後加一句這種店特別要注意的事。
卡片是創途整理的經驗，不是官方數據；有數字的地方都附官方出處。
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from agent_service.market_answer import DOCS

_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
with open(os.path.join(_DATA, "food_types.json"), encoding="utf-8") as _f:
    TYPES: List[Dict[str, Any]] = json.load(_f)

# 這些是法規、稅務、算錢的題目，交給原本的顧問
_NOT_MINE = r"登記|註冊|消防|滅火|油煙|濾油|排煙|廢水|衛生|檢修|一定要|必須|規定|合法|違法|登錄|許可|證照|執照|罰|法規|法律|申請|稅|發票|勞保|健保|商標|丙級|檢查|補助|貸款|合約|租約|保險|標示|打平|回本|時薪|幾份|會賺多少|賺不賺"
_REVIEW = r"(五星|好評|評論|評價|打卡).{0,8}(送|換|折|買|刷|優惠|請客人|可以|怎麼)|(送|換|折|買|刷|優惠|請客人).{0,8}(五星|好評|評論|評價)|負評"
_ADCLAIM = r"(廣告|文案|招牌|宣傳|標榜|標語|海報|菜單|貼文|店名|品名).{0,12}(療效|降血|減肥|瘦|排毒|養生|健康|治|抗癌|美白|養顏|補氣)|(療效|降血壓|減肥|排毒|養生|抗癌|美白|養顏).{0,10}(可以寫|能寫|可以說|能說|廣告|文案|宣傳|標榜)"
_TOPICS = [
    ("season", r"淡季|旺季|淡旺季|季節性|(冬天|夏天|雨天|下雨|寒假|暑假|天氣).{0,8}(怎麼辦|生意|好賣|賣得|會不會|撐|要賣什麼)"),
    ("equip", r"設備|器材|生財工具|(要|需要)(買|準備).{0,4}(什麼|哪些)(東西|機器)|攤車.{0,6}(怎麼配置|怎麼設計|要放)"),
    ("cost", r"(成本|花費|開銷|支出|費用).{0,8}(有哪些|哪些|結構|項目|怎麼算|怎麼抓|怎麼控|如何控|控制|怎麼降|降低|怎麼省|占比|佔比|比例|要注意|包含|包括|容易漏)|(怎麼|如何)(控制|降低|抓|算|省|壓低).{0,6}成本|毛利.{0,8}(正常|合理|多少才|行情|同業|一般|應該)|同業.{0,6}(毛利|利潤)|(食材|原料|備料|材料).{0,8}(漲價|損耗|報廢|浪費|太貴|怎麼省|多少錢|價格|行情)|報廢|損耗|(芒果|草莓|檸檬|高麗菜|青蔥|蒜頭|蔬菜|菜價).{0,6}(價|多少錢|行情|漲)"),
    ("brand", r"品牌.{0,10}(怎麼|如何|定位|故事|特色|設計|切入|方向|建議|經營|想法|做)|(特色|差異化|賣點|區隔|招牌).{0,8}(怎麼|如何|是什麼|做|想|有哪些)|(怎麼|如何)(跟|和|與)(別人|同行|其他).{0,6}不一樣|(取|想).{0,3}(店)?名|店名.{0,6}(怎麼|取|想|建議)|命名|(怎麼|如何).{0,4}(吸引客人|讓客人記得|做出特色|脫穎而出)"),
    ("risk", r"(賣|開|做|擺).{0,12}(要注意|該注意|注意什麼|注意哪些|風險|陷阱|眉角|地雷|難處|會遇到)|(最大|主要|常見)的?.{0,4}(風險|問題|失敗|地雷)|為什麼會倒|容易失敗"),
]
_CREATIVE = r"幫我(寫|想|取|設計|擬)|寫一(篇|段|則|個)|給我.{0,4}(文案|貼文|標語|店名)"


def find_types(text: str) -> List[Dict[str, Any]]:
    """句子裡提到哪幾種店，照出現順序，最多兩種"""
    hits = []
    for t in TYPES:
        m = re.search(t["match"], text or "")
        if m:
            hits.append((m.start(), -len(m.group(0)), t))
    out, seen = [], set()
    for pos, _, t in sorted(hits, key=lambda h: (h[0], h[1])):
        if pos not in seen:                    # 同一個詞（滷肉飯）只算一種店
            seen.add(pos)
            out.append(t)
    return out[:2]


def types_of(question: str, profile: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    p = profile or {}
    return find_types(question) or find_types(str(p.get("idea") or "")) or find_types(
        "、".join(str(i.get("name", "")) for i in p.get("products") or [])) or find_types(f"{p.get('industry') or ''}{p.get('brand_name') or ''}")


def card_doc(t: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": f"type-{t['id']}", "title": f"店種卡：{t['name']}", "agency": "創途整理", "law_article": "AI 整理的開店經驗，各店情況不同",
            "official_url": "", "kind": "exp", "content": ""}


def _prices(ts: List[Dict[str, Any]], question: str = "") -> str:
    table = DOCS["cost-price"]["prices"]
    names = [n for n in table if n in question] or list(dict.fromkeys(n for t in ts for n in t["price"]))[:4]
    return "、".join(f"{n} {table[n]:g} 元" for n in names if n in table)


def _mine(profile: Dict[str, Any]) -> str:
    est = profile.get("estimated_fields") or []
    if "unit_price" in est or "unit_variable_cost" in est:
        return ""
    try:
        price, cost = float(profile.get("unit_price") or 0), float(profile.get("unit_variable_cost") or 0)
    except (TypeError, ValueError):
        return ""
    if price <= 0 or cost <= 0 or "unit_price" not in profile:
        return ""
    if cost >= price:
        return f"**你的數字**：一份賣 {price:g} 元、成本 {cost:g} 元，現在是賣越多虧越多，要先調整售價或成本。"
    return f"**你的數字**：一份賣 {price:g} 元、成本 {cost:g} 元，還剩 {price - cost:g} 元（毛利率 {(price - cost) / price * 100:.0f}%）。這還沒扣房租、水電和你自己的工錢。"


def _std(t: Dict[str, Any], stall: bool) -> str:
    name, gm, _, nm = t["std"]
    if stall and name not in ("餐食攤販",) and t["id"] != "dessert":
        name, gm, nm = ("飲料攤販" if t["id"] in ("tea", "coffee") else "餐食攤販"), 24, 8
    return f"財政部「{name}」的報稅標準是毛利率 {gm}%、淨利率 {nm}%（算法和你自己算的不同，只看大方向）"


def _bul(items: List[str]) -> str:
    return "\n".join(f"- {x}" for x in items)


def _section(topic: str, t: Dict[str, Any], profile: Dict[str, Any], question: str) -> Tuple[str, List[str]]:
    stall = profile.get("store_type") == "攤車" or bool(re.search(r"攤|夜市|市集|餐車", question))
    if re.search(r"店面", question):
        stall = False
    n = t["name"]
    if topic == "cost":
        s = f"**{n}的成本，最容易漏算這些**\n\n{_bul(t['cost'])}\n\n**該盯的數字**：{'、'.join(t['watch'])}。\n\n**同業參考**：{_std(t, stall)}。"
        return s, ["cost-std"]
    if topic == "risk":
        return (f"**賣{n}，最要注意的是**\n\n{t['risk']}\n\n**{'擺攤' if stall else '開店'}前先確認**：{t['stall' if stall else 'shop']}\n\n"
                f"**淡旺季**：{t['season']}\n\n**開始賣之後該盯的數字**：{'、'.join(t['watch'])}。"), []
    if topic == "season":
        return f"**{n}的淡旺季**\n\n{t['season']}", []
    if topic == "equip":
        return f"**{n}{'擺攤' if stall else '開店'}的設備和場地**\n\n{t['stall' if stall else 'shop']}\n\n設備先問二手價和維修費，確定位置能用電、用火之後再買。**實際價格我沒收錄**，建議找 2～3 家報價。", []
    return (f"**{n}的品牌，可以從這幾個角度挑一個**\n\n{_bul(t['brand'])}\n\n**一句話範例**：{t['line']}"), ["brand-survey", "brand-local"]


def answer(question: str, profile: Optional[Dict[str, Any]] = None, live: bool = False) -> Optional[Tuple[str, List[Dict[str, Any]]]]:
    q = re.sub(r"\s+", "", question or "")
    profile = profile or {}
    if re.search(_REVIEW, q):
        d = DOCS["brand-review"]
        return f"**不行，給好處換評論違反 Google 的規定**，評論可能被刪掉。\n\n{d['content']}\n\n**可以這樣做**：在桌上放 QR code，寫「歡迎留下你的真實感想」，不附任何優惠。" if not re.search(r"負評", q) else (
            f"**負評不能花錢或送東西請客人刪掉**，這違反 Google 的規定。\n\n比較好的做法：先道歉、說明你會怎麼改，語氣平和，因為其他客人也在看。如果內容是假的（例如根本沒來過），可以在 Google 上檢舉。"), [d]
    if re.search(_ADCLAIM, q) and not re.search(r"罰", q):
        d = DOCS["brand-ad"]
        return f"**這類寫法要很小心。**\n\n{d['content']}\n\n**比較安全的寫法**：講食材、做法、產地和口味，例如「每天現煮」「用○○產的水果」，而且要是真的。", [d]
    if re.search(_NOT_MINE, q):
        return None
    topic = next((name for name, rx in _TOPICS if re.search(rx, q)), None)
    if not topic or (live and re.search(_CREATIVE, q)):
        return None
    named = [n for n in DOCS["cost-price"]["prices"] if n in q]
    if named and re.search(r"價|多少錢|行情|漲|貴", q):
        return (f"**批發價**（每公斤，台北第一果菜市場最近一個月平均）：{_prices([], q)}。\n\n你自己去買會比這個貴。"
                "價格天天變，定成本時抓比平均再貴一些，颱風後或產季尾才不會虧。"), [DOCS["cost-price"]]
    ts = types_of(q, profile)
    if not ts:
        return None
    parts, ids = [], []
    for t in ts:
        s, more = _section(topic, t, profile, q)
        parts.append(s)
        ids += more
    txt = "\n\n---\n\n".join(parts)
    if topic == "cost":
        price = _prices(ts, q)
        if price:
            txt += f"\n\n**食材批發價**（每公斤，最近一個月平均）：{price}。你自己去買會比這個貴。"
            ids.append("cost-price")
        txt += f"\n\n**整個餐飲業**：{DOCS['cost-moea']['content'].split('。')[0]}。"
        ids.append("cost-moea")
        mine = _mine(profile)
        if mine:
            txt += f"\n\n{mine}"
    elif topic == "season":
        txt += "\n\n記得：淡季一樣要付固定支出，旺季先存起來。"
    elif topic == "brand":
        txt += f"\n\n**怎麼挑**：選一個你真的做得到、而且隔壁攤講不出來的。故事要是真的，客人問起來你答得出來。\n\n**客人在意什麼**：{DOCS['brand-survey']['content'].split('：', 1)[1]}所以先把味道做穩，再談故事。"
    return txt, [card_doc(t) for t in ts] + [DOCS[i] for i in dict.fromkeys(ids)]


def context(question: str, profile: Optional[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
    ts = types_of(question, profile)
    if not ts:
        return "", []
    lines = []
    for t in ts:
        lines.append(f"店種「{t['name']}」的特性：容易漏算的成本：{'；'.join(t['cost'])}。風險：{t['risk']}淡旺季：{t['season']}品牌角度：{'；'.join(t['brand'])}。")
    return "\n這種店的特性（回答要扣住這些，不要講放諸四海皆準的話）：\n" + "\n".join(lines) + f"\n寫文案時要遵守：{DOCS['brand-ad']['content']}", [card_doc(t) for t in ts]


def tip(profile: Optional[Dict[str, Any]]) -> str:
    ts = types_of("", profile)
    return f"\n\n**賣{ts[0]['name']}特別要注意**：{ts[0]['risk']}" if ts else ""
