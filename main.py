"""
創途 StartupMap — 台灣個人創業者 AI 總顧問平台 (FastAPI 主伺服器)
"""

import os
from typing import Any, Dict, List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agent_service.agents import supervisor_agent
from agent_service.llm_client import llm_client
from agent_service.state_store import state_store
from agent_service.tools import VENUE_TYPES, calculate_cost_and_labor, check_document_readiness

app = FastAPI(
    title="創途 StartupMap — 台灣新手創業 AI 總顧問平台 API",
    description="總顧問 Agent + 成本試算 / 財稅登記 / 法規合規 / 品牌行銷，支援 Google Gemini 與 AMD AUP Learning Cloud ROCm 雙引擎切換。",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(BASE_DIR, "web_app")
if os.path.exists(WEB_DIR):
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


# =====================================================================
# Request Models
# =====================================================================

class EngineConfigRequest(BaseModel):
    provider: Optional[str] = Field(default=None, description="gemini | aup_ollama | aup_vllm")
    gemini_api_key: Optional[str] = None
    aup_base_url: Optional[str] = None
    aup_model: Optional[str] = None


class RegisterRequest(BaseModel):
    email: str
    password: str
    name: str = ""


class LoginRequest(BaseModel):
    email: str
    password: str


class GoogleLoginRequest(BaseModel):
    as_new_user: bool = False


class ResetPasswordRequest(BaseModel):
    email: str
    new_password: str


class OnboardingRequest(BaseModel):
    brand_name: str = "微光半熟手作甜點"
    industry: str = "餐飲烘焙（手作甜點網售）"
    channel: str = "IG 社群接單＋冷藏宅配"
    city: str = "新北市"
    venue_type: str = ""
    held_docs: List[str] = Field(default_factory=list)
    unsure_fields: List[str] = Field(default_factory=list)
    stage: str = "籌備中（預計 1 個月內開賣）"
    startup_budget: float = 50000
    monthly_fixed_cost: float = 8500
    unit_price: float = 480
    unit_variable_cost: float = 175
    expected_monthly_revenue: float = 65000
    weekly_work_hours: float = 28


class SimulatorRequest(BaseModel):
    startup_budget: float
    monthly_fixed_cost: float
    unit_price: float
    unit_variable_cost: float
    expected_monthly_revenue: float
    weekly_work_hours: float


class ComplianceCheckRequest(BaseModel):
    venue_type: str = ""
    industry: str = ""
    held_docs: List[str] = Field(default_factory=list)
    expected_monthly_revenue: float = 0


class AdvisorAskRequest(BaseModel):
    save_history: bool = True
    question: str
    image_base64: Optional[str] = None
    image_mime: Optional[str] = None
    image_filename: str = ""


class AddTodoRequest(BaseModel):
    title: str
    category: str = "總顧問建議"
    agency: str = "主管機關"
    due_days: int = 7
    source_url: str = "https://startup.sme.gov.tw/"
    source_label: str = "官方參考出處"
    note: str = ""


class CompleteTodoRequest(BaseModel):
    completed: bool = True
    proof_filename: str = ""
    proof_note: str = ""
    proof_image_preview: str = ""


class ReviewTodoProofRequest(BaseModel):
    file_base64: Optional[str] = None
    file_mime: Optional[str] = None
    filename: str = ""
    proof_note: str = ""


class PushNotifyRequest(BaseModel):
    channel: str = "LINE"


# =====================================================================
# Endpoints
# =====================================================================

@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    return FileResponse(
        os.path.join(WEB_DIR, "index.html"),
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


@app.get("/api/v1/status")
async def get_status() -> Dict[str, Any]:
    return {
        "engine": llm_client.get_status(),
        "agents": [
            {"id": "supervisor", "name": "總顧問 Agent", "desc": "產出個人創業地圖、判斷問題類別、整合回答與下一步導航"},
            {"id": "cost", "name": "成本試算", "desc": "損益兩平、回本期與工時時薪檢核"},
            {"id": "tax", "name": "財稅登記", "desc": "行號與公司比較、稅籍門檻與補助配對"},
            {"id": "legal", "name": "法規合規", "desc": "食安登錄、商品標示、商標檢索與消保"},
            {"id": "marketing", "name": "品牌行銷", "desc": "開賣前社群冷啟動排程與高轉換文案"},
        ],
        "current_user": state_store.get_current_user_public(),
    }


@app.post("/api/v1/config")
async def update_config(req: EngineConfigRequest) -> Dict[str, Any]:
    engine = llm_client.set_runtime_config(
        provider=req.provider,
        gemini_api_key=req.gemini_api_key,
        aup_base_url=req.aup_base_url,
        aup_model=req.aup_model,
    )
    return {"ok": True, "engine": engine}


# --- 帳號註冊、登入、Google 登入、重設密碼 ---
@app.post("/api/v1/auth/register")
async def auth_register(req: RegisterRequest) -> Dict[str, Any]:
    try:
        user = state_store.register_user(req.email, req.password, req.name, provider="email")
        return {"ok": True, "user": user}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/v1/auth/login")
async def auth_login(req: LoginRequest) -> Dict[str, Any]:
    try:
        user = state_store.login_user(req.email, req.password)
        return {"ok": True, "user": user}
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))


