"""
新用戶引導問卷（圖 A：登入後、進儀表板前）
3 段問題 → 整理成創業資料 → 產出「雛形儀表板」

問卷沒問到的數字（客單價、成本、固定支出、每天賣幾份）先用保守暫估值，
並記在 profile["estimated_fields"]，之後在對話健檢裡會被當成「還沒聊到」重新問。
"""

from typing import Any, Dict, List, Optional

OPEN_DAYS_PER_MONTH = 25

BUDGET_MAP = {
    "10 萬以下": 80000,
    "10～30 萬": 200000,
    "30～100 萬": 600000,
    "100 萬以上": 1500000,
}

DEADLINE_SCALE = {
    "3 個月內": 1.0,
    "半年內": 2.0,
    "一年內": 3.0,
    "還不確定": 2.0,
}

PRIORITY_LABELS = [
    "點子可不可行", "成本和定價", "證照登記", "稅和發票",
    "地點和租店面", "品牌行銷", "補助貸款", "找真人顧問",
]


def _store_type(sell_mode: str) -> Optional[str]:
    if not sell_mode:
        return None
    if "店面" in sell_mode:
        return "店面"
    if any(k in sell_mode for k in ["攤", "夜市", "市集", "餐車"]):
        return "攤車"
    return None


def build_profile_from_welcome(ans: Dict[str, Any]) -> Dict[str, Any]:
    store = _store_type(ans.get("sell_mode", ""))
    is_stall = store == "攤車"
    food_type = (ans.get("food_type") or "").strip()
    idea_text = (ans.get("idea_text") or "").strip()
    idea = idea_text or food_type or "餐飲"

    estimated: List[str] = []

    budget = BUDGET_MAP.get(ans.get("budget", ""))
    if budget is None:
        budget = 150000 if is_stall else 800000
        estimated.append("startup_budget")

    time_commit = ans.get("time_commit", "")
    if time_commit == "全職":
        hours = 60 if not is_stall else 50
    elif "兼職" in time_commit:
        hours = 25
    else:
        hours = 45
        estimated.append("weekly_work_hours")

    unit_price = 80 if is_stall else 180
    daily_units = 80 if is_stall else 60
    estimated += ["unit_price", "unit_variable_cost", "monthly_fixed_cost", "daily_units"]

    store_label = store or "店型未定"
    return {
        "brand_name": f"{idea}（店名未定）",
        "idea": idea,
        "store_type": store,
        "venue_type": (
            "移動餐車／路邊流動攤" if "餐車" in ans.get("sell_mode", "")
            else "市集／商圈固定攤位" if is_stall
            else "有門市的實體店面（一樓／街邊店）" if store == "店面"
            else ""
        ),
        "industry": f"實體餐飲（{store_label}{'・餐車' if '餐車' in ans.get('sell_mode', '') else ''}）：{idea}",
        "channel": "實體店面現場銷售" if store == "店面" else ("攤車現場銷售（夜市／市集／活動）" if is_stall else "實體餐飲（店型未定）"),
        "city": ans.get("city") or "",
        "stage": ans.get("stage") or "只有想法",
        "startup_budget": budget,
        "monthly_fixed_cost": 15000 if is_stall else 60000,
        "unit_price": unit_price,
        "unit_variable_cost": round(unit_price * 0.35),
        "daily_units": daily_units,
        "expected_monthly_revenue": daily_units * unit_price * OPEN_DAYS_PER_MONTH,
        "weekly_work_hours": hours,
        "deadline_scale": DEADLINE_SCALE.get(ans.get("launch_time", ""), 2.0),
        "estimated_fields": estimated,
    }


def welcome_summary(ans: Dict[str, Any], profile: Dict[str, Any]) -> str:
    name = (ans.get("nickname") or "").strip() or "你"
    store = profile.get("store_type")
    where = {"店面": "開店面", "攤車": "擺攤"}.get(store, "做餐飲")
    worries: List[str] = ans.get("worries") or []
    priorities: List[str] = ans.get("priorities") or []

    lines = [f"{name}好！你打算{'在' + profile['city'] if profile.get('city') else ''}{where}，點子是「{profile.get('idea')}」，目前在「{profile.get('stage')}」階段。"]
    if ans.get("launch_time") and ans["launch_time"] != "還不確定":
        lines.append(f"預計{ans['launch_time']}開賣，待辦期限已經照這個時間排好。")
    if worries:
        lines.append(f"你最擔心的是：{'、'.join(worries[:3])}，我會優先幫你處理。")
    if priorities:
        lines.append(f"儀表板最上面放了你最想先搞定的事：{'、'.join(priorities[:3])}。")
    if ans.get("partner") == "跟朋友合夥":
        lines.append("你提到跟朋友合夥，我另外排了一項「合夥協議找真人顧問把關」，這種事最好開店前就談清楚。")
    lines.append("目前損益數字是先用預設值暫估的，還不是你的真實狀況，跟我聊 3 個數字（客單價、成本、每天賣幾份），就能算出你自己的版本。")
    return "\n".join(lines)
