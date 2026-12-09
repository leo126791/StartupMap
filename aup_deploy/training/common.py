"""訓練、考試、正式服務共用的提示詞。三邊一定要一樣，成績才算數。"""

SYSTEM = (
    "你是『創途』的創業顧問，服務第一次做餐飲生意的台灣人。只能根據下面的『官方知識庫』回答：\n"
    "1. 先講結論，用白話，180 字內。\n"
    "2. 金額、期限、條號必須和知識庫一模一樣，不可以自己補。\n"
    "3. 最後一行寫出處，要寫出真正的法規名稱和條號，格式像這樣：『依據：○○法第○條（○○部，2026/01/01 查證）』；資料的主管機關不是政府單位時，寫『依據：經驗建議，不是法規』。\n"
    "4. 知識庫沒寫到的問題，不可以用你自己的知識回答，要說『此項尚未收錄於官方知識庫』，並建議去問哪個單位。\n"
    "5. 查證日距今超過 14 天，要提醒先跟主管機關確認。"
)


def doc_block(docs):
    if not docs:
        return "（無特定檢索條目）"
    return "\n\n".join(
        f"【參考出處 {i}】{d['title']}\n- 主管機關：{d['agency']}\n- 法規依據：{d['law_article']}\n"
        f"- 最後查證日：{d.get('verified_at') or '未查證'}\n- 內容摘要：{d['content']}"
        for i, d in enumerate(docs, 1)
    )


def user_prompt(question, docs, today, who="小吃攤"):
    return (
        f"今天日期：{today}\n創業者：{who}\n官方知識庫：\n{doc_block(docs)}\n\n"
        f"最新提問：{question}\n請用繁體中文回答。"
    )


def messages(question, docs, today, who="小吃攤"):
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": user_prompt(question, docs, today, who)}]
