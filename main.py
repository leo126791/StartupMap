"""
創途 Startup Compass — 台灣個人創業者 AI 總顧問平台 (FastAPI 主伺服器)
"""

import asyncio
import hashlib
import os
import secrets
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Literal, Optional
from urllib.parse import unquote

import uvicorn
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agent_service.agents import supervisor_agent
from agent_service.kb_updater import auto_update_enabled, kb_updater
from agent_service.llm_client import llm_client
from agent_service.onboarding_chat import onboarding_chat_turn
from agent_service.welcome import build_profile_from_welcome, welcome_summary
from agent_service.products import MAX_FILE_BYTES, SheetError, build_template, clean_products, parse_sheet
from agent_service.state_store import NotLoggedIn, current_session, state_store
from agent_service.tools import VENUE_TYPES, calculate_cost_and_labor, check_document_readiness

@asynccontextmanager
async def lifespan(_: FastAPI):
    """網站開著的時候，背景每週一自動更新知識庫"""
    task = asyncio.create_task(kb_updater.run_forever()) if auto_update_enabled() else None
    yield
    if task:
        task.cancel()


app = FastAPI(
    lifespan=lifespan,
    title="創途 Startup Compass — 台灣新手創業 AI 總顧問平台 API",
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


# --- 登入狀態：靠 cookie 認瀏覽器，多人同時用才不會互相蓋掉 ---
# cookie 名字帶資料夾代號，同一台電腦開兩份網站（不同 port）才不會互相登出
_COOKIE = "sc_" + hashlib.sha256(BASE_DIR.encode()).hexdigest()[:6]


@app.middleware("http")
async def session_middleware(request: Request, call_next):
    if not request.url.path.startswith("/api/"):
        return await call_next(request)
    session = {"token": request.cookies.get(_COOKIE, ""), "device": request.cookies.get(_COOKIE + "_d", ""), "changed": False}
    new_device = not session["device"]
    if new_device:
        session["device"] = secrets.token_urlsafe(16)
    current_session.set(session)
    # 同一個瀏覽器在別的分頁換了帳號：舊分頁的操作不能寫進新帳號
    expected = unquote(request.headers.get("x-sc-user", ""))
    if expected and not request.url.path.startswith("/api/v1/auth/"):
        actual = state_store.current_email()
        if actual and actual != expected:
            return JSONResponse({"detail": "這個瀏覽器已經換成別的帳號了"}, status_code=409, headers={"X-SC-Switched": "1"})
    response = await call_next(request)
    opts = {"path": "/", "httponly": True, "samesite": "lax", "max_age": 30 * 86400}
    if session["changed"]:
        if session["token"]:
            response.set_cookie(_COOKIE, session["token"], **opts)
        else:
            response.delete_cookie(_COOKIE, path="/")
    if new_device:
        response.set_cookie(_COOKIE + "_d", session["device"], **{**opts, "max_age": 365 * 86400})
    return response


@app.exception_handler(NotLoggedIn)
async def _not_logged_in(_: Request, __: NotLoggedIn) -> JSONResponse:
    return JSONResponse({"detail": "請先登入"}, status_code=401)


# =====================================================================
# Request Models
# =====================================================================

class EngineConfigRequest(BaseModel):
    provider: Optional[str] = Field(default=None, description="gemini | aup_ollama | aup_vllm | aup_tuned")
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
    estimated_fields: List[str] = Field(default_factory=list)  # 沒聊到、先用預設值的欄位
    stage: str = "籌備中（預計 1 個月內開賣）"
    startup_budget: float = 50000
    monthly_fixed_cost: float = 8500
    unit_price: float = 480
    unit_variable_cost: float = 175
    expected_monthly_revenue: float = 65000
    weekly_work_hours: float = 28
    deadline_scale: float = 1.0
    products: List[Dict[str, Any]] = Field(default_factory=list)  # 多商品的售價與成本
    products_estimated: bool = False  # 有商品沒填份數，平均值是暫估


class WelcomeRequest(BaseModel):
    answers: Dict[str, Any] = Field(default_factory=dict)


class OnboardingChatRequest(BaseModel):
    messages: List[Dict[str, str]] = Field(default_factory=list)
    profile: Dict[str, Any] = Field(default_factory=dict)
    considerations: List[str] = Field(default_factory=list)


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


class TodoStepRequest(BaseModel):
    step: int = 0


class HeldDocsRequest(BaseModel):
    held_docs: List[str] = Field(default_factory=list)


ChatAdvisor = Literal["", "cost", "tax", "legal", "marketing"]


class ChatCreateRequest(BaseModel):
    title: str = ""
    advisor: ChatAdvisor = ""


class ChatUpdateRequest(BaseModel):
    title: Optional[str] = None
    pinned: Optional[bool] = None
    advisor: Optional[ChatAdvisor] = None


class AdvisorAskRequest(BaseModel):
    chat_id: str = ""
    advisor: str = ""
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


class RescheduleTodoRequest(BaseModel):
    due_date: str


class UpdateTodoRequest(BaseModel):
    title: Optional[str] = None
    note: Optional[str] = None
    category: Optional[str] = None


class CompetitionRequest(BaseModel):
    road: str
    district: str = ""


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


# --- 知識庫自動更新 ---

def _local_only(request: Request) -> None:
    if not request.client or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(status_code=403, detail="只有開伺服器的這台電腦可以操作")


_kb_jobs: set = set()


@app.get("/api/v1/kb/status")
async def kb_status() -> Dict[str, Any]:
    return kb_updater.status()


@app.post("/api/v1/kb/check")
async def kb_check(request: Request) -> Dict[str, Any]:
    _local_only(request)
    if not kb_updater.lock.locked():
        job = asyncio.create_task(kb_updater.tick(force=True))
        _kb_jobs.add(job)
        job.add_done_callback(_kb_jobs.discard)
    return {"ok": True}


@app.post("/api/v1/kb/resume")
async def kb_resume(request: Request) -> Dict[str, Any]:
    _local_only(request)
    return {"ok": True, "count": kb_updater.resume_held()}


@app.post("/api/v1/kb/{doc_id}/restore")
async def kb_restore(doc_id: str, request: Request) -> Dict[str, Any]:
    _local_only(request)
    if kb_updater.lock.locked():
        raise HTTPException(status_code=409, detail="正在檢查中，等一下再試")
    try:
        kb_updater.restore(doc_id)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e.args[0]))
    return {"ok": True}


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
    user = state_store.google_one_click_login()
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
    state_store.get_current_user_record()
    profile = req.model_dump()
    profile["products"] = clean_products(profile["products"])
    roadmap = await supervisor_agent.generate_onboarding_roadmap(profile)
    updated_user = state_store.save_onboarding_result(profile, roadmap)
    welcome = (state_store.get_current_user_record().get("welcome") or {})
    if welcome.get("partner") == "跟朋友合夥":
        updated_user = _add_partner_referral_todo()
    return {"roadmap": roadmap, "user": updated_user}


