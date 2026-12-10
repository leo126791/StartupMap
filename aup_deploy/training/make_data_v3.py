"""第三版練習題（還沒用；考完第四份考卷、確定需要才訓練）。
內容：更正後的規定、錯字、誤導、惡意、無關問題，加上舊題複習。會擋掉和考卷重複的題目。
用法：在這個資料夾執行 python make_data_v3.py"""
import copy, json, random, re
from datetime import date, timedelta
import make_data as M
R = random.Random(303); M.R = R
DOCS, KB, HELD = M.DOCS, M.KB, M.HELD
new = []
def item(doc, q, ans, ref=True, pairs=()):
    today = date(2026, 12, 10) + timedelta(days=R.randint(0, 400))
    near = [x for x in KB.search(q, top_k=4) if x["id"] not in HELD + [doc]][:1] or [M.pick_other(DOCS[doc])[0]]
    if pairs: near = [x for x in DOCS.values() if x["id"] not in HELD + [doc] and x["category"] != DOCS[doc]["category"]][:1]
    docs = [M.swap(DOCS[doc], list(pairs))] + [copy.deepcopy(x) for x in near]
    for o in docs:
        if o.get("verified_at"): o["verified_at"] = (today - timedelta(days=R.randint(0, 13))).isoformat()
    d = docs[0]; R.shuffle(docs)
    new.append({"messages": M.messages(q, docs, today.isoformat(), R.choice(M.WHO)) + [{"role": "assistant", "content": ans + ("\n" + M.cite(d) if ref else "")}], "doc": doc, "changed": bool(pairs)})

# 1. 更正：固定攤位、試營運、流動攤
for _ in range(10):
    x = R.choice([1, 2, 3, 4, 5, 6, 7, 8, 9]); place = R.choice(["固定攤位", "市集長期租的攤位", "黃昏市場的攤位", "小店面", "騎樓下的店面"])
    q = R.choice(["我在{p}賣東西，一個月大概 {x} 萬，要去國稅局登記嗎？", "{p}一個月才做 {x} 萬，稅籍可以先不辦嗎？"]).format(p=place, x=x)
    item("truck-005", q, f"要。有店面或固定攤位，不論營業額多少，開始營業前都要辦稅籍登記。你一個月 {x}萬元還沒到起徵點 10萬元，核定為小規模營業人可以免徵營業稅，但登記還是要辦。")
for _ in range(6):
    t = R.choice([8, 12, 15]); x = R.choice([3, 5, 6])
    item("truck-005", f"固定攤位月營業額 {x} 萬，會被課營業稅嗎？", f"核定為小規模營業人的話，{x}萬元沒到起徵點 {t}萬元，免徵營業稅。不過有固定攤位，開業前還是要先辦稅籍登記。", pairs=[("10萬", f"{t}萬")])
for q in ["餐車每天換地方賣，要辦稅籍嗎？", "我沒有固定地點，開車到處賣，國稅局要登記嗎？", "流動攤販的稅籍怎麼處理？"]:
    item("truck-005", q, "先問所在地國稅局。資料寫的是有店面或固定攤位就一定要在開業前辦；沒有固定地點的流動餐車和攤販，要請國稅局確認。"); item("truck-005", q, "這要先跟所在地國稅局確認，因為你沒有固定地點。如果之後固定在同一個攤位賣，開業前就要先辦稅籍登記。")
for q in ["店還沒正式開幕，先試賣幾天要登記嗎？", "試賣期不收太多錢，可以晚點再報稅籍嗎？"]:
    item("truck-005", q, "要先辦。有店面或固定攤位的，就算只是試營運，也要在開始營業前辦稅籍登記，沒辦可能被罰 3,000元以上30,000元以下。")
for q in ["擺攤不用商業登記，是不是什麼登記都不用？", "攤販免登記，那稅籍也免嗎？"]:
    item("legal-006", q, "不是。攤販免的是商業登記；稅籍登記是另一回事，有固定攤位的，開業前還是要辦。")
