"""
商業級 5 大 AI Agent 編排核心 (1 總顧問 + 4 專業子 Agent)
支援跨產業（餐飲烘焙、飲品餐車、服飾電商、個人接案服務）動態合規檢核、單據照片多模態辨識、真人專家轉介清單生成與進度閉環。
"""

import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from agent_service.knowledge_base import knowledge_base
from agent_service.llm_client import llm_client
from agent_service.tools import (
    calculate_cost_and_labor,
    check_document_readiness,
    evaluate_tax_threshold,
    match_government_subsidies,
)


def _format_chat_history(chat_history: Optional[List[Dict[str, Any]]], max_msgs: int = 6) -> str:
    """將近期對話整理成精簡文字，提供各 Agent 多輪上下文記憶。"""
    if not chat_history:
        return "（無先前對話）"
    lines: List[str] = []
    for msg in chat_history[-max_msgs:]:
        role = "創業者" if msg.get("role") == "user" else "總顧問"
        text = str(msg.get("content", "")).strip().replace("\n", " ")
        if len(text) > 220:
            text = text[:220] + "…"
        if text:
            lines.append(f"- {role}：{text}")
    return "\n".join(lines) if lines else "（無先前對話）"


def _build_profile_doc_context(profile: Dict[str, Any]) -> str:
    """彙整創業者已備文件、尚缺文件與「還不清楚」的估算欄位，讓聊天室 Agent 同步掌握狀態。"""
    venue_type = profile.get("venue_type", "") or ""
    industry = profile.get("industry", "") or ""
    held_docs = profile.get("held_docs") or []
    unsure_fields = profile.get("unsure_fields") or []
    revenue = float(profile.get("expected_monthly_revenue", 65000) or 65000)

    doc_check = check_document_readiness(
        venue_type=venue_type,
        industry=industry,
        held_docs=held_docs,
        expected_monthly_revenue=revenue,
    )
    held_labels = [i["label"] for i in doc_check["items"] if i["held"]]
    missing_labels = [i["label"] for i in doc_check["missing"]]
    parts = [
        f"營業場地型態：{venue_type or '未填寫'}",
        f"已備妥文件：{('、'.join(held_labels)) if held_labels else '目前無已勾選項目'}",
        f"尚缺強制文件：{('、'.join(missing_labels)) if missing_labels else '目前無缺漏'}",
    ]
    if unsure_fields:
        parts.append(f"創業者標記「還不清楚（暫以同業參考值估算）」的項目：{'、'.join(unsure_fields)}")
    return "\n".join(parts)


class CostEstimationAgent:
    agent_id = "cost"
    name = "成本試算"
    subtitle = "損益兩平・回本期・工時檢核"
    kb_categories = ["cost"]
    system_prompt = (
        "你是『成本試算 Agent』，專責損益兩平銷量、回本期與備料工時真實時薪檢核。"
        "請嚴格依據系統提供的 Python 精算數據進行專業且易懂的分析，絕不自行捏造數字。"
    )

    async def analyze(
        self,
        question: str,
        profile: Dict[str, Any],
        image_base64: Optional[str] = None,
        image_mime: Optional[str] = None,
        history_block: str = "",
        doc_context: str = "",
    ) -> Dict[str, Any]:
        calc = calculate_cost_and_labor(
            startup_budget=float(profile.get("startup_budget", 50000)),
            monthly_fixed_cost=float(profile.get("monthly_fixed_cost", 8500)),
            unit_price=float(profile.get("unit_price", 480)),
            unit_variable_cost=float(profile.get("unit_variable_cost", 175)),
            expected_monthly_revenue=float(profile.get("expected_monthly_revenue", 65000)),
            weekly_work_hours=float(profile.get("weekly_work_hours", 28)),
        )
        docs = knowledge_base.search(question, categories=self.kb_categories, top_k=1)
        prompt = (
            f"創業者財務輪廓：{profile}\n"
            f"文件與預估狀態：\n{doc_context or _build_profile_doc_context(profile)}\n"
            f"Python 損益兩平與工時精算：{calc}\n"
            f"近期對話脈絡：\n{history_block or '（無先前對話）'}\n"
            f"參考知識庫：\n{knowledge_base.format_for_prompt(docs)}\n\n"
            f"最新提問：{question}\n"
            "請以繁體中文（160字內）結合對話上下文給出具體數字解讀與優化建議；若涉及創業者標記「還不清楚」的參考估算項，請提醒先確認實際報價。"
        )
        res = await llm_client.chat(
            self.system_prompt, prompt, temperature=0.2, image_base64=image_base64, image_mime=image_mime
        )
        if not res:
            payback_str = f"{calc['payback_months']} 個月" if calc.get("payback_months") else "尚未達獲利門檻"
            res = (
                f"依目前客單價 NT${int(profile.get('unit_price', 480)):,}、單位變動成本 NT${int(profile.get('unit_variable_cost', 175)):,} 計算："
                f"產品毛利率為 **{calc['gross_margin_pct']}%**，每月需售出 **{calc['break_even_units_monthly']} 件**（約每日 {calc['break_even_units_daily']} 件）達損益兩平；"
                f"啟動資金預估回本期為 **{payback_str}**，納入每週 {profile.get('weekly_work_hours', 28)} 小時工時後，真實時薪約 **NT${calc['real_hourly_wage']}/時**。"
            )
        return {"opinion": res, "citations": docs}


