"""
AI Agent 專屬 Python 工具庫 (Deterministic Tools)
避免語言模型心算數字出錯，提供精確的損益兩平、真實時薪、稅籍門檻、青創補助配對與採購包材優化試算。
"""

import math
from datetime import datetime, timedelta, timezone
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
    bep_units_daily = round(bep_units_monthly / 25.0, 1)  # 以每月營業 25 天計，與健檢對話一致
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
            f"毛利率 {gross_margin_pct}%，再扣掉租金、人力和耗損後可能剩不多（經驗提醒，不是官方標準）。"
        )
    if expected_monthly_profit <= 0:
        warnings.append(
            f"預估月營收 NT${int(expected_monthly_revenue):,} 尚未跨過損益兩平線（需 NT${bep_revenue:,}），每月將虧損 NT${abs(expected_monthly_profit):,}。"
        )
    elif real_hourly_wage < minimum_hourly_wage():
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


def minimum_hourly_wage() -> int:
    """法定最低工資時薪（勞動部 115 年 10 月 16 日發布：115 年 196 元、116 年 205 元）"""
    return 205 if datetime.now(timezone(timedelta(hours=8))).year >= 2027 else 196


def has_fixed_place(venue_type: str) -> bool:
    """有店面或固定攤位：不論營業額，開業前都要辦稅籍登記（高雄國稅局 115/7/8 新聞稿）"""
    return any(k in (venue_type or "") for k in ["實體店面", "固定攤位", "百貨", "快閃"])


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
        venue_note = "【移動餐車／流動攤】如果其實固定在同一個位置擺，開業前就要先辦稅籍登記；沒有固定地點的，請先問所在地國稅局要不要辦。月營業額未滿 20 萬元通常可核定為小規模營業人（免用統一發票、1% 查定課徵），進貨單據要留存。"
    elif "市集" in venue_type or "固定攤位" in venue_type:
        venue_note = "【市集／商圈固定攤位】有固定攤位，不論營業額多少，開業前都要先辦稅籍登記。月營業額介於 10 萬～20 萬元多可核定免用統一發票（1% 營業稅），主辦單位若有開發票或統編要求則需配合辦理。"
    elif "居家工作室" in venue_type:
        venue_note = "【居家工作室】以住家辦理稅籍登記時，房屋稅與地價稅可向地方稅務局申請按實際營業面積（最低 1/6）課徵營業用稅率，減少額外稅負。"

    if expected_monthly_revenue < threshold and has_fixed_place(venue_type) and not force_invoice_by_venue:
        return {
            "status": "開業前須辦稅籍登記（營業額未達起徵點，可免徵營業稅）",
            "tax_rate": "0%（未達起徵點）",
            "invoice_required": False,
            "venue_note": venue_note,
            "summary": (
                f"你有固定的店面或攤位，不論賣多少、就算只是試營運，都要在開始營業前向國稅局辦稅籍登記。預估月營收 NT${int(expected_monthly_revenue):,} 未達{threshold_label}，核定為小規模營業人可免徵營業稅。"
                + (f"\n{venue_note}" if venue_note else "")
            ),
        }
    if expected_monthly_revenue < threshold and ("移動餐車" in venue_type or "流動攤" in venue_type):
        return {
            "status": "先問國稅局要不要辦稅籍登記（營業額未達起徵點，可免徵營業稅）",
            "tax_rate": "0%（未達起徵點）",
            "invoice_required": False,
            "venue_note": venue_note,
            "summary": f"預估月營收 NT${int(expected_monthly_revenue):,} 未達{threshold_label}，核定為小規模營業人可免徵營業稅。\n{venue_note}",
        }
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


