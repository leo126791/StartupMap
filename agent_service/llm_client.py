"""
雙引擎 LLM 推論客戶端 (Dual-Engine LLM Client)
支援：
1. Google Gemini API (支援文字推論與圖 B「上傳單據照片」多模態影像辨識)
2. AMD AUP Learning Cloud 本地 ROCm GPU 推論 (Ollama / vLLM OpenAI-Compatible API)
3. 智慧離線示範備援 (當尚未填入 API Key 或離線展示時，自動回傳結構化結果)
"""

import json
import os
import re
from typing import Any, Dict, List, Optional

import httpx
from dotenv import load_dotenv

load_dotenv(override=True)


class DualEngineLLMClient:
    def __init__(self) -> None:
        self.reload_config()

    def reload_config(self) -> None:
        load_dotenv(override=True)
        self.provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if self.gemini_api_key == "PASTE_YOUR_GEMINI_API_KEY_HERE":
            self.gemini_api_key = ""
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

        # 知識庫「雙 AI 查證」的第二個模型
        self.gemini_model_2 = os.getenv("GEMINI_MODEL_2", "gemini-2.5-flash-lite").strip()

        self.aup_ollama_url = os.getenv("AUP_OLLAMA_BASE_URL", "http://localhost:11434/v1").rstrip("/")
        self.aup_ollama_model = os.getenv("AUP_OLLAMA_MODEL", "qwen2.5:7b").strip()

        self.aup_vllm_url = os.getenv("AUP_VLLM_BASE_URL", "http://localhost:8001/v1").rstrip("/")
        self.aup_vllm_model = os.getenv("AUP_VLLM_MODEL", "Qwen/Qwen2.5-7B-Instruct").strip()

        # 我們自己在 AMD 上訓練的模型（aup_deploy/training/serve.py 開的服務）
        self.aup_tuned_url = os.getenv("AUP_TUNED_BASE_URL", "http://localhost:8001/v1").rstrip("/")
        self.aup_tuned_model = os.getenv("AUP_TUNED_MODEL", "startup-compass-8b").strip()

    def _aup_target(self) -> tuple:
        """目前選的 AMD 模型：(網址, 模型名稱)"""
        return {
            "aup_vllm": (self.aup_vllm_url, self.aup_vllm_model),
            "aup_tuned": (self.aup_tuned_url, self.aup_tuned_model),
        }.get(self.provider, (self.aup_ollama_url, self.aup_ollama_model))

    def set_runtime_config(
        self,
        provider: Optional[str] = None,
        gemini_api_key: Optional[str] = None,
        aup_base_url: Optional[str] = None,
        aup_model: Optional[str] = None,
    ) -> Dict[str, Any]:
        if provider:
            self.provider = provider.strip().lower()
        if gemini_api_key is not None and gemini_api_key.strip():
            self.gemini_api_key = gemini_api_key.strip()
        if aup_base_url:
            if self.provider == "aup_vllm":
                self.aup_vllm_url = aup_base_url.rstrip("/")
            elif self.provider == "aup_tuned":
                self.aup_tuned_url = aup_base_url.rstrip("/")
            else:
                self.aup_ollama_url = aup_base_url.rstrip("/")
        if aup_model:
            if self.provider == "aup_vllm":
                self.aup_vllm_model = aup_model.strip()
            elif self.provider == "aup_tuned":
                self.aup_tuned_model = aup_model.strip()
            else:
                self.aup_ollama_model = aup_model.strip()

        self._persist_env()
        return self.get_status()

    def _persist_env(self) -> None:
        env_path = os.path.join(os.getcwd(), ".env")
        lines = [
            f"LLM_PROVIDER={self.provider}",
            f"GEMINI_API_KEY={self.gemini_api_key}",
            f"GEMINI_MODEL={self.gemini_model}",
            f"GEMINI_MODEL_2={self.gemini_model_2}",
            f"KB_AUTO_UPDATE={os.getenv('KB_AUTO_UPDATE', '1')}",
            f"AUP_OLLAMA_BASE_URL={self.aup_ollama_url}",
            f"AUP_OLLAMA_MODEL={self.aup_ollama_model}",
            f"AUP_VLLM_BASE_URL={self.aup_vllm_url}",
            f"AUP_VLLM_MODEL={self.aup_vllm_model}",
            f"AUP_TUNED_BASE_URL={self.aup_tuned_url}",
            f"AUP_TUNED_MODEL={self.aup_tuned_model}",
            f"PORT={os.getenv('PORT', '8000')}",
        ]
        try:
            with open(env_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        except OSError:
            pass

    def get_status(self) -> Dict[str, Any]:
        if self.provider == "aup_ollama":
            return {
                "provider": "aup_ollama",
                "display_name": f"AMD AUP ROCm GPU (Ollama: {self.aup_ollama_model})",
                "ready": True,
                "mode": "live_aup",
                "base_url": self.aup_ollama_url,
                "model": self.aup_ollama_model,
            }
        if self.provider == "aup_vllm":
            return {
                "provider": "aup_vllm",
                "display_name": f"AMD AUP ROCm GPU (vLLM: {self.aup_vllm_model})",
                "ready": True,
                "mode": "live_aup",
                "base_url": self.aup_vllm_url,
                "model": self.aup_vllm_model,
            }
        if self.provider == "aup_tuned":
            return {
                "provider": "aup_tuned",
                "display_name": "創途 8B（AMD GPU 訓練版）",
                "ready": True,
                "mode": "live_aup",
                "base_url": self.aup_tuned_url,
                "model": self.aup_tuned_model,
            }
        has_key = bool(self.gemini_api_key)
        return {
            "provider": "gemini",
            "display_name": (
                f"Google Gemini ({self.gemini_model})"
                if has_key
                else "示範模式 (右上角設定 Gemini Key 或連上 AUP 即可啟用即時 AI)"
            ),
            "ready": has_key,
            "mode": "live_gemini" if has_key else "demo_fallback",
            "model": self.gemini_model,
            "has_gemini_key": has_key,
        }

    def is_live_ready(self) -> bool:
        if self.provider in ("aup_ollama", "aup_vllm", "aup_tuned"):
            return True
        return bool(self.gemini_api_key)

    def second_model(self) -> Optional[str]:
        """雙 AI 查證用：Gemini 換另一個模型；AUP 只有一個模型就沿用"""
        return self.gemini_model_2 if self.provider == "gemini" else None

    async def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        expect_json: bool = False,
        image_base64: Optional[str] = None,
        image_mime: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Optional[str]:
        if not self.is_live_ready():
            return None

        try:
            if self.provider == "gemini":
                return await self._call_gemini_native(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    expect_json=expect_json,
                    image_base64=image_base64,
                    image_mime=image_mime,
                    model=model,
                )

            base_url, default_model = self._aup_target()
            model = model or default_model
            return await self._call_openai_compatible(
                base_url=base_url,
                api_key="aup-local-rocm",
                model=model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                expect_json=expect_json,
            )
        except Exception:
            return None

    async def _call_gemini_native(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        expect_json: bool,
        image_base64: Optional[str] = None,
        image_mime: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Optional[str]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model or self.gemini_model}:generateContent?key={self.gemini_api_key}"
        )
        generation_config: Dict[str, Any] = {"temperature": temperature}
        if expect_json:
            generation_config["responseMimeType"] = "application/json"

        user_parts: List[Dict[str, Any]] = [{"text": user_prompt}]
        if image_base64 and image_mime:
            user_parts.append(
                {
                    "inline_data": {
                        "mime_type": image_mime,
                        "data": image_base64,
                    }
                }
            )

        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": user_parts}],
            "generationConfig": generation_config,
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates", [])
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts", [])
            return "".join(p.get("text", "") for p in parts).strip()

    async def _call_openai_compatible(
        self,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        expect_json: bool,
    ) -> Optional[str]:
        url = f"{base_url}/chat/completions"
        messages: List[Dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        payload: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if expect_json:
            payload["response_format"] = {"type": "json_object"}

        headers = {"Authorization": f"Bearer {api_key}"}
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()

    @staticmethod
    def parse_json_safely(raw_text: Optional[str]) -> Optional[Dict[str, Any]]:
        if not raw_text:
            return None
        cleaned = raw_text.strip()
        fence_match = re.search(r"```(?:json)?\s*(\{.*\}|\[.*\])\s*```", cleaned, re.DOTALL)
        if fence_match:
            cleaned = fence_match.group(1)
        else:
            brace_start = cleaned.find("{")
            brace_end = cleaned.rfind("}")
            if brace_start != -1 and brace_end != -1 and brace_end > brace_start:
                cleaned = cleaned[brace_start : brace_end + 1]
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return None


llm_client = DualEngineLLMClient()
