"""行銷題：貼文、標語、店名、優惠活動。

小模型寫文案會自己編優惠（前 50 名送）和承諾（油每天換），老闆照貼就可能是不實廣告。
所以 AI 只負責寫吸引人的那幾句，程式負責三件事：
1. 沒問排程就不附排程  2. 老闆沒說過的優惠、承諾拿掉，改成請老闆自己填  3. 提醒貼出去前要確認的地方
優惠活動題不靠 AI，直接用老闆自己的售價和成本算。
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from agent_service import type_answer
from agent_service.llm_client import llm_client
from agent_service.market_answer import DOCS

_ASK = r"幫我|幫忙|請|給我|可以|想要?|寫|取|設計|擬|來|改"
_POST = r"貼文|文案|ig|限動|限時動態|脆文|threads|臉書文|開幕文"
_SLOGAN = r"標語|slogan|口號|招牌.{0,3}(一句|怎麼寫|的話)"
_NAME = r"店名|品牌名|(取|想).{0,4}名字?"
_DEAL = r"(優惠|促銷|折扣|集點|開幕活動).{0,10}(什麼|甚麼|怎麼|如何|哪些|建議|點子|想法|比較好|辦|做|設計)|(辦|做|想|設計|規劃|有什麼|有哪些).{0,8}(優惠|促銷|折扣|集點|開幕活動)|(辦|設計|規劃).{0,4}(什麼|哪些|甚麼)?活動|開幕.{0,6}活動"
_PLAN = r"排程|時程|行事曆|幾天前|什麼時候開始|預熱|步驟|計畫"

_PLAN_TALK = r"備註|開[賣幕]前|第\s*\d+\s*[~～天]|reels|試吃員|置頂|排程|倒數|冷啟動"
_OFFER = r"送|折|免費|優惠|限量|限定|前\s*\d+\s*[名位]|半價|買一|贈|抽獎|集點|特價|領"
_CLAIM = r"每天|每日|天天|日期牌|獨家|祖傳|秘方|秘製|百年|老字號|產地|產區|高海拔|莊園|無添加|零添加|有機|小農|直送|全台|第一名|冠軍|唯一|保證|安心|健康|養生|最好吃|最強|得獎|網友|評價|認證|主廚"
_MILD = r"現煮|現炸|現做|現熬|現烤|現切|現沖|手工|手作|手桿|手擀|自製|新鮮|慢火|慢熬|熬煮|當季"
_NUM = r"\d+(?:\.\d+)?"


def kind(question: str) -> str:
    q = re.sub(r"\s+", "", question or "").lower()
    if re.search(_PLAN, q):
        return ""
    if re.search(_POST, q) and re.search(_ASK, q) and not re.search(type_answer._NOT_MINE.replace("|保險", ""), q):
        return "post"
    if re.search(type_answer._NOT_MINE, q):
        return ""
    if re.search(_SLOGAN, q):
        return "slogan"
    if re.search(_NAME, q) and re.search(r"幫我|給我|推薦|建議|想|取", q):
        return "name"
    return "deal" if re.search(_DEAL, q) else ""


def _said(question: str, profile: Dict[str, Any], history: Optional[List[Dict[str, Any]]]) -> str:
    """老闆自己講過的話，只有這裡出現過的優惠和特色才能寫"""
    mine = [question, str(profile.get("idea") or ""), str(profile.get("brand_name") or ""), str(profile.get("city") or "")]
    mine += [str(i.get("name", "")) for i in profile.get("products") or []]
    mine += [str(m.get("content", "")) for m in history or [] if m.get("role") == "user"]
    return "\n".join(mine)


def _bad(sentence: str, said: str) -> bool:
    s = sentence.lower()
    if re.search(_PLAN_TALK, s):
        return True
    if re.search(_OFFER, s) and not re.search(r"送|折|免費|優惠|限量|前\s*\d+|半價|買一|贈|抽|集點|特價", said):
        return True
    if any(w.strip() not in said for w in re.findall(r"送(?:你|您|上|一份|一杯)?(\S{2})", s)):   # 老闆說送紅茶，不能寫成送小菜
        return True
    if any(w not in said for w in re.findall(_CLAIM, s)):
        return True
    return any(n not in re.findall(_NUM, said) for n in re.findall(_NUM, s))


def guard(text: str, said: str) -> str:
    text = re.sub(r"[（(【]?\s*備註[\s\S]*$", "", text or "")
    keep = [s for s in re.findall(r"[^。！？!?～\n]+[。！？!?～]*|\n", text) if not _bad(s, said)]
    return re.sub(r"\n{2,}", "\n", "".join(keep)).strip(" \n「」\"")


def _what(profile: Dict[str, Any]) -> str:
    names = [str(i.get("name", "")) for i in profile.get("products") or [] if i.get("name")]
    return str(profile.get("idea") or "").strip() or "、".join(names[:2]) or "我們的招牌"


async def _ai(task: str, profile: Dict[str, Any], question: str, history_block: str, temp: float = 0.5) -> str:
    out = await llm_client.chat(
        "你是台灣小吃店老闆的文案助手，用台灣人平常講話的口氣寫繁體中文。只寫使用者要的東西，不加說明、備註或排程。"
        "不可以自己編優惠、贈品、名額、日期、產地、獲獎，也不可以替老闆保證（例如每天換油、獨家配方）。",
        f"店：賣{_what(profile)}（{profile.get('store_type') or profile.get('channel') or ''}）{('，店名「' + profile['brand_name'] + '」') if profile.get('brand_name') else ''}\n"
        f"之前的對話：{history_block or '無'}\n老闆說：{question}\n{task}", temperature=temp)
    return (out or "").strip()


async def _post(q: str, p: Dict[str, Any], said: str, hist: str) -> str:
    what = _what(p)
    body = guard(await _ai(f"寫一段 IG 貼文，60 字內，描述{what}的口感、香味或吃的時機，讓人想來吃。只寫貼文本身。", p, q, hist), said)
    if len(body) < 15:
        body = f"{what}要開賣了！下班、放學、嘴饞的時候，來找我們吃一份。"
    brand = re.sub(r"\s", "", str(p.get("brand_name") or ""))
    brand = "" if "未定" in brand else brand   # 還沒取店名，就不要放進 hashtag
    tag = " ".join(dict.fromkeys(f"#{t}" for t in [brand, re.sub(r"\W", "", what)[:10], re.sub(r"\W", "", str(p.get('city') or '')) + "美食"] if t))
    given = next((c.strip() for c in re.split(r"[，,。！!\n]", q) if re.search(r"送|折|優惠|免費|半價|買一", c) and not re.search(r"幫我|寫|什麼|怎麼", c)), "")
    offer = (f"\n🎁 {given}" if given not in body else "") if given else "\n🎁 開幕優惠：（填你真的要給的，沒有就刪掉這行）"
    txt = f"{body}\n\n📍 （填地址或夜市攤位）\n🕐 （填開賣日期和營業時間）{offer}\n\n{tag}"
    mild = list(dict.fromkeys(w for w in re.findall(_MILD, body) if w not in said))
    check = f"貼文寫到「{'、'.join(mild)}」，你真的這樣做再留著，不然會變成不實廣告。" if mild else "括號裡的資料填好再發，沒有的就整行刪掉。"
    return f"{txt}\n\n---\n\n**發文前確認**：{check}"


async def _slogan(q: str, p: Dict[str, Any], said: str, hist: str) -> str:
    n = 1 if re.search(r"一句|1句", q) else 3
    raw = await _ai(f"寫 {max(n, 3)} 句招牌標語，每句 15 字內，一行一句，不要編號。", p, q, hist, 0.7)
    got = []
    for line in re.split(r"\n", raw):
        s = re.sub(r"^[\s\d.、\-*•]+", "", line).strip(" 「」\"*")
        s = re.split(r"[（(]", s)[0].strip(" 「」")
        if 4 <= len(s) <= 20 and not _bad(s, said) and not re.search(r"[：:]", s) and s not in got:
            got.append(s)
    got = (got + [f"想吃{_what(p)}，就來這裡。"])[:n] if not got else got[:n]
    return "\n".join(f"**「{s}」**" for s in got)


async def _name(q: str, p: Dict[str, Any], said: str, hist: str) -> str:
    raw = await _ai("想 5 個店名，每個 2～6 個字，一行一個，只寫店名，不要編號和解釋。", p, q, hist, 0.8)
    got = []
    for line in re.split(r"[\n、]", raw):
        s = re.sub(r"^[\s\d.、\-*•]+", "", line)
        s = re.split(r"[（(：:—\-]", s)[0].strip(" 「」\"*。")
        if not re.search(r"[，,！？!?]|店名|建議|排程|以下", s) and 2 <= len(s) <= 7 and not _bad(s, said) and s not in got:
            got.append(s)
    what = re.sub(r"\W", "", _what(p))[:4]
    for s in (f"巷口{what}", f"阿暖{what}", f"日日{what}"):
        if len(got) < 3:
            got.append(s)
    return ("**可以考慮這 3 個**\n\n" + "\n".join(f"{i}. **{s}**" for i, s in enumerate(got[:3], 1))
            + "\n\n**挑之前**：唸出來給朋友聽，聽一次就寫得出來的比較好記。決定之前，先上 Google 地圖和智慧局的商標查詢看看有沒有人用了。")


def _deal(p: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
    txt = ("**開幕活動挑一個就好，太多客人記不住**\n\n"
           "1. **第二份便宜一點**：客人會揪朋友來，一次多賣一份。\n"
           "2. **送成本低的小東西**：例如加一份配料或小份試吃，比直接打折省。\n"
           "3. **集點卡**：例如集滿幾點換一份，把第一次來的客人帶回來第二次。")
    est = p.get("estimated_fields") or []
    try:
        price, cost = float(p.get("unit_price") or 0), float(p.get("unit_variable_cost") or 0)
    except (TypeError, ValueError):
        price = cost = 0
    if price > cost > 0 and "unit_price" not in est and "unit_variable_cost" not in est:
        off, two, both = price * .9 - cost, price * 1.5 - cost * 2, price - cost * 2
        g = lambda v: f"賺 {v:g} 元" if v > 0 else f"虧 {-v:g} 元" if v < 0 else "沒賺沒賠"
        txt += (f"\n\n**先看你賠不賠得起**（一份賣 {price:g} 元、成本 {cost:g} 元，原價一份賺 {price - cost:g} 元）\n\n"
                f"- 打 9 折：一份{g(round(off, 1))}\n- 第二份半價：兩份共{g(round(two, 1))}\n- 買一送一：兩份共{g(round(both, 1))}"
                + "\n\n這還沒扣攤位費、水電和你的工錢。")
    txt += "\n\n**公告時要寫清楚**：哪幾天、送完為止還是每人一份。\n\n**不要做**：用優惠或贈品換五星評論，違反 Google 的規定，評論可能被刪。"
    return txt, [DOCS["brand-review"]]


def _cards(question: str, p: Dict[str, Any]) -> List[Dict[str, Any]]:
    """先看老闆開什麼店；「送紅茶」的紅茶只是贈品，不能當成賣飲料"""
    return type_answer.types_of("", p) or type_answer.types_of(question, p)


async def answer(question: str, original: str, profile: Optional[Dict[str, Any]], history: Optional[List[Dict[str, Any]]] = None,
                 history_block: str = "") -> Optional[Tuple[str, List[Dict[str, Any]]]]:
    p, k = profile or {}, kind(question)
    if not k:
        return None
    if k == "deal":
        txt, docs = _deal(p)
        return txt, docs + [type_answer.card_doc(t) for t in _cards(original, p)]
    said = _said(original, p, history)
    fn = {"post": _post, "slogan": _slogan, "name": _name}[k]
    txt = await fn(original, p, said, history_block)
    docs = [type_answer.card_doc(t) for t in _cards(original, p)]
    return txt, docs + ([DOCS["brand-ad"]] if k != "name" else [])