CITY_SUBSIDIES: Dict[str, Dict[str, str]] = {
    "臺北市": {
        "name": "臺北市產業發展獎勵補助計畫（SITI 創業補助）與青創融資貼息",
        "agency": "臺北市政府產業發展局／青年局",
        "benefit": "提供臺北市新創品牌研發、營運模式創新最高百萬級無償補助，以及青年創業融資貸款利息補貼",
        "url": "https://www.industry-incentive.taipei/",
    },
    "新北市": {
        "name": "新北市青年局創業資源、青創浮洲基地與市集展攤輔導計畫",
        "agency": "新北市政府青年局",
        "benefit": "提供青年初次創業空間媒合、青創貸款利息補貼與市集展攤曝光資源",
        "url": "https://www.youth.ntpc.gov.tw/",
    },
    "基隆市": {
        "name": "基隆市青年投入創業補助計畫（免償還補助金）",
        "agency": "基隆市政府產業發展處（青年事務科）",
        "benefit": "18～45 歲設籍基隆、設立未滿 5 年或創業團隊，修畢 20 小時課程，每案最高補助 20 萬元（不用還）",
        "url": "https://www.klcg.gov.tw/",
    },
    "桃園市": {
        "name": "桃園市青年創業及中小企業信用保證融資貸款（最長 5 年免息）",
        "agency": "桃園市政府青年事務局／經濟發展局",
        "benefit": "個人創業準備金最高 100～250 萬、企業最高 500 萬元；桃園設籍登記享最高 200 萬元、最長 5 年利息補貼",
        "url": "https://youth.tycg.gov.tw/",
    },
    "新竹市": {
        "name": "新竹市「竹挺利」青年創業貸款利息補貼與小額創業補助",
        "agency": "新竹市政府勞工及青年處",
        "benefit": "搭配中央青創貸款提供最高年息 2.5%、最長 2 年利息補貼，並設有 35 歲以下小額創業／店家改造補助",
        "url": "https://dep-labor.hccg.gov.tw/",
    },
    "新竹縣": {
        "name": "新竹縣青年創業補助、圓夢貸款與地方型 SBIR",
        "agency": "新竹縣政府教育局青年事務科／產業發展處",
        "benefit": "提供青年返鄉與地方創生小型創業補助（約 5 萬元起）、圓夢信保貸款對接及地方型 SBIR 研發補助",
        "url": "https://youth.hsinchu.gov.tw/",
    },
    "苗栗縣": {
        "name": "苗栗縣青年創業貸款（首年息補貼）與青年返鄉創業補助",
        "agency": "苗栗縣政府勞工及青年發展處（青年創業指揮部）",
        "benefit": "縣級青創貸款最高 200 萬元並補貼第一年貸款利息；另有返鄉青年創業審查補助約 10 萬～20 萬元",
        "url": "https://youth.miaoli.gov.tw/",
    },
    "臺中市": {
        "name": "臺中市青年創業及中小企業貸款與青年返鄉創業補助",
        "agency": "臺中市政府勞工局／經濟發展局",
        "benefit": "創業貸款累計最高 300 萬元（具 SBIR 或創新資格最高 500 萬元）含利息補貼，並提供青年返鄉創業補助約 10 萬～20 萬元",
        "url": "https://www.labor.taichung.gov.tw/",
    },
    "彰化縣": {
        "name": "彰化縣青年創業圓夢補助（免償還最高 50 萬元）",
        "agency": "彰化縣政府青年發展處",
        "benefit": "18～45 歲設籍彰化、設立未滿 3 年且修畢 30 小時課程，每案最高 50 萬元無償補助（可用於租金、設備、裝潢與行銷）",
        "url": "https://youth.chcg.gov.tw/",
    },
    "南投縣": {
        "name": "南投縣青年返鄉創業獎勵與地方創生補助",
        "agency": "南投縣政府青年發展所",
        "benefit": "針對 35 歲以下返鄉青年結合地方創生、風土物產或觀光創新，提供每案約 5 萬～20 萬元創業補助與輔導",
        "url": "https://youth.nantou.gov.tw/",
    },
    "雲林縣": {
        "name": "「雲青創業金站」雲林縣青年創業補助金（微創型最高 50 萬元）",
        "agency": "雲林縣政府勞動暨青年事務發展處",
        "benefit": "設籍雲林、設立未滿 5 年且修畢 20 小時課程，微創型最高 50 萬元無償補助（專案型可達 200 萬～300 萬元級距）",
        "url": "https://youthdevelopment.yunlin.gov.tw/",
    },
    "嘉義市": {
        "name": "嘉義市「看嘉本領」青年創業輔導與在地獎勵計畫",
        "agency": "嘉義市政府智慧科技處／建設處",
        "benefit": "針對 35 歲以下青年提供在地創業輔導、地方型 SBIR 創新研發補助與青創空間媒合資源",
        "url": "https://www.chiayi.gov.tw/",
    },
    "嘉義縣": {
        "name": "嘉義縣青年返鄉創業補助與青創貸款輔導",
        "agency": "嘉義縣政府勞工暨青年發展處",
        "benefit": "針對在地產業與地方創生團隊提供每案約 5 萬～10 萬元創業補助，並協助對接中央青創與信保貸款",
        "url": "https://ly.cyhg.gov.tw/",
    },
    "臺南市": {
        "name": "臺南市青年創業及中小企業信保專案貸款（前 5 年全額利息補貼）",
        "agency": "臺南市政府經濟發展局",
        "benefit": "青創類最高貸款 200 萬元並享前 5 年利息全額補貼（第一類中小企業最高 1,000 萬元），可同步申請地方型 SBIR",
        "url": "https://economic.tainan.gov.tw/",
    },
    "高雄市": {
        "name": "高雄市「雄挺利」青創利息補貼（5 年）＆青年創業發展無償補助",
        "agency": "高雄市政府青年局",
        "benefit": "「雄挺利」最高 200 萬元本金享最長 5 年、年息最高 2.5% 補貼；另有青年創業發展補助（一般型最高 8 萬、競爭型最高 50 萬～60 萬元）",
        "url": "https://youth.kcg.gov.tw/",
    },
    "屏東縣": {
        "name": "屏東縣「青創屏實利」貸款利息補貼計畫（3 年免息級補貼）",
        "agency": "屏東縣政府勞動暨青年發展處",
        "benefit": "18～45 歲設籍滿 6 個月且修滿 20 小時課程（含屏東青年學院實體 10 小時），最高 200 萬元貸款享最長 3 年、最高 2.5% 利息補貼",
        "url": "https://www.pthg.gov.tw/planjdp/",
    },
    "宜蘭縣": {
        "name": "宜蘭縣青年創業貸款利息補貼計畫（最長 60 個月）",
        "agency": "宜蘭縣政府青年事務科",
        "benefit": "設籍滿 1 年、設立未滿 5 年，獲貸中央青創或鳳凰貸款後享最長 5 年利息補貼（免登記小規模上限 50 萬、登記事業上限 150 萬元）",
        "url": "https://youth.e-land.gov.tw/",
    },
    "花蓮縣": {
        "name": "花蓮縣青年安心創業貸款（200 萬）＆青年創業獎勵補助（最高 100 萬）",
        "agency": "花蓮縣政府青年發展中心",
        "benefit": "提供最高 200 萬元安心創業貸款，另設有新創設立組／創業發展組最高 100 萬元無償獎勵補助（上限總經費 70%）",
        "url": "https://ydc.org.tw/",
    },
    "臺東縣": {
        "name": "臺東縣一站式產業輔導辦公室＆青創融資與地方型 SBIR 輔導",
        "agency": "臺東縣政府財政及經濟發展處",
        "benefit": "提供免費在地創業顧問陪伴、中央青創貸款與信保融資輔導，並協助申請臺東地方型 SBIR 創新補助",
        "url": "https://bdsone.taitung.gov.tw/",
    },
    "澎湖縣": {
        "name": "澎湖縣青年創業及中小企業信用保證專案貸款",
        "agency": "澎湖縣政府建設處",
        "benefit": "結合信保基金提供 9 成信用保證與優惠利率，中小企業最高 150 萬元、青年創業貸款最高 75 萬元",
        "url": "https://www.penghu.gov.tw/",
    },
    "金門縣": {
        "name": "金門縣中小企業及青年創業信保融資貸款（全額利息補貼）",
        "agency": "金門縣政府產業發展處",
        "benefit": "20～45 歲設籍金門、設立未滿 5 年並修畢 20 小時課程，青創貸款最高 100 萬元並由地方建設基金全額補貼利息",
        "url": "https://ed.kinmen.gov.tw/",
    },
    "連江縣": {
        "name": "連江縣離島創業融資＆勞動部微型創業鳳凰貸款（設籍離島專案）",
        "agency": "連江縣政府產業發展處／勞動部",
        "benefit": "設籍離島成年人適用微型創業鳳凰貸款（最高 200 萬元、前 2 年免息）及經濟部離島專案信保融資輔導",
        "url": "https://www.matsu.gov.tw/",
    },
}