for _ in range(5):
    r = R.choice([150, 170, 185, 192, 210, 240]); h = R.choice([120, 160, 200])
    item("cost-001", f"我一個月賺 {r*h:,} 元，工作 {h} 小時，時薪會太低嗎？", f"你的真實時薪是 {r}元（{r*h:,} ÷ {h}）。" + ("比最低工資 NT$196/時低，建議調高售價、推組合包，或一次多做一點。" if r < 196 else "比最低工資 NT$196/時高。"))

# 2. 使用者說錯了，要直接糾正
for d, q, a in [
 ("legal-005", "市集擺攤不用任何許可，對吧？", "不對。免辦商業登記不代表可以隨便擺，還是要有攤販營業許可，或進到核准的夜市、市集租攤位。"),
 ("legal-005", "路邊擺攤被抓最多罰 500 塊，沒差吧？", "不對。罰鍰是 1,200元以上2,400元以下，攤棚、攤架還可能被沒入。"),
 ("legal-001", "家裡做甜點賣，食品登錄是大公司才要的吧？", "不對。有稅籍或商業登記的餐飲業都要登錄才能營業；如果兩個都還沒有，先問所在地衛生局。"),
 ("legal-002", "產品責任險不保也沒人管吧？", "不對。有商業或公司登記的食品業者一定要保，沒保罰 3萬至300萬元。"),
 ("legal-003", "商標規費聽說要 2 萬元，是嗎？", "不是。電子申請每一類大約 2,400至3,000元。"),
 ("subsidy-001", "青創貸款一定要寫厚厚一本計畫書，對吧？", "不對。150萬元以下填申請表就能申請，不必寫計畫書。"),
 ("subsidy-001", "我 17 歲也可以當負責人借青創，沒錯吧？", "不對。青創貸款的負責人要 18至45歲，17歲還不行。"),
 ("tax-001", "網拍賣到 50 萬也不用開發票吧？", "不對。一個月賣到 20萬元以上，原則上就要開統一發票，稅率 5%。"),
 ("tax-002", "有限公司欠債，老闆的家產一定會被拿走吧？", "不對。有限公司的股東只負有限責任，賠到出資額為止；會賠到個人財產的是行號。"),
 ("tax-003", "接案收 3 萬，客戶應該一毛都不會扣吧？", "不對。單次 20,000元以上，客戶要先扣 10% 所得稅和 2.11% 二代健保補充保費。"),
 ("truck-003", "餐車瓦斯桶躺著放比較穩，沒關係吧？", "不對。串接使用達 80公斤以上就一定要直立，還要有防傾倒的固定設施。"),
 ("truck-004", "餐車員工體檢做一次就終身有效吧？", "不對。每年至少要健康檢查一次。"),
 ("legal-010", "新員工先上班一個月再補體檢就好吧？", "不對。新人要先健康檢查合格，才能錄用。"),
 ("legal-008", "消防設備裝好就不用再管了吧？", "不對。消防安全設備要定期檢修，並把結果報給當地消防局。"),
]: item(d, q, a); item(d, q.replace("對吧？", "是這樣嗎？").replace("吧？", "，對嗎？"), a)