def _add_partner_referral_todo() -> Dict[str, Any]:
    title = "合夥開店前，預約新創圓夢網免費真人顧問，談清楚出資、分工與退場方式"
    if any(t["title"] == title for t in state_store.get_current_user_record()["todos"]):
        return state_store.get_current_user_public()
    return state_store.add_todo(
        title=title,
        category="轉介真人專家",
        agency="經濟部新創圓夢網／執業律師或記帳士",
        due_days=14,
        source_url="https://startup.sme.gov.tw/",
        source_label="新創圓夢網真人顧問",
        note="合夥出資比例與退場機制屬個案判斷，AI 不代擬契約",
    )


@app.post("/api/v1/welcome")
async def submit_welcome(req: WelcomeRequest) -> Dict[str, Any]:
    """新用戶引導問卷：依答案產出雛形創業地圖與儀表板"""
    state_store.get_current_user_record()
    ans = req.answers or {}
    profile = build_profile_from_welcome(ans)
    roadmap = await supervisor_agent.generate_onboarding_roadmap(profile)
    roadmap["advisor_overview"] = welcome_summary(ans, profile) + "\n\n參考來源：你剛剛填的問卷；每件待辦都附主管機關的官方連結。"
    roadmap["is_draft"] = True
    state_store.save_onboarding_result(profile, roadmap)
    if ans.get("partner") == "跟朋友合夥":
        _add_partner_referral_todo()
    user = state_store.save_welcome(ans)
    return {"ok": True, "user": user, "roadmap": roadmap}


@app.post("/api/v1/onboarding/chat")
async def onboarding_chat(req: OnboardingChatRequest) -> Dict[str, Any]:
    """對話式創業健檢：每輪回傳總顧問回覆與更新後的創業資料"""
    return await onboarding_chat_turn(req.messages, req.profile, req.considerations)


@app.post("/api/v1/products/parse")
def parse_products_file(file: UploadFile = File(...)) -> Dict[str, Any]:
    """讀商品 Excel／CSV，只回傳內容給使用者確認，不存檔"""
    data = file.file.read(MAX_FILE_BYTES + 1)
    try:
        return {"ok": True, **parse_sheet(data, file.filename or "")}
    except SheetError as e:
        return {"ok": False, "message": str(e)}


@app.get("/api/v1/products/template.xlsx")
def products_template() -> Response:
    try:
        content = build_template()
    except ImportError:
        raise HTTPException(status_code=503, detail="這台主機還沒裝 Excel 套件（openpyxl）")
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="products-template.xlsx"'},
    )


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
@app.post("/api/v1/advisor/route")
async def advisor_route(req: AdvisorAskRequest) -> Dict[str, Any]:
    """只判斷這題該找哪位顧問，不產生回答（給前端自動切換用）"""
    return {"matched": supervisor_agent.match_agents(req.question)}


@app.put("/api/v1/profile/held-docs")
async def update_held_docs(req: HeldDocsRequest) -> Dict[str, Any]:
    """法規顧問的文件勾選：記住創業者已備妥哪些文件"""
    return {"ok": True, "user": state_store.set_held_docs(req.held_docs)}


