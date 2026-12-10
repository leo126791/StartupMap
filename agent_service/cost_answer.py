"""成本顧問的數字全部由程式算好，AI 只負責講解。

answer()：問題是「哪樣最賺、賣幾份打平、漲價會怎樣、時薪多少」這幾類，直接給算好的答案。
facts()：其他成本題，把算好的數字交給 AI 參考。
"""

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from agent_service.health_numbers import normalize
from agent_service.products import apply_products, clean_products, weights
from agent_service.tools import calculate_cost_and_labor, minimum_hourly_wage

DAYS = 25
_N = r"(\d+(?:,\d{3})*(?:\.\d+)?)"
DEFAULTS = {"startup_budget": 50000, "monthly_fixed_cost": 8500, "unit_price": 480, "unit_variable_cost": 175,
            "expected_monthly_revenue": 65000, "weekly_work_hours": 28}
LABELS = {"unit_price": "售價", "unit_variable_cost": "每份成本", "monthly_fixed_cost": "每月固定支出",
          "daily_units": "每天份數", "weekly_work_hours": "每週工時", "startup_budget": "開店預算"}


def _f(v: float, d: int = 0) -> str:
    return f"{v:,.{d}f}" if d == 0 or abs(v - round(v)) >= 0.05 else f"{v:,.0f}"


def state(profile: Dict[str, Any]) -> Dict[str, Any]:
    """把創業者的資料整理成計算用的樣子"""
    p = {k: float(profile.get(k) if profile.get(k) not in (None, "") else d) for k, d in DEFAULTS.items()}
    p["daily_units"] = p["expected_monthly_revenue"] / p["unit_price"] / DAYS if p["unit_price"] > 0 else 0
    p["products"] = clean_products(profile.get("products"))
    p["estimated"] = list(profile.get("estimated_fields") or [])
    return p


def _calc(s: Dict[str, Any]) -> Dict[str, Any]:
    c = calculate_cost_and_labor(
        startup_budget=s["startup_budget"], monthly_fixed_cost=s["monthly_fixed_cost"], unit_price=s["unit_price"],
        unit_variable_cost=s["unit_variable_cost"], weekly_work_hours=s["weekly_work_hours"],
        expected_monthly_revenue=s["daily_units"] * s["unit_price"] * DAYS,
    )
    c["margin"] = s["unit_price"] - s["unit_variable_cost"]
    c["need"] = math.ceil(s["monthly_fixed_cost"] / c["margin"] / DAYS - 1e-9) if c["margin"] > 0 else None
    c["profit"] = s["daily_units"] * DAYS * c["margin"] - s["monthly_fixed_cost"]
    return c


def _products_applied(s: Dict[str, Any], items: List[Dict[str, Any]]) -> Dict[str, Any]:
    q = apply_products({"products": items})
    units = s["daily_units"]
    if items and all(i["units"] is not None for i in items):
        units = sum(i["units"] for i in items)
    return {**s, "products": items, "unit_price": q["unit_price"], "unit_variable_cost": q["unit_variable_cost"], "daily_units": units}


