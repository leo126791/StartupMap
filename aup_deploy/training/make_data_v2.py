"""第二版練習題：第一版 400 題 + 把規定套到使用者數字的題目 + 更多「資料沒寫」的題目"""
import copy, json, os, re, random
from datetime import date, timedelta
import make_data as M
R = random.Random(77)
DOCS, KB, HELD = M.DOCS, M.KB, M.HELD
out = [json.loads(l) for l in open("train.jsonl", encoding="utf-8")]
seen = {m["messages"][1]["content"].split("最新提問：")[1] for m in out}

def item(doc, q, ans, pairs=()):
    today = date(2026, 12, 10) + timedelta(days=R.randint(0, 400))
    d = M.swap(DOCS[doc], list(pairs))
    clash = [x for x, _ in pairs]
    safe = [x for i, x in DOCS.items() if i not in HELD + [doc] and not any(c in x["content"] for c in clash)]
    docs = [d, copy.deepcopy(R.choice([x for x in safe if x["category"] != d["category"]]))] if pairs else [d] + ([copy.deepcopy(x) for x in [k for k in KB.search(q, top_k=4) if k["id"] not in HELD + [doc]][:1]] or [copy.deepcopy(M.pick_other(d)[0])])
    for o in docs:
        if o.get("verified_at"): o["verified_at"] = (today - timedelta(days=R.randint(0, 13))).isoformat()
    R.shuffle(docs)
    out.append({"messages": M.messages(q, docs, today.isoformat(), R.choice(M.WHO)) + [{"role": "assistant", "content": ans + "\n" + M.cite(d)}],
                "doc": doc, "changed": bool(pairs)})
w = lambda n: ("%g" % n)
for _ in range(16):      # 賣東西的門檻
    t = R.choice([10, 10, 12, 8, 14]); x = R.choice([1.5, 2, 4, 6, 7.5, 9, 11, 13, 16, 18])
    if x == t: x += 1
    p = [] if t == 10 else [("10萬", f"{t}萬")]
    q = R.choice(["我網拍一個月大概賣 {}萬元，要去登記嗎？", "IG 賣東西月營業額 {}萬，需要辦稅籍嗎？", "這個月賣了 {}萬元，國稅局那邊要處理嗎？"]).format(w(x))
    item("tax-001", q, f"還不用。你一個月賣 {w(x)}萬元，還沒到 {t}萬元的門檻，可以先不辦稅籍登記。" if x < t else f"要。你一個月賣 {w(x)}萬元，已經超過 {t}萬元的門檻，要馬上去國稅局辦稅籍登記。", p)
for _ in range(16):      # 接案扣繳
    t = R.choice([20000, 20000, 24000, 28000, 22000]); x = R.choice([5000, 8000, 12000, 15000, 19000, 26000, 32000, 40000, 50000])
    p = [] if t == 20000 else [("20,000", f"{t:,}")]
    q = R.choice(["接案一次拿 {}元，客戶會先扣錢嗎？", "這張勞報單金額是 {}元，實拿多少？", "單次酬勞 {}，會被扣所得稅和二代健保嗎？"]).format(f"{x:,}")
    if x < t: a = f"不會先扣。這次 {x:,}元，還沒到 {t:,}元，可以拿到全額。"
    else:
        a1, a2 = round(x * .1), round(x * .0211)
        a = f"會先扣。{x:,}元已達 {t:,}元，客戶會先扣 10% 所得稅（{a1:,}元）和 2.11% 二代健保補充保費（{a2:,}元），實拿大約 {x-a1-a2:,}元。"
    item("tax-003", q, a, p)
for _ in range(12):      # 貸款年齡
    t = R.choice([45, 45, 48, 40, 42]); x = R.choice([19, 22, 28, 35, 39, 41, 44, 47, 49, 52])
    p = [] if t == 45 else [("18至45歲", f"18至{t}歲")]
    q = R.choice(["我{}歲可以借青年創業貸款嗎？", "{}歲還借得到青創嗎？", "老闆今年{}歲，青創貸款可不可以申請？"]).format(f" {x} ")
    item("subsidy-001", q, f"年齡可以，你 {x}歲，在 18至{t}歲的範圍內。另外還要事業成立未滿8年、修畢 20小時創業課程。" if x <= t else f"不行，青創貸款要 18至{t}歲，你 {x}歲已經超過了。可以打 0800-589-168 問新創圓夢網的免費顧問，看有沒有其他資源。", p)
for _ in range(10):      # 瓦斯
    t = R.choice([80, 80, 60, 70, 100]); x = R.choice([20, 40, 50, 75, 90, 120, 160]); p = [] if t == 80 else [("80公斤", f"{t}公斤")]
    q = R.choice(["餐車上放 {} 公斤瓦斯可以嗎？", "我準備了 {} 公斤的瓦斯，合規嗎？"]).format(x)
    item("truck-003", q, f"可以，{x}公斤沒有超過 {t}公斤的上限。" if x <= t else f"不行，備用量不能超過 {t}公斤，你放 {x}公斤超過了，會被罰 2萬元以上30萬元以下。", p)
for _ in range(12):      # 餐車營業稅
    x = R.choice([3, 5, 8, 9, 11, 14, 17, 19])
    q = R.choice(["餐車月營業額 {} 萬，要不要稅籍登記？", "我的攤子一個月做 {} 萬，稅要怎麼弄？", "流動攤一個月 {} 萬元要繳稅嗎？"]).format(x)
    item("truck-005", q, f"還不用辦。你一個月 {x}萬元，沒到 10萬元的門檻。" if x < 10 else f"要辦稅籍登記，因為 {x}萬元已經達到 10萬元的門檻。不過未滿 20萬元，多半可以免開統一發票，稅率 1%。")
