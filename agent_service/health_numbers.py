"""健檢聊天的數字由程式抓，AI 只負責聊天。

AI 很容易把「每天 10 小時」的 10 記成「每天賣 10 份」，所以：
1. extract()：工時、份數、固定支出用固定規則抓，抓到就以這個為準。
2. guard()：AI 給的數字，使用者這句話真的講過、而且講的是同一件事，才採用。
"""

import re
from typing import Any, Dict, List, Optional

_N = r"(\d+(?:,\d{3})*(?:\.\d+)?)"
_CN = {"零": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_WEEK = r"(?:一|1|每)(?:個)?(?:週|周|星期|禮拜)"
_DAY = r"(?:每天|每日|一天|1 ?天|天天|平均每天)"
_UNIT = r"(?:份|杯|個|碗|顆|支|片|盒|單|組|套|球|塊雞排)"


def _cn_value(s: str) -> Optional[float]:
    total = cur = 0
    for ch in s:
        if ch in _CN:
            cur = _CN[ch]
        elif ch in "十百千":
            total += (cur or 1) * {"十": 10, "百": 100, "千": 1000}[ch]
            cur = 0
    return float(total + cur) if total + cur > 0 else None


def normalize(text: str) -> str:
    """「十小時」→「10 小時」、「3 萬 5」→「35000」。一天、一週、一份這些是單位，不動"""
    t = re.sub(r"[０-９]", lambda m: str(ord(m.group()) - 65296), text or "")
    t = t.replace("周", "週").replace("禮拜", "星期")

    def cn(m):
        if re.match(r"一(?:天|個?週|星期|個月|份|年|杯|個(?!小時)|碗)", m.group()):
            return m.group()
        v = _cn_value(m.group(1))
        return m.group() if v is None else f"{v:g}{m.group(2)}"
    t = re.sub(r"([一二兩三四五六七八九十百千]+)(\s*(?:個?小時|天|萬|元|塊|份|杯|個|碗))", cn, t)

    t = re.sub(r"(\d+(?:\.\d+)?\s*萬)\s*([一二兩三四五六七八九])(?:千)?(?![十百千\d])", lambda m: m.group(1) + str(_CN[m.group(2)]), t)

    def wan(m):
        v = float(m.group(1)) * 10000
        tail = m.group(2)
        if tail:
            v += float(tail) * (1000 if len(tail) == 1 else 1 if len(tail) >= 4 else 0)
        return f"{v:g}" if v < 1e6 else str(int(v))
    t = re.sub(r"(\d+(?:\.\d+)?)\s*萬\s*(\d{1,4})?(?:\s*千)?(?![\d,])", wan, t)
    return re.sub(r"(\d+(?:\.\d+)?)\s*(?:千|[kK])(?![a-zA-Z])", lambda m: f"{float(m.group(1)) * 1000:g}", t)


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _hours_day(t: str) -> Optional[float]:
    m = re.search(_DAY + r"[^，。,;；\n]{0,10}?" + _N + r"\s*個?(?:小時|鐘頭)", t)
    return _num(m.group(1)) if m and _num(m.group(1)) <= 24 else None


def _days_week(t: str) -> Optional[float]:
    m = re.search(_WEEK + r"[^，。,;；\d\n休]{0,8}" + _N + r"\s*天", t)
    if m:
        return _num(m.group(1)) if 0 < _num(m.group(1)) <= 7 else None
    m = re.search(_WEEK + r"[^，。,;；\d\n]{0,4}休\s*([一二兩三1-3])", t) or re.search(r"週休\s*([一二兩三1-3])", t)
    if m:
        return 7 - (_CN.get(m.group(1)) or float(m.group(1)))
    return 7.0 if re.search(r"天天|全年無休|沒有休|不休息", t) else None


def extract(text: str, previous_user: str = "") -> Dict[str, Any]:
    """回傳 {欄位: 數字}；hours_per_day 代表只講了每天幾小時、還不知道一週幾天"""
    t, prev = normalize(text), normalize(previous_user)
    out: Dict[str, Any] = {}

    # ---- 每週工時
    week = re.search(_WEEK + r"[^，。,;；\d\n]{0,10}" + _N + r"\s*個?(?:小時|鐘頭)", t)
    hd, dw = _hours_day(t), _days_week(t)
    if week:
        out["weekly_work_hours"] = _num(week.group(1))
    elif hd and dw:
        out["weekly_work_hours"], out["_hours"] = round(hd * dw, 1), (hd, dw)
    elif hd:
        out["hours_per_day"] = hd
    else:
        only = dw or (float(m.group(1)) if (m := re.fullmatch(r"\D{0,4}([1-7])\s*天\D{0,4}", t.strip())) else None)
        before = _hours_day(prev)
        if only and before and not _days_week(prev):
            out["weekly_work_hours"], out["_hours"] = round(before * only, 1), (before, only)

    # ---- 每天賣幾份
    m = re.search(_DAY + r"[^，。,;；\d\n]{0,12}" + _N + r"\s*" + _UNIT + r"(?!小時|鐘頭)", t) or \
        re.search(_DAY + r"[^，。,;；\d\n]{0,8}賣[^，。,;；\d\n]{0,6}" + _N + r"(?!\s*(?:個?小時|鐘頭|天|元|塊))", t)
    if m and not re.search(r"至少要賣|打平", t):
        out["daily_units"] = _num(m.group(1))

    # ---- 每月固定支出：同一句裡的租金、水電、人事加起來
    total, found = 0.0, False
    for part in re.split(r"[，。,;；、\n](?!\d{3})|(?:還有|另外|以及|加上)|和(?=水|電|瓦|人)", t):
        if re.search(r"押金|保證金|裝潢|設備|頂讓|預算|資金", part):
            continue
        for m in re.finditer(r"(租金|房租|月租|攤位費|攤租|攤位|店租|場租|水電瓦斯|水電費?|水費|電費|瓦斯費?|人事費?|薪水|人力|網路費?|管理費|固定(?:支出|成本|開銷|費用)?)[^\d]{0,8}" + _N + r"(?!\s*(?:份|杯|個|天|小時|坪|%))", part):
            v = _num(m.group(2))
            daily = re.search(r"每天|一天|每日|一日|/天", part) and not re.search(r"每月|一個月|月租", part)
            total, found = total + v * (25 if daily else 1), True
    if found and total > 0:
        out["monthly_fixed_cost"] = round(total)
        out["_fixed_add"] = bool(re.match(r"\s*(還有|另外|再加|加上|對了)", text or ""))
    return out


_KW = {
    "startup_budget": r"預算|資金|準備了?|存了|存款|本錢|投入|啟動|手上",
    "unit_price": r"售價|定價|客單|價格|賣|一份|一杯|每份|元|塊",
    "unit_variable_cost": r"成本|食材|原料|包材|進貨",
    "monthly_fixed_cost": r"租|攤位|水電|瓦斯|固定|每月|一個月|人事|薪水",
    "weekly_work_hours": r"小時|鐘頭|工時",
    "daily_units": r"份|杯|碗|賣",
}


def said_numbers(text: str) -> List[float]:
    return [_num(m.group(1)) for m in re.finditer(_N, normalize(text))]


def guard(updates: Dict[str, Any], text: str, last_reply: str = "", asked: Optional[str] = None) -> Dict[str, Any]:
    """拿掉 AI 自己編的、或張冠李戴的數字"""
    t, nums, ok = normalize(text), said_numbers(text), {}
    for k, v in updates.items():
        if k not in _KW:
            ok[k] = v
            continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if not any(abs(f - n) < 0.01 for n in nums):
            continue
        follows = re.search(re.escape(f"{f:g}") + r"\s*(個?小時|鐘頭|天|份|杯|碗)", t.replace(",", ""))
        unit = follows.group(1) if follows else ""
        if unit and {"weekly_work_hours": "時頭", "daily_units": "份杯碗"}.get(k, "").find(unit[-1]) < 0:
            continue                                     # 「10 小時」不能當成 10 份、也不能當成 10 元
        if k == "weekly_work_hours" and re.search(_DAY, t) and not re.search(_WEEK, t):
            continue                                     # 只說了每天幾小時，不是每週
        if re.search(_KW[k], t) or asked == k or (last_reply and re.search(_KW[k], last_reply) and len(t) <= 14):
            ok[k] = v
    return ok


# ------------------------------------------------------------- 回話

_SLOT_KW = {
    "idea": r"想賣什麼|賣什麼", "store_type": r"店面還是|攤車還是|開店面", "city": r"縣市|哪裡擺|哪個城市",
    "startup_budget": r"預算|資金", "unit_price": r"售價|賣多少|定價|一份.{0,4}多少", "unit_variable_cost": r"成本",
    "monthly_fixed_cost": r"固定支出|固定.{0,4}錢|租金|攤位費|水電", "weekly_work_hours": r"工時|幾小時|多少時間|幾天",
    "daily_units": r"賣幾份|幾份|幾杯|賣多少份",
}
_STATUS = re.compile(r"還缺|先填|資料齊|資料.{0,4}齊|資料夠|產出.{0,4}創業地圖|JSON|這輪")


def _key(s: str) -> str:
    return re.sub(r"[^\w]", "", s)


def tidy_reply(reply: str, previous: List[str], missing: List[str]) -> str:
    """拿掉講過的話、以及「還缺什麼」的判斷（由程式接手），避免每輪都一樣"""
    said = "".join(_key(p) for p in previous)
    keep = []
    for s in re.findall(r"[^。！？!?\n]+[。！？!?]?|\n", reply or ""):
        k = _key(s)
        if not k:
            keep.append(s)
            continue
        if (len(k) >= 8 and k in said) or _STATUS.search(s):
            continue
        if s.strip()[-1] in "？?" or re.search(r"多少$|嗎$|有嗎", s.strip()):
            asks = [x for x, rx in _SLOT_KW.items() if re.search(rx, s)]
            if asks and not set(asks) & set(missing[:2]):
                continue
        keep.append(s)
    return re.sub(r"\n{3,}", "\n\n", "".join(keep)).strip()


def asks_about(reply: str, slot: str) -> bool:
    return any(re.search(_SLOT_KW[slot], s) for s in re.findall(r"[^。！!\n]+[？?]", reply))
