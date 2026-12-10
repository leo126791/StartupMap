"""
商業級 5 大 AI Agent 編排核心 (1 總顧問 + 4 專業子 Agent)
支援跨產業（餐飲烘焙、飲品餐車、服飾電商、個人接案服務）動態合規檢核、單據照片多模態辨識、真人專家轉介清單生成與進度閉環。
"""

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from agent_service import cost_answer, market_answer, promo, tuned_prompt, type_answer
from agent_service.kb_updater import kb_updater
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


ESTIMATED_LABELS = {
    "unit_price": "售價",
    "unit_variable_cost": "每份成本",
    "monthly_fixed_cost": "每月固定支出",
    "daily_units": "每天賣幾份",
    "weekly_work_hours": "每週工時",
    "startup_budget": "開店預算",
}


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
    est = [ESTIMATED_LABELS[k] for k in (profile.get("estimated_fields") or []) if k in ESTIMATED_LABELS]
    if est:
        parts.append(f"這些數字創業者沒填，是系統預設值，不是真實資料：{'、'.join(est)}。用到時請說明是暫估，並請他補上自己的數字")
    if unsure_fields:
        parts.append(f"創業者標記「還不清楚（暫以預設值估算）」的項目：{'、'.join(unsure_fields)}")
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
            f"創業者：{profile.get('brand_name', '')}，{profile.get('industry', '')}，{profile.get('city', '')}\n"
            f"文件與預估狀態：\n{doc_context or _build_profile_doc_context(profile)}\n"
            f"系統已經算好的數字（只能用這些，不可以自己算或改）：\n{cost_answer.facts(profile)}\n"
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
            if any(k in ESTIMATED_LABELS for k in profile.get("estimated_fields") or []):
                res += "\n\n其中有些數字是預設值暫估的，補上你自己的售價、成本和銷量會更準。"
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
            city=profile.get("city") or "",
            industry=profile.get("industry", ""),
            startup_budget=float(profile.get("startup_budget", 50000) or 50000),
        )
        docs = knowledge_base.search(question, categories=self.kb_categories, top_k=2)
        img_hint = "（使用者已附上單據影像，請一併辨識單據金額、憑證類型與報稅認列注意事項）" if image_base64 else ""
        prompt = (
            f"所在縣市：{profile.get('city') or '未填寫'}\n"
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
        "你是『法規合規 Agent』，專責實體餐飲店面與攤車的開店法規：攤販營業許可、店面使用執照與類組、消防安全設備與瓦斯用火安全、衛生稽查與從業人員健康檢查、油煙廢水等環保規範、食藥署食品業者登錄（非登不可），以及商標檢索與商品標示。"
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
            f"行銷知識庫：\n{knowledge_base.format_for_prompt(docs)}\n"
            f"{doc_context}\n\n"
            "不可以寫任何市場數據、百分比或調查結果；沒有資料就說資料庫沒收錄。\n"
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


_FOLLOW = re.compile(
    r"^(那|這|它|然後|所以|接著|接下來|再來|還有呢|為什麼|真的嗎|怎麼(申請|辦|弄|做|改|登記|查)|去哪|哪裡|要多久|多久|多少錢|要錢嗎|要準備|需要什麼|要帶)"
    r"|^(改|寫|再|換|縮|加|刪).{0,8}(短|長|次|一點|一個|版)"
)
_NEXT = re.compile(r"^(我|那|請問|現在|目前|那我|我現在|你覺得|我們)*(下一步|接下來)(我|我們)?(該|要|應該|可以|先)*(先)?(做|辦|準備|怎麼做|是)(什麼|甚麼|啥|哪些)?[？?]?$|(該|要|應該)(先)?從哪.{0,3}開始|(該|要|應該)?先(做|辦)(什麼|甚麼|哪)|我該做什麼")


def effective_question(question: str, history: Optional[List[Dict[str, Any]]]) -> str:
    """「那要怎麼申請？」這種追問，把上一題接上來，才知道在問什麼"""
    if not history or not _FOLLOW.search(question.strip()):
        return question
    top = knowledge_base.score(question)[:1]
    if top and top[0][0] >= 5 and len(question) > 6:
        return question                       # 這句話自己就說得清楚
    for m in reversed(history):
        prev = str(m.get("content", "")).strip()
        if m.get("role") == "user" and prev and not _FOLLOW.search(prev):
            return f"（前面在問：{prev[:80]}）{question}"
    return question


def tidy_tuned(text: str, question: str) -> str:
    """修掉「可以，48 歲超過上限，不能申請」這種前後相反的開頭"""
    first = re.split(r"[。\n]", text, maxsplit=1)[0]
    yes = re.match(r"^(可以|能|行|會|符合|有資格)(申請|的)?[，,、。 ]", first)
    no = re.search(r"不能|不行|不可以|不得|不符合|無法|沒有資格", first)
    if yes and no and not re.search(r"但|不過|除非|只要|如果|若|否則|而且", first):
        text = "不行，" + text[yes.end():]
    age = re.search(r"(\d{2})\s*歲", question)
    if age and re.search(r"青創|青年創業", question) and not 18 <= int(age.group(1)) <= 45:
        if not re.match(r"^(不|無法|沒辦法|很可惜|抱歉)", text):
            text = re.sub(r"^(可以|能|行|符合)(申請|的)?[，,、。 ]", "", text)
            text = f"不行，{age.group(1)} 歲不在 18～45 歲的申請範圍內。" + ("" if "不能申請" in first or "超過" in first else "\n") + (text if not yes else "\n".join(text.split("\n")[1:]))
    if re.search(r"登錄", question) and re.search(r"食品|非登不可|業者", question) and re.search(r"什麼時候|何時|多久前|開店前|開賣前|先", question) \
            and "尚未收錄" not in text and not re.search(r"(營業|開店|開賣)(之)?前", text):
        text = "**開始賣之前就要登錄好。**\n" + text
    return text.strip()


def fix_overview(text: Optional[str], sources: str) -> str:
    """總評裡 AI 常寫錯的詞和編的數字：毛利率寫成淨利率、打平寫成回本、資料裡沒有的金額"""
    if not text:
        return ""
    have = re.findall(r"毛利率 ?([\d.]+)%", sources)
    out = []
    for s in re.findall(r"[^。！？!?\n]+[。！？!?]?|\n", text):
        s = re.sub(r"淨利率|純益率|獲利率", "毛利率", s) if any(h in s for h in have) or not re.search(r"\d", s) else s
        if "淨利率" in s:
            continue
        if re.search(r"回本", s) and re.search(r"\d+ ?(份|杯|件|個(?!月))", s) and not re.search(r"個月", s):
            s = s.replace("回本點", "打平點").replace("回本", "打平")
        out.append(s)
    clean = cost_answer.drop_made_up("".join(out), sources)
    return clean if len(clean) >= 80 else ""    # 刪到只剩一兩句，就改用程式寫好的版本


def overview_sources(is_stall: bool) -> str:
    ids = ["legal-005" if is_stall else "legal-007", "legal-001", "truck-005" if is_stall else "legal-001"]
    ids = list(dict.fromkeys(ids))
    names = [f"{re.split('；|／', d['agency'])[0].replace('各直轄市、縣（市）', '各縣市').split('（')[0]}《{d['title'].split('：')[0].split('（')[0]}》" for i in ids for d in knowledge_base.docs if d["id"] == i]
    return "\n\n參考來源：" + "、".join(names) + "；金額是用你填的數字算的。每件待辦都附官方連結。"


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
        if not venue_type and "實體餐飲" in industry_str:
            venue_type = (
                "移動餐車／路邊流動攤" if "餐車" in industry_str
                else "市集／商圈固定攤位" if any(k in industry_str for k in ["攤車", "攤", "夜市", "市集"])
                else "有門市的實體店面（一樓／街邊店）" if "店面" in industry_str
                else ""
            )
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
            city=profile.get("city") or "",
            industry=industry_str,
            startup_budget=float(profile.get("startup_budget", 50000)),
        )

        today = datetime.now()
        todos: List[Dict[str, Any]] = []

        deadline_scale = float(profile.get("deadline_scale", 1.0) or 1.0)

        def _todo(title, category, agency, days, url, label, note, channel=""):
            days = max(1, round(days * deadline_scale))
            return {
                "id": f"todo-{uuid.uuid4().hex[:6]}",
                "title": title,
                "category": category,
                "agency": agency,
                "due_date": (today + timedelta(days=days)).strftime("%Y-%m-%d"),
                "source_url": url,
                "source_label": label,
                "note": note,
                "completed": False,
                "proof_filename": "",
                "proof_note": "",
                "proof_image_preview": "",
                "completed_at": "",
                "postponed_count": 0,
                "last_notified_channel": channel,
            }

        is_physical_food = "實體餐飲" in industry_str
        is_stall = is_physical_food and any(k in industry_str for k in ["攤車", "攤", "夜市", "市集", "餐車"])
        city_name = profile.get("city") or "所在縣市"

        # 依產業動態產生精準法規必辦事項
        if is_physical_food and is_stall:
            todos.append(_todo(
                "實地踩點：平日與假日晚上各去目標夜市或市集 2 次，記錄人潮、同類攤數量與售價",
                "成本試算", "總顧問・選點檢核", 4,
                "https://startup.sme.gov.tw/", "新創圓夢網",
                "同一條街賣一樣東西的攤位超過 3 攤，就要想清楚你的差異在哪裡", ""))
            todos.append(_todo(
                "向夜市自治會或市集主辦方確認攤位租金、押金、輪排方式，並簽好書面租約",
                "法規合規", "夜市自治會／市集主辦單位", 6,
                "https://law.moj.gov.tw/LawClass/LawSingle.aspx?pcode=K0040012&flno=82", "道路交通管理處罰條例第82條",
                "口頭約定最容易出事：租期、退租與漲價規則都要寫清楚", "LINE"))
            todos.append(_todo(
                f"向{city_name}政府申請攤販營業許可（部分夜市由自治會統一申請，先問清楚）",
                "法規合規", f"{city_name}政府（經發／產業局、市場處）・各縣市攤販管理自治條例", 9,
                "https://law.moj.gov.tw/LawClass/LawSingle.aspx?pcode=K0040012&flno=82", "道路交通管理處罰條例第82條",
                "未經許可在道路擺攤，處 1,200～2,400 元罰鍰，攤棚、攤架得沒入；各縣市申請資格與窗口不同", "LINE"))
            todos.append(_todo(
                "取得營業許可後，到食藥署「非登不可」平台完成食品業者登錄",
                "法規合規", "衛福部食藥署（食安法第8條第3項、第48條）", 12,
                "https://fadenbook.fda.gov.tw/", "食藥署非登不可平台",
                "經地方政府許可營業的攤販屬應登錄業者；未登錄經限期改正仍未改，處 3 萬～300 萬元罰鍰", "LINE"))
            todos.append(_todo(
                "瓦斯與用火安全檢查：確認鋼瓶在檢驗期限內、爐具管線由合格業者安裝、攤車備妥滅火器",
                "法規合規", f"{city_name}消防局（消防法第15條之4）", 14,
                "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0120001", "全國法規資料庫（消防法）",
                "夜市人潮密集，瓦斯外洩或用火不慎容易釀災；向合格瓦斯行購買鋼瓶", "LINE"))
        elif is_physical_food:
            todos.append(_todo(
                "實地踩點：平日與假日的用餐時段各去目標商圈 2 次，記錄人流、同業家數與客單價",
                "成本試算", "總顧問・選點檢核", 3,
                "https://startup.sme.gov.tw/", "新創圓夢網",
                "店面一簽就是 2～3 年，選錯地點是最貴的錯誤", ""))
            todos.append(_todo(
                "簽租約前，查詢店面的使用執照與使用類組，確認能否做餐飲或需辦變更使用",
                "法規合規", f"{city_name}建築主管機關（建築法第73條第2項）", 5,
                "https://law.moj.gov.tw/LawClass/LawSingle.aspx?pcode=D0070109&flno=73", "全國法規資料庫（建築法第73條）",
                "供不特定人餐飲且直接使用燃具的場所屬 B-3 類組；簽約裝潢後才發現不能做餐飲，損失最大", "LINE"))
            todos.append(_todo(
                "跟房東談好租約條款：免租裝潢期、排油煙管路與招牌位置、提前解約條件",
                "法規合規", "總顧問・租約檢核（可轉介律師審約）", 7,
                "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=B0000001", "全國法規資料庫（民法租賃）",
                "排煙管能不能走外牆、招牌能不能掛，簽約前不寫進合約，之後很難再談", "Email"))
            todos.append(_todo(
                f"向{city_name}政府辦理商業登記（行號）或公司登記",
                "財稅登記", f"{city_name}政府商業登記窗口（商業登記法）", 12,
                "https://gcis.nat.gov.tw/mainNew/", "經濟部商工行政服務入口網",
                "開店面通常需要商業登記；登記後才能用店名開立發票、申請補助與貸款", "Email"))
            todos.append(_todo(
                "完成商業登記後，到食藥署「非登不可」平台完成食品業者登錄",
                "法規合規", "衛福部食藥署（食安法第8條第3項）", 15,
                "https://fadenbook.fda.gov.tw/", "食藥署非登不可平台",
                "具商業、公司或稅籍登記的餐飲業屬應登錄業者；未登錄經限期改正仍未改，處 3 萬～300 萬元罰鍰", "LINE"))
            todos.append(_todo(
                "投保食品產品責任保險（有商業或公司登記的餐飲業者必保）",
                "法規合規", "衛福部食藥署（食安法第13條・食品業者投保產品責任保險）", 18,
                "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0040001", "全國法規資料庫（食安法）",
                "應投保而未投保，可依食安法處罰；保單也能保障客人吃壞肚子時的理賠", "Email"))
            todos.append(_todo(
                "確認營業場所應設置的消防安全設備，並規劃定期檢修申報",
                "法規合規", f"{city_name}消防局（消防法第6條、第9條）", 20,
                "https://law.moj.gov.tw/LawClass/LawSingle.aspx?pcode=D0120001&flno=9", "全國法規資料庫（消防法第9條）",
                "應設設備與申報頻率依場所規模、用途而定；開幕前先向消防局確認", "Email"))

        if is_physical_food:
            todos.append(_todo(
                "建立食材進貨憑證與冷藏溫度紀錄表，以備衛生局稽查",
                "法規合規", f"{city_name}衛生局（食品良好衛生規範準則）", 16,
                "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0040006", "全國法規資料庫（食品良好衛生規範準則）",
                "冷藏 7°C 以下、冷凍 -18°C 以下；進貨單據留存，出問題才能追溯來源", ""))
            todos.append(_todo(
                "安排所有食品從業人員（包含自己）完成健康檢查，之後每年至少一次",
                "法規合規", f"{city_name}衛生局（食品良好衛生規範準則附件二）", 15,
                "https://www.mlshb.gov.tw/nc/article?id=2622f601-92a8-4d03-b4db-cf2c7a7e16a2", "衛生局：從業人員健康檢查規定",
                "衛生稽查會查看作業場所清潔、食材保存與從業人員衛生", "Email"))
            todos.append(_todo(
                "規劃油煙、廚房廢水與垃圾廚餘的處理方式，避免被鄰居檢舉",
                "法規合規", f"{city_name}環境保護局（空氣污染防制法）", 17,
                "https://oaout.moenv.gov.tw/Law/LawContent.aspx?id=GL007785", "環境部：餐飲業空氣污染防制設施管理辦法",
                "油煙直排溝渠或造成異味可被查處；廢水油脂不可直接倒入水溝", ""))
        elif is_food:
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

        if is_physical_food:
            monthly_bep = int(cost_metrics.get("break_even_units_monthly", 0) or 0)
            daily_bep = -(-monthly_bep // 25)
            todos.append(_todo(
                f"試做 3 次算出真實單份成本，確認每月賣到 {monthly_bep} 份（約每天 {daily_bep} 份）才損益兩平",
                "成本試算", "成本試算 Agent 財務模型", 3,
                "https://smelearning.sme.gov.tw/", "中小企業網路大學校",
                f"目前毛利率 {cost_metrics.get('gross_margin_pct')}%、真實時薪約 NT${cost_metrics.get('real_hourly_wage')}/時；食材含耗損與包材都要算進去", ""))
            brand = str(profile.get("brand_name", ""))
            todos.append(_todo(
                "取好店名後，先到智慧財產局檢索商標是否已被註冊，再做招牌與包材"
                if (not brand or "店名未定" in brand or brand == "我的餐飲小店")
                else f"做招牌與包材前，先到智慧財產局檢索「{brand}」商標是否已被註冊",
                "品牌行銷", "經濟部智慧財產局（商標法第18條）", 21,
                "https://cloud.tipo.gov.tw/S282/OS0/OS0101.jsp", "智慧局商標檢索系統",
                "招牌做好才發現撞名，重做的錢比查詢多很多", ""))
            todos.append(_todo(
                ("先記好每天營收與進貨單據，月營收快到起徵點時再向國稅局辦理稅籍登記"
                 if "暫免" in str(tax_metrics.get("status", ""))
                 else "打電話問國稅局（0800-000-321）：流動攤要不要辦稅籍登記"
                 if str(tax_metrics.get("status", "")).startswith("先問國稅局")
                 else "向國稅局辦理稅籍登記，並確認要開統一發票還是免用發票"),
                "財稅登記", "財政部國稅局（營業稅法第13條、第28條）", 22,
                "https://www.etax.nat.gov.tw/etwmain/tax-info/understanding/tax-q-and-a/national/business-tax", "財政部稅務入口網",
                f"依你的預估營收：{tax_metrics['status']}。每月銷售額未達 20 萬元的小店，可申請免用統一發票、按 1% 查定課徵；收據與進貨單都要留", ""))
            todos.append(_todo(
                "開張前準備收款與價目牌：行動支付（LINE Pay、街口）、零錢、清楚的價目與過敏原標示",
                "品牌行銷", "總顧問・開張準備", 24,
                "https://startup.sme.gov.tw/", "新創圓夢網",
                "夜市、市集客人多半臨時起意，結帳越快、價目越清楚，排隊越不會流失", ""))
            todos.append(_todo(
                "開幕前 14 天：建立 Google 商家與 IG，公布開幕日、試吃或打卡優惠",
                "品牌行銷", "品牌行銷 Agent 社群排程", 26,
                "https://business.google.com/", "Google 商家檔案",
                "附近的人會用 Google 地圖找吃的；先建好商家檔案，開幕就有人找得到你", ""))
        else:
            todos.append(
                {
                    "id": f"todo-{uuid.uuid4().hex[:6]}",
                    "title": (
                        "取好店名後，先到智慧財產局檢索商標是否已被註冊，再做招牌與包材"
                        if "店名未定" in str(profile.get("brand_name", ""))
                        else f"至智慧財產局檢索「{profile.get('brand_name', '品牌名稱')}」商標是否已被搶註"
                    ),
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
        if is_physical_food:
            # 實體餐飲版待辦已涵蓋這些文件（攤販許可、健檢、消防、產品責任險），不重複產生
            covered_ids |= {"health_check", "venue_permit", "fire_safety", "liability_insurance"}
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
        facts = cost_answer.facts(profile)
        prompt_user = (
            f"健檢問卷：{profile}\n"
            f"系統算好的數字（照抄，不要改名稱：毛利率就寫毛利率、打平就寫打平）：\n{facts}\n"
            f"成本試算：{cost_metrics}\n"
            f"財稅評估：{tax_metrics}\n"
            f"文件齊備度：{doc_check['readiness_pct']}%，缺少：{[m['label'] for m in doc_check['missing']]}\n"
            f"創業者表示「還不清楚（暫以預設值估算）」的項目：{profile.get('unsure_fields') or '無'}\n"
            "請點出開賣前最關鍵的法規紅線、稅籍門檻與成本工時重點；若有標記「還不清楚」的項目，請提醒開賣前優先釐清這些預估數字。"
        )
        overview = fix_overview(await llm_client.chat(prompt_sys, prompt_user, temperature=0.3), prompt_user)
        if not overview and is_physical_food:
            first_step = (
                "先實地踩點，再跟夜市自治會或市集主辦方談好攤位與書面租約"
                if is_stall else
                "簽租約前先查店面的使用執照與使用類組，確認能做餐飲"
            )
            permit = "攤販營業許可與食藥署「非登不可」登錄" if is_stall else "商業登記、食藥署「非登不可」登錄與產品責任險"
            overview = (
                f"已完成「{profile.get('brand_name', '你的小店')}」（{profile.get('city') or '縣市未定'}・{'攤車' if is_stall else '店面'}）創業健檢！"
                f"總顧問把開張前要做的事排成 5 關，最重要的三件事：\n"
                f"1. 找地點：{first_step}；\n"
                f"2. 辦證照：{permit}，沒辦好就開賣最高可罰 300 萬元；\n"
                f"3. 算清楚：每月賣到 {cost_metrics.get('break_even_units_monthly')} 份才打平，真實時薪約 NT${cost_metrics.get('real_hourly_wage')}/時；{tax_metrics['status']}。"
            )
        if not overview:
            unsure_list = profile.get("unsure_fields") or []
            unsure_note = (
                f"\n4. 待釐清預估項：你對「{'、'.join(unsure_list)}」暫以同業參考值試算，建議開賣前先向廠商詢價或用儀表板滑桿微調。"
                if unsure_list
                else ""
            )
            overview = (
                f"已完成「{profile.get('brand_name', '新創品牌')}」（{profile.get('city') or '縣市未定'}・{industry_str}）創業健檢分析！"
                f"總顧問已協同成本試算、財稅登記、法規合規與品牌行銷四位專家，為你標出開賣前最關鍵的三道防線：\n"
                f"1. 合規防線：7 天內請優先完成產業強制登錄／標示檢核與智慧局商標查詢，避開高額行政罰鍰與撞名風險；\n"
                f"2. 財稅門檻：{tax_metrics['status']}；\n"
                f"3. 獲利與工時：每月達 {cost_metrics.get('break_even_units_monthly')} 件即損益兩平（預估 {cost_metrics.get('payback_months') or '-'} 個月回本），真實時薪約 NT${cost_metrics.get('real_hourly_wage')}/時。"
                f"{unsure_note}"
            )

        overview += type_answer.tip(profile) + overview_sources(is_stall)
        return {
            "engine": llm_client.get_status(),
            "advisor_overview": overview,
            "cost_metrics": cost_metrics,
            "tax_metrics": tax_metrics,
            "doc_check": doc_check,
            "subsidies": subsidies,
            "todos": todos,
        }

    @staticmethod
    def match_agents(question: str, has_receipt_image: bool = False) -> List[str]:
        """只看關鍵字，回傳這題屬於哪幾位顧問的專長（都不像就回傳空清單）。"""
        q = question.lower()
        strong = {
            "cost": ["成本", "改裝費", "攤位費", "損益", "回本", "打平", "定價", "售價", "價格", "毛利", "利潤", "賺多少", "賣幾份", "賣多少", "工時", "時薪", "租金", "預算", "算帳", "賠", "虧"],
            "tax": ["稅", "行號", "公司", "發票", "營登", "登記", "記帳", "收據", "單據", "統編", "國稅局", "補助", "貸款", "合夥", "勞報", "二代健保"],
            "legal": ["法規", "法律", "許可", "證照", "執照", "食安", "食品", "登錄", "非登不可", "商標", "搶註", "標示", "過敏原", "鑑賞期", "退貨", "消保", "罰", "合約", "契約", "租約", "合夥", "保險", "著作權", "路權", "消防", "瓦斯", "滅火器", "油煙", "環保", "廢水", "衛生", "稽查", "檢舉", "健康檢查", "改裝", "驗車", "文件", "缺漏", "健檢"],
            "marketing": ["行銷", "品牌", "店名", "社群", "文案", "貼文", "客源", "客人", "流量", "廣告", "預熱", "宣傳", "曝光", "優惠", "開幕活動", "threads", "臉書", "抖音", "小紅書"],
        }
        # 「改裝費」是錢的問題，不要因為「改裝」又算成法規
        hits = {a: [k for k in ks if k in q] for a, ks in strong.items()}
        if "改裝費" in q:
            hits["legal"] = [k for k in hits["legal"] if k != "改裝"]
        if re.search(r"(?<![a-z])(ig|fb)(?![a-z])", q):
            hits["marketing"].append("ig")
        if has_receipt_image:
            hits["tax"].append("單據")
        routed = [a for a in ["cost", "tax", "legal", "marketing"] if hits[a]]
        # 只提到「攤車、店面」這類場景詞、沒有更明確的字時，才交給法規
        if not routed and any(k in q for k in ["攤販", "擺攤", "攤車", "夜市", "市集", "店面", "租店", "餐車"]):
            routed = ["legal"]
        return routed

    def route_question(
        self,
        question: str,
        has_receipt_image: bool = False,
        chat_history: Optional[List[Dict[str, Any]]] = None,
    ) -> List[str]:
        question = knowledge_base.fix_typos(question)
        routed = self.match_agents(question, has_receipt_image)
        # 關鍵字沒認出來，但知識庫明顯有答案：把負責那筆資料的顧問也找來
        top = knowledge_base.score(question)[:1]
        if top and top[0][0] >= 5:
            owner = {"subsidy": "tax"}.get(top[0][1]["category"], top[0][1]["category"])
            if owner not in routed:
                routed.append(owner)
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

    def pick_tuned_docs(self, question: str, direct: str, routed_ids: Optional[List[str]] = None) -> Optional[List[Dict[str, Any]]]:
        """先找資料，再看最像的那筆屬於誰；回傳 None 代表這題不交給訓練好的模型。"""
        if routed_ids is None:
            routed_ids = self.route_question(question)
        if direct in ("cost", "marketing"):
            return None
        if direct:  # 使用者指定顧問，就只看那位顧問的資料
            return knowledge_base.search(question, categories=getattr(self, f"{direct}_agent").kb_categories, top_k=2)
        docs = knowledge_base.search(question, top_k=2)
        if docs and docs[0]["category"] in ("cost", "marketing"):
            return None
        if not docs and not set(routed_ids) & {"tax", "legal"}:
            return None
        return docs

    async def _ask_tuned(self, question: str, profile: Dict[str, Any], routed_ids: List[str], direct: str = "") -> Optional[Dict[str, Any]]:
        """用訓練好的模型回答。成本、行銷題有另外的算法，交回原本的流程；連不上也一樣。"""
        if llm_client.provider != "aup_tuned":
            return None
        docs = self.pick_tuned_docs(question, direct, routed_ids)
        if docs is None:
            return None
        today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
        who = str(profile.get("venue_type") or profile.get("business_type") or "小吃攤")
        text = await llm_client.chat(tuned_prompt.SYSTEM, tuned_prompt.user_prompt(question, docs, today, who), temperature=0)
        return {"text": tidy_tuned(text, question), "docs": docs} if text else None

    def _tuned_result(self, tuned: Dict[str, Any], question: str, routed_ids: List[str],
                      direct: str, suggested_advisors: List[str]) -> Dict[str, Any]:
        docs = tuned["docs"]
        referral = self.check_individual_case_referral(question)
        # 模型說知識庫沒有，就不要附上無關的出處
        cites = [] if "尚未收錄" in tuned["text"] else docs
        todo = {
            "title": f"跟進辦理：{question[:30]}{'...' if len(question) > 30 else ''}",
            "category": "、".join("財稅登記" if a == "tax" else "法規合規" for a in routed_ids),
            "agency": cites[0]["agency"] if cites else "創業地圖自主檢核",
            "due_days": 7,
            "source_url": cites[0]["official_url"] if cites else "https://startup.sme.gov.tw/",
            "source_label": cites[0]["title"] if cites else "官方知識庫",
            "note": "由 AI 總顧問諮詢室轉入之行動事項",
        }
        return {
            "engine": llm_client.get_status(),
            "routed_agents": routed_ids,
            "advisor": direct or "supervisor",
            "suggested_advisors": suggested_advisors,
            "sub_results": [],
            "integrated_answer": tuned["text"],
            "citations": [
                {"title": c["title"], "agency": c["agency"], "law_article": c["law_article"],
                 "official_url": c["official_url"], **kb_updater.annotate(c)}
                for c in cites
            ],
            "referral": referral,
            "suggested_todo": referral.get("referral_todo") if referral.get("needs_referral") else todo,
        }

    async def _cost_result(self, solved: str, question: str, profile: Dict[str, Any], direct: str) -> Dict[str, Any]:
        """程式算好的答案；有接 AI 時請它補一句建議，建議裡不准出現新的數字"""
        tip = None
        if llm_client.is_live_ready():
            tip = await llm_client.chat(
                "你是台灣餐飲創業的成本顧問。系統已經算好答案，你只要補一句實用的建議（50 字內、白話、繁體中文）。不要重複答案，不要寫任何數字，也不要自己計算。",
                f"創業者：{profile.get('industry', '')}\n問題：{question}\n系統算好的答案：{solved}\n請只寫一句建議。",
                temperature=0.2,
            )
            tip = (tip or "").strip().split("\n")[0][:90]
            if re.search(r"\d", tip) or len(tip) < 6:
                tip = None
        docs = [d for d in knowledge_base.docs if d["id"] == "cost-001"]
        return {
            "engine": llm_client.get_status(), "routed_agents": ["cost"], "advisor": direct or "supervisor",
            "suggested_advisors": [], "sub_results": [], "suggested_todo": None,
            "integrated_answer": solved + (f"\n\n**建議**：{tip}" if tip else ""),
            "citations": [market_answer.yours()] + [
                {"title": c["title"], "agency": c["agency"], "law_article": c["law_article"],
                 "official_url": c["official_url"], **kb_updater.annotate(c)} for c in docs
            ],
            "referral": {"needs_referral": False},
        }

    def _next_step_result(self, todos: List[Dict[str, Any]], advisor: str) -> Dict[str, Any]:
        """「我下一步該做什麼」：直接看待辦清單回答"""
        left = sorted((t for t in todos if not t.get("completed")), key=lambda t: t.get("due_date") or "9999")
        if left:
            t = left[0]
            txt = f"下一步先做這件：**{t['title']}**（{t.get('due_date', '')} 前）。"
            if t.get("note"):
                txt += f"\n\n為什麼：{t['note']}。"
            if t.get("agency"):
                txt += f"\n\n找誰：{t['agency']}"
            if left[1:3]:
                txt += "\n\n做完之後接著：\n" + "\n".join(f"- {x['title']}（{x.get('due_date', '')} 前）" for x in left[1:3])
            txt += f"\n\n你的待辦清單還有 {len(left)} 件，都可以點進去看步驟。"
        else:
            txt = "你的待辦都完成了！可以到「修改我的資料」更新數字，看看還有沒有要補的。"
        return {
            "engine": llm_client.get_status(), "routed_agents": [advisor] if advisor in ("cost", "tax", "legal", "marketing") else [],
            "advisor": advisor or "supervisor", "suggested_advisors": [], "sub_results": [],
            "citations": [market_answer.from_todo(t) for t in left[:1]],
            "suggested_todo": None, "integrated_answer": txt, "referral": {"needs_referral": False},
        }

    async def ask_question(self, question: str, profile: Dict[str, Any], **kw: Any) -> Dict[str, Any]:
        """每一則回覆都要有參考來源：查不到資料的，標示清楚並告訴使用者去哪裡確認"""
        result = await self._ask(question, profile, **kw)
        if not result["citations"]:
            result["citations"] = market_answer.fallback(result)
        return result

    def _market_result(self, found: tuple, advisor: str) -> Dict[str, Any]:
        text, docs = found
        return {
            "engine": llm_client.get_status(), "routed_agents": ["marketing"], "advisor": advisor or "supervisor",
            "suggested_advisors": [], "sub_results": [], "suggested_todo": None, "integrated_answer": text,
            "citations": [market_answer.cite(d) for d in docs], "referral": {"needs_referral": False},
        }

    async def _ask(
        self,
        question: str,
        profile: Dict[str, Any],
        image_base64: Optional[str] = None,
        image_mime: Optional[str] = None,
        image_filename: str = "",
        chat_history: Optional[List[Dict[str, Any]]] = None,
        advisor: str = "",
        todos: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        if not image_base64 and knowledge_base.is_gibberish(question):
            return {
                "engine": llm_client.get_status(), "routed_agents": [], "advisor": advisor or "supervisor",
                "suggested_advisors": [], "sub_results": [], "citations": [], "suggested_todo": None,
                "integrated_answer": "我看不太懂這個問題，可以換個說法嗎？例如：「擺攤要不要登記？」「青創貸款怎麼申請？」",
                "referral": {"needs_referral": False},
            }
        if not image_base64 and todos and _NEXT.search(question.strip()):
            return self._next_step_result(todos, advisor)
        found = None if image_base64 else market_answer.answer(question, profile)
        if found:
            return self._market_result(found, advisor)
        found = None if image_base64 else type_answer.answer(question, profile, live=llm_client.is_live_ready())
        if found:
            agent = "cost" if found[1][-1]["id"].startswith("cost") else "marketing"
            return {**self._market_result(found, advisor), "routed_agents": [agent]}
        original, question = question, effective_question(question, chat_history)
        if not image_base64 and advisor in ("", "supervisor", "marketing"):
            found = await promo.answer(question, original, profile, chat_history, _format_chat_history(chat_history) if chat_history else "")
            if found:
                return self._market_result(found, advisor)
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
        # 使用者指定找某位顧問：只由他回答；問題若屬於別人的專長，附上建議改問誰
        direct = advisor if advisor in agent_map else ""
        suggested_advisors: List[str] = []
        if direct:
            matched = self.match_agents(original)
            if matched and direct not in matched:
                suggested_advisors = matched
            routed_ids = [direct]

        # 成本題能算的就由程式算，AI 只補一句講解
        if routed_ids == ["cost"] and not image_base64:
            solved = cost_answer.answer(original, profile, chat_history)
            if solved:
                return await self._cost_result(solved, original, profile, direct)

        # 選了自己訓練的模型：法規、稅務題交給它直接看知識庫回答
        tuned = await self._ask_tuned(question, profile, routed_ids, direct) if not image_base64 else None
        if tuned:
            owner = {"tax": "tax", "subsidy": "tax", "legal": "legal"}
            if tuned["docs"] and not direct:
                routed_ids = list(dict.fromkeys(owner[d["category"]] for d in tuned["docs"] if d["category"] in owner))
            return self._tuned_result(tuned, original, routed_ids, direct, suggested_advisors)

        history_block = _format_chat_history(chat_history)
        doc_context = _build_profile_doc_context(profile)
        if "cost" in routed_ids:
            doc_context += f"\n系統算好的數字（只能用這些，不可以自己算或編）：\n{cost_answer.facts(profile)}"
        card_docs: List[Dict[str, Any]] = []
        if set(routed_ids) & {"cost", "marketing"}:
            card_text, card_docs = type_answer.context(original, profile)
            doc_context += card_text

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

        referral = self.check_individual_case_referral(original)
        citations = list(citations_by_id.values())

        synth_sys = (
            "你是台灣創業者的『總顧問 Agent』。請將底下專業子 Agent 的意見與官方法源整合成結構清晰、專業好讀的繁體中文建議（約 200~300 字），"
            "可使用條列重點與粗體標示關鍵數字與法規條文。請承接先前的對話脈絡，不要重複已經回答過的基本背景；若有上傳單據照片，請先說明單據憑證檢核結論。"
        )
        if direct:
            names = "、".join(agent_map[a].name for a in suggested_advisors)
            synth_sys = (
                f"你是台灣餐飲創業者的『{agent_map[direct].name}顧問』，使用者指定要找你單獨聊。請用第一人稱、親切好懂的繁體中文回答（約 200 字），"
                "從你的專業出發，可用條列與粗體標示關鍵數字與法規條文，不要重複已經回答過的內容；若有上傳照片，請先說明檢查結果。"
                + (f"這題比較屬於{names}顧問的專長，請先簡短回應，再建議使用者改問他。" if names else "")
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
        if integrated and routed_ids in (["cost"], ["marketing"]) and llm_client.provider == "aup_tuned":
            # 小模型會編數字：沒有根據的句子拿掉，全拿光就只給算好的數字
            source = f"{original}\n{doc_context}\n" + knowledge_base.format_for_prompt(list(citations_by_id.values()))
            integrated = cost_answer.drop_made_up(integrated, source) or (
                "這題我手上沒有可靠的資料，不敢亂猜。" + ("目前能確定的是你自己的數字：\n" + cost_answer.facts(profile) if routed_ids == ["cost"] else "可以先看下面的參考來源，或換個更具體的問法。"))
        if integrated and "cost" in routed_ids:
            integrated = cost_answer.say_daily(integrated, profile)
        if not integrated:
            blocks = [f"**【{r['agent_name']}專家分析】**\n{r['opinion']}" for r in sub_results]
            integrated = (
                f"這題比較屬於**{'、'.join(agent_map[a].name for a in suggested_advisors)}顧問**的專長，換他來回答會更準確。"
                if suggested_advisors
                else sub_results[0]["opinion"]
            ) if direct and sub_results else "\n\n".join(blocks)

        primary_cat = sub_results[0]["agent_name"] if sub_results else "總顧問建議"
        default_todo = {
            "title": f"跟進辦理：{original[:30]}{'...' if len(original) > 30 else ''}",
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
            "advisor": direct or "supervisor",
            "suggested_advisors": suggested_advisors,
            "sub_results": sub_results,
            "integrated_answer": integrated,
            "citations": [
                {
                    "title": c["title"],
                    "agency": c["agency"],
                    "law_article": c["law_article"],
                    "official_url": c["official_url"],
                    **kb_updater.annotate(c),
                }
                for c in citations
            ] + [market_answer.cite(d) for d in card_docs],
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
        link = next_item.get("source_label") or next_item.get("agency")
        return f"{tip}\n\n參考來源：{link}" if link else tip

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