for _ in range(12):      # 打平、回本、時薪
    k = R.randint(0, 2)
    if k == 0:
        m, u, c = R.choice([100, 200, 300, 400, 500]), R.choice([20, 30, 40, 50]), R.choice([15, 25, 30, 35])
        item("cost-001", f"固定成本一個月 {m*u:,} 元，一份賣 {u+c} 元、成本 {c} 元，賣多少份才不會賠？", f"一個月要賣 {m}份才打平。算法：{m*u:,} ÷（{u+c} － {c}）＝ {m}份，賣超過就開始賺。")
    elif k == 1:
        n, e = R.choice([6, 8, 10, 15, 18]), R.choice([1, 2, 3, 4])
        item("cost-001", f"總共投了 {n*e} 萬，一個月淨賺 {e} 萬，幾個月回本？", f"大約 {n}個月。算法：{n*e}萬 ÷ {e}萬 ＝ {n}個月。")
    else:
        h, r = R.choice([120, 150, 160, 220, 250]), R.choice([120, 150, 180, 220, 260])
        item("cost-001", f"每個月淨利 {h*r:,} 元、工作 {h} 小時，這樣時薪划算嗎？", f"你的真實時薪是 {r}元（{h*r:,} ÷ {h}）。" + ("比 NT$190/時低，建議調高售價、推組合包，或一次多做一點。" if r < 190 else "比 NT$190/時高，算合理。"))
for q, d, a in [
 ("在人行道擺攤被開 2,000 元罰單，正常嗎？", "legal-005", "正常。沒有許可在道路擺攤，罰 1,200元以上2,400元以下，2,000元在範圍內。"),
 ("路邊擺攤罰單寫 5,000 元，合理嗎？", "legal-005", "不太對。沒有許可在道路擺攤是罰 1,200元以上2,400元以下，5,000元超過了，可以問開單機關依據哪一條。"),
 ("員工上次體檢是一年半前，有關係嗎？", "legal-010", "有關係。每年至少要健檢一次，一年半已經超過了，趕快安排補檢。"),
 ("員工三個月前才體檢過，現在還要再檢嗎？", "legal-010", "還不用。每年至少一次就好，三個月前做過還算數。"),
 ("我公司開了 9 年，可以申請青創貸款嗎？", "subsidy-001", "不行，事業要成立未滿8年，你開 9年已經超過了。"),
 ("想借 120 萬青創貸款，要寫企劃嗎？", "subsidy-001", "不必。150萬元以下填申請表就好，120萬元在範圍內，不用寫計畫書。"),
 ("想借 300 萬青創貸款，可以只填申請表嗎？", "subsidy-001", "不行。只有 150萬元以下才能只用申請表，300萬元超過了。"),
 ("我有開行號，沒保產品責任險可以嗎？", "legal-002", "不行。有商業登記的食品業者一定要保，沒保罰 3萬至300萬元。"),
 ("我在實體店面一個月只賣 2 萬，也要稅籍登記嗎？", "truck-005", "要。固定店面不管賣多少，營業前都要先辦稅籍登記。"),
 ("沒登錄非登不可，收到限期改正的公文，多久會被罰？", "legal-001", "公文上的期限內改好就不會罰；到期還沒改，罰 3萬元以上300萬元以下。先照公文的日期把登錄補完。"),
]: item(d, q, a); item(d, q, a)

NO2 = """稅籍登記要跑幾天|所在地國稅局
商標被駁回可以再送一次嗎|經濟部智慧財產局
青創貸款要找哪家銀行|新創圓夢網
餐車可以貸款買嗎|各家銀行
食品登錄要付錢嗎|所在地衛生局
冷藏溫度要幾度才合格|所在地衛生局
餐具要用哪種消毒水|所在地衛生局
店員一定要戴口罩嗎|所在地衛生局
店面裝潢大概要多少錢|室內裝修業者
學校門口可以擺攤嗎|縣市政府
開餐車需要哪種駕照|公路監理機關
餐車車身尺寸有限制嗎|公路監理機關
夜市攤位要抽籤嗎|各夜市自治會
公司最少要幾個股東|經濟部商業發展署
行號名稱可以跟別人一樣嗎|縣市政府商業登記單位
商標圖案可以用 AI 畫嗎|經濟部智慧財產局
小規模營業人可以扣抵進項稅額嗎|所在地國稅局
包裝袋要印條碼嗎|商品條碼策進會
手工蛋糕可以放幾天|所在地衛生局
IG 廣告一天要投多少錢|行銷顧問
試吃員要付酬勞嗎|行銷顧問或律師
房租漲價可以拒絕嗎|律師或縣市政府地政局
消防檢查沒過可以先營業嗎|所在地消防局
滅火器一支多少錢|消防設備業者
合夥人要退出錢怎麼分|律師或新創圓夢網顧問
員工聚餐可以報帳嗎|記帳士或所在地國稅局
外送員出車禍誰負責|律師或外送平台
營業稅單弄丟怎麼辦|所在地國稅局
換地址開店要重新登錄嗎|所在地衛生局
行號可以改成公司嗎|經濟部商業發展署
勞報單忘記填會怎樣|所在地國稅局
瓦斯行半夜有送嗎|附近的瓦斯行
團購主要抽多少才合理|行銷顧問
店名可以用英文嗎|縣市政府商業登記單位
過敏的客人吃出問題要賠多少|律師""".split("\n")
_r = M.R; M.R = R
for l in NO2:
    out.append(M.refuse(l)); out.append(M.refuse(l))
old, new = out[:400], out[400:]
out = new + R.sample(old, 150)      # 新題目 + 150 題舊題複習
R.shuffle(out)
open("train_v2.jsonl", "w", encoding="utf-8").write("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n")
print(len(out), sum(x["doc"] is None for x in out))
