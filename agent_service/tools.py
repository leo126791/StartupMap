"""
AI Agent 專屬 Python 工具庫 (Deterministic Tools)
避免語言模型心算數字出錯，提供精確的損益兩平、真實時薪、稅籍門檻、青創補助配對與採購包材優化試算。
"""

import math
from typing import Any, Dict, List


def calculate_cost_and_labor(
    startup_budget: float,
    monthly_fixed_cost: float,
    unit_price: float,
    unit_variable_cost: float,
    expected_monthly_revenue: float,
    weekly_work_hours: float,
) -> Dict[str, Any]:
    """
    【成本試算 Agent 工具】計算毛利率、損益兩平銷量、回本月數與創業者真實時薪
    """
    unit_margin = unit_price - unit_variable_cost
    gross_margin_pct = round((unit_margin / unit_price) * 100, 1) if unit_price > 0 else 0.0

    if unit_margin <= 0:
        return {
            "viable": False,
            "warning": "單位售價低於或等於原料包材變動成本，每賣一單都在賠錢！請立即調高售價或降低包材原料成本。",
            "gross_margin_pct": gross_margin_pct,
            "break_even_units_monthly": None,
            "break_even_units_daily": None,
            "break_even_revenue": None,
            "payback_months": None,
            "real_hourly_wage": 0,
        }

    bep_units_monthly = math.ceil(monthly_fixed_cost / unit_margin)
    bep_units_daily = round(bep_units_monthly / 30.0, 1)
    bep_revenue = round(bep_units_monthly * unit_price)

    expected_units = expected_monthly_revenue / unit_price if unit_price > 0 else 0
    expected_monthly_profit = round((expected_units * unit_margin) - monthly_fixed_cost)

    payback_months = (
        round(startup_budget / expected_monthly_profit, 1)
        if expected_monthly_profit > 0
        else None
    )

    monthly_hours = max(weekly_work_hours * 4.33, 1.0)
    real_hourly_wage = round(expected_monthly_profit / monthly_hours)

    warnings: List[str] = []
    if gross_margin_pct < 55:
        warnings.append(
            f"毛利率僅 {gross_margin_pct}%（餐飲烘焙建議 60%~70%），扣除冷鏈耗損與行銷後容易沒利潤。"
        )
    if expected_monthly_profit <= 0:
        warnings.append(
            f"預估月營收 NT${int(expected_monthly_revenue):,} 尚未跨過損益兩平線（需 NT${bep_revenue:,}），每月將虧損 NT${abs(expected_monthly_profit):,}。"
        )
    elif real_hourly_wage < 190:
        warnings.append(
            f"警訊：納入每週 {weekly_work_hours} 小時備料烘烤與客服工時後，你的真實時薪僅 NT${real_hourly_wage}/時（低於基本工資時薪），小心陷入『忙到累倒卻沒賺錢』的陷阱！"
        )

    return {
        "viable": expected_monthly_profit > 0,
        "unit_margin": round(unit_margin),
        "gross_margin_pct": gross_margin_pct,
        "break_even_units_monthly": bep_units_monthly,
        "break_even_units_daily": bep_units_daily,
        "break_even_revenue": bep_revenue,
        "expected_monthly_profit": expected_monthly_profit,
        "payback_months": payback_months,
        "monthly_work_hours": round(monthly_hours, 1),
        "real_hourly_wage": real_hourly_wage,
        "warnings": warnings,
    }


def evaluate_tax_threshold(expected_monthly_revenue: float, is_service: bool = False) -> Dict[str, Any]:
    """
    【財稅登記 Agent 工具】依台灣最新營業稅起徵點判斷稅籍登記與發票義務
    """
    threshold = 50000 if is_service else 100000
    if expected_monthly_revenue < threshold:
        return {
            "status": "暫免稅籍登記（預警觀察期）",
            "tax_rate": "0%（未達起徵點）",
            "invoice_required": False,
            "summary": (
                f"預估月營收 NT${int(expected_monthly_revenue):,} 未達銷售貨物起徵點（NT$100,000），初期用 IG／網拍測試市場暫免辦稅籍登記。"
                "但務必保留所有進貨單據與匯款紀錄，一旦單月營收突破 10 萬元須立即向國稅局補辦稅籍登記，避免日後遭檢舉追補稅款。"
            ),
        }
    if expected_monthly_revenue < 200000:
        return {
            "status": "須辦理稅籍登記（小規模營業人）",
            "tax_rate": "1%（每季查定課徵）",
            "invoice_required": False,
            "summary": (
                f"預估月營收 NT${int(expected_monthly_revenue):,} 已達 10 萬元起徵點！開賣當月必須向國稅局申請稅籍登記。"
                "未滿 20 萬元可申請核定免用統一發票（營業稅率 1%，每季發單繳納，進項稅額還可扣抵 10%）。"
            ),
        }
    return {
        "status": "須辦理營業＆稅籍登記並開立統一發票",
        "tax_rate": "5%（每雙月單月15日前申報）",
        "invoice_required": True,
        "summary": (
            f"預估月營收 NT${int(expected_monthly_revenue):,} 已達 20 萬元使用統一發票標準！"
            "建議直接設立行號或有限公司並申請購買／開立電子發票，建議委任記帳士（約 NT$2,500~3,000/月）處理每雙月報稅。"
        ),
    }