@app.post("/api/v1/advisor/ask")
async def advisor_ask(req: AdvisorAskRequest) -> Dict[str, Any]:
    if not req.question.strip() and not req.image_base64:
        raise HTTPException(status_code=400, detail="請輸入問題或上傳單據照片")
    user_rec = state_store.get_current_user_record()
    profile = user_rec.get("profile") or {}
    q_text = req.question.strip() or f"請協助檢核這張單據照片（{req.image_filename or '上傳憑證'}）的報稅與合規注意事項。"
    # 只看「這一串」的前文，不同主題才不會互相干擾
    chat = None
    if req.save_history:
        if req.chat_id:
            chat = state_store.get_chat(req.chat_id, user_rec)
            if not chat:
                raise HTTPException(status_code=404, detail="找不到這串對話，可能已經刪除了")
        else:
            chat = state_store.create_chat(q_text, user=user_rec)
    recent_history = chat["messages"][-8:] if chat else []

    result = await supervisor_agent.ask_question(
        question=q_text,
        profile=profile,
        image_base64=req.image_base64,
        image_mime=req.image_mime,
        image_filename=req.image_filename,
        chat_history=recent_history,
        todos=user_rec.get("todos") or [],
        advisor=req.advisor,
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
        chat_id=chat["id"],
        user=user_rec,
    )
    result["user"] = updated_user
    result["chat"] = chat
    return result


# --- 對話清單：新增、讀取、改名／置頂／固定顧問、刪除、搜尋 ---
@app.get("/api/v1/chats")
async def search_chats(q: str = "") -> Dict[str, Any]:
    return {"ids": state_store.search_chats(q)}


@app.post("/api/v1/chats")
async def create_chat(req: ChatCreateRequest) -> Dict[str, Any]:
    chat = state_store.create_chat(req.title, req.advisor)
    return {"chat": chat, "chats": state_store.list_chats()}


@app.get("/api/v1/chats/{chat_id}")
async def get_chat(chat_id: str) -> Dict[str, Any]:
    chat = state_store.get_chat(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="找不到這串對話")
    return {"chat": chat}


@app.patch("/api/v1/chats/{chat_id}")
async def update_chat(chat_id: str, req: ChatUpdateRequest) -> Dict[str, Any]:
    changes = req.model_dump(exclude_none=True)
    if "title" in changes:
        changes["title"] = changes["title"].strip()[:40]
        if not changes["title"]:
            raise HTTPException(status_code=400, detail="名稱不能空白")
    if not state_store.update_chat(chat_id, changes):
        raise HTTPException(status_code=404, detail="找不到這串對話")
    return {"chats": state_store.list_chats()}


@app.delete("/api/v1/chats/{chat_id}")
async def delete_chat(chat_id: str) -> Dict[str, Any]:
    state_store.delete_chat(chat_id)
    return {"chats": state_store.list_chats()}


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


@app.put("/api/v1/todos/{todo_id}/step")
async def set_todo_step(todo_id: str, req: TodoStepRequest) -> Dict[str, Any]:
    try:
        return {"ok": True, "user": state_store.set_todo_step(todo_id, req.step)}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/v1/todos/{todo_id}/postpone")
async def postpone_todo(todo_id: str) -> Dict[str, Any]:
    try:
        user = state_store.postpone_todo_3_days(todo_id)
        return {"ok": True, "user": user}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/v1/todos/{todo_id}/reschedule")
async def reschedule_todo(todo_id: str, req: RescheduleTodoRequest) -> Dict[str, Any]:
    """調整待辦日期：軟期限可前可後，法定期限只能提前（safari 分支新增）"""
    try:
        user = state_store.reschedule_todo(todo_id, req.due_date)
        return {"ok": True, "user": user}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/v1/todos/{todo_id}/edit")
async def edit_todo(todo_id: str, req: UpdateTodoRequest) -> Dict[str, Any]:
    """修改待辦的名稱、說明或負責顧問（safari 分支新增）"""
    try:
        user = state_store.update_todo(todo_id, title=req.title, note=req.note, category=req.category)
        return {"ok": True, "user": user}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/v1/todos/{todo_id}/delete")
async def delete_todo(todo_id: str) -> Dict[str, Any]:
    """刪除一筆待辦（safari 分支新增）"""
    try:
        user = state_store.delete_todo(todo_id)
        return {"ok": True, "user": user}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/v1/competition")
async def competition_check(req: CompetitionRequest) -> Dict[str, Any]:
    """競爭雷達：這條街有幾家同類店、跟同區比起來算多還是少（safari 分支新增）"""
    from agent_service import competition
    profile = (state_store.get_current_user_record().get("profile") or {})
    result = competition.analyze(req.road, req.district, profile)
    if not result.get("ok") and result.get("reason") == "not_found":
        # 不是路名（例如「政治大學」）：改查地標附近 500 公尺內的路
        try:
            result = await competition.analyze_place(req.road, profile)
        except Exception as e:  # 地圖服務出任何意外，都不要讓網站壞掉
            print(f"[競爭雷達] 查地標時發生意外：{type(e).__name__} {e}", flush=True)
            result = {"ok": False, "reason": "error",
                      "message": "查地標時出了點問題，請稍後再試，或直接輸入附近的路名。"}
    return result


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