class TaxRegistrationAgent:
    agent_id = "tax"
    name = "財稅登記"
    subtitle = "行號與公司・稅籍門檻・補助"
    kb_categories = ["tax", "subsidy"]
    system_prompt = (
        "你是『財稅登記 Agent』，專責台灣行號與有限公司比較、營業稅起徵點（銷售貨物10萬／銷售勞務5萬／20萬使用統一發票）、"
        "二代健保勞報扣繳與政府青創貸款補助。若有上傳單據照片，請檢視單據憑證格式與統一編號／店章注意事項，回答必附官方依據。"
    )

    async def analyze(
        self,
        question: str,
        profile: Dict[str, Any],
        image_base64: Optional[str] = None,
        image_mime: Optional[str] = None,
        history_block: str = "",
        doc_context: str = "",
    ) -> Dict[str, Any]:
        is_service = any(k in profile.get("industry", "") for k in ["服務", "設計", "顧問", "接案", "教學"])
        venue_type = profile.get("venue_type", "") or ""
        tax_eval = evaluate_tax_threshold(
            float(profile.get("expected_monthly_revenue", 65000)),
            is_service=is_service,
            venue_type=venue_type,
        )
        subsidies = match_government_subsidies(
            city=profile.get("city", "臺北市"),
            industry=profile.get("industry", ""),
            startup_budget=float(profile.get("startup_budget", 50000) or 50000),
        )
        docs = knowledge_base.search(question, categories=self.kb_categories, top_k=2)
        img_hint = "（使用者已附上單據影像，請一併辨識單據金額、憑證類型與報稅認列注意事項）" if image_base64 else ""
        prompt = (
            f"所在縣市：{profile.get('city', '未填寫')}\n"
            f"文件與預估狀態：\n{doc_context or _build_profile_doc_context(profile)}\n"
            f"稅籍門檻評估：{tax_eval}\n"
            f"適用地方青創補助資源：{subsidies}\n"
            f"近期對話脈絡：\n{history_block or '（無先前對話）'}\n"
            f"官方知識庫：\n{knowledge_base.format_for_prompt(docs)}\n\n"
            f"最新提問：{question} {img_hint}\n"
            "請以繁體中文（180字內）結合對話上下文、已備／缺漏文件與場地型態清楚回答，並標註法規依據。"
        )
        res = await llm_client.chat(
            self.system_prompt, prompt, temperature=0.2, image_base64=image_base64, image_mime=image_mime
        )
        if not res:
            if image_base64:
                res = (
                    "【單據憑證檢核結果】請確認該進貨／設備憑證是否載明**賣方統一編號**（或蓋有「免用統一發票專用章」及負責人私章）、交易日期與品名金額。"
                    "即使初期月營收未達起徵點暫免稅籍登記，仍應按月彙整保存成本單據，日後辦理稅籍登記或申報所得時方可核實扣抵成本費用。"
                )
            elif any(k in question for k in ["行號", "公司", "合夥"]):
                res = (
                    "**行號（商業登記）vs 有限公司核心差異**：\n"
                    "1. **行號**：設立規費低、免會計師驗資，免課 20% 營所稅（盈餘併入個人綜所稅），但負責人與合夥人負**無限清償責任**；\n"
                    "2. **有限公司**：股東僅就出資額負**有限責任**，個人財產與營運風險隔離，適合合夥出資或具食安風險之品牌（委任記帳士約 NT$2,500~3,000/月）。"
                )
            else:
                res = tax_eval["summary"]
        return {"opinion": res, "citations": docs}


class LegalComplianceAgent:
    agent_id = "legal"
    name = "法規合規"
    subtitle = "食安登錄・商標檢索・消保"
    kb_categories = ["legal"]
    system_prompt = (
        "你是『法規合規 Agent』，專責食藥署食品業者登錄（非登不可）、商品與過敏原標示、產品責任險、智慧財產局商標檢索及消保法網購退換貨規範。"
        "請明確指出主管機關、法條條號與未辦理之罰則地雷；若遇複雜合夥契約或法律訴訟個案則標記轉介真人專家。"
    )

    async def analyze(
        self,
        question: str,
        profile: Dict[str, Any],
        image_base64: Optional[str] = None,
        image_mime: Optional[str] = None,
        history_block: str = "",
        doc_context: str = "",
    ) -> Dict[str, Any]:
        docs = knowledge_base.search(question, categories=self.kb_categories, top_k=2)
        prompt = (
            f"創業者產業：{profile.get('industry', '餐飲烘焙')} / 通路：{profile.get('channel', '網路販售')}\n"
            f"文件與預估狀態：\n{doc_context or _build_profile_doc_context(profile)}\n"
            f"近期對話脈絡：\n{history_block or '（無先前對話）'}\n"
            "若問題涉及的規範不在下列知識庫內，請先給通用方向，並明確標註『此項尚未收錄於官方知識庫，請以主管機關最新公告為準』。\n"
            f"官方知識庫：\n{knowledge_base.format_for_prompt(docs)}\n\n"
            f"最新提問：{question}\n"
            "請以繁體中文（180字內）結合創業者已備／尚缺文件與對話上下文，列出具體合規動作、罰則警示與法條依據。"
        )
        res = await llm_client.chat(
            self.system_prompt, prompt, temperature=0.2, image_base64=image_base64, image_mime=image_mime
        )
        if not res:
            res = docs[0]["content"] if docs else "開賣前請務必確認產業強制登錄規範與智慧財產局商標預先檢索。"
        return {"opinion": res, "citations": docs}


