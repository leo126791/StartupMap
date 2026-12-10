"""
對話式創業健檢（圖 A 的「填創業健檢問卷」改成跟總顧問聊天）
聚焦：實體餐飲店面與街邊攤車

前端每次把「整段對話 + 目前已整理好的資料」送來，這裡回傳：
- reply：總顧問這一輪的回答（評估點子、提醒還沒想到的事、追問 1~2 個問題）
- profile：更新後的創業資料（欄位與原本健檢表單相同，產出創業地圖時直接沿用）
- considerations：目前累積的「還要留意的事」
- missing / ready：還缺哪些資料、是否已可產出創業地圖

有接 AI（Gemini 或 AUP）時由 AI 回答；沒接 AI 時用下方的固定追問順序，確保 demo 不會卡住。
"""

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from agent_service import cost_answer, market_answer, type_answer
from agent_service import health_numbers as hn
from agent_service.kb_updater import kb_updater
from agent_service.knowledge_base import knowledge_base
from agent_service.llm_client import llm_client
from agent_service.products import apply_products, clean_products, edit_by_text, parse_text, products_reply

# 依序要問到的資料（slot），label 顯示在右側「創業地圖草稿」
SLOTS: List[Dict[str, str]] = [
    {"key": "idea", "label": "想賣什麼"},
    {"key": "store_type", "label": "店面或攤車"},
    {"key": "city", "label": "營業縣市"},
    {"key": "startup_budget", "label": "啟動預算"},
    {"key": "unit_price", "label": "客單價"},
    {"key": "unit_variable_cost", "label": "每份食材＋包材成本"},
    {"key": "monthly_fixed_cost", "label": "每月固定支出（租金／攤位費＋水電）"},
    {"key": "weekly_work_hours", "label": "每週投入工時"},
    {"key": "daily_units", "label": "每天預計賣幾份"},
]

OPEN_DAYS_PER_MONTH = 25  # 估月營收時假設每月營業天數

CITIES = [
    "臺北市", "新北市", "桃園市", "臺中市", "臺南市", "高雄市", "基隆市", "新竹市", "嘉義市",
    "新竹縣", "苗栗縣", "彰化縣", "南投縣", "雲林縣", "嘉義縣", "屏東縣", "宜蘭縣", "花蓮縣", "臺東縣",
    "澎湖縣", "金門縣", "連江縣",
]

QUESTIONS: Dict[str, str] = {
    "idea": "先說說你的點子吧：想賣什麼？",
    "store_type": "你打算**開店面**，還是**用攤車**（夜市、市集、路邊）？在**哪個縣市**？",
    "city": "預計在**哪個縣市**營業？",
    "startup_budget": "手上準備的**啟動預算**大概多少？（例如：30 萬）",
    "unit_price": "一份賣多少錢？**每份的食材＋包材成本**大概多少？（例如：賣 80 元、成本 30 元）",
    "unit_variable_cost": "那**每份的食材＋包材成本**大概多少？",
    "monthly_fixed_cost": "**每個月固定要付的錢**大概多少？包含租金或攤位費、水電瓦斯。（例如：2 萬）",
    "weekly_work_hours": "你**每週**大概會投入幾小時？備料、營業、收攤清潔都算進去。（例如：50 小時）",
    "daily_units": "最後一題：你覺得**一天大概能賣幾份**？",
}

