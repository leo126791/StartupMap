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


def evaluate_tax_threshold(
    expected_monthly_revenue: float,
    is_service: bool = False,
    venue_type: str = "",
) -> Dict[str, Any]:
    """
    【財稅登記 Agent 工具】依台灣最新營業稅起徵點與營業場地型態判斷稅籍登記與發票義務
    """
    threshold = 50000 if is_service else 100000
    threshold_label = "銷售勞務起徵點（NT$50,000）" if is_service else "銷售貨物起徵點（NT$100,000）"

    venue_note = ""
    force_invoice_by_venue = False
    if "百貨" in venue_type or "快閃" in venue_type:
        venue_note = "【百貨／商場快閃櫃】商場進駐多要求具備統一編號或由商場代開發票，實務上較難申請免用統一發票，建議先與商場確認開票與抽成結算方式。"
        force_invoice_by_venue = True
    elif "實體店面" in venue_type:
        venue_note = "【實體店面】具固定營業場所，開賣前須辦妥商業／公司登記與稅籍登記；若位於熱門商圈或導入 POS 系統，國稅局可能核定使用統一發票。"
    elif "移動餐車" in venue_type or "流動攤" in venue_type:
        venue_note = "【移動餐車／流動攤】月營業額未滿 20 萬元通常可核定為小規模營業人（免用統一發票、1% 查定課徵），但達起徵點仍須以戶籍地或登記地址辦理稅籍登記並留存進貨單據。"
    elif "市集" in venue_type or "固定攤位" in venue_type:
        venue_note = "【市集／商圈固定攤位】月營業額介於 10 萬～20 萬元多可核定免用統一發票（1% 營業稅），主辦單位若有開發票或統編要求則需配合辦理。"
    elif "居家工作室" in venue_type:
        venue_note = "【居家工作室】以住家辦理稅籍登記時，房屋稅與地價稅可向地方稅務局申請按實際營業面積（最低 1/6）課徵營業用稅率，減少額外稅負。"

    if expected_monthly_revenue < threshold and not force_invoice_by_venue:
        return {
            "status": "暫免稅籍登記（預警觀察期）",
            "tax_rate": "0%（未達起徵點）",
            "invoice_required": False,
            "venue_note": venue_note,
            "summary": (
                f"預估月營收 NT${int(expected_monthly_revenue):,} 未達{threshold_label}，初期測試市場暫免辦稅籍登記。"
                "但務必保留所有進貨單據與匯款紀錄，一旦單月營收突破起徵點須立即向國稅局補辦稅籍登記。"
                + (f"\n{venue_note}" if venue_note else "")
            ),
        }
    if expected_monthly_revenue < 200000 and not force_invoice_by_venue:
        return {
            "status": "須辦理稅籍登記（小規模營業人・可申請免用發票）",
            "tax_rate": "1%（每季查定課徵）",
            "invoice_required": False,
            "venue_note": venue_note,
            "summary": (
                f"預估月營收 NT${int(expected_monthly_revenue):,} 已達{threshold_label}！開賣當月須向國稅局申請稅籍登記。"
                "未滿 20 萬元可申請核定免用統一發票（營業稅率 1%，每季發單繳納，進項稅額可扣抵 10%）。"
                + (f"\n{venue_note}" if venue_note else "")
            ),
        }
    return {
        "status": "須辦理營業＆稅籍登記並開立統一發票",
        "tax_rate": "5%（每雙月單月15日前申報）",
        "invoice_required": True,
        "venue_note": venue_note,
        "summary": (
            (
                f"因場地型態為「{venue_type}」且進駐櫃位多需開立發票，建議直接辦理行號或有限公司登記並申請使用統一發票。"
                if force_invoice_by_venue and expected_monthly_revenue < 200000
                else f"預估月營收 NT${int(expected_monthly_revenue):,} 已達 20 萬元使用統一發票標準！建議直接設立行號或有限公司並開立電子發票，委任記帳士約 NT$2,500~3,000/月。"
            )
            + (f"\n{venue_note}" if venue_note else "")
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
VENUE_TYPES = [
    "移動餐車／路邊流動攤",
    "市集／商圈固定攤位",
    "百貨／商場快閃櫃",
    "有門市的實體店面（一樓／街邊店）",
    "居家工作室／無內用備料",
]

_MOBILE = {"移動餐車／路邊流動攤"}
_MARKET = {"移動餐車／路邊流動攤", "市集／商圈固定攤位", "百貨／商場快閃櫃"}

# 文件檢核規則：applies_to 為 None 代表所有場地；food_only 代表僅食品業適用
DOCUMENT_RULES: List[Dict[str, Any]] = [
    {
        "id": "food_registration",
        "label": "食品業者登錄字號（非登不可）",
        "food_only": True,
        "applies_to": None,
        "agency": "衛福部食藥署",
        "law": "食安法第8條第3項、第48條",
        "penalty": "未登錄經限期改正屆期未改，可處 3 萬～300 萬元罰鍰",
        "url": "https://fadenbook.fda.gov.tw/",
    },
    {
        "id": "health_check",
        "label": "從業人員健康檢查證明",
        "food_only": True,
        "applies_to": None,
        "agency": "衛福部食藥署／地方衛生局",
        "law": "食安法第8條、食品良好衛生規範準則",
        "penalty": "衛生稽查不合格，依食安法第47條可處 3 萬～300 萬元罰鍰並限期改善",
        "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0040001",
    },
    {
        "id": "venue_permit",
        "label": "擺攤場地許可（市集主辦契約／攤販集中區或地方核准文件）",
        "applies_to": sorted(_MARKET),
        "agency": "地方政府（攤販管理自治條例）／市集或商場主辦方",
        "law": "道路交通管理處罰條例第82條、各縣市攤販管理規定",
        "penalty": "無許可於道路或騎樓擺攤，可能遭勸導、取締並處罰鍰（金額依地方規定）",
        "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=K0040012",
    },
    {
        "id": "vehicle_license",
        "label": "餐車車輛合法登記／改裝檢驗與投保證明",
        "applies_to": sorted(_MOBILE),
        "agency": "公路監理機關",
        "law": "道路交通安全規則（車輛改裝與檢驗）",
        "penalty": "違規改裝或未檢驗上路，可能遭罰鍰並限期改正；發生事故保險可能不理賠",
        "url": "https://www.mvdis.gov.tw/",
    },
    {
        "id": "fire_safety",
        "label": "瓦斯／發電設備安全檢查與滅火器配置",
        "applies_to": sorted(_MARKET),
        "agency": "地方消防局／市集主辦方",
        "law": "消防法及各縣市消防安全規定",
        "penalty": "設備不合格可能被主辦方拒絕進場或遭消防局限期改善；意外責任由業者自負",
        "url": "https://www.nfa.gov.tw/",
    },
    {
        "id": "food_label",
        "label": "包裝食品中文標示與過敏原醒語",
        "food_only": True,
        "applies_to": None,
        "agency": "衛福部食藥署",
        "law": "食安法第22條",
        "penalty": "標示不實或不全，可處 3 萬～300 萬元罰鍰（食安法第47條）",
        "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0040001",
    },
    {
        "id": "liability_insurance",
        "label": "產品責任險保單",
        "food_only": True,
        "applies_to": None,
        "agency": "衛福部食藥署／金融監督管理委員會",
        "law": "食安法第13條（依規模與登記狀態適用）",
        "penalty": "應投保而未投保，依規定可處罰鍰；食安事故時恐自行承擔全額賠償",
        "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0040001",
    },
    {
        "id": "tax_registration",
        "label": "稅籍登記證明（月營收達起徵點時）",
        "applies_to": None,
        "revenue_gated": True,
        "agency": "財政部國稅局",
        "law": "營業稅法第28條、第45條、第51條",
        "penalty": "達起徵點未登記，除追繳稅款外可處罰鍰（營業稅法第45條、第51條）",
        "url": "https://www.etax.nat.gov.tw/etwmain/tax-info/understanding/tax-q-and-a/national/business-tax",
    },
]


def check_document_readiness(
    venue_type: str,
    industry: str,
    held_docs: List[str],
    expected_monthly_revenue: float = 0,
) -> Dict[str, Any]:
    """
    【法規合規 Agent 工具】依營業場地型態與產業，檢核已備文件，列出缺漏項目、法源與罰則。
    """
    is_food = any(k in (industry or "") for k in ["餐飲", "甜點", "烘焙", "食品", "飲品", "咖啡", "小吃", "攤", "餐車"])
    held = set(held_docs or [])
    threshold = 100000
    items: List[Dict[str, Any]] = []
    for rule in DOCUMENT_RULES:
        if rule.get("food_only") and not is_food:
            continue
        applies = rule.get("applies_to")
        if applies is not None and venue_type not in applies:
            continue
        if rule.get("revenue_gated") and expected_monthly_revenue < threshold:
            continue
        items.append(
            {
                "id": rule["id"],
                "label": rule["label"],
                "held": rule["id"] in held,
                "agency": rule["agency"],
                "law": rule["law"],
                "penalty": rule["penalty"],
                "url": rule["url"],
            }
        )
    missing = [i for i in items if not i["held"]]
    total = len(items)
    pct = round((total - len(missing)) / total * 100) if total else 100
    return {
        "venue_type": venue_type,
        "total": total,
        "held_count": total - len(missing),
        "readiness_pct": pct,
        "items": items,
        "missing": missing,
        "level": "ok" if not missing else ("danger" if len(missing) >= 3 else "warn"),
    }