class BrandMarketingAgent:
    agent_id = "marketing"
    name = "品牌行銷"
    subtitle = "社群冷啟動・高轉換文案"
    kb_categories = ["marketing"]
    system_prompt = (
        "你是『品牌行銷 Agent』，專責新品牌開賣前 14 天社群冷啟動規劃與高轉換文案撰寫。"
        "請針對創業者的品牌與通路給出具體排程建議與一段可直接複製發布的社群文案。"
    )

    async def analyze(
        self,
        question: str,
        profile: Dict[str, Any],
        image_base64: Optional[str] = None,
        image_mime: Optional[str] = None,
        history_block: str = "",
        doc_context: str = "",
    ) -> Dict[str, Any]:
        docs = knowledge_base.search(question, categories=self.kb_categories, top_k=1)
        prompt = (
            f"品牌：{profile.get('brand_name', '新創品牌')}（{profile.get('industry')} / {profile.get('channel')} / {profile.get('venue_type', '')}）\n"
            f"近期對話脈絡：\n{history_block or '（無先前對話）'}\n"
            f"行銷知識庫：\n{knowledge_base.format_for_prompt(docs)}\n\n"
            f"最新提問：{question}\n"
            "請在 180 字內結合對話上下文給出冷啟動排程與一段吸睛社群貼文草稿。"
        )
        res = await llm_client.chat(
            self.system_prompt, prompt, temperature=0.5, image_base64=image_base64, image_mime=image_mime
        )
        if not res:
            res = (
                "**開賣前 14 天冷啟動預熱排程**：第 14~10 天發布選材與製作過程短影音建立信任；第 9~4 天招募 10 位種子體驗員累積真實口碑；第 3~1 天置頂訂購規則與首波限量倒數。\n\n"
                f"「從無數次配方調整到自己也天天想吃的日常儀式感——{profile.get('brand_name', '我們')}首波限量預購即將開啟，留言『+1』第一時間私訊傳送開賣連結！」"
            )
        return {"opinion": res, "citations": docs}


