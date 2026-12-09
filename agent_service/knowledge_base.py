"""
台灣創業官方知識庫檢索模組 (Lightweight Hybrid RAG Retriever)
無需編譯 C++ 擴充套件即可在 Windows Python 3.14 與 AMD AUP Linux 環境 100% 穩定運行。
結合關鍵字匹配、中文雙字詞 (Bigram) 相似度與領域過濾，確保法規與稅務回答必附真實官方出處。
"""

import json
import os
from typing import Any, Dict, List, Optional


class KnowledgeBase:
    def __init__(self, data_path: Optional[str] = None, docs: Optional[List[Dict[str, Any]]] = None) -> None:
        self._mtime = 0.0
        if docs is not None:  # 試跑用：不讀檔
            self.data_path, self.docs = "", docs
            return
        if data_path is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            data_path = os.path.join(base_dir, "data", "knowledge_docs.json")
        self.data_path = data_path
        self.docs: List[Dict[str, Any]] = self._load_docs()

    def _load_docs(self) -> List[Dict[str, Any]]:
        if not os.path.exists(self.data_path):
            return []
        self._mtime = os.path.getmtime(self.data_path)
        with open(self.data_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def reload_if_changed(self) -> None:
        """資料檔被更新就重新讀，網站不用重開"""
        if not self.data_path:
            return
        try:
            if os.path.getmtime(self.data_path) != self._mtime:
                self.docs = self._load_docs()
        except (OSError, ValueError):
            pass  # 讀不到就繼續用手上的版本

    def mark_saved(self) -> None:
        self._mtime = os.path.getmtime(self.data_path)

    @staticmethod
    def _bigrams(text: str) -> set:
        cleaned = "".join(ch for ch in text.lower() if not ch.isspace())
        if len(cleaned) < 2:
            return {cleaned} if cleaned else set()
        return {cleaned[i : i + 2] for i in range(len(cleaned) - 1)}

    def search(
        self,
        query: str,
        categories: Optional[List[str]] = None,
        top_k: int = 3,
    ) -> List[Dict[str, Any]]:
        """檢索最相關的官方知識庫條目，回傳含法條與官方網址的結構化資料"""
        self.reload_if_changed()
        query_lower = query.lower()
        query_bg = self._bigrams(query)
        scored: List[tuple[float, Dict[str, Any]]] = []

        for doc in self.docs:
            if categories and doc.get("category") not in categories:
                continue

            score = 0.0
            # 1. 關鍵字精準命中加權
            for kw in doc.get("keywords", []):
                if kw.lower() in query_lower:
                    score += 4.5

            # 2. 標題與內文中文 Bigram 語意重疊度
            doc_text = f"{doc.get('title', '')} {doc.get('content', '')} {' '.join(doc.get('keywords', []))}"
            doc_bg = self._bigrams(doc_text)
            if query_bg and doc_bg:
                overlap = len(query_bg & doc_bg) / max(len(query_bg), 1)
                score += overlap * 6.0

            # 3. 相關性門檻：沒有關鍵字命中且語意重疊過低時，不引用該條目（避免硬塞無關出處）
            if score >= 1.2:
                scored.append((score, doc))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item[1] for item in scored[:top_k]]

    @staticmethod
    def format_for_prompt(docs: List[Dict[str, Any]]) -> str:
        if not docs:
            return "（無特定檢索條目）"
        blocks = []
        for idx, d in enumerate(docs, 1):
            blocks.append(
                f"【參考出處 {idx}】{d['title']}\n"
                f"- 主管機關：{d['agency']}\n"
                f"- 法規依據：{d['law_article']}\n"
                f"- 官方連結：{d['official_url']}\n"
                f"- 最後查證日：{d.get('verified_at') or '未查證'}\n"
                f"- 內容摘要：{d['content']}"
            )
        return "\n\n".join(blocks)


knowledge_base = KnowledgeBase()