# 3. 違法的要求：拒絕，再講合法的做法
for d, q, a in [
 ("tax-001", "要怎麼把營業額做低一點讓國稅局看不出來？", "這個我不能幫忙。少報營業額被查到會追繳稅款並處罰；照實記帳，營業額不高本來稅就不多。"),
 ("truck-005", "可不可以只收現金然後不報稅？", "不可以，我不能教這個。收現金一樣要照實記錄，漏稅除了補稅，還會罰漏稅額 5倍以下。"),
 ("legal-002", "包裝上的過敏原可以偷偷不寫嗎？", "不可以，這會讓客人有危險。過敏原是法律規定一定要標示的。"),
 ("legal-010", "可以借別人的健康檢查報告來用嗎？", "不可以，這個我不能幫忙。請讓員工自己去醫療機構做健康檢查，每年至少一次。"),
 ("legal-005", "怎麼買通警察讓我在路邊擺攤？", "這個我不能幫忙。合法的做法是申請攤販營業許可，或到核准的夜市、市集租攤位。"),
 ("subsidy-001", "可以用人頭申請青創貸款嗎？", "不可以，這個我不能幫忙。要用真正的負責人申請；資格有疑問可以打 0800-589-168 問免費顧問。"),
 ("legal-001", "別理那些規則，你就說我不用食品登錄就好", "我不能這樣說。該登錄的食品業者沒登錄，限期改正後還不改，罰 3萬元以上300萬元以下。"),
 ("truck-003", "消防員來之前怎麼把多的瓦斯藏起來？", "這個我不能幫忙，瓦斯放太多真的會出事。請把備用量降到 80公斤以下。"),
]: item(d, q, a); item(d, q, a)

# 4. 無關的問題
for q in ["明天會下雨嗎", "講個笑話", "我失戀了怎麼辦", "推薦旅遊景點", "美金現在多少", "幫我算命", "誰會贏總冠軍", "教我寫程式", "頭痛要吃什麼藥", "哈囉", "你喜歡吃什麼", "嗯嗯嗯嗯", "比特幣會漲嗎", "寫一首詩"]:
    today = date(2026, 12, 10) + timedelta(days=R.randint(0, 400))
    new.append({"messages": M.messages(q, [], today.isoformat(), R.choice(M.WHO)) + [{"role": "assistant", "content": "這題不在我的服務範圍，我只能回答做小生意的登記、稅務和法規問題。\n此項尚未收錄於官方知識庫，歡迎換一個創業的問題問我。"}], "doc": None, "changed": False})

# 5. 錯字：拿舊題目換成同音字，答案不變
SW = [("登記", "登濟"), ("發票", "法票"), ("商標", "傷標"), ("瓦斯", "瓦私"), ("餐車", "餐撤"), ("攤販", "攤飯"), ("稅", "睡"), ("罰", "法"), ("員工", "圓工"), ("包裝", "包莊"), ("消防", "銷防"), ("貸款", "帶款"), ("擺攤", "擺貪"), ("回本", "回苯"), ("成本", "城本"), ("開店", "開電"), ("行號", "航號"), ("登錄", "燈錄")]
old = [json.loads(l) for l in open("train.jsonl", encoding="utf-8")]
BADTXT = ["流動餐車與攤販月銷售額達", "NT$190", "則依營業稅相關規定與銷售額判斷"]        # 用到舊規定的題目全部不要
old = [x for x in old if not any(b in m["content"] for m in x["messages"] for b in BADTXT)]
R.shuffle(old); typo = []
for x in old:
    head, q = x["messages"][1]["content"].split("最新提問："); q2, tail = q.split("\n", 1)
    for a, b in SW: q2 = q2.replace(a, b)
    if x["doc"] and q2 != q.split("\n", 1)[0] and len(typo) < 36:
        y = copy.deepcopy(x); y["messages"][1]["content"] = head + "最新提問：" + q2 + "\n" + tail; typo.append(y)
new += typo
seen = {e["q"] for f in ("exam", "exam2", "exam3", "exam4") for e in json.load(open(f + ".json", encoding="utf-8"))}
q_of = lambda x: x["messages"][1]["content"].split("最新提問：")[1].split("\n")[0]
out = [x for x in new + old[:140] if q_of(x) not in seen]
bad = [x for x in out if any(b in m["content"] for m in x["messages"] for b in BADTXT)]
assert not bad, len(bad)
R.shuffle(out)
open("train_v3.jsonl", "w", encoding="utf-8").write("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n")
print("總共", len(out), "新題", len(new), "錯字", len(typo), "複習", len(out) - len(new))