SYSTEM_PROMPT = """你是「創途 Startup Compass」的總顧問 Agent，正在跟一位剛有創業想法的新手聊天。
這個平台聚焦在台灣的「實體餐飲店面」與「街邊攤車／夜市／市集攤位」。

你的任務：
1. 用朋友聊天的口吻（繁體中文、白話、不打官腔）回應對方的想法：先說點子哪裡不錯，再點出最大的風險。
2. 主動提醒新手還沒想到的事。實體餐飲常見的有：地點與人流、攤位能不能合法擺、店面建物用途能不能做餐飲、
   消防安全、衛生稽查與從業人員健康檢查、油煙廢水與垃圾等環保問題、營業登記與稅籍、成本與工時。
   一次挑 1~2 個跟對方情況最相關的講，不要一次全部丟出來。
3. 每次最多追問 1~2 個問題，優先補齊「還缺的資料」清單裡最前面的項目。
4. 若要舉例參考，只講做法的「類型」（例如「很多攤商會先到週末市集試賣」），
   絕對不要編造具體的店名、人名、數據或法條條號。不確定的法規就說「要再跟主管機關確認」。
5. 回覆控制在 180 字以內，可以用 **粗體** 標重點。

你必須只輸出一個 JSON 物件，格式如下（沒提到的欄位填 null，不要猜）：
{
  "reply": "給使用者看的回覆",
  "profile_updates": {
    "idea": "想賣的東西，簡短描述",
    "brand_name": "店名（有提到才填）",
    "store_type": "店面 或 攤車",
    "city": "縣市全名，如 臺北市",
    "startup_budget": 數字（新台幣元）,
    "unit_price": 數字,
    "unit_variable_cost": 數字,
    "monthly_fixed_cost": 數字,
    "weekly_work_hours": 數字,
    "daily_units": 數字,
    "products": [{"name": "品名", "price": 售價, "cost": 每份成本, "units": 每天賣幾份或 null}]（使用者說了兩樣以上商品的售價和成本才填，否則 null）
  },
  "considerations": ["這輪提醒的事，每項 20 字內", "..."]
}"""


# =====================================================================
# 工具函式
# =====================================================================

def _is_filled(profile: Dict[str, Any], key: str) -> bool:
    v = profile.get(key)
    if v is None:
        return False
    if isinstance(v, str):
        return bool(v.strip())
    return True


def missing_slots(profile: Dict[str, Any]) -> List[str]:
    return [s["key"] for s in SLOTS if not _is_filled(profile, s["key"])]