def match_government_subsidies(city: str, industry: str, startup_budget: float) -> List[Dict[str, str]]:
    """
    【總顧問／財稅資源工具】依全台 22 縣市與產業配對青創貸款、地方無償補助與免費真人顧問
    """
    matches = [
        {
            "name": "新創圓夢網 — 免費一對一真人創業顧問輔導",
            "agency": "經濟部中小及新創企業署（0800-589-168）",
            "benefit": "免費申請會計師／律師／餐飲顧問 1 對 1 諮詢（適合審閱合夥條件、租約、稅務規劃）",
            "url": "https://startup.sme.gov.tw/",
        },
        {
            "name": "經濟部青年創業貸款（150 萬以下簡化申請）",
            "agency": "經濟部中小及新創企業署",
            "benefit": "18～45 歲、事業設立未滿 8 年且 3 年內修畢 20 小時免費創業課，開辦費最高 200 萬／資本性最高 1,200 萬，150 萬以下得以簡化申請表取代計畫書",
            "url": "https://startup.sme.gov.tw/home/modules/funding/",
        },
    ]

    city_norm = (city or "").strip().replace("台", "臺")
    local = CITY_SUBSIDIES.get(city_norm)
    if not local:
        for k, v in CITY_SUBSIDIES.items():
            if k[:2] and k[:2] in city_norm:
                local = v
                break
    if local:
        matches.append(local)
    else:
        matches.append(
            {
                "name": f"{city_norm or '地方政府'}青年創業啟動與市集展攤補助資源",
                "agency": f"{city_norm or '各縣市'}政府青年事務專責局處",
                "benefit": "針對在地青年初次創業提供設備購置、利息補貼或青創市集設攤輔導（可透過新創圓夢網資金快搜查詢）",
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
        "law": "食品安全衛生管理法第8條第3項、第48條",
        "penalty": "未登錄經命限期改正屆期不改，處新臺幣 3 萬～300 萬元罰鍰（情節重大得命歇業或停業）",
        "url": "https://fadenbook.fda.gov.tw/",
    },
    {
        "id": "health_check",
        "label": "從業人員健康檢查證明（每年一次）",
        "food_only": True,
        "applies_to": None,
        "agency": "衛福部食藥署／地方衛生局",
        "law": "食品安全衛生管理法第8條第1項、第44條第1項第1款、食品良好衛生規範準則（GHP）",
        "penalty": "從業人員未體檢或現場衛生不符 GHP，經命限期改正屆期不改，處新臺幣 6 萬元以上 2 億元以下罰鍰",
        "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0040001",
    },
    {
        "id": "venue_permit",
        "label": "擺攤場地許可（市集主辦契約／攤販集中區或地方核准文件）",
        "applies_to": sorted(_MARKET),
        "agency": "地方政府（攤販管理自治條例）／警察機關／市集主辦方",
        "law": "道路交通管理處罰條例第82條第1項第10款、第2項",
        "penalty": "未經許可在道路（含人行道、騎樓）擺攤，處新臺幣 1,200～2,400 元罰鍰並責令即時停止，攤棚、攤架得沒入",
        "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=K0040012",
    },
    {
        "id": "vehicle_license",
        "label": "餐車車輛合法登記／改裝檢驗與投保證明",
        "applies_to": sorted(_MOBILE),
        "agency": "交通部公路監理機關",
        "law": "道路交通管理處罰條例第18條、第16條、道路交通安全規則",
        "penalty": "變更車身／底盤／電系等重要設備未檢驗上路，依第18條處新臺幣 2,400～9,600 元罰鍰並責令檢驗（一年內 2 次吊扣牌照 3 個月）；一般設備違規依第16條處 900～1,800 元",
        "url": "https://www.mvdis.gov.tw/",
    },
    {
        "id": "fire_safety",
        "label": "瓦斯／發電設備安全檢查與滅火器配置",
        "applies_to": sorted(_MARKET),
        "agency": "內政部消防署／地方消防局／市集主辦方",
        "law": "消防法第42條、公共危險物品及可燃性高壓氣體安全管理辦法第73條、第73條之1",
        "penalty": "瓦斯備用量逾 80 公斤或串接達 80 公斤以上未依規設滅火器／防傾倒／漏氣警報器，依消防法第42條處新臺幣 2 萬～30 萬元罰鍰，未改善得按次處罰並停業 30 日以下",
        "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0120001",
    },
    {
        "id": "food_label",
        "label": "包裝食品中文標示與過敏原醒語",
        "food_only": True,
        "applies_to": None,
        "agency": "衛福部食藥署",
        "law": "食品安全衛生管理法第22條、第47條第8款",
        "penalty": "完整包裝食品標示不實或不全，依食安法第47條第8款處新臺幣 3 萬～300 萬元罰鍰",
        "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0040001",
    },
    {
        "id": "liability_insurance",
        "label": "產品責任險保單",
        "food_only": True,
        "applies_to": None,
        "agency": "衛福部食藥署／金融監督管理委員會",
        "law": "食品安全衛生管理法第13條、第47條第5款（具商登／公司登記者適用）",
        "penalty": "應投保而未投保，依食安法第47條第5款處新臺幣 3 萬～300 萬元罰鍰；發生食安事故恐自行承擔賠償",
        "url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0040001",
    },
    {
        "id": "tax_registration",
        "label": "稅籍登記證明（店面與固定攤位營業前／網售達起徵點時）",
        "applies_to": None,
        "revenue_gated": True,
        "agency": "財政部國稅局",
        "law": "加值型及非加值型營業稅法第28條、第45條、第51條",
        "penalty": "未依規定申請稅籍登記，依第45條處新臺幣 3,000～30,000 元罰鍰（得按次處罰）；未登記而營業或漏稅，依第51條追繳稅款並按所漏稅額處 5 倍以下罰鍰",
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
        if rule.get("revenue_gated") and expected_monthly_revenue < threshold and not has_fixed_place(venue_type):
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
