# 個人創業者 AI 總顧問平台：架構、流程圖與 AMD AUP 實作藍圖

本文件記錄專案的核心流程設計（圖 A～D）、運作情境故事線、AMD AUP 學習雲（VSCode Server GPU）上的「1 總顧問 + 5 專業子 Agent」技術規格，以及與 Web 網站專案前後端融合的架構。

---

## 一、 新版產品流程圖

### 1. 產品總覽架構（籌備期 0→1 ＋ 營運期 1→N 數據閉環）

```mermaid
flowchart TD
    Start["創業健檢與日常營運輸入：問卷、單據照片、顧客評論與客訴"] --> Supervisor["總顧問 Agent：意圖路由、產出創業地圖、營運決策整合"]

    Supervisor --> A1["1. 成本試算 Agent：損益兩平、回本期、採購備料試算"]
    Supervisor --> A2["2. 財稅登記 Agent：行號或公司、稅籍門檻、報稅申報"]
    Supervisor --> A3["3. 法規合規 Agent：食安登錄、商標、消保退換貨規範"]
    Supervisor --> A4["4. 品牌行銷 Agent：開攤宣傳、社群文案、好評賣點放大"]
    Supervisor --> A5["5. 客訴與評論 Agent：情緒與議題分類、回覆草稿、風險攔截"]

    A1 --- KB["官方知識庫（附法條與出處）：全國法規資料庫、財政部、食藥署、智慧局"]
    A2 --- KB
    A3 --- KB
    A4 --- KB
    A5 --- FeedbackDB[("顧客回饋結構化資料庫：痛點統計、好評標籤、客訴趨勢")]

    FeedbackDB -.->|"數據閉環：累積達門檻主動觸發營運優化"| Supervisor

    KB --> ActionList["整合成行動清單與回覆建議（每項附出處、SOP 與期限）"]
    FeedbackDB --> ActionList

    ActionList -->|"一般事項與日常客服"| Dashboard["儀表板主動提醒與一鍵回覆（報稅通知、營運預警、客服草稿）"]
    ActionList -->|"高風險客訴或複雜個案"| Expert["轉介真人專家或店長接手（新創圓夢網、記帳士、食安危機處理）"]

    Dashboard -.->|"進度核銷與新數據匯入，產生下一步"| Supervisor
```

### 2. 圖 D：客訴評論自動分類回覆 ＆ 數據回饋閉環流程

```mermaid
flowchart TD
    Entry["接圖 B 儀表板：進入客服與評論中心"] --> Input["匯入或接收顧客訊息：Google 評論、社群私訊、電商客訴表單"]
    Input --> Agent5["客訴與評論 Agent：自動解析情緒等級、議題標籤與關鍵商品"]

    Agent5 --> WriteDB[("寫入顧客回饋資料庫：累計各類痛點、尺寸規格或餐點評價次數")]
    Agent5 --> RiskCheck{"是否為高風險客訴？（如食安爭議、消保求償）"}

    RiskCheck -->|"是（高風險）"| LegalSync["連動法規合規 Agent：調出消保／食安應對 SOP 與禁用措辭提醒"]
    LegalSync --> HumanTakeover["標記紅色警示：通知店長真人接手處理"]

    RiskCheck -->|"否（一般評論／常見客訴）"| DraftReply["產出品牌語氣回覆草稿：提供新人／店家一鍵確認或微調發送"]

    HumanTakeover --> ThresholdCheck{"回饋資料庫中，單一議題累積達預警門檻？"}
    DraftReply --> ThresholdCheck
    WriteDB --> ThresholdCheck

    ThresholdCheck -->|"否（持續累積數據）"| BackB["更新客服統計圖表，回圖 B 儀表板"]
    ThresholdCheck -->|"是（觸發數據決策閉環）"| SupervisorInsight["總顧問 Agent 主動介入：跨 Agent 產出營運優化方案"]

    SupervisorInsight --> Cross1["連動成本試算：評估更換包材、調整進貨採購配比與毛利"]
    SupervisorInsight --> Cross2["連動品牌行銷：將高頻好評特色轉為下週主打貼文文案"]

    Cross1 --> AddTodo{"店家確認採納並加入待辦？"}
    Cross2 --> AddTodo

    AddTodo -->|"是"| GoC["接圖 C 待辦提醒：追蹤改善成效"]
    AddTodo -->|"否"| BackB
```

---

## 二、 AMD AUP 學習雲 × Web 專案系統融合架構

- **開發環境選擇**：AMD AUP 學習雲 `Development Environments -> VSCode Server GPU`（1 GPU + 16GB RAM + Git）。
- **記憶體最佳化設計**：底層只啟動 **1 個共用的本地 ROCm LLM 推論服務**（如 Ollama / vLLM 載入 `Qwen2.5-7B-Instruct`），上層用 LangGraph / FastAPI 實作 **1 個總顧問 Router + 5 個專業子 Agent**（各自獨立 System Prompt、ChromaDB 知識庫 Collection 與 Python Tools），避免多模型載入造成 OOM。
- **前後端串接**：AUP 容器內透過 FastAPI 提供 4 支核心 API（`/onboarding`, `/advisor/chat`, `/reviews/process`, `/insights/feedback-loop`），開發展示時透過 Cloudflare Tunnel 與本機／雲端 Web 平台串接。