def _parse_numbers(text: str) -> List[float]:
    """把「30 萬」「1.5萬」「80 元」「2,000」轉成數字"""
    nums: List[float] = []
    text = hn.normalize(text)
    for m in re.finditer(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(萬|千|k|K)?", text):
        val = float(m.group(1).replace(",", ""))
        unit = m.group(2)
        if unit == "萬":
            val *= 10000
        elif unit in ("千", "k", "K"):
            val *= 1000
        nums.append(val)
    return nums


def _detect_store_type(text: str) -> Optional[str]:
    if any(k in text for k in ["攤車", "餐車", "夜市", "市集", "擺攤", "攤位", "路邊", "行動"]):
        return "攤車"
    if any(k in text for k in ["店面", "開店", "開一間", "開間", "租店", "坪", "實體店", "店舖", "店鋪"]):
        return "店面"
    return None


def _detect_city(text: str) -> Optional[str]:
    t = text.replace("台", "臺")
    for c in CITIES:
        if c in t or c[:-1] in t:
            return c
    return None


def _merge(profile: Dict[str, Any], updates: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(profile)
    numeric = {"startup_budget", "unit_price", "unit_variable_cost", "monthly_fixed_cost", "weekly_work_hours", "daily_units"}
    for k, v in (updates or {}).items():
        if v is None or v == "":
            continue
        if k in numeric:
            try:
                v = float(v)
            except (TypeError, ValueError):
                continue
            if v <= 0 and k != "unit_variable_cost":
                continue
        if k == "city" and isinstance(v, str):
            v = v.replace("台", "臺")
        merged[k] = v
    return merged


def _derive_fields(profile: Dict[str, Any]) -> Dict[str, Any]:
    """補上原本健檢表單需要、但聊天不直接問的欄位"""
    p = dict(profile)
    store = p.get("store_type") or "實體"
    idea = p.get("idea") or "餐飲"
    p["industry"] = f"實體餐飲（{store}）：{idea}"
    p["channel"] = "實體店面現場銷售" if store == "店面" else "攤車現場銷售（夜市／市集／路邊）"
    if not p.get("brand_name"):
        p["brand_name"] = f"{idea}（店名未定）"
    p.setdefault("stage", "構想評估期（尚未投入資金）")
    if _is_filled(p, "daily_units") and _is_filled(p, "unit_price"):
        p["expected_monthly_revenue"] = round(float(p["daily_units"]) * float(p["unit_price"]) * OPEN_DAYS_PER_MONTH)
    return p


def _margin_text(p: Dict[str, Any]) -> Tuple[Optional[float], str]:
    try:
        price = float(p["unit_price"])
        cost = float(p["unit_variable_cost"])
    except (KeyError, TypeError, ValueError):
        return None, ""
    if price <= 0:
        return None, ""
    m = (price - cost) / price * 100
    return m, f"{m:.0f}%"


# =====================================================================
# 沒接 AI 時的固定追問流程
# =====================================================================

def _fallback_turn(user_text: str, profile: Dict[str, Any], turn_no: int = 0,
                   picked: Optional[Dict[str, Any]] = None, per_day: Optional[float] = None) -> Tuple[str, Dict[str, Any], List[str]]:
    before_missing = missing_slots(profile)
    asked = before_missing[0] if before_missing else None
    if asked is None:
        return _edit_turn(user_text, profile, turn_no, picked)
    updates: Dict[str, Any] = dict(picked or {})
    notes: List[str] = []
    comment = ""

    # 不管在問哪一題，都順便從文字裡抓店型與縣市
    st = _detect_store_type(user_text)
    city = _detect_city(user_text)
    if st and not _is_filled(profile, "store_type"):
        updates["store_type"] = st
    if city and not _is_filled(profile, "city"):
        updates["city"] = city

    nums = _parse_numbers(user_text)

    # 使用者中途改價格（例如「改賣 90 元」「售價調成 90」），先更新售價，不拿這個數字回答目前的問題
    price_fix = re.search(r"(改|調整?|漲|降)(成|到|為)?(賣|價|售價)?\s*(\d[\d,]*)\s*(元|塊)?", user_text)
    if price_fix and _is_filled(profile, "unit_price") and re.search(r"賣|價|元|塊", user_text):
        new_price = float(price_fix.group(4).replace(",", ""))
        updates["unit_price"] = new_price
        nums = []
        asked = None

    if asked == "idea":
        idea = re.sub(r"^(我)?(想要|想|打算|準備|計畫)(在|去)?", "", user_text.strip())
        core = re.sub(r"[，。！？!?、,.\s]|創業|開店|做生意|賺錢|自己|當老闆|開一間店|開間店|餐飲|吃的|東西|一個|一間|什麼|好|嗎|呢|啊|吧", "", idea)
        if len(core) < 2:
            reply = (
                "好啊！先說說**具體想賣什麼**吧，越具體我越能幫你看。\n\n"
                "例如：「想在夜市賣雞蛋糕」「想開一間 20 坪的早午餐店」「想開咖啡餐車跑市集」。"
            )
            return reply, _merge(profile, updates), notes
        updates["idea"] = idea[:40] or user_text.strip()[:40]
        comment = (
            "這個方向不錯！實體餐飲的好處是**現金流快、客人回饋直接**；"
            "但新手第一年最常卡在三件事：**地點人流、成本控管，還有開賣前的法規**（消防、衛生、環保）。我們一步一步來。"
        )
    elif asked == "store_type":
        if not updates.get("store_type"):
            comment = "我沒看出來是店面還是攤車，再跟我說一次？"
    elif asked == "city":
        if not updates.get("city"):
            comment = "我沒看出是哪個縣市，可以直接打縣市名稱，例如「臺中市」。"
    elif asked == "startup_budget" and nums:
        updates["startup_budget"] = nums[0]
    elif asked == "unit_price" and nums:
        updates["unit_price"] = nums[0]
        if len(nums) > 1:
            updates["unit_variable_cost"] = nums[1]
    elif asked == "unit_variable_cost" and nums:
        updates["unit_variable_cost"] = nums[0]
    elif asked in updates:
        pass                                  # 程式已經抓到這題的答案
    elif asked == "weekly_work_hours" and per_day:
        comment = f"每天 {per_day:g} 小時，那**一週大概做幾天**？（例如：一週 6 天）"
        return comment, _merge(profile, updates), notes
    elif asked in ("monthly_fixed_cost", "weekly_work_hours", "daily_units") and nums:
        updates[asked] = nums[0]
    elif asked and asked not in ("idea",) and not nums and not updates:
        comment = "我沒抓到數字，可以直接給我一個大概的數字嗎？抓個範圍也可以。"

    new_profile = _merge(profile, updates)
    store = new_profile.get("store_type")

    # 依這輪補到的資料給評語與提醒
    if "store_type" in updates:
        if store == "攤車":
            comment += (
                "\n\n攤車最常踩的雷是**擺的地方能不能合法擺**：夜市、市集通常要向管理單位申請攤位，"
                "路邊自己擺可能被開罰。另外**瓦斯安全、油煙和廢水**怎麼處理，也要先想好。"
            )
            notes += ["確認擺攤地點是否合法", "瓦斯與用火安全", "油煙、廢水、垃圾處理"]
        else:
            comment += (
                "\n\n店面最常踩的雷是**簽約後才發現那間房子不能做餐飲**：建物用途、消防設備、排油煙和廢水，"
                "簽租約前就要問清楚。"
            )
            notes += ["簽約前確認建物可做餐飲", "消防設備與安檢", "排油煙與廢水處理"]
        notes.append("衛生稽查與從業人員健康檢查")
    if "startup_budget" in updates:
        b = updates["startup_budget"]
        if store == "店面" and b < 500000:
            comment += f"\n\n預算 {b/10000:.0f} 萬開店面**可能偏緊**，押金、裝潢、設備加起來常常就要好幾十萬，建議先列一張開店清單逐項估價。"
            notes.append("列開店清單逐項估價")
        elif store == "攤車" and b < 100000:
            comment += f"\n\n預算 {b/10000:.0f} 萬做攤車**偏緊**，車體、設備、首批食材都要算進去，可以考慮先租攤車或到市集試賣。"
            notes.append("考慮先租攤車或市集試賣")
        else:
            comment += f"\n\n預算 {b/10000:.0f} 萬記下來了，記得**留 3 個月的周轉金**，不要全部花在開幕前。"
            notes.append("保留 3 個月周轉金")
    if "unit_variable_cost" in updates or ("unit_price" in updates and _is_filled(new_profile, "unit_variable_cost")):
        m, mtxt = _margin_text(new_profile)
        if m is not None:
            if m <= 0:
                comment += (
                    f"\n\n注意！每份成本已經**高於或等於售價**（毛利率 {mtxt}），**賣越多虧越多**。"
                    "要先調高售價、換便宜一點的材料或改做加購組合，再往下算。想改價格的話，直接跟我說「改賣 ○○ 元」。"
                )
                notes.append("售價低於成本，先調整定價")
            elif m < 50:
                comment += f"\n\n每份毛利率約 **{mtxt}**，扣掉租金和人力可能不好賺。可以想想**提高客單價或做加購組合**。"
                notes.append("毛利偏低，檢討定價")
            else:
                comment += f"\n\n每份毛利率約 **{mtxt}**，還不錯。"
    if "monthly_fixed_cost" in updates and _is_filled(new_profile, "unit_price") and _is_filled(new_profile, "unit_variable_cost"):
        unit_margin = float(new_profile["unit_price"]) - float(new_profile["unit_variable_cost"])
        if unit_margin > 0:
            bep_daily = updates["monthly_fixed_cost"] / unit_margin / OPEN_DAYS_PER_MONTH
            comment += f"\n\n以每月營業 {OPEN_DAYS_PER_MONTH} 天算，**每天至少要賣約 {math.ceil(bep_daily)} 份**才打平固定支出。"
    if "daily_units" in updates:
        p2 = _derive_fields(new_profile)
        rev = p2.get("expected_monthly_revenue")
        if rev:
            comment += f"\n\n這樣估月營收約 **NT${rev:,.0f}**（以每月營業 {OPEN_DAYS_PER_MONTH} 天算）。右邊有你的真實時薪試算，可以看看合不合理。"
        notes.append("月營收超過門檻要辦稅籍")

    remaining = missing_slots(new_profile)
    if remaining:
        nxt = remaining[0]
        q = QUESTIONS[nxt]
        if nxt == "store_type" and _is_filled(new_profile, "city"):
            q = "你打算**開店面**，還是**用攤車**（夜市、市集、路邊）？"
        if nxt == "city" and _is_filled(new_profile, "store_type"):
            q = QUESTIONS["city"]
        reply = (comment.strip() + "\n\n" + q).strip()
    else:
        reply = (
            comment.strip()
            + "\n\n資料夠了！按右邊的「**產出我的創業地圖**」，我會請成本、財稅、法規、行銷四位專家幫你排出開賣前的必辦清單。"
        ).strip()

    return reply, new_profile, notes



EDIT_KEYWORDS: List[Tuple[str, str]] = [
    ("startup_budget", r"預算|資金|啟動"),
    ("unit_price", r"售價|客單|定價|價格|一份賣|賣\s*\d"),
    ("unit_variable_cost", r"成本|食材|原料|包材"),
    ("monthly_fixed_cost", r"租金|房租|攤位費|固定|水電"),
    ("weekly_work_hours", r"工時|小時|每週|一週"),
    ("daily_units", r"一天|每天|每日|賣幾份|份/天|份／天"),
]

DEMO_TIPS: Dict[str, List[str]] = {
    "攤車": [
        "攤車開賣前，先確認**擺攤地點有沒有合法許可**，夜市、市集通常要向管理單位申請攤位。",
        "記得**瓦斯鋼瓶要在檢驗期限內**，攤位也最好備一支滅火器。",
        "你和幫忙的人都要先做**食品從業人員健康檢查**，之後每年一次。",
        "油煙、廢水和垃圾怎麼處理要先想好，夜市周邊住戶的檢舉是攤商常見的麻煩。",
    ],
    "店面": [
        "簽租約前，先查這間店面的**使用執照與使用類組**，確認能不能做餐飲。",
        "開幕前先問所在地消防局，店面**要設哪些消防設備、多久檢修申報一次**。",
        "你和員工都要先做**食品從業人員健康檢查**，之後每年一次。",
        "排油煙和廚房廢水要在裝潢時就規劃好，事後補做通常更貴。",
    ],
}


def _edit_turn(user_text: str, profile: Dict[str, Any], turn_no: int, picked: Optional[Dict[str, Any]] = None) -> Tuple[str, Dict[str, Any], List[str]]:
    """資料都齊了之後：讓使用者用一句話調整數字或店型；聽不懂的話給一則新的提醒，不重複同一句"""
    updates: Dict[str, Any] = {}
    st = _detect_store_type(user_text)
    city = _detect_city(user_text)
    if st and st != profile.get("store_type"):
        updates["store_type"] = st
    if city and city != profile.get("city"):
        updates["city"] = city

    nums = _parse_numbers(user_text)
    hits = []
    for key, pat in EDIT_KEYWORDS:
        m = re.search(pat, user_text)
        if m:
            hits.append((m.start(), key))
    hits.sort()
    for (_, key), val in zip(hits, nums):
        updates[key] = val
    if picked:
        # 這句話講的是工時、份數或固定支出，以程式抓到的為準
        updates = {k: v for k, v in updates.items() if k in ("store_type", "city", "startup_budget")} | picked

    new_profile = _merge(profile, updates)
    store = new_profile.get("store_type") or "店面"

    if updates:
        labels = {s["key"]: s["label"] for s in SLOTS}
        changed = []
        for k, v in updates.items():
            shown = f"{v:,.0f}" if isinstance(v, float) else v
            changed.append(f"{labels.get(k, k)} → **{shown}**")
        reply = "好，幫你改好了：" + "、".join(changed) + "。右邊的試算已經跟著更新。"
        m, mtxt = _margin_text(new_profile)
        if m is not None and m < 50:
            reply += f"\n\n毛利率現在約 **{mtxt}**，扣掉租金和人力可能不好賺，要留意定價。"
        reply += "\n\n還想調整別的就直接說，沒問題的話按右邊「**產出我的創業地圖**」。"
        return reply, new_profile, []

    tips = DEMO_TIPS.get(store, DEMO_TIPS["店面"])
    tip = tips[turn_no % len(tips)]
    reply = (
        "（目前是示範模式，還沒接上 AI，所以我只聽得懂「改數字」或「改店型」這類指令。）\n\n"
        f"趁這個機會提醒你一件事：{tip}\n\n"
        "想調整的話可以直接說，例如「預算改成 20 萬」「一天賣 100 份」「改成攤車」。"
        "資料已經齊了，隨時可以按右邊「**產出我的創業地圖**」。"
    )
    return reply, new_profile, []


def _products_turn(user_text: str, profile: Dict[str, Any], lead: str) -> Tuple[str, Dict[str, Any], List[str]]:
    """沒接 AI 時，這一輪在講商品表：先回應商品，再接著問下一題"""
    updates = {"store_type": _detect_store_type(user_text), "city": _detect_city(user_text)}
    new_profile = dict(profile)
    for k, v in updates.items():
        if v and not _is_filled(new_profile, k):
            new_profile[k] = v
    if not _is_filled(new_profile, "idea"):
        new_profile["idea"] = "、".join(p["name"] for p in new_profile["products"])[:40]
    remaining = missing_slots(new_profile)
    tail = QUESTIONS[remaining[0]] if remaining else "資料夠了！按右邊的「**產出我的創業地圖**」就可以了。"
    if remaining and remaining[0] == "daily_units":
        tail = "最後一題：這些商品加起來，**一天總共大概能賣幾份**？"
    return f"{lead}\n\n{tail}", new_profile, []


# =====================================================================
# 主流程
# =====================================================================

def _transcript(messages: List[Dict[str, str]]) -> str:
    lines = []
    for m in messages[-12:]:
        who = "使用者" if m.get("role") == "user" else "總顧問"
        lines.append(f"{who}：{m.get('content', '')}")
    return "\n".join(lines)


def _live_reply(reply, before, after, last_replies, remaining, hours, per_day, product_msg) -> str:
    """AI 負責聊天；記了什麼數字、下一題問什麼，由程式寫，才不會跟右邊的資料對不起來"""
    parts: List[str] = []
    if product_msg:
        parts.append(product_msg)
    skip = {"unit_price", "unit_variable_cost"} if product_msg else set()
    labels = {"startup_budget": ("開店預算", "元"), "unit_price": ("售價", "元"), "unit_variable_cost": ("每份成本", "元"),
              "monthly_fixed_cost": ("每月固定支出", "元"), "weekly_work_hours": ("每週工時", "小時"), "daily_units": ("每天", "份")}
    got = []
    for k, (name, unit) in labels.items():
        if k in skip or after.get(k) is None or after.get(k) == before.get(k):
            continue
        txt = f"{name} **{float(after[k]):,.0f} {unit}**"
        if k == "weekly_work_hours" and hours:
            txt = f"每天 {hours[0]:g} 小時 × 一週 {hours[1]:g} 天 = {txt}"
        got.append(txt)
    if got:
        parts.append("記下來了：" + "、".join(got) + "。")
    body = hn.tidy_reply(reply, last_replies, remaining)
    if body:
        parts.append(body)
    if per_day and not hours and "weekly_work_hours" in remaining:
        parts.append(f"每天 {per_day:g} 小時，那**一週大概做幾天**？")
    elif remaining:
        if not hn.asks_about(body, remaining[0]):
            q = QUESTIONS[remaining[0]]
            if remaining[0] == "unit_price" and _is_filled(after, "unit_variable_cost"):
                q = "一份大概**賣多少錢**？"
            parts.append(q)
    else:
        parts.append("資料齊了！按右邊的「**產出我的創業地圖**」就可以了，想改數字也可以直接跟我說。")
    return "\n\n".join(parts)


_SOURCE_RULES = [
    (r"合法擺|攤販許可|申請攤位|路邊|攤位許可", "legal-005"), (r"使用執照|使用類組|建物|不能做餐飲|租約", "legal-007"),
    (r"瓦斯|鋼瓶|用火", "legal-009"), (r"消防|滅火器", "legal-008"), (r"健康檢查|衛生稽查|衛生", "legal-010"),
    (r"油煙|廢水|垃圾", "legal-011"), (r"稅籍|國稅局|發票|營業稅", "tax-001"), (r"登錄|非登不可", "legal-001"), (r"貸款|補助", "subsidy-001"),
    (r"毛利|打平|損益|時薪|月營收|回本", "cost-001"),
]


def _sources(reply: str, market: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """這一輪的回覆根據什麼：講到法規就附官方資料，其他就是使用者自己說的話"""
    out = [market_answer.cite(d) for d in market or []]
    docs = {d["id"]: d for d in knowledge_base.docs}
    for rx, i in _SOURCE_RULES:
        if i in docs and re.search(rx, reply) and len(out) < 3:
            d = docs[i]
            out.append({"title": d["title"], "agency": d["agency"], "law_article": d["law_article"], "official_url": d["official_url"], **kb_updater.annotate(d)})
    return out or [dict(market_answer.yours(), title="你剛剛說的內容", law_article="這一輪沒有引用外部資料")]


async def onboarding_chat_turn(
    messages: List[Dict[str, str]],
    profile: Dict[str, Any],
    considerations: List[str],
) -> Dict[str, Any]:
    profile = dict(profile or {})
    considerations = list(considerations or [])
    user_text = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")

    live = False
    reply: Optional[str] = None
    new_notes: List[str] = []
    said = [m.get("content", "") for m in messages if m.get("role") == "user"]
    last_replies = [m.get("content", "") for m in messages if m.get("role") != "user"]
    missing_before = missing_slots(profile)
    asked = missing_before[0] if missing_before else None

    # 工時、份數、固定支出由程式直接抓，AI 不能改
    picked = hn.extract(user_text, said[-2] if len(said) > 1 else "")
    hours, fixed_add = picked.pop("_hours", None), picked.pop("_fixed_add", False)
    per_day = picked.pop("hours_per_day", None)
    if fixed_add and _is_filled(profile, "monthly_fixed_cost"):
        picked["monthly_fixed_cost"] += float(profile["monthly_fixed_cost"])
    before = dict(profile)

    # 商品表：一句話講了好幾樣，或指名改其中一樣，先用固定規則記下來
    products = clean_products(profile.get("products"))
    product_lead = ""
    product_ask = None
    spoken = parse_text(user_text)
    if spoken:
        by_name = {p["name"]: p for p in products}
        for p in spoken:
            old = by_name.get(p["name"])
            by_name[p["name"]] = dict(p, units=old["units"]) if old and p["units"] is None else p
        profile = apply_products({**profile, "products": list(by_name.values())})
        product_lead = products_reply(profile)
    elif len(products) > 1:
        edited, msg = edit_by_text(user_text, products)
        if edited:
            profile = apply_products({**profile, "products": edited})
            product_lead = msg
        else:
            product_ask = msg
    products = clean_products(profile.get("products"))
    locked = {k: profile.get(k) for k in ("unit_price", "unit_variable_cost", "daily_units")}
    new_profile = profile

    if llm_client.is_live_ready():
        miss = missing_slots(profile)
        miss_labels = [s["label"] for s in SLOTS if s["key"] in miss]
        user_prompt = (
            f"目前已整理的資料：{ {k: v for k, v in profile.items() if k in {s['key'] for s in SLOTS} | {'brand_name'}} }\n"
            + (f"商品表（已記好，平均售價與成本由系統換算，不要自己重算或填 unit_price、unit_variable_cost）：{products}\n" if len(products) > 1 else "")
            + f"還缺的資料（依優先順序）：{miss_labels or '無，已可產出創業地圖'}\n"
            f"已經提醒過的事（不要重複）：{considerations}\n\n"
            f"對話紀錄：\n{_transcript(messages)}\n\n"
            "請依規定輸出 JSON。若資料已齊全，reply 最後請提醒使用者按右邊「產出我的創業地圖」。"
        )
        raw = await llm_client.chat(SYSTEM_PROMPT, user_prompt, temperature=0.4, expect_json=True)
        data = llm_client.parse_json_safely(raw)
        if data and isinstance(data.get("reply"), str) and data["reply"].strip():
            live = True
            reply = data["reply"].strip()
            pu = dict(data["profile_updates"]) if isinstance(data.get("profile_updates"), dict) else {}
            ai_items = clean_products(pu.pop("products", None))
            new_profile = _merge(profile, hn.guard(pu, user_text, last_replies[-1] if last_replies else "", asked))
            # AI 抓到的商品，數字必須真的出現在使用者講過的話裡才採用
            said = {n for m in messages if m.get("role") == "user" for n in _parse_numbers(m.get("content", ""))}
            ai_items = [p for p in ai_items if p["price"] in said and p["cost"] in said]
            for p in ai_items:
                if p["units"] not in said:
                    p["units"] = None
            if len(products) < 2 and len(ai_items) > 1:
                new_profile["products"] = ai_items
            new_notes = [str(n) for n in (data.get("considerations") or []) if n]

    if reply is None:
        turn_no = sum(1 for m in messages if m.get("role") == "user")
        if product_lead:
            reply, new_profile, new_notes = _products_turn(user_text, profile, product_lead)
        elif product_ask:
            reply, new_profile, new_notes = product_ask, profile, []
        else:
            reply, new_profile, new_notes = _fallback_turn(user_text, profile, turn_no, picked, per_day)

    # 一天總共幾份：有商品表時交給下面按比例分，其他的直接寫入
    new_profile = _merge(new_profile, picked)

    # 有商品表時，平均售價與成本以商品表為準；使用者另外講的「一天總共幾份」照他說的
    if clean_products(new_profile.get("products")):
        total = new_profile.get("daily_units")
        changed = total if total and total != locked["daily_units"] else None
        new_profile = apply_products(new_profile, changed)

    # 店型是從問卷帶進來時，對話中不會再觸發店型提醒，這裡補上
    if not considerations:
        store_now = (new_profile or {}).get("store_type")
        if store_now == "攤車":
            new_notes = ["確認擺攤地點是否合法", "瓦斯與用火安全", "油煙、廢水、垃圾處理", "衛生稽查與從業人員健康檢查"] + new_notes
        elif store_now == "店面":
            new_notes = ["簽約前確認建物可做餐飲", "消防設備與安檢", "排油煙與廢水處理", "衛生稽查與從業人員健康檢查"] + new_notes

    for n in new_notes:
        if n not in considerations:
            considerations.append(n)

    full_profile = _derive_fields(new_profile)
    m_now, _ = _margin_text(full_profile)
    if m_now is not None and m_now > 0:
        considerations = [c for c in considerations if c != "售價低於成本，先調整定價"]
    remaining = missing_slots(full_profile)
    if live:
        # AI 講的金額、比例，使用者沒說過、資料也沒有的，整句拿掉
        known = "\n".join([m.get("content", "") for m in messages if m.get("role") == "user"]) + f"\n{full_profile}\n"
        if all(_is_filled(full_profile, k) for k in ("unit_price", "unit_variable_cost", "monthly_fixed_cost", "daily_units")):
            known += cost_answer.facts(full_profile)
        reply = cost_answer.drop_made_up(reply, known)
        reply = _live_reply(reply, before, full_profile, last_replies, remaining, hours, per_day, product_lead or product_ask)
    market = market_answer.answer(user_text, full_profile)
    if not market and not re.search(r"\d", user_text):
        market = type_answer.answer(user_text, full_profile, live=live)
    if market:
        ask = QUESTIONS[remaining[0]] if remaining else "資料齊了，可以按右邊的「**產出我的創業地圖**」。"
        reply = market[0] + "\n\n---\n\n回到你的健檢，" + ask
    return {
        "reply": reply,
        "sources": _sources(reply, market[1] if market else None),
        "profile": full_profile,
        "considerations": considerations[-12:],
        "slots": [
            {"key": s["key"], "label": s["label"], "value": full_profile.get(s["key"]), "done": s["key"] not in remaining}
            for s in SLOTS
        ],
        "missing": remaining,
        "ready": not remaining,
        "live_ai": live,
        "engine": llm_client.get_status(),
    }