def match_government_subsidies(city: str, industry: str, startup_budget: float) -> List[Dict[str, str]]:
    """
    【總顧問／財稅資源工具】依縣市與產業配對青創貸款、補助與免費真人顧問
    """
    matches = [
        {
            "name": "新創圓夢網 — 免費一對一真人創業顧問輔導",
            "agency": "經濟部中小及新創企業署（0800-589-168）",
            "benefit": "免費申請會計師／律師／餐飲顧問 1 對 1 諮詢（適合審閱合夥條件、租約、稅務規劃）",
            "url": "https://startup.sme.gov.tw/",
        },
        {
            "name": "青年創業及啟動金貸款（100萬以下簡便申請）",
            "agency": "經濟部中小及新創企業署",
            "benefit": "18-45歲修畢20小時免費線上創業課並完成登記，100萬以下免寫繁瑣計畫書、享利息補貼",
            "url": "https://startup.sme.gov.tw/home/modules/funding/",
        },
    ]

    city_clean = city.strip()
    if "台北" in city_clean or "臺北" in city_clean:
        matches.append(
            {
                "name": "臺北市產業發展獎勵補助計畫（SITI 創業補助）與青創融資貼息",
                "agency": "臺北市政府產業發展局／青年局",
                "benefit": "提供臺北市新創品牌研發、營運模式創新最高百萬級補助與青年無息／低利貸款支援",
                "url": "https://www.industry-incentive.taipei/",
            }
        )
    elif "新北" in city_clean:
        matches.append(
            {
                "name": "新北市青年局創業資源與市集參展輔導計畫",
                "agency": "新北市政府青年局",
                "benefit": "提供青年初次創業空間媒合、市集展攤曝光機會與青創貸款利息補貼",
                "url": "https://www.youth.ntpc.gov.tw/",
            }
        )
    else:
        matches.append(
            {
                "name": f"{city_clean or '地方政府'}青年創業啟動與市集展攤補助資源",
                "agency": f"{city_clean or '各縣市'}政府青年事務專責局處",
                "benefit": "針對在地青年初次創業提供設備購置、租金補貼或青創市集設攤輔導（可透過新創圓夢網資金快搜查詢）",
                "url": "https://startup.sme.gov.tw/",
            }
        )
    return matches


def simulate_package_and_stock_adjustment(
    current_price: float,
    current_var_cost: float,
    box_upgrade_cost: float = 8.0,
    stock_increase_pct: int = 30,
) -> Dict[str, Any]:
    """
    【數據閉環工具】當客訴評論累積「包裝壓傷」與「熱門口味缺貨」時，試算升級包材與增加備料後的財務效益
    """
    old_margin_pct = round(((current_price - current_var_cost) / current_price) * 100, 1)
    new_var_cost = current_var_cost + box_upgrade_cost
    new_margin_pct = round(((current_price - new_var_cost) / current_price) * 100, 1)
    return {
        "old_unit_cost": current_var_cost,
        "new_unit_cost": new_var_cost,
        "box_upgrade_cost": box_upgrade_cost,
        "old_margin_pct": old_margin_pct,
        "new_margin_pct": new_margin_pct,
        "stock_increase_pct": stock_increase_pct,
        "analysis": (
            f"每盒升級防撞厚卡紙內襯＋保冷袋約增加 NT${int(box_upgrade_cost)} 成本，毛利率由 {old_margin_pct}% 微降至 {new_margin_pct}%，"
            "但只要每 50 單減少 1 單壓毀全額退費（損失 NT$480），總淨利反而提升！同時熱門口味備料量提升 "
            f"{stock_increase_pct}% 可直接挽回週末向隅訂單。"
        ),
    }