class SupervisorAdvisorAgent:
    agent_id = "supervisor"
    name = "總顧問 Agent"

    def __init__(self) -> None:
        self.cost_agent = CostEstimationAgent()
        self.tax_agent = TaxRegistrationAgent()
        self.legal_agent = LegalComplianceAgent()
        self.marketing_agent = BrandMarketingAgent()

    async def generate_onboarding_roadmap(self, profile: Dict[str, Any]) -> Dict[str, Any]:
        cost_metrics = calculate_cost_and_labor(
            startup_budget=float(profile.get("startup_budget", 50000)),
            monthly_fixed_cost=float(profile.get("monthly_fixed_cost", 8500)),
            unit_price=float(profile.get("unit_price", 480)),
            unit_variable_cost=float(profile.get("unit_variable_cost", 175)),
            expected_monthly_revenue=float(profile.get("expected_monthly_revenue", 65000)),
            weekly_work_hours=float(profile.get("weekly_work_hours", 28)),
        )
        industry_str = profile.get("industry", "")
        is_service = any(k in industry_str for k in ["服務", "設計", "顧問", "接案", "教學", "工作室", "科技", "軟體"])
        is_food = any(k in industry_str for k in ["餐飲", "甜點", "烘焙", "食品", "飲品", "咖啡", "小吃", "攤", "餐車"])
        venue_type = profile.get("venue_type", "") or ""
        held_docs = profile.get("held_docs") or []
        doc_check = check_document_readiness(
            venue_type=venue_type,
            industry=industry_str,
            held_docs=held_docs,
            expected_monthly_revenue=float(profile.get("expected_monthly_revenue", 65000)),
        )
        is_retail = any(k in industry_str for k in ["服飾", "選物", "電商", "零售", "網拍", "代購"])

        tax_metrics = evaluate_tax_threshold(
            float(profile.get("expected_monthly_revenue", 65000)),
            is_service=is_service,
            venue_type=venue_type,
        )
        subsidies = match_government_subsidies(
            city=profile.get("city", "新北市"),
            industry=industry_str,
            startup_budget=float(profile.get("startup_budget", 50000)),
        )

        today = datetime.now()
        todos: List[Dict[str, Any]] = []

        # 依產業動態產生精準法規必辦事項
        if is_food:
            todos.append(
                {
                    "id": f"todo-{uuid.uuid4().hex[:6]}",
                    "title": "開賣前完成食藥署「食品業者登錄（非登不可）」取得登錄字號",
                    "category": "法規合規",
                    "agency": "衛福部食藥署（食安法第8條、第48條）",
                    "due_date": (today + timedelta(days=5)).strftime("%Y-%m-%d"),
                    "source_url": "https://fadenbook.fda.gov.tw/",
                    "source_label": "食藥署非登不可平台",
                    "note": "自家廚房網售或行動餐車均屬食品業者，未登錄開賣最高可處 3 萬～300 萬元罰鍰",
                    "completed": False,
                    "proof_filename": "",
                    "proof_note": "",
                    "proof_image_preview": "",
                    "completed_at": "",
                    "postponed_count": 0,
                    "last_notified_channel": "LINE",
                }
            )
            todos.append(
                {
                    "id": f"todo-{uuid.uuid4().hex[:6]}",
                    "title": "備妥合規中文食品標示＆過敏原醒語（冷藏生鮮須事先載明排除7日鑑賞期）",
                    "category": "法規合規",
                    "agency": "衛福部食藥署／行政院消保處（食安法第22條）",
                    "due_date": (today + timedelta(days=7)).strftime("%Y-%m-%d"),
                    "source_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0040001",
                    "source_label": "全國法規資料庫（食安法）",
                    "note": "完整包裝食品須標示成分排序、有效日期與過敏原資訊；具商登者須投保產品責任險",
                    "completed": False,
                    "proof_filename": "",
                    "proof_note": "",
                    "proof_image_preview": "",
                    "completed_at": "",
                    "postponed_count": 0,
                    "last_notified_channel": "Email",
                }
            )
        elif is_retail:
            todos.append(
                {
                    "id": f"todo-{uuid.uuid4().hex[:6]}",
                    "title": "檢核商品中文標示與洗燙標籤（符合經濟部服飾／商品標示基準）",
                    "category": "法規合規",
                    "agency": "經濟部商業發展署（商品標示法）",
                    "due_date": (today + timedelta(days=5)).strftime("%Y-%m-%d"),
                    "source_url": "https://gcis.nat.gov.tw/mainNew/",
                    "source_label": "經濟部商工行政法規",
                    "note": "進口選物或服飾須標示產地、成分與國內負責廠商資訊，避免遭抽查下架",
                    "completed": False,
                    "proof_filename": "",
                    "proof_note": "",
                    "proof_image_preview": "",
                    "completed_at": "",
                    "postponed_count": 0,
                    "last_notified_channel": "LINE",
                }
            )
            todos.append(
                {
                    "id": f"todo-{uuid.uuid4().hex[:6]}",
                    "title": "擬定符合消保法第19條之網購 7 日猶豫期退換貨須知公告",
                    "category": "法規合規",
                    "agency": "行政院消費者保護處（消保法第19條）",
                    "due_date": (today + timedelta(days=7)).strftime("%Y-%m-%d"),
                    "source_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=J0170012",
                    "source_label": "全國法規資料庫（消保法）",
                    "note": "一般網購服飾不得以「代購連線不退換」預先排除七天鑑賞期，違反規定條款無效",
                    "completed": False,
                    "proof_filename": "",
                    "proof_note": "",
                    "proof_image_preview": "",
                    "completed_at": "",
                    "postponed_count": 0,
                    "last_notified_channel": "Email",
                }
            )
        else:
            todos.append(
                {
                    "id": f"todo-{uuid.uuid4().hex[:6]}",
                    "title": "建立標準專案報價單、訂金比例與著作權歸屬條款範本",
                    "category": "法規合規",
                    "agency": "經濟部智慧財產局（著作權法第11條、第12條）",
                    "due_date": (today + timedelta(days=6)).strftime("%Y-%m-%d"),
                    "source_url": "https://www.tipo.gov.tw/",
                    "source_label": "智慧財產局著作權專區",
                    "note": "出資聘人完成之著作應於合約明定著作財產權歸屬與修改次數上限，預防尾款爭議",
                    "completed": False,
                    "proof_filename": "",
                    "proof_note": "",
                    "proof_image_preview": "",
                    "completed_at": "",
                    "postponed_count": 0,
                    "last_notified_channel": "LINE",
                }
            )

        todos.append(
            {
                "id": f"todo-{uuid.uuid4().hex[:6]}",
                "title": f"至智慧財產局檢索「{profile.get('brand_name', '品牌名稱')}」商標是否已被搶註",
                "category": "法規合規",
                "agency": "經濟部智慧財產局（商標法第18條）",
                "due_date": (today + timedelta(days=6)).strftime("%Y-%m-%d"),
                "source_url": "https://cloud.tipo.gov.tw/S282/OS0/OS0101.jsp",
                "source_label": "智慧局商標檢索系統",
                "note": "商號名稱登記不等於擁有商標權！印包材與買廣告前務必先完成檢索",
                "completed": False,
                "proof_filename": "",
                "proof_note": "",
                "proof_image_preview": "",
                "completed_at": "",
                "postponed_count": 0,
                "last_notified_channel": "LINE",
            }
        )
        todos.append(
            {
                "id": f"todo-{uuid.uuid4().hex[:6]}",
                "title": f"稅籍與帳務規劃：{tax_metrics['status']}（留存所有進貨憑證與金流明細）",
                "category": "財稅登記",
                "agency": "財政部國稅局（營業稅法第28條）",
                "due_date": (today + timedelta(days=11)).strftime("%Y-%m-%d"),
                "source_url": "https://www.etax.nat.gov.tw/etwmain/tax-info/understanding/tax-q-and-a/national/business-tax",
                "source_label": "財政部稅務入口網",
                "note": f"{'銷售勞務月滿 5 萬元' if is_service else '銷售貨物月滿 10 萬元'}須立即辦理稅籍登記，避免日後遭追補稅款",
                "completed": False,
                "proof_filename": "",
                "proof_note": "",
                "proof_image_preview": "",
                "completed_at": "",
                "postponed_count": 0,
                "last_notified_channel": "",
            }
        )
        todos.append(
            {
                "id": f"todo-{uuid.uuid4().hex[:6]}",
                "title": f"財務損益控管：確認每月達 {cost_metrics.get('break_even_units_monthly', 28)} 件損益兩平目標",
                "category": "成本試算",
                "agency": "成本試算 Agent 財務模型",
                "due_date": (today + timedelta(days=10)).strftime("%Y-%m-%d"),
                "source_url": "https://smelearning.sme.gov.tw/",
                "source_label": "中小企業網路大學校財務基準",
                "note": f"產品毛利率 {cost_metrics.get('gross_margin_pct')}%，納入每週 {profile.get('weekly_work_hours')} 小時工時後真實時薪約 NT${cost_metrics.get('real_hourly_wage')}/時",
                "completed": False,
                "proof_filename": "",
                "proof_note": "",
                "proof_image_preview": "",
                "completed_at": "",
                "postponed_count": 0,
                "last_notified_channel": "",
            }
        )
        todos.append(
            {
                "id": f"todo-{uuid.uuid4().hex[:6]}",
                "title": "執行開賣前 14 天社群冷啟動預熱：發布創辦故事與首批種子體驗招募",
                "category": "品牌行銷",
                "agency": "品牌行銷 Agent 社群排程",
                "due_date": (today + timedelta(days=14)).strftime("%Y-%m-%d"),
                "source_url": "https://startup.sme.gov.tw/",
                "source_label": "新創圓夢網行銷資源",
                "note": "開賣前提前累積種子名單與口碑素材，突破新手首月零客源瓶頸",
                "completed": False,
                "proof_filename": "",
                "proof_note": "",
                "proof_image_preview": "",
                "completed_at": "",
                "postponed_count": 0,
                "last_notified_channel": "",
            }
        )

        # 缺少的證明文件 → 轉為待辦（食品登錄／標示／稅籍已有專屬待辦，不重複產生）
        covered_ids = {"food_registration", "food_label", "tax_registration"}
        for miss in doc_check["missing"]:
            if miss["id"] in covered_ids:
                continue
            todos.append(
                {
                    "id": f"todo-{uuid.uuid4().hex[:6]}",
                    "title": f"補齊缺漏文件：{miss['label']}",
                    "category": "法規合規",
                    "agency": miss["agency"],
                    "due_date": (today + timedelta(days=8)).strftime("%Y-%m-%d"),
                    "source_url": miss["url"],
                    "source_label": miss["law"],
                    "note": f"未備齊的風險：{miss['penalty']}",
                    "completed": False,
                    "proof_filename": "",
                    "proof_note": "",
                    "proof_image_preview": "",
                    "completed_at": "",
                    "postponed_count": 0,
                    "last_notified_channel": "LINE",
                }
            )

        prompt_sys = (
            "你是台灣個人創業者的『總顧問 Agent』，核心使命是讓新手先拿到創業地圖，地雷在踩到前就被提醒。"
            "請根據健檢資料寫出一段專業、溫暖且一針見血的『創業地圖導航總評』（約 150~210 字，繁體中文）。"
        )
        prompt_user = (
            f"健檢問卷：{profile}\n"
            f"成本試算：{cost_metrics}\n"
            f"財稅評估：{tax_metrics}\n"
            f"文件齊備度：{doc_check['readiness_pct']}%，缺少：{[m['label'] for m in doc_check['missing']]}\n"
            f"創業者表示「還不清楚（暫以同業參考值估算）」的項目：{profile.get('unsure_fields') or '無'}\n"
            "請點出開賣前最關鍵的法規紅線、稅籍門檻與成本工時重點；若有標記「還不清楚」的項目，請提醒開賣前優先釐清這些預估數字。"
        )
        overview = await llm_client.chat(prompt_sys, prompt_user, temperature=0.3)
        if not overview:
            unsure_list = profile.get("unsure_fields") or []
            unsure_note = (
                f"\n4. 待釐清預估項：你對「{'、'.join(unsure_list)}」暫以同業參考值試算，建議開賣前先向廠商詢價或用儀表板滑桿微調。"
                if unsure_list
                else ""
            )
            overview = (
                f"已完成「{profile.get('brand_name', '新創品牌')}」（{profile.get('city')}・{industry_str}）創業健檢分析！"
                f"總顧問已協同成本試算、財稅登記、法規合規與品牌行銷四位專家，為你標出開賣前最關鍵的三道防線：\n"
                f"1. 合規防線：7 天內請優先完成產業強制登錄／標示檢核與智慧局商標查詢，避開高額行政罰鍰與撞名風險；\n"
                f"2. 財稅門檻：{tax_metrics['status']}；\n"
                f"3. 獲利與工時：每月達 {cost_metrics.get('break_even_units_monthly')} 件即損益兩平（預估 {cost_metrics.get('payback_months') or '-'} 個月回本），真實時薪約 NT${cost_metrics.get('real_hourly_wage')}/時。"
                f"{unsure_note}"
            )

        return {
            "engine": llm_client.get_status(),
            "advisor_overview": overview,
            "cost_metrics": cost_metrics,
            "tax_metrics": tax_metrics,
            "doc_check": doc_check,
            "subsidies": subsidies,
            "todos": todos,
        }

    def route_question(
        self,
        question: str,
        has_receipt_image: bool = False,
        chat_history: Optional[List[Dict[str, Any]]] = None,
    ) -> List[str]:
        q = question.lower()
        routed: List[str] = []
        if any(k in q for k in ["成本", "改裝費", "攤位費", "損益", "回本", "定價", "毛利", "工時", "時薪", "租金", "預算", "算帳", "賠"]):
            routed.append("cost")
        if has_receipt_image or any(
            k in q for k in ["稅", "行號", "公司", "發票", "營登", "營業登記", "記帳", "收據", "單據", "統編", "國稅局", "補助", "貸款", "合夥", "勞報", "二代健保"]
        ):
            routed.append("tax")
        if any(
            k in q for k in ["法規", "餐車", "攤車", "擺攤", "路權", "消防", "瓦斯", "改裝", "驗車", "食安", "食品", "登錄", "非登不可", "商標", "搶註", "標示", "鑑賞期", "退貨", "消保", "罰", "合約", "契約", "合夥", "保險", "著作權", "文件", "缺漏", "健檢"]
        ):
            routed.append("legal")
        if any(k in q for k in ["行銷", "品牌", "社群", "文案", "ig", "貼文", "客源", "流量", "廣告", "預熱", "threads"]):
            routed.append("marketing")
        if not routed and chat_history:
            for prev in reversed(chat_history):
                if prev.get("role") == "assistant" and prev.get("routed_agents"):
                    routed = list(prev["routed_agents"])
                    break
        if not routed:
            routed = ["tax", "legal"]
        return routed

    @staticmethod
    def check_individual_case_referral(question: str) -> Dict[str, Any]:
        q = question.lower()
        if any(k in q for k in ["合夥", "拆夥", "股權", "出資", "合約", "契約"]):
            return {
                "needs_referral": True,
                "expert_name": "新創圓夢網免費真人顧問（0800-589-168）＆ 執業記帳士／律師",
                "expert_url": "https://startup.sme.gov.tw/",
                "reason": "合夥出資比例、退場機制與無限／有限清償責任歸屬屬於高風險『個案判斷』，AI 不代擬具法律拘束力之契約，建議攜帶下方問題清單預約免費真人專家審閱。",
                "prepared_questions": [
                    "依我們的出資金額與分工模式，應設立『合夥行號』還是『有限公司』以隔離個人財產風險？",
                    "技術勞務出資與純資金出資的分紅比例、表決權與中途退場買回估價機制如何明定？",
                    "品牌商標、社群帳號與配方／作品著作權應登記於個人名下或事業體名下？",
                ],
                "referral_todo": {
                    "title": "預約「新創圓夢網 0800-589-168」免費真人顧問（審閱合夥出資條件與組織型態）",
                    "category": "轉介真人專家",
                    "agency": "經濟部新創圓夢網／執業記帳士",
                    "due_days": 5,
                    "source_url": "https://startup.sme.gov.tw/",
                    "source_label": "新創圓夢網真人顧問預約",
                    "note": "總顧問已為您整理好 3 項諮詢必問清單，預約諮詢已自動排入待辦時程",
                },
            }
        if any(k in q for k in ["補稅", "被檢舉", "罰單", "國稅局發函", "申複", "記帳士報價", "請記帳士", "被告"]):
            return {
                "needs_referral": True,
                "expert_name": "合格記帳士事務所 ／ 新創圓夢網財稅真人顧問（0800-589-168）",
                "expert_url": "https://startup.sme.gov.tw/",
                "reason": "稅務稽查補稅申複或正式委任記帳報稅需核對實際金流與進項帳證，屬於『個案判斷』範疇。",
                "prepared_questions": [
                    "請協助檢視現有進貨單據與匯款紀錄，能否核實認列成本費用或適用稅捐稽徵法第48條之1自動補報免罰？",
                    "委任記帳報稅（行情約每月 NT$2,500~3,000）包含哪些每雙月營業稅與年度申報服務？",
                ],
                "referral_todo": {
                    "title": "整理近一年進項單據與金流明細，預約合格記帳士或新創圓夢網財稅顧問諮詢",
                    "category": "轉介真人專家",
                    "agency": "執業記帳士／新創圓夢網",
                    "due_days": 4,
                    "source_url": "https://startup.sme.gov.tw/",
                    "source_label": "新創圓夢網／記帳士轉介",
                    "note": "需個案帳證判斷，總顧問已備妥諮詢提問清單",
                },
            }
        return {"needs_referral": False}

    async def ask_question(
        self,
        question: str,
        profile: Dict[str, Any],
        image_base64: Optional[str] = None,
        image_mime: Optional[str] = None,
        image_filename: str = "",
        chat_history: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        routed_ids = self.route_question(
            question,
            has_receipt_image=bool(image_base64),
            chat_history=chat_history,
        )
        agent_map = {
            "cost": self.cost_agent,
            "tax": self.tax_agent,
            "legal": self.legal_agent,
            "marketing": self.marketing_agent,
        }

        history_block = _format_chat_history(chat_history)
        doc_context = _build_profile_doc_context(profile)

        sub_results: List[Dict[str, str]] = []
        citations_by_id: Dict[str, Dict[str, Any]] = {}

        for aid in routed_ids:
            ag = agent_map[aid]
            res = await ag.analyze(
                question=question,
                profile=profile,
                image_base64=image_base64,
                image_mime=image_mime,
                history_block=history_block,
                doc_context=doc_context,
            )
            sub_results.append({"agent_id": aid, "agent_name": ag.name, "opinion": res["opinion"]})
            for doc in res["citations"]:
                citations_by_id[doc["id"]] = doc

        referral = self.check_individual_case_referral(question)
        citations = list(citations_by_id.values())

        synth_sys = (
            "你是台灣創業者的『總顧問 Agent』。請將底下專業子 Agent 的意見與官方法源整合成結構清晰、專業好讀的繁體中文建議（約 200~300 字），"
            "可使用條列重點與粗體標示關鍵數字與法規條文。請承接先前的對話脈絡，不要重複已經回答過的基本背景；若有上傳單據照片，請先說明單據憑證檢核結論。"
        )
        synth_user = (
            f"近期對話脈絡：\n{history_block}\n"
            f"創業者文件與預估狀態：\n{doc_context}\n"
            f"使用者最新提問：{question}\n"
            f"上傳單據檔名：{image_filename or '無'}\n"
            f"專家子 Agent 分析：{sub_results}\n"
            f"真人轉介評估：{referral}\n"
            "請輸出整合專業建議。"
        )
        integrated = await llm_client.chat(
            synth_sys, synth_user, temperature=0.3, image_base64=image_base64, image_mime=image_mime
        )
        if not integrated:
            blocks = [f"**【{r['agent_name']}專家分析】**\n{r['opinion']}" for r in sub_results]
            integrated = "\n\n".join(blocks)

        primary_cat = sub_results[0]["agent_name"] if sub_results else "總顧問建議"
        default_todo = {
            "title": f"跟進辦理：{question[:30]}{'...' if len(question) > 30 else ''}",
            "category": primary_cat,
            "agency": citations[0]["agency"] if citations else "創業地圖自主檢核",
            "due_days": 7,
            "source_url": citations[0]["official_url"] if citations else "https://startup.sme.gov.tw/",
            "source_label": citations[0]["title"] if citations else "官方知識庫",
            "note": "由 AI 總顧問諮詢室轉入之行動事項",
        }

        return {
            "engine": llm_client.get_status(),
            "routed_agents": routed_ids,
            "sub_results": sub_results,
            "integrated_answer": integrated,
            "citations": [
                {
                    "title": c["title"],
                    "agency": c["agency"],
                    "law_article": c["law_article"],
                    "official_url": c["official_url"],
                }
                for c in citations
            ],
            "referral": referral,
            "suggested_todo": referral.get("referral_todo") if referral.get("needs_referral") else default_todo,
        }

    async def suggest_next_step_after_completion(
        self,
        completed_todo: Dict[str, Any],
        remaining_todos: List[Dict[str, Any]],
        profile: Dict[str, Any],
    ) -> str:
        if not remaining_todos:
            return "恭喜完成所有首年開賣與合規準備里程碑！你已成功避開新手第一年最昂貴的法規罰單、稅籍追稅與成本盲區，正式達成「第一年站穩腳步」目標！"

        next_item = sorted(remaining_todos, key=lambda x: x.get("due_date", "9999-12-31"))[0]
        sys_p = "你是『總顧問 Agent』。創業者剛完成一項合規或籌備待辦並上傳憑證，請用 2~3 句簡潔專業的話肯定進度並指引下一步最優先事項。"
        usr_p = f"剛完成：{completed_todo['title']}\n下一項最優先：{next_item}\n品牌：{profile}"
        tip = await llm_client.chat(sys_p, usr_p, temperature=0.3)
        if not tip:
            tip = (
                f"已核銷完成「{completed_todo['title']}」，創業地圖進度已更新！"
                f"建議下一步優先處理：{next_item['title']}（主管機關：{next_item['agency']}，期限：{next_item['due_date']}）。"
            )
        return tip

    async def review_todo_proof(
        self,
        todo: Dict[str, Any],
        profile: Dict[str, Any],
        file_base64: Optional[str] = None,
        file_mime: Optional[str] = None,
        filename: str = "",
        proof_note: str = "",
    ) -> Dict[str, Any]:
        """
        【憑證與合約 AI 審閱】針對行動清單上傳之圖片／PDF 憑證（合約範本、食品登錄核准函、保單、稅籍／標示等）進行逐項檢核。
        """
        title = todo.get("title", "")
        if any(k in title for k in ["合約", "報價單", "著作權", "契約"]):
            doc_kind = "專案報價單與合約範本"
            checklist = [
                "明確記載專案工作範圍、交付項目與總價",
                "訂金比例（建議 30%～50%）與尾款付款條件",
                "修改次數上限與超次加價規則",
                "著作財產權歸屬條款（依著作權法第11、12條明定歸屬與授權範圍）",
            ]
        elif any(k in title for k in ["食品業者登錄", "非登不可"]):
            doc_kind = "食藥署食品業者登錄（非登不可）證明"
            checklist = [
                "登錄字號清晰可辨（如縣市英文字母開頭＋9碼＋5碼＋1碼）",
                "業者或商號名稱與品牌一致",
                "登錄業別符合實際營運（餐飲／製造／販售）",
                "已完成年度確認或仍在有效期間",
            ]
        elif any(k in title for k in ["責任險", "保險", "保單"]):
            doc_kind = "產品責任險保單"
            checklist = [
                "險種確認為「產品責任保險」",
                "被保險人名稱與商號／負責人一致",
                "保險期間尚未過期",
                "載明承保產品範圍與保險金額",
            ]
        elif any(k in title for k in ["標示", "過敏原"]):
            doc_kind = "食品／商品中文標示樣張"
            checklist = [
                "標示品名、內容物成分（依含量由高到低排序）與淨重／容量",
                "標示國內負責廠商名稱、電話與地址及原產地",
                "標示有效日期與法定過敏原醒語（如牛奶、蛋、堅果、麩質等）",
                "網購冷藏／生鮮食品已載明不適用消保法 7 日猶豫期告知",
            ]
        elif any(k in title for k in ["稅籍", "營業登記", "統編", "收據"]):
            doc_kind = "稅籍登記／營業憑證"
            checklist = [
                "載明統一編號或國稅局核准文號",
                "營業人名稱與設籍地址清晰可辨",
                "載明課稅方式（免用統一發票或使用統一發票）",
            ]
        else:
            doc_kind = f"「{title}」相關證明文件"
            checklist = [
                "文件內容確實與本項待辦主題相符（非空白或無關圖片）",
                "核發單位、廠商或簽署雙方名稱清楚可辨",
                "包含有效日期、申辦日期或編號等可追溯資訊",
                "無明顯缺漏欄位或模糊無法辨識之處",
            ]

        disclaimer = "AI 審閱僅協助核對必備欄位與條款是否齊全，不取代律師、會計師或主管機關正式審查。"
        engine_status = llm_client.get_status()

        if not file_base64:
            return {
                "reviewed": False,
                "passed": False,
                "verdict": "請先選擇檔案",
                "doc_kind": doc_kind,
                "summary": "尚未選擇圖片或 PDF 檔案，請先點「選擇檔案」後再進行 AI 審閱。",
                "checks": [{"item": c, "ok": False, "detail": "尚未提供檔案"} for c in checklist],
                "missing_suggestions": ["請上傳圖片（JPG/PNG/WebP）或 PDF 檔案進行審閱。"],
                "extracted_note": proof_note,
                "disclaimer": disclaimer,
                "engine": engine_status,
            }

        if not llm_client.is_live_ready() or engine_status.get("provider") != "gemini":
            reason = (
                "目前為離線示範模式（尚未設定 Gemini API Key），無法讀取圖片或 PDF 檔案內容。"
                if not llm_client.is_live_ready()
                else f"目前使用 {engine_status.get('display_name')}，本地文字模型無法直接讀取影像或掃描 PDF；請切換至 Google Gemini 引擎以啟用 AI 讀檔審閱。"
            )
            return {
                "reviewed": False,
                "passed": False,
                "verdict": "無法自動讀檔",
                "doc_kind": doc_kind,
                "summary": reason,
                "checks": [{"item": c, "ok": False, "detail": "請人工核對確認"} for c in checklist],
                "missing_suggestions": ["可於右上角「AI 引擎」設定 Gemini API Key 啟用讀檔審閱，或自行核對上述清單後直接核銷。"],
                "extracted_note": proof_note,
                "disclaimer": disclaimer,
                "engine": engine_status,
            }

        sys_prompt = (
            "你是台灣創業合規審閱專家。請嚴格檢視使用者上傳的檔案（圖片或 PDF）是否符合指定待辦事項的檢核清單。"
            "若檔案模糊、空白或與待辦完全無關，務必判定 passed=false 並 verdict='憑證不符'，切勿捏造檔案中未出現的字號或條款。"
            "只回傳合法 JSON，格式如下："
            '{"passed": true/false, "verdict": "審閱通過"|"建議補件修正"|"憑證不符", '
            '"summary": "80字內結論", '
            '"checks": [{"item": "檢核項", "ok": true/false, "detail": "看到的原文摘要或缺失說明(40字內)"}], '
            '"missing_suggestions": ["若缺漏，具體建議補上的條款或文件內容"], '
            '"extracted_note": "辨識出的字號/保單號/關鍵日期摘要，沒有就回傳空字串"}'
        )
        usr_prompt = (
            f"待辦事項：{title}\n"
            f"主管機關：{todo.get('agency', '')}\n"
            f"文件類型：{doc_kind}\n"
            f"品牌輪廓：{profile.get('brand_name', '')}（{profile.get('industry', '')}／{profile.get('venue_type', '')}）\n"
            f"上傳檔名：{filename}\n"
            f"使用者備註：{proof_note or '無'}\n"
            f"請逐項檢核以下 {len(checklist)} 點並輸出 JSON：\n"
            + "\n".join(f"{idx}. {c}" for idx, c in enumerate(checklist, 1))
        )

        raw = await llm_client.chat(
            sys_prompt,
            usr_prompt,
            temperature=0.1,
            expect_json=True,
            image_base64=file_base64,
            image_mime=file_mime,
        )
        parsed = llm_client.parse_json_safely(raw)
        if not parsed or not isinstance(parsed, dict):
            return {
                "reviewed": False,
                "passed": False,
                "verdict": "審閱失敗",
                "doc_kind": doc_kind,
                "summary": "AI 讀取檔案時發生暫時性錯誤（可能是檔案過大或 API 逾時），請壓縮檔案後重試或人工核對後核銷。",
                "checks": [{"item": c, "ok": False, "detail": "未能完成自動判讀"} for c in checklist],
                "missing_suggestions": ["請確認檔案大小在 5MB 以內、文字清晰後重試。"],
                "extracted_note": proof_note,
                "disclaimer": disclaimer,
                "engine": engine_status,
            }

        checks = parsed.get("checks") or []
        passed = bool(parsed.get("passed"))
        verdict = parsed.get("verdict") or ("審閱通過" if passed else "建議補件修正")
        return {
            "reviewed": True,
            "passed": passed,
            "verdict": verdict,
            "doc_kind": doc_kind,
            "summary": parsed.get("summary") or "",
            "checks": checks,
            "missing_suggestions": parsed.get("missing_suggestions") or [],
            "extracted_note": parsed.get("extracted_note") or proof_note,
            "disclaimer": disclaimer,
            "engine": engine_status,
        }


supervisor_agent = SupervisorAdvisorAgent()
