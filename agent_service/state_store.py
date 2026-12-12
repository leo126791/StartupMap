"""
商業級專案狀態資料庫 (支援多帳號、多產業模板、顧問對話歷史持久化、LINE/Email 推播紀錄、憑證縮圖核銷)
"""

import hashlib
import json
import os
import re
import secrets
import uuid
from contextvars import ContextVar
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

# 這次連線是哪個瀏覽器（main.py 的 session_middleware 依 cookie 填入）：{"token", "device", "changed"}
current_session: ContextVar[Optional[Dict[str, Any]]] = ContextVar("current_session", default=None)
MAX_SESSIONS = 500


class NotLoggedIn(Exception):
    """這個瀏覽器還沒登入"""


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _todo_key(title: str, city: str) -> str:
    """同一件待辦重新產生時，縣市和數字可能不同，拿掉之後再比對"""
    for word in (city, "所在縣市"):
        if word:
            title = title.replace(word, "")
    return re.sub(r"\d[\d,]*", "#", title)


def merge_todos(old: List[Dict[str, Any]], new: List[Dict[str, Any]], old_city: str, new_city: str) -> List[Dict[str, Any]]:
    """重做健檢：沿用做過的進度，自己加的待辦留著；不再適用又還沒做的才拿掉"""
    by_key = {_todo_key(t["title"], old_city): t for t in old}
    used = set()
    merged = []
    for n in new:
        o = by_key.get(_todo_key(n["title"], new_city))
        if o and o["id"] not in used:
            used.add(o["id"])
            for k in ("id", "completed", "completed_at", "proof_filename", "proof_note", "proof_image_preview", "postponed_count", "step"):
                if k in o:
                    n[k] = o[k]
            if o.get("postponed_count"):
                n["due_date"] = o["due_date"]
        merged.append(n)
    # 自己加的（或顧問建議加入的）編號是 8 碼，健檢自動產生的是 6 碼
    kept = [
        t for t in old
        if t["id"] not in used and (
            re.fullmatch(r"todo-[0-9a-f]{8}", t["id"]) or t.get("completed") or t.get("step") or t.get("proof_filename")
        )
    ]
    return kept + merged


