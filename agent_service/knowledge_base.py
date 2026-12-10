"""
台灣創業官方知識庫檢索模組 (Lightweight Hybrid RAG Retriever)
無需編譯 C++ 擴充套件即可在 Windows Python 3.14 與 AMD AUP Linux 環境 100% 穩定運行。
結合關鍵字、口語對照表與中文雙字詞 (Bigram) 相似度，確保法規與稅務回答必附真實官方出處。
"""

import json
import math
import os
import re
from typing import Any, Dict, List, Optional

from agent_service.search_terms import ALIASES, STOP


with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pinyin.txt"), encoding="utf-8") as _f:
    PINYIN = {line[0]: line[1:].strip() for line in _f if line.strip()}
_CJK = re.compile(r"[\u4e00-\u9fff]{2,}")


def _sound(text: str) -> tuple:
    return tuple(PINYIN.get(c, c) for c in text)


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

    def _index(self) -> Dict[str, Any]:
        """每個字詞在幾筆資料出現過：到處都有的字（例如餐車）比較不重要"""
        if getattr(self, "_idx_docs", None) is not self.docs:
            grams, kw_count, bg_count = {}, {}, {}
            for d in self.docs:
                head = self._bigrams(f"{d.get('title', '')} {' '.join(d.get('keywords', []))}")
                body = self._bigrams(d.get("content", ""))
                if d.get("match") == "keywords":   # 列了很多店種的對照表：只認關鍵字，免得問早餐店就跳出來
                    head, body = set(), set()
                grams[d["id"]] = (head, body)
                for g in head | body:
                    bg_count[g] = bg_count.get(g, 0) + 1
                for k in {k.lower() for k in d.get("keywords", [])}:
                    kw_count[k] = kw_count.get(k, 0) + 1
            words = {w for d in self.docs for k in d.get("keywords", []) for w in _CJK.findall(k)}
            words |= {w for rxs in ALIASES.values() for rx in rxs for w in _CJK.findall(rx)}
            words = {w for w in words if not set(w) & set("幾請")} | {"勞保", "健保"}   # 後兩個是正確的詞，別改成勞報
            sounds: Dict[tuple, str] = {}
            for w in sorted(words):
                sounds.setdefault(_sound(w), w)
            self._idx = {"grams": grams, "kw": kw_count, "bg": bg_count, "words": words, "sounds": sounds}
            self._idx_docs = self.docs
        return self._idx

    def fix_typos(self, query: str) -> str:
        """同音錯字改回正確的詞（登紀→登記、參車→餐車）；至少要有一個字相同，免得改錯"""
        idx, q = self._index(), query
        for n in (5, 4, 3, 2):
            i = 0
            while i + n <= len(q):
                w = q[i : i + n]
                right = None if w in idx["words"] else idx["sounds"].get(_sound(w))
                if right and any(a == b for a, b in zip(w, right)):
                    # 這幾個字如果本來就屬於另一個認得的詞，就不要動
                    around = q[max(0, i - 1) : i + n + 1]
                    if not any(around[k : k + 2] in idx["words"] for k in range(len(around) - 1)):
                        q = q[:i] + right + q[i + n :]
                        i += n
                        continue
                i += 1
        return q

    @staticmethod
    def is_gibberish(query: str) -> bool:
        """亂打的內容：沒有兩個以上的中文字，也不像一句英文"""
        return len(re.findall(r"[\u4e00-\u9fff]", query)) < 2 and len(re.findall(r"[A-Za-z]{2,}", query)) < 3

    def score(self, query: str) -> List[tuple]:
        """每筆資料和這個問題有多像，高的在前；有錯字就兩種寫法都算，取高的"""
        fixed = self.fix_typos(query)
        first = self._score(query)
        if fixed != query:
            other = {d["id"]: s for s, d in self._score(fixed)}
            first = sorted([(max(s, other[d["id"]]), d) for s, d in first], key=lambda x: x[0], reverse=True)
        return first

    def _score(self, query: str) -> List[tuple]:
        idx, n, q = self._index(), max(len(self.docs), 1), query.lower()
        q_bg = set()
        for part in re.split(STOP + r"|[^\u4e00-\u9fff0-9]", q):
            if part and len(part) > 1:
                q_bg |= self._bigrams(part)
        out = []
        for doc in self.docs:
            s = 0.0
            # 1. 關鍵字：越少資料共用的越準
            for kw in doc.get("keywords", []):
                k = kw.lower()
                if k in q and not (k.isascii() and re.search(rf"(?<![a-z]){re.escape(k)}(?![a-z])", q) is None):
                    s += 4.5 / math.sqrt(idx["kw"][k])
            # 2. 口語對照
            s += 5.0 * sum(1 for rx in ALIASES.get(doc["id"], []) if re.search(rx, q))
            # 3. 字詞重疊：標題算得多、內文算得少
            head, body = idx["grams"][doc["id"]]
            for g in q_bg:
                w = math.log(1 + n / idx["bg"].get(g, n))
                s += w * (0.8 if g in head else 0.3 if g in body else 0)
            out.append((s, doc))
        return sorted(out, key=lambda x: x[0], reverse=True)

    def search(
        self,
        query: str,
        categories: Optional[List[str]] = None,
        top_k: int = 3,
    ) -> List[Dict[str, Any]]:
        """檢索最相關的官方知識庫條目，回傳含法條與官方網址的結構化資料"""
        self.reload_if_changed()
        hits = [(s, d) for s, d in self.score(query)
                if s >= 1.2 and (not categories or d.get("category") in categories)]
        return [d for _, d in hits[:top_k]]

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