def find_product(text: str, items: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    hits = [p for p in items if p["name"] in text]
    hits = [p for p in hits if not any(p is not q and p["name"] in q["name"] for q in hits)]
    return hits[0] if len(hits) == 1 else None


def what_if(question: str, s: Dict[str, Any], last_user: str = "") -> Tuple[Optional[Dict[str, Any]], str, Optional[str], Optional[str]]:
    """「珍奶漲到 70 元」「租金變 4 萬」→ (新的資料, 說明, 反問, 商品名)"""
    t = normalize(question)
    items = s["products"]
    target = find_product(t, items) or find_product(last_user, items)
    name = target["name"] if target else None
    body = t.replace(name, "") if name else t
    changing = re.search(r"如果|假如|要是|假設|改|調|漲|降|變|換成|提高|便宜|貴|省|增加|減少|多賣|少賣", body)

    def pick(pat):
        m = re.search(pat, body)
        return float(m.group(1).replace(",", "")) if m else None

    to = r"[^\d，。,？?；;]{0,8}"
    fixed = pick(r"(?:租金|房租|攤位費|月租|固定支出|固定成本|固定)" + to + _N)
    units = pick(r"(?:一天|每天|每日)[^\d，。？?]{0,6}" + _N + r"\s*(?:份|杯|個|碗)") or pick(r"賣" + to + _N + r"\s*(?:份|杯|個|碗)")
    hours = pick(r"(?:一週|每週|工時)" + to + _N + r"\s*個?小時")
    cost = pick(r"成本" + to + _N)
    rest = re.sub(r"(?:租金|房租|攤位費|月租|固定支出|固定成本|固定|成本)" + to + _N, "", body)
    m = re.search(r"(?:售價|定價|價格|賣|漲|降|調|改|提高)" + to + r"(?:到|成|為|至)?\s*" + _N + r"(?!\s*(?:份|杯|個|碗|%|％|成|小時|天|萬))", rest)
    price = float(m.group(1).replace(",", "")) if m else None
    if price is not None and re.search(r"(?:漲|貴|調高|提高)\s*" + _N + r"\s*(?:元|塊)", rest) and not re.search(r"(?:到|成|為|至)\s*" + _N, rest):
        price = (target["price"] if target else s["unit_price"]) + price
    elif price is not None and re.search(r"(?:降|便宜|調低)\s*" + _N + r"\s*(?:元|塊)", rest) and not re.search(r"(?:到|成|為|至)\s*" + _N, rest):
        price = (target["price"] if target else s["unit_price"]) - price
    if price is None and cost is None and fixed is None and units is None and hours is None:
        return None, "", None, name
    if not changing and price is None and cost is None:
        return None, "", None, name

    new, says = dict(s), []
    if (price is not None or cost is not None) and len(items) > 1:
        if not target:
            return None, "", f"你有 {len(items)} 樣商品（{'、'.join(i['name'] for i in items[:6])}），要改哪一樣呢？例如：「{items[0]['name']}改成 {items[0]['price']:g} 元會怎樣」。", None
        changed = [dict(i, **({"price": price} if price is not None else {}), **({"cost": cost} if cost is not None else {})) if i["name"] == name else dict(i) for i in items]
        new = _products_applied(new, changed)
        if price is not None:
            says.append(f"{name}從 {_f(target['price'])} 元改成 {_f(price)} 元")
        if cost is not None:
            says.append(f"{name}的成本從 {_f(target['cost'])} 元改成 {_f(cost)} 元")
    else:
        if price is not None:
            says.append(f"售價從 {_f(s['unit_price'])} 元改成 {_f(price)} 元"); new["unit_price"] = price
        if cost is not None:
            says.append(f"每份成本從 {_f(s['unit_variable_cost'])} 元改成 {_f(cost)} 元"); new["unit_variable_cost"] = cost
    if fixed is not None:
        says.append(f"每月固定支出從 {_f(s['monthly_fixed_cost'])} 元改成 {_f(fixed)} 元"); new["monthly_fixed_cost"] = fixed
    if units is not None:
        says.append(f"每天賣 {_f(units)} 份"); new["daily_units"] = units
    if hours is not None:
        says.append(f"每週做 {_f(hours)} 小時"); new["weekly_work_hours"] = hours
    return new, "、".join(says), None, name


def _note(s: Dict[str, Any], used: List[str]) -> str:
    est = [LABELS[k] for k in used if k in s["estimated"]]
    return f"\n\n其中{'、'.join(est)}是暫估的，補上你自己的數字會更準。" if est else ""


def _need_text(s: Dict[str, Any], c: Dict[str, Any], name: Optional[str] = None) -> str:
    if c["margin"] <= 0:
        return f"一份賣 {_f(s['unit_price'],1)} 元、成本 {_f(s['unit_variable_cost'],1)} 元，**賣越多虧越多**，要先調高售價或降低成本。"
    many = len(s["products"]) > 1
    txt = (f"**每天要賣約 {c['need']} 份才打平**{'（所有商品加起來）' if many else ''}。\n\n"
           f"算法：{'平均' if many else ''}一份賣 {_f(s['unit_price'],1)} 元、成本 {_f(s['unit_variable_cost'],1)} 元，賺 {_f(c['margin'],1)} 元；"
           f"每月固定要付 {_f(s['monthly_fixed_cost'])} 元，一個月開 {DAYS} 天。")
    one = find_product(name, s["products"]) if name and many else None
    if one and one["price"] > one["cost"]:
        txt += f"\n\n如果只賣{one['name']}，一份賺 {_f(one['price']-one['cost'],1)} 元，每天要賣約 {math.ceil(s['monthly_fixed_cost']/(one['price']-one['cost'])/DAYS - 1e-9)} 份。"
    return txt


def answer(question: str, profile: Dict[str, Any], history: Optional[List[Dict[str, Any]]] = None) -> Optional[str]:
    s = state(profile)
    q = normalize(question)
    items = s["products"]
    last_user = next((str(m.get("content", "")) for m in reversed(history or []) if m.get("role") == "user"), "")

    # 1. 哪一樣最賺
    if re.search(r"(哪|那)(一)?(樣|個|種|款|項).{0,8}(賺|利潤|毛利|划算|主打|主力|推)|(最賺|賺最多|毛利最高|利潤最高|最不賺|最好賺)", q):
        if len(items) < 2:
            return "你目前只記了一樣商品，還沒辦法比。可以在「修改我的資料」裡加上其他商品的售價和成本，或上傳 Excel，我就能幫你排名。"
        w, est = weights(items)
        rows = sorted(zip(items, w), key=lambda t: t[0]["price"] - t[0]["cost"], reverse=True)
        best = rows[0][0]
        txt = f"**賣一份賺最多的是「{best['name']}」**，每份賺 {_f(best['price']-best['cost'],1)} 元。\n"
        for i, _ in rows[:8]:
            txt += f"\n- {i['name']}：賣 {_f(i['price'],1)} 元、成本 {_f(i['cost'],1)} 元，賺 **{_f(i['price']-i['cost'],1)} 元**（毛利率 {(i['price']-i['cost'])/i['price']*100:.0f}%）"
        if not est:
            top = max(rows, key=lambda t: (t[0]["price"] - t[0]["cost"]) * t[1])
            txt += f"\n\n再把每天賣的份數算進去，**整天賺最多的是「{top[0]['name']}」**，一天約 {_f((top[0]['price']-top[0]['cost'])*top[1])} 元。"
        else:
            txt += "\n\n這是「賣一份」的排名。告訴我每樣一天賣幾份，我就能算出哪樣整天賺最多。"
        return txt

    # 2. 假設改價格、租金、份數
    new, says, ask, name = what_if(question, s, last_user)
    if ask:
        return ask
    be = re.search(r"打平|損益|兩平|要賣幾|賣幾(份|杯|個)|至少.{0,4}賣|不賠|不虧", q)
    if new is not None:
        a, b = _calc(s), _calc(new)
        if be:
            return f"{says}的話，" + _need_text(new, b, name) + (f"\n\n（原本要 {a['need']} 份）" if a["need"] and a["need"] != b["need"] else "") + _note(s, ["monthly_fixed_cost"])
        if b["margin"] <= 0:
            return f"{says}的話，" + _need_text(new, b)
        txt = f"{says}的話：\n\n- 一份賺 **{_f(b['margin'],1)} 元**（原本 {_f(a['margin'],1)} 元）\n- 每天要賣約 **{b['need']} 份**才打平" + (f"（原本 {a['need']} 份）" if a["need"] else "")
        txt += f"\n- 以每天賣 {_f(new['daily_units'])} 份算，每月大約**{'賺' if b['profit'] >= 0 else '虧'} {_f(abs(b['profit']))} 元**（原本{'賺' if a['profit'] >= 0 else '虧'} {_f(abs(a['profit']))} 元）"
        if b["margin"] != a["margin"] and b["margin"] < a["margin"] or new["unit_price"] > s["unit_price"]:
            txt += "\n\n提醒：價格變了，買的人也可能變多或變少，這裡先當作份數不變。"
        return txt + _note(s, ["monthly_fixed_cost", "daily_units"])

    c = _calc(s)
    # 3. 打平
    if be:
        txt = _need_text(s, c, name)
        if c["need"]:
            txt += f"\n\n你預計每天賣 {_f(s['daily_units'])} 份，" + (f"比打平多 {_f(s['daily_units']-c['need'])} 份。" if s["daily_units"] >= c["need"] else f"**還差 {_f(c['need']-s['daily_units'])} 份**。")
        return txt + _note(s, ["unit_price", "unit_variable_cost", "monthly_fixed_cost", "daily_units"])
    # 4. 時薪
    if re.search(r"時薪|一小時賺|每小時賺", q):
        wage = c["profit"] / max(s["weekly_work_hours"] * 4.33, 1)
        txt = f"換算下來，你的真實時薪約 **{_f(wage)} 元**。\n\n算法：每月大約{'賺' if c['profit'] >= 0 else '虧'} {_f(abs(c['profit']))} 元，每週做 {_f(s['weekly_work_hours'])} 小時，一個月約 {_f(s['weekly_work_hours']*4.33)} 小時。"
        txt += f"\n\n最低工資是每小時 {minimum_hourly_wage()} 元，" + ("你有超過。" if wage >= minimum_hourly_wage() else "**比去打工還少**，要想辦法提高售價、壓低成本或縮短工時。")
        return txt + _note(s, ["monthly_fixed_cost", "daily_units", "weekly_work_hours"])
    # 5. 回本
    if re.search(r"回本|多久.{0,4}賺回", q):
        if c["profit"] <= 0:
            return f"照現在的數字，每月會虧約 {_f(abs(c['profit']))} 元，**還沒辦法回本**。\n\n要先賣到每天 {c['need'] or '—'} 份打平，再談回本。" + _note(s, ["daily_units", "monthly_fixed_cost"])
        return f"大約 **{s['startup_budget']/c['profit']:.1f} 個月**回本。\n\n算法：開店預算 {_f(s['startup_budget'])} 元 ÷ 每月大約賺 {_f(c['profit'])} 元（每天賣 {_f(s['daily_units'])} 份）。還沒扣掉你自己的薪水和稅。" + _note(s, ["startup_budget", "daily_units", "monthly_fixed_cost"])
    # 6. 一個月賺多少
    if re.search(r"(一個月|每月|每個月|月).{0,6}(賺|虧|賠)多少|會賺(多少|錢)?嗎?|賺不賺|能賺多少", q):
        return (f"以每天賣 {_f(s['daily_units'])} 份算，每月大約**{'賺' if c['profit'] >= 0 else '虧'} {_f(abs(c['profit']))} 元**。\n\n"
                f"算法：一份賺 {_f(c['margin'],1)} 元 × {_f(s['daily_units'])} 份 × {DAYS} 天，再扣掉每月固定 {_f(s['monthly_fixed_cost'])} 元。還沒扣掉你自己的薪水和稅。"
                + _note(s, ["unit_price", "unit_variable_cost", "monthly_fixed_cost", "daily_units"]))
    return None


def facts(profile: Dict[str, Any]) -> str:
    s = state(profile)
    c = _calc(s)
    lines = [f"{'平均' if len(s['products']) > 1 else ''}一份賣 {_f(s['unit_price'],1)} 元、成本 {_f(s['unit_variable_cost'],1)} 元、賺 {_f(c['margin'],1)} 元，毛利率 {c['gross_margin_pct']}%",
             f"每月固定支出 {_f(s['monthly_fixed_cost'])} 元，開店預算 {_f(s['startup_budget'])} 元",
             f"預計每天賣 {_f(s['daily_units'])} 份，每天要賣 {c['need']} 份才打平，每月約{'賺' if c['profit'] >= 0 else '虧'} {_f(abs(c['profit']))} 元"]
    for i in s["products"]:
        lines.append(f"商品「{i['name']}」：賣 {_f(i['price'],1)} 元、成本 {_f(i['cost'],1)} 元、賺 {_f(i['price']-i['cost'],1)} 元")
    est = [LABELS[k] for k in s["estimated"] if k in LABELS]
    if est:
        lines.append(f"其中{'、'.join(est)}是系統暫估，不是創業者自己填的")
    return "\n".join("- " + x for x in lines)


_MONEY = re.compile(_N + r"\s*(?:萬|千)?\s*(?:元|塊|份|杯|%|％|個月|小時|折)")


def drop_made_up(text: str, sources: str) -> str:
    """小模型會自己編數字：拿掉「出現了資料裡沒有的金額、份數、比例」的句子"""
    have = {float(x.replace(",", "")) for x in re.findall(_N, normalize(sources))}
    keep = []
    for s in re.findall(r"[^。！？!?\n]+[。！？!?]?|\n", text or ""):
        bad = any(not any(abs(float(m.group(1).replace(",", "")) - h) <= max(0.5, h * 0.01) for h in have) for m in _MONEY.finditer(normalize(s)))
        if not bad:
            keep.append(s)
    out = re.sub(r"\n{3,}", "\n\n", "".join(keep)).strip()
    return out if len(out) >= 12 else ""


def say_daily(text: str, profile: Dict[str, Any]) -> str:
    """AI 常把「每天要賣 16 份」講成「要賣 16 份」，差 25 倍，補回「每天」"""
    need = _calc(state(profile)).get("need")
    if not need:
        return text
    return re.sub(rf"(每天|一天|每日|天)?([^。，,；\n天日月]{{0,3}}?)((?:至少)?(?:需要|要|得|只要)?(?:至少)?賣(?:到|出|約|大約)?\s*\**{need}\**\s*(?:份|杯|個|碗))",
                  lambda m: m.group(0) if m.group(1) else f"{m.group(2)}每天{m.group(3)}", text)