class StateStore:
    def __init__(self) -> None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.state_path = os.path.join(base_dir, "data", "runtime_state.json")
        self.state: Dict[str, Any] = self._load_or_init()

    @staticmethod
    def _build_default_dessert_todos() -> List[Dict[str, Any]]:
        today = datetime.now()
        return [
            {
                "id": "todo-fda-1",
                "title": "完成食藥署「食品業者登錄（非登不可）」取得 F 字頭登錄字號",
                "category": "法規合規",
                "agency": "衛福部食藥署（食安法第8條）",
                "due_date": (today + timedelta(days=5)).strftime("%Y-%m-%d"),
                "source_url": "https://fadenbook.fda.gov.tw/",
                "source_label": "食藥署非登不可平台",
                "note": "自家廚房網售甜點亦屬食品業者，未登錄開賣可處 3 萬～300 萬元罰鍰",
                "completed": False,
                "proof_filename": "",
                "proof_note": "",
                "proof_image_preview": "",
                "completed_at": "",
                "postponed_count": 0,
                "last_notified_channel": "LINE",
            },
            {
                "id": "todo-label-2",
                "title": "印製合規中文食品標示＆過敏原貼紙，並於訂購頁載明冷藏生鮮排除7日鑑賞期",
                "category": "法規合規",
                "agency": "衛福部食藥署／行政院消保處",
                "due_date": (today + timedelta(days=7)).strftime("%Y-%m-%d"),
                "source_url": "https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=L0040001",
                "source_label": "全國法規資料庫（食安法第22條）",
                "note": "未事先標明易腐敗食品排除7日解除權，消費者仍可要求無條件退貨",
                "completed": False,
                "proof_filename": "",
                "proof_note": "",
                "proof_image_preview": "",
                "completed_at": "",
                "postponed_count": 0,
                "last_notified_channel": "Email",
            },
            {
                "id": "todo-tipo-3",
                "title": "至智慧財產局查詢「微光半熟」商標是否已被註冊（第30類／第35類）",
                "category": "法規合規",
                "agency": "經濟部智慧財產局（商標法第18條）",
                "due_date": (today + timedelta(days=6)).strftime("%Y-%m-%d"),
                "source_url": "https://cloud.tipo.gov.tw/S282/OS0/OS0101.jsp",
                "source_label": "智慧局商標檢索系統",
                "note": "印製包裝盒與投放社群廣告前務必先查商標，避免日後遭搶註被迫改名",
                "completed": False,
                "proof_filename": "",
                "proof_note": "",
                "proof_image_preview": "",
                "completed_at": "",
                "postponed_count": 0,
                "last_notified_channel": "",
            },
            {
                "id": "todo-tax-4",
                "title": "建立每月營收與進貨憑證帳冊（監控月銷售額 10 萬元稅籍登記門檻）",
                "category": "財稅登記",
                "agency": "財政部國稅局（營業稅法第28條）",
                "due_date": (today + timedelta(days=12)).strftime("%Y-%m-%d"),
                "source_url": "https://www.etax.nat.gov.tw/etwmain/tax-info/understanding/tax-q-and-a/national/business-tax",
                "source_label": "財政部稅務入口網",
                "note": "單月銷售貨物達 10 萬元須立即向國稅局申請稅籍登記，避免遭追補稅處罰",
                "completed": False,
                "proof_filename": "",
                "proof_note": "",
                "proof_image_preview": "",
                "completed_at": "",
                "postponed_count": 0,
                "last_notified_channel": "",
            },
            {
                "id": "todo-mkt-5",
                "title": "啟動開賣前 14 天 IG 冷啟動預熱：發布減糖配方幕後短片與試吃員招募",
                "category": "品牌行銷",
                "agency": "品牌行銷 Agent 行動排程",
                "due_date": (today + timedelta(days=10)).strftime("%Y-%m-%d"),
                "source_url": "https://startup.sme.gov.tw/",
                "source_label": "新創圓夢網行銷指南",
                "note": "提前累積首批種子顧客與真實口碑，突破新手開賣無客源困境",
                "completed": True,
                "proof_filename": "ig_teaser_campaign.png",
                "proof_note": "已發布首支 Reels 並募集 12 位試吃種子名單",
                "proof_image_preview": "",
                "completed_at": today.strftime("%Y-%m-%d %H:%M"),
                "postponed_count": 0,
                "last_notified_channel": "",
            },
        ]

    def _default_state(self) -> Dict[str, Any]:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        default_profile = {
            "brand_name": "微光半熟手作甜點",
            "industry": "餐飲烘焙（手作甜點網售）",
            "channel": "IG 社群接單＋冷藏宅配",
            "city": "新北市",
            "stage": "籌備中（預計 1 個月內開賣）",
            "startup_budget": 50000,
            "monthly_fixed_cost": 8500,
            "unit_price": 480,
            "unit_variable_cost": 175,
            "expected_monthly_revenue": 65000,
            "weekly_work_hours": 28,
        }
        default_roadmap = {
            "advisor_overview": (
                "歡迎回到「微光半熟手作甜點」創業導航工作區！總顧問已協同四大專家持續監控你的開賣準備進度："
                "目前「社群預熱」已順利完成，接下來 7 天內有 3 項關鍵法規事項即將到期，請優先完成食藥署「食品業者登錄（非登不可）」與智慧局商標檢索，確保開賣零罰單風險。"
            ),
            "cost_metrics": {
                "viable": True,
                "unit_margin": 305,
                "gross_margin_pct": 63.5,
                "break_even_units_monthly": 28,
                "break_even_units_daily": 0.9,
                "break_even_revenue": 13440,
                "expected_monthly_profit": 32802,
                "payback_months": 1.5,
                "monthly_work_hours": 121.2,
                "real_hourly_wage": 271,
                "warnings": [],
            },
            "tax_metrics": {
                "status": "暫免稅籍登記（預警觀察期）",
                "tax_rate": "0%（未達10萬元起徵點）",
                "invoice_required": False,
                "summary": "預估月營收 NT$65,000 未達銷售貨物起徵點（NT$100,000），初期測試市場暫免辦稅籍登記；但務必留存進貨單據，單月破 10 萬元須立即補辦登記。",
            },
            "subsidies": [
                {
                    "name": "新創圓夢網 — 免費一對一真人創業顧問輔導",
                    "agency": "經濟部中小及新創企業署（0800-589-168）",
                    "benefit": "免費申請會計師／律師／餐飲顧問 1 對 1 諮詢（適合審閱合夥條件、租約、稅務規劃）",
                    "url": "https://startup.sme.gov.tw/",
                },
                {
                    "name": "青年創業貸款（150 萬以下可用申請表申請）",
                    "agency": "經濟部中小及新創企業署",
                    "benefit": "18-45歲修畢20小時免費線上創業課並完成登記，150 萬以下得以申請表取代計畫書",
                    "url": "https://startup.sme.gov.tw/home/modules/funding/",
                },
                {
                    "name": "新北市青年局創業資源與市集參展輔導計畫",
                    "agency": "新北市政府青年局",
                    "benefit": "提供青年初次創業空間媒合、市集展攤曝光機會與青創貸款利息補貼",
                    "url": "https://www.youth.ntpc.gov.tw/",
                },
            ],
        }
        return {
            "schema_version": 3,
            "sessions": {},
            "users": {
                "newbie@demo.tw": {
                    "email": "newbie@demo.tw",
                    "name": "林小美",
                    "role_title": "初次創業者",
                    "password": "123456",
                    "auth_provider": "email",
                    "is_first_time": True,
                    "profile": None,
                    "roadmap": None,
                    "todos": [],
                    "chat_history": [],
                    "push_logs": [],
                    "latest_advisor_tip": "歡迎加入創途 Startup Compass！請先完成 2 分鐘創業健檢，總顧問將為你建立專屬避雷創業地圖。",
                },
                "owner@demo.tw": {
                    "email": "owner@demo.tw",
                    "name": "陳宇哲",
                    "role_title": "微光半熟手作甜點・主理人",
                    "password": "123456",
                    "auth_provider": "email",
                    "is_first_time": False,
                    "profile": default_profile,
                    "roadmap": default_roadmap,
                    "todos": self._build_default_dessert_todos(),
                    "chat_history": [
                        {
                            "id": "msg-welcome-1",
                            "role": "assistant",
                            "timestamp": now_str,
                            "routed_agents": ["legal", "tax"],
                            "content": (
                                "你好宇哲！我是你的創業總顧問。根據「微光半熟手作甜點」目前的籌備進度，距離開賣還有 3 項 7 天內到期的合規任務。\n\n"
                                "你可以隨時在這裡詢問**成本定價、行號與公司稅籍、食安商標法規或社群文案**，也可以直接**上傳進貨收據或租約照片**讓我幫你檢核報稅憑證！"
                            ),
                            "citations": [
                                {
                                    "title": "食品業者登錄制度（非登不可）：自家烘焙與網售食品強制規範",
                                    "agency": "衛生福利部食品藥物管理署",
                                    "law_article": "食品安全衛生管理法第8條第3項、第48條",
                                    "official_url": "https://fadenbook.fda.gov.tw/",
                                }
                            ],
                            "referral": {"needs_referral": False},
                            "suggested_todo": None,
                        }
                    ],
                    "push_logs": [
                        {
                            "channel": "LINE",
                            "time": now_str,
                            "title": "完成食藥署「食品業者登錄（非登不可）」取得 F 字頭登錄字號",
                            "due_date": (datetime.now() + timedelta(days=5)).strftime("%Y-%m-%d"),
                            "agency": "衛福部食藥署",
                        }
                    ],
                    "latest_advisor_tip": "距離「食品業者登錄（非登不可）」期限只剩 5 天，建議今日憑自然人憑證或健保卡線上完成登錄並上傳字號核銷！",
                },
            },
        }

    def _load_or_init(self) -> Dict[str, Any]:
        if os.path.exists(self.state_path):
            try:
                with open(self.state_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if loaded.get("schema_version") == 3:
                        return loaded
            except (OSError, json.JSONDecodeError):
                pass
        default = self._default_state()
        self.state = default
        self.save()
        return default

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(self.state, f, ensure_ascii=False, indent=2)

    @staticmethod
    def _calc_days_left(due_date_str: str) -> int:
        try:
            due = datetime.strptime(due_date_str, "%Y-%m-%d").date()
            return (due - datetime.now().date()).days
        except ValueError:
            return 7

    def enrich_todos(self, todos: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        for t in todos:
            days = self._calc_days_left(t.get("due_date", ""))
            t["days_left"] = days
            t["needs_7day_push"] = (not t.get("completed", False)) and (days <= 7)
        return todos

    # ==================== 帳號驗證 ====================
    def register_user(self, email: str, password: str, name: str = "", provider: str = "email") -> Dict[str, Any]:
        email_key = email.strip().lower()
        if not email_key or "@" not in email_key:
            raise ValueError("請輸入有效的 Email 電子信箱格式。")
        if len(password) < 4:
            raise ValueError("密碼長度請至少設定 4 個字元。")
        if email_key in self.state["users"]:
            raise ValueError("此電子信箱已註冊過帳號，請直接切換至登入頁面。")
        user = {
            "email": email_key,
            "name": name.strip() or email_key.split("@")[0],
            "role_title": "新創品牌主理人",
            "password": password,
            "auth_provider": provider,
            "is_first_time": True,
            "profile": None,
            "roadmap": None,
            "todos": [],
            "chat_history": [],
            "push_logs": [],
            "latest_advisor_tip": "帳號建立完成！請填寫創業健檢問卷以產出個人創業地圖。",
        }
        self.state["users"][email_key] = user
        self.save()
        return self._public_user(user)

    def login_user(self, email: str, password: str) -> Dict[str, Any]:
        email_key = email.strip().lower()
        user = self.state["users"].get(email_key)
        if user and not user.get("password"):
            raise ValueError("這個帳號是用 Google 登入的，請按「使用 Google 帳號繼續」。")
        if not user or user.get("password") != password:
            raise ValueError("電子信箱或密碼不正確。若忘記密碼，請點選下方「重設密碼」。")
        self._bind_session(email_key)
        self.save()
        return self._public_user(user)

    def reset_demo_newbie(self) -> Dict[str, Any]:
        """讓新創業者快速體驗按鈕每次都能完整體驗首次健檢流程"""
        default_newbie = self._default_state()["users"]["newbie@demo.tw"]
        self.state["users"]["newbie@demo.tw"] = default_newbie
        self._bind_session("newbie@demo.tw")
        self.save()
        return self._public_user(default_newbie)

    def google_one_click_login(self) -> Dict[str, Any]:
        """示範用的 Google 登入（沒有真的連 Google）：每個瀏覽器固定對應一個帳號，再登入資料都還在"""
        session = current_session.get() or {}
        device = _hash(session.get("device") or "local")[:12]
        devices = self.state.setdefault("google_devices", {})
        if device not in devices:
            old = "google_founder@demo.tw"  # 舊版大家共用的帳號，給第一個登入的瀏覽器接手
            devices[device] = old if not devices else f"google_{device}@demo.tw"
        email_key = devices[device]
        if email_key not in self.state["users"]:
            self.state["users"][email_key] = {
                "email": email_key,
                "name": "Google 創業帳號",
                "role_title": "新創品牌創辦人",
                "password": "",
                "auth_provider": "google",
                "is_first_time": True,
                "profile": None,
                "roadmap": None,
                "todos": [],
                "chat_history": [],
                "push_logs": [],
                "latest_advisor_tip": "已登入，請完成首次創業健檢以建立創業地圖。",
            }
        self._bind_session(email_key)
        self.save()
        return self._public_user(self.state["users"][email_key])

    def reset_password(self, email: str, new_password: str) -> Dict[str, Any]:
        email_key = email.strip().lower()
        user = self.state["users"].get(email_key)
        if not user:
            raise ValueError("查無此註冊信箱，請確認輸入是否正確或先建立新帳號。")
        if user.get("auth_provider") == "google":
            raise ValueError("這個帳號是用 Google 登入的，不需要密碼。")
        if not new_password or len(new_password) < 4:
            raise ValueError("新密碼長度至少需 4 個字元。")
        user["password"] = new_password
        self.save()
        return {"ok": True, "message": f"帳號 {email_key} 密碼已更新，請使用新密碼登入。"}

    # ---------- 登入狀態：每個瀏覽器各自一張，不會互相蓋掉 ----------
    def _bind_session(self, email: str) -> None:
        self.logout_user(save=False)
        session = current_session.get()
        if session is None:  # 不是從網頁來的（例如測試腳本）
            session = {}
            current_session.set(session)
        session["token"] = secrets.token_urlsafe(32)
        session["changed"] = True
        sessions = self.state.setdefault("sessions", {})
        sessions[_hash(session["token"])] = email
        while len(sessions) > MAX_SESSIONS:
            sessions.pop(next(iter(sessions)))

    def logout_user(self, save: bool = True) -> None:
        session = current_session.get()
        if session and session.get("token"):
            self.state.setdefault("sessions", {}).pop(_hash(session["token"]), None)
            session["token"] = ""
            session["changed"] = True
        if save:
            self.save()

    def current_email(self) -> Optional[str]:
        token = (current_session.get() or {}).get("token")
        email = self.state.get("sessions", {}).get(_hash(token)) if token else None
        return email if email in self.state["users"] else None

    def get_current_user_record(self) -> Dict[str, Any]:
        email = self.current_email()
        if not email:
            raise NotLoggedIn()
        return self.state["users"][email]

    def get_current_user_public(self) -> Optional[Dict[str, Any]]:
        email = self.current_email()
        return self._public_user(self.state["users"][email]) if email else None

    def _public_user(self, user: Dict[str, Any]) -> Dict[str, Any]:
        todos = self.enrich_todos(user.get("todos", []))
        total = len(todos)
        done = sum(1 for t in todos if t.get("completed"))
        urgent_reminders = [t for t in todos if t.get("needs_7day_push")]
        return {
            "email": user["email"],
            "name": user["name"],
            "role_title": user.get("role_title", "品牌主理人"),
            "is_first_time": user.get("is_first_time", True),
            "profile": user.get("profile"),
            "roadmap": user.get("roadmap"),
            "todos": todos,
            "chats": self.list_chats(user),
            "push_logs": user.get("push_logs", []),
            "latest_advisor_tip": user.get("latest_advisor_tip", ""),
            "welcome": user.get("welcome"),
            "progress": {
                "total": total,
                "completed": done,
                "remaining": total - done,
                "pct": round((done / total) * 100) if total else 0,
                "all_completed": total > 0 and done == total,
            },
            "urgent_7day_reminders": urgent_reminders,
        }

    # ==================== 健檢與對話紀錄 ====================
    def save_onboarding_result(self, profile: Dict[str, Any], roadmap: Dict[str, Any]) -> Dict[str, Any]:
        user = self.get_current_user_record()
        old_city = (user.get("profile") or {}).get("city") or ""
        todos = merge_todos(user.get("todos") or [], roadmap.get("todos", []), old_city, profile.get("city") or "")
        user["is_first_time"] = False
        user["profile"] = profile
        user["role_title"] = f"{profile.get('brand_name', '新創品牌')}・主理人"
        user["roadmap"] = roadmap
        user["todos"] = todos
        user["latest_advisor_tip"] = roadmap.get("advisor_overview", "")
        if not self._chats(user):
            user["chat_history"] = [  # 歡迎訊息，下次讀取時會自動變成第一串對話
                {
                    "id": f"msg-{uuid.uuid4().hex[:6]}",
                    "role": "assistant",
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "routed_agents": ["cost", "tax", "legal", "marketing"],
                    "content": (
                        f"恭喜完成「{profile.get('brand_name')}」創業健檢！我已協同成本試算、財稅登記、法規合規與品牌行銷四位專家，"
                        f"為你建立了 {len(user['todos'])} 項附官方出處的創業行動清單。\n\n"
                        "有任何法規細節、行號與公司選擇、或是進貨收據／租約照片想確認，都可以直接在下方輸入或上傳照片問我！"
                    ),
                    "citations": [],
                    "referral": {"needs_referral": False},
                    "suggested_todo": None,
                }
            ]
        self.save()
        return self._public_user(user)

    def save_welcome(self, answers: Dict[str, Any]) -> Dict[str, Any]:
        """儲存新用戶引導問卷的答案；有填稱呼就更新顯示名稱"""
        user = self.get_current_user_record()
        user["welcome"] = answers
        nickname = str(answers.get("nickname") or "").strip()
        if nickname:
            user["name"] = nickname[:20]
        self.save()
        return self._public_user(user)

    # ---------- 對話：每個主題各存一串 ----------
    @staticmethod
    def _new_chat(title: str, advisor: str = "", messages: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return {
            "id": f"chat-{uuid.uuid4().hex[:10]}",
            "title": title,
            "advisor": advisor,  # 空字串＝由總顧問自動分派；填顧問代號＝整串固定由他回答
            "pinned": False,
            "created_at": now,
            "updated_at": now,
            "messages": messages or [],
        }

    def _chats(self, user: Dict[str, Any]) -> List[Dict[str, Any]]:
        """取得這位使用者的所有對話；舊版只有一串的紀錄會自動搬成第一串"""
        chats = user.setdefault("chats", [])
        old = user.pop("chat_history", None)
        if old:
            asked = any(m.get("role") == "user" for m in old)
            chat = self._new_chat("之前的對話" if asked else "歡迎使用", messages=old)
            stamp = str(old[-1].get("timestamp") or "")
            if stamp:
                chat["created_at"] = chat["updated_at"] = f"{stamp}:00"
            chats.append(chat)
            self.save()
        return chats

    def list_chats(self, user: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """側欄用的清單（不含對話內容）：最近聊過的排前面"""
        chats = self._chats(user or self.get_current_user_record())
        rows = []
        for c in chats:
            used = [m.get("advisor") or "supervisor" for m in c["messages"] if m.get("role") == "assistant"]
            rows.append({
                **{k: c.get(k) for k in ("id", "title", "advisor", "pinned", "updated_at")},
                "advisors": list(dict.fromkeys(reversed(used)))[:3],
            })
        return sorted(rows, key=lambda r: r["updated_at"], reverse=True)

    def get_chat(self, chat_id: str, user: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        chats = self._chats(user or self.get_current_user_record())
        return next((c for c in chats if c["id"] == chat_id), None)

    def create_chat(self, title: str, advisor: str = "", user: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        user = user or self.get_current_user_record()
        chat = self._new_chat(self.make_chat_title(title), advisor)
        self._chats(user).append(chat)
        self.save()
        return chat

    @staticmethod
    def make_chat_title(question: str) -> str:
        """用第一句話當標題：拿掉開頭的客套話，只留前 20 個字"""
        t = " ".join(question.split())
        for lead in ("請問", "我想問", "想問", "可以幫我", "請幫我", "幫我"):
            if t.startswith(lead) and len(t) > len(lead) + 2:
                t = t[len(lead):].lstrip("，, ")
                break
        return (t[:20] + "…" if len(t) > 20 else t) or "新對話"

    def update_chat(self, chat_id: str, changes: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        chat = self.get_chat(chat_id)
        if chat:
            chat.update(changes)
            self.save()
        return chat

    def delete_chat(self, chat_id: str) -> bool:
        user = self.get_current_user_record()
        chats = self._chats(user)
        keep = [c for c in chats if c["id"] != chat_id]
        user["chats"] = keep
        self.save()
        return len(keep) < len(chats)

    def search_chats(self, keyword: str) -> List[str]:
        kw = keyword.strip().lower()
        return [
            c["id"] for c in self._chats(self.get_current_user_record())
            if kw in c["title"].lower() or any(kw in str(m.get("content", "")).lower() for m in c["messages"])
        ]

    def append_chat_turn(
        self,
        user_question: str,
        image_filename: str,
        image_preview: str,
        assistant_payload: Dict[str, Any],
        chat_id: str,
        user: Dict[str, Any],
    ) -> Dict[str, Any]:
        chat = self.get_chat(chat_id, user)
        if not chat:  # 等回答的時候，使用者把這串刪掉了
            return self._public_user(user)
        now = datetime.now()
        now_str = now.strftime("%Y-%m-%d %H:%M")
        history = chat["messages"]
        if not any(m.get("role") == "user" for m in history) and chat["title"] == "歡迎使用":
            chat["title"] = self.make_chat_title(user_question)
        chat["updated_at"] = now.strftime("%Y-%m-%d %H:%M:%S")
        history.append(
            {
                "id": f"msg-u-{uuid.uuid4().hex[:6]}",
                "role": "user",
                "timestamp": now_str,
                "content": user_question,
                "image_filename": image_filename,
                "image_preview": image_preview,
            }
        )
        history.append(
            {
                "id": f"msg-a-{uuid.uuid4().hex[:6]}",
                "role": "assistant",
                "timestamp": now_str,
                "routed_agents": assistant_payload.get("routed_agents", []),
                "advisor": assistant_payload.get("advisor", "supervisor"),
                "suggested_advisors": assistant_payload.get("suggested_advisors", []),
                "sub_results": assistant_payload.get("sub_results", []),
                "content": assistant_payload.get("integrated_answer", ""),
                "citations": assistant_payload.get("citations", []),
                "referral": assistant_payload.get("referral", {"needs_referral": False}),
                "suggested_todo": assistant_payload.get("suggested_todo"),
                "auto_added_referral_todo": assistant_payload.get("auto_added_referral_todo", False),
            }
        )
        self.save()
        return self._public_user(user)

    def set_held_docs(self, held_docs: List[str]) -> Dict[str, Any]:
        user = self.get_current_user_record()
        profile = user.get("profile") or {}
        profile["held_docs"] = list(held_docs)
        user["profile"] = profile
        self.save()
        return self._public_user(user)

    # ==================== 待辦管理、延後3天、憑證核銷與推播紀錄 ====================
    def add_todo(
        self,
        title: str,
        category: str,
        agency: str,
        due_days: int = 7,
        source_url: str = "https://startup.sme.gov.tw/",
        source_label: str = "官方參考出處",
        note: str = "",
    ) -> Dict[str, Any]:
        user = self.get_current_user_record()
        due_dt = datetime.now() + timedelta(days=due_days)
        item = {
            "id": f"todo-{uuid.uuid4().hex[:8]}",
            "title": title,
            "category": category,
            "agency": agency,
            "due_date": due_dt.strftime("%Y-%m-%d"),
            "source_url": source_url,
            "source_label": source_label,
            "note": note,
            "completed": False,
            "proof_filename": "",
            "proof_note": "",
            "proof_image_preview": "",
            "completed_at": "",
            "postponed_count": 0,
            "last_notified_channel": "LINE" if due_days <= 7 else "",
        }
        user["todos"].insert(0, item)
        self.save()
        return self._public_user(user)

    def set_todo_step(self, todo_id: str, step: int) -> Dict[str, Any]:
        """記住這件待辦做到哪一步：0 還沒開始、1 辦理中、2 第一步已完成"""
        user = self.get_current_user_record()
        for item in user["todos"]:
            if item["id"] == todo_id:
                item["step"] = max(0, min(2, int(step)))
                self.save()
                return self._public_user(user)
        raise KeyError("找不到該筆待辦事項")

    def postpone_todo_3_days(self, todo_id: str) -> Dict[str, Any]:
        user = self.get_current_user_record()
        for item in user["todos"]:
            if item["id"] == todo_id:
                try:
                    cur_due = datetime.strptime(item["due_date"], "%Y-%m-%d")
                except ValueError:
                    cur_due = datetime.now()
                base_dt = max(cur_due, datetime.now())
                new_due = base_dt + timedelta(days=3)
                item["due_date"] = new_due.strftime("%Y-%m-%d")
                item["postponed_count"] = item.get("postponed_count", 0) + 1
                user["latest_advisor_tip"] = (
                    f"已將「{item['title']}」期限順延 3 天至 {item['due_date']}（累計順延 {item['postponed_count']} 次）。"
                    "記得在新期限前辦好。"
                )
                self.save()
                return self._public_user(user)
        raise KeyError("找不到該筆待辦事項")

    # ==================== 調整待辦日期（safari 分支新增）====================
    # 軟期限（自己排的進度）可以往前或往後；硬期限（法規、稅務、有罰則）只能提前，
    # 第一次調整時記下原本的法定期限，之後怎麼改都不能晚於它。
    @staticmethod
    def is_hard_deadline(item: Dict[str, Any]) -> bool:
        text = f"{item.get('title', '')} {item.get('note', '')}"
        return item.get("category") in ("法規合規", "財稅登記") or bool(re.search(r"罰|追補|追討|取締|勒令|過了就不能申請", text))

    def reschedule_todo(self, todo_id: str, new_due_date: str) -> Dict[str, Any]:
        try:
            new_due = datetime.strptime(new_due_date, "%Y-%m-%d").date()
        except ValueError:
            raise ValueError("日期格式不正確，請用 YYYY-MM-DD。")
        if new_due < datetime.now().date():
            raise ValueError("不能選今天以前的日期。")
        user = self.get_current_user_record()
        for item in user["todos"]:
            if item["id"] == todo_id:
                old_str = item.get("due_date", "")
                try:
                    old_due = datetime.strptime(old_str, "%Y-%m-%d").date()
                except ValueError:
                    old_due = None
                if self.is_hard_deadline(item):
                    original = item.get("original_due_date") or old_str
                    try:
                        limit = datetime.strptime(original, "%Y-%m-%d").date()
                    except ValueError:
                        limit = None
                    if limit and new_due > limit:
                        raise ValueError(f"這件有法定或申請期限，只能提前，不能晚於 {original}。")
                    if original:
                        item["original_due_date"] = original
                item["due_date"] = new_due.strftime("%Y-%m-%d")
                if old_due and new_due > old_due:
                    item["postponed_count"] = item.get("postponed_count", 0) + 1
                self.save()
                return self._public_user(user)
        raise KeyError("找不到該筆待辦事項")

    # ==================== 編輯與刪除待辦（safari 分支新增）====================
    TODO_CATEGORIES = ("法規合規", "財稅登記", "成本試算", "品牌行銷")

    def update_todo(
        self,
        todo_id: str,
        title: Optional[str] = None,
        note: Optional[str] = None,
        category: Optional[str] = None,
    ) -> Dict[str, Any]:
        user = self.get_current_user_record()
        for item in user["todos"]:
            if item["id"] == todo_id:
                if title is not None:
                    title = title.strip()
                    if not title:
                        raise ValueError("待辦名稱不能空白。")
                    if len(title) > 120:
                        raise ValueError("待辦名稱太長了，請控制在 120 字以內。")
                    if title != item.get("title"):
                        item["title"] = title
                        item["custom_title"] = True
                if note is not None:
                    note = note.strip()
                    if len(note) > 500:
                        raise ValueError("說明太長了，請控制在 500 字以內。")
                    item["note"] = note
                if category is not None and category != item.get("category"):
                    if category not in self.TODO_CATEGORIES:
                        raise ValueError("請選擇一位顧問。")
                    item["category"] = category
                self.save()
                return self._public_user(user)
        raise KeyError("找不到該筆待辦事項")

    def delete_todo(self, todo_id: str) -> Dict[str, Any]:
        user = self.get_current_user_record()
        before = len(user["todos"])
        user["todos"] = [t for t in user["todos"] if t["id"] != todo_id]
        if len(user["todos"]) == before:
            raise KeyError("找不到該筆待辦事項")
        self.save()
        return self._public_user(user)

    def complete_todo_with_proof(
        self,
        todo_id: str,
        completed: bool,
        proof_filename: str = "",
        proof_note: str = "",
        proof_image_preview: str = "",
        advisor_next_tip: str = "",
    ) -> Dict[str, Any]:
        user = self.get_current_user_record()
        for item in user["todos"]:
            if item["id"] == todo_id:
                item["completed"] = completed
                if completed:
                    item["completed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                    if proof_filename:
                        item["proof_filename"] = proof_filename
                    if proof_note:
                        item["proof_note"] = proof_note
                    if proof_image_preview:
                        item["proof_image_preview"] = proof_image_preview
                else:
                    item["completed_at"] = ""
                if advisor_next_tip:
                    user["latest_advisor_tip"] = advisor_next_tip
                self.save()
                return self._public_user(user)
        raise KeyError("找不到該筆待辦事項")

    def record_push_notification(self, todo_id: str, channel: str) -> Dict[str, Any]:
        user = self.get_current_user_record()
        for item in user["todos"]:
            if item["id"] == todo_id:
                item["last_notified_channel"] = channel
                log_entry = {
                    "channel": channel,
                    "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "title": item["title"],
                    "due_date": item["due_date"],
                    "agency": item["agency"],
                    "source_url": item.get("source_url", ""),
                }
                logs = user.setdefault("push_logs", [])
                logs.insert(0, log_entry)
                user["push_logs"] = logs[:10]
                self.save()
                return item
        raise KeyError("找不到該筆待辦事項")


state_store = StateStore()