@app.post("/api/v1/auth/demo-newbie")
async def auth_demo_newbie() -> Dict[str, Any]:
    user = state_store.reset_demo_newbie()
    return {"ok": True, "user": user}


@app.post("/api/v1/auth/google")
async def auth_google(req: GoogleLoginRequest) -> Dict[str, Any]:
    user = state_store.google_one_click_login(as_new_user=req.as_new_user)
    return {"ok": True, "user": user}


@app.post("/api/v1/auth/reset-password")
async def auth_reset_password(req: ResetPasswordRequest) -> Dict[str, Any]:
    try:
        return state_store.reset_password(req.email, req.new_password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/v1/auth/logout")
async def auth_logout() -> Dict[str, Any]:
    state_store.logout_user()
    return {"ok": True}


# --- 創業健檢與即時財務模擬 ---
@app.post("/api/v1/onboarding")
async def submit_onboarding(req: OnboardingRequest) -> Dict[str, Any]:
    profile = req.model_dump()
    roadmap = await supervisor_agent.generate_onboarding_roadmap(profile)
    updated_user = state_store.save_onboarding_result(profile, roadmap)
    return {"roadmap": roadmap, "user": updated_user}


@app.get("/api/v1/venue-types")
async def get_venue_types() -> Dict[str, Any]:
    return {"venue_types": VENUE_TYPES}


@app.post("/api/v1/compliance/check")
async def compliance_check(req: ComplianceCheckRequest) -> Dict[str, Any]:
    return check_document_readiness(
        venue_type=req.venue_type,
        industry=req.industry,
        held_docs=req.held_docs,
        expected_monthly_revenue=req.expected_monthly_revenue,
    )


@app.post("/api/v1/cost/simulate")
async def simulate_cost(req: SimulatorRequest) -> Dict[str, Any]:
    return calculate_cost_and_labor(
        startup_budget=req.startup_budget,
        monthly_fixed_cost=req.monthly_fixed_cost,
        unit_price=req.unit_price,
        unit_variable_cost=req.unit_variable_cost,
        expected_monthly_revenue=req.expected_monthly_revenue,
        weekly_work_hours=req.weekly_work_hours,
    )


# --- AI 總顧問諮詢（含單據照片上傳與對話持久化） ---
@app.post("/api/v1/advisor/ask")
async def advisor_ask(req: AdvisorAskRequest) -> Dict[str, Any]:
    if not req.question.strip() and not req.image_base64:
        raise HTTPException(status_code=400, detail="請輸入問題或上傳單據照片")
    user_rec = state_store.get_current_user_record()
    profile = user_rec.get("profile") or {}
    recent_history = (user_rec.get("chat_history") or [])[-8:]
    q_text = req.question.strip() or f"請協助檢核這張單據照片（{req.image_filename or '上傳憑證'}）的報稅與合規注意事項。"

    result = await supervisor_agent.ask_question(
        question=q_text,
        profile=profile,
        image_base64=req.image_base64,
        image_mime=req.image_mime,
        image_filename=req.image_filename,
        chat_history=recent_history,
    )

    auto_added_referral_todo = False
    if not req.save_history:
        result["auto_added_referral_todo"] = False
        return result
    if result.get("referral", {}).get("needs_referral") and result.get("suggested_todo"):
        td = result["suggested_todo"]
        state_store.add_todo(
            title=td["title"],
            category=td.get("category", "轉介真人專家"),
            agency=td.get("agency", "新創圓夢網／記帳士"),
            due_days=int(td.get("due_days", 5)),
            source_url=td.get("source_url", "https://startup.sme.gov.tw/"),
            source_label=td.get("source_label", "新創圓夢網"),
            note=td.get("note", ""),
        )
        auto_added_referral_todo = True

    result["auto_added_referral_todo"] = auto_added_referral_todo
    preview_data = (
        f"data:{req.image_mime};base64,{req.image_base64}"
        if (req.image_base64 and req.image_mime and len(req.image_base64) < 350000)
        else ""
    )
    updated_user = state_store.append_chat_turn(
        user_question=q_text,
        image_filename=req.image_filename,
        image_preview=preview_data,
        assistant_payload=result,
    )
    result["user"] = updated_user
    return result


@app.delete("/api/v1/advisor/history")
async def clear_advisor_history() -> Dict[str, Any]:
    return {"ok": True, "user": state_store.clear_chat_history()}


# --- 待辦清單、LINE/Email 推播、延後 3 天與憑證核銷 ---
@app.post("/api/v1/todos")
async def create_todo(req: AddTodoRequest) -> Dict[str, Any]:
    user = state_store.add_todo(
        title=req.title,
        category=req.category,
        agency=req.agency,
        due_days=req.due_days,
        source_url=req.source_url,
        source_label=req.source_label,
        note=req.note,
    )
    return {"ok": True, "user": user}


@app.post("/api/v1/todos/{todo_id}/postpone")
async def postpone_todo(todo_id: str) -> Dict[str, Any]:
    try:
        user = state_store.postpone_todo_3_days(todo_id)
        return {"ok": True, "user": user}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/v1/todos/{todo_id}/review")
async def review_todo_proof(todo_id: str, req: ReviewTodoProofRequest) -> Dict[str, Any]:
    user_rec = state_store.get_current_user_record()
    target = next((t for t in user_rec["todos"] if t["id"] == todo_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="找不到該筆待辦事項")

    review = await supervisor_agent.review_todo_proof(
        todo=target,
        profile=user_rec.get("profile") or {},
        file_base64=req.file_base64,
        file_mime=req.file_mime,
        filename=req.filename,
        proof_note=req.proof_note,
    )
    return {"ok": True, "todo_id": todo_id, "review": review}


@app.post("/api/v1/todos/{todo_id}/complete")
async def complete_todo(todo_id: str, req: CompleteTodoRequest) -> Dict[str, Any]:
    user_rec = state_store.get_current_user_record()
    target = next((t for t in user_rec["todos"] if t["id"] == todo_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="找不到該筆待辦事項")

    remaining = [t for t in user_rec["todos"] if t["id"] != todo_id and not t.get("completed")]
    next_tip = ""
    if req.completed:
        next_tip = await supervisor_agent.suggest_next_step_after_completion(
            completed_todo=target,
            remaining_todos=remaining,
            profile=user_rec.get("profile") or {},
        )
    preview_safe = req.proof_image_preview if len(req.proof_image_preview) < 350000 else ""
    user = state_store.complete_todo_with_proof(
        todo_id=todo_id,
        completed=req.completed,
        proof_filename=req.proof_filename,
        proof_note=req.proof_note,
        proof_image_preview=preview_safe,
        advisor_next_tip=next_tip,
    )
    return {"ok": True, "advisor_next_tip": next_tip, "user": user}


@app.post("/api/v1/todos/{todo_id}/notify")
async def send_push_reminder(todo_id: str, req: PushNotifyRequest) -> Dict[str, Any]:
    try:
        item = state_store.record_push_notification(todo_id, req.channel)
        return {
            "ok": True,
            "channel": req.channel,
            "todo": item,
            "user": state_store.get_current_user_public(),
        }
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
