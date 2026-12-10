"""
多商品的售價與成本：整理商品表、加權平均、從文字或 Excel 讀取

profile["products"] 是 [{name, price, cost, units}]，units（每天賣幾份）可以是 None。
兩樣以上才會留在 profile，並換算成 unit_price / unit_variable_cost / daily_units，
損益與創業地圖照原本的單一數字算就好。
"""

import csv
import io
import math
import re
import zipfile
from typing import Any, Dict, List, Optional, Tuple

MAX_PRODUCTS = 50
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_UNZIPPED_BYTES = 40 * 1024 * 1024
MAX_ROWS = 500


# ---------------------------------------------------------------- 整理與計算

def to_number(v: Any) -> Optional[float]:
    """「NT$1,200」「60 元」→ 數字；看不懂或不只一個數字就回 None，不猜"""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    s = str(v).strip().translate(str.maketrans("０１２３４５６７８９．，＄", "0123456789.,$"))
    m = re.fullmatch(r"(?:NT\s*)?\$?\s*(-?\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:元|塊|份|杯|個|台幣)?", s, re.I)
    return float(m.group(1).replace(",", "")) if m else None


def clean_products(items: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or "").strip()[:30]
        price, cost, units = (to_number(it.get(k)) for k in ("price", "cost", "units"))
        if not name or price is None or price <= 0 or cost is None or cost < 0:
            continue
        out.append({"name": name, "price": price, "cost": cost, "units": units if units is not None and units >= 0 else None})
    return out[:MAX_PRODUCTS]


def weights(products: List[Dict[str, Any]]) -> Tuple[List[float], bool]:
    """每樣商品的份量比重。沒填份數的先當作跟其他商品的平均一樣多（回傳 True 代表有暫估）"""
    known = [p["units"] for p in products if p["units"] is not None]
    avg = sum(known) / len(known) if known else 1.0
    w = [p["units"] if p["units"] is not None else avg for p in products]
    if sum(w) <= 0:
        return [1.0] * len(products), True
    return w, len(known) < len(products)


def apply_products(profile: Dict[str, Any], total_units: Optional[float] = None) -> Dict[str, Any]:
    """依商品表換算平均售價、平均成本與每天總份數。total_units：使用者另外說了「一天總共賣幾份」"""
    p = dict(profile)
    items = clean_products(p.get("products"))
    p.pop("products", None)
    p.pop("products_estimated", None)
    if not items:
        return p
    has_units = any(i["units"] is not None for i in items)
    w, est = weights(items)
    if len(items) > 1 and total_units and has_units and sum(w) > 0:
        ratio = total_units / sum(w)
        for i in items:
            if i["units"] is not None:
                i["units"] = round(i["units"] * ratio, 1)
    tot = sum(w)
    p["unit_price"] = round(sum(i["price"] * x for i, x in zip(items, w)) / tot, 2)
    p["unit_variable_cost"] = round(sum(i["cost"] * x for i, x in zip(items, w)) / tot, 2)
    if total_units:
        p["daily_units"] = total_units
    elif has_units:
        p["daily_units"] = round(tot, 1)
    if len(items) > 1:
        p["products"] = items
        p["products_estimated"] = est
    return p


def products_reply(profile: Dict[str, Any]) -> str:
    """記下商品表之後要跟使用者說的話"""
    items = clean_products(profile.get("products"))
    w, est = weights(items)
    num = lambda n: f"{n:,.1f}".rstrip("0").rstrip(".")
    txt = (
        f"記下 **{len(items)} 樣商品**了：{'、'.join(i['name'] for i in items[:6])}{'…' if len(items) > 6 else ''}。"
        f"平均一份賣 **{num(profile['unit_price'])} 元**、成本 **{num(profile['unit_variable_cost'])} 元**。"
    )
    losing = [i["name"] for i in items if i["price"] <= i["cost"]]
    if losing:
        txt += f"\n\n注意！**{'、'.join(losing[:3])}** 的成本高於或等於售價，賣越多虧越多，先調整定價。"
    elif not est:
        best = max(zip(items, w), key=lambda t: (t[0]["price"] - t[0]["cost"]) * t[1])[0]
        txt += f"\n\n目前賺最多的是 **{best['name']}**。"
    if est:
        txt += "\n\n有些商品還不知道一天賣幾份，我先當作賣得差不多，平均數字是**暫估**的。"
    return txt


# ---------------------------------------------------------------- 聊天文字

_N = r"(\d+(?:,\d{3})*(?:\.\d+)?)"
_ITEM = re.compile(
    r"([A-Za-z一-鿿][A-Za-z一-鿿（）()]{0,14}?)\s*[:：]?\s*"
    r"(?:一份|一杯|一個|每份|每杯|每個)?(?:賣|售價|定價|價格|是)*\s*(?:NT)?\$?\s*" + _N + r"\s*(?:元|塊)?\s*"
    r"(?:[/／]\s*|[，,、;；\s]*(?:每份|一份)?(?:的)?(?:食材|包材|食材＋包材)?成本(?:大概|大約|約|是|要)?\s*(?:NT)?\$?\s*)"
    + _N + r"\s*(?:元|塊)?"
    r"(?:\s*[/／，,、]?\s*(?:一天|每天|日)(?:大概|大約|約|能|可以|賣)*\s*" + _N + r"\s*(?:份|杯|個)?)?"
)
_LEAD = re.compile(r"^(?:我們|我|還有|還|也|另外|然後|以及|和|跟|與|會|要|想|有|賣|的|分別)+")
_BAD = re.compile(r"一份|每份|成本|售價|定價|平均|例如|預算|租金|固定|水電|改|調|資金|營收|工時|小時|電話|日期|月")


def parse_text(text: str) -> List[Dict[str, Any]]:
    """從一句話抓出多個商品；抓到兩個以上才算數"""
    found: Dict[str, Dict[str, Any]] = {}
    for m in _ITEM.finditer(text or ""):
        name = _LEAD.sub("", m.group(1)).strip()
        if not name or _BAD.search(name):
            continue
        row = {"name": name, "price": m.group(2), "cost": m.group(3), "units": m.group(4)}
        for r in clean_products([{k: (v.replace(",", "") if v and k != "name" else v) for k, v in row.items()}]):
            found[name] = r
    return list(found.values()) if len(found) > 1 else []


_PRICE_WORDS = re.compile(r"售價|客單|定價|價格|賣\s*\d|成本|(?:改|調|漲|降).{0,4}\d+\s*(?:元|塊)")


def edit_by_text(text: str, products: List[Dict[str, Any]]) -> Tuple[Optional[List[Dict[str, Any]]], Optional[str]]:
    """「珍奶改成 65 元」→ (新的商品表, 回覆)。提到價格但沒說哪一樣 → (None, 反問)。無關 → (None, None)"""
    hits = [p for p in products if p["name"] in text]
    hits = [p for p in hits if not any(p is not q and p["name"] in q["name"] for q in hits)]
    nums = re.findall(_N, text if not hits else text.replace(hits[0]["name"], " "))
    price_talk = bool(_PRICE_WORDS.search(text)) and not re.search(r"固定|租金|水電|預算|一天|每天|\d\s*(?:份|杯|個)", text)
    if len(hits) == 1 and len(nums) == 1:
        val = float(nums[0].replace(",", ""))
        key = label = None
        if "成本" in text:
            key, label = "cost", "成本"
        elif re.search(r"一天|每天|\d\s*(?:份|杯|個)", text):
            key, label = "units", "每天份數"
        elif price_talk or re.search(r"改|調|漲|降|元|塊", text):
            key, label = "price", "售價"
        if key and not (key == "price" and val <= 0):
            new = [dict(p, **{key: val}) if p is hits[0] else dict(p) for p in products]
            return new, f"好，**{hits[0]['name']}** 的{label}改成 **{val:g}** 了，右邊的試算已經跟著更新。"
    if price_talk and nums:
        return None, (
            f"你現在有 {len(products)} 樣商品，要改哪一樣呢？跟我說「{products[0]['name']}改成 {products[0]['price']:g} 元」，"
            "或直接按右邊的「編輯商品」。"
        )
    return None, None


# ---------------------------------------------------------------- Excel

class SheetError(ValueError):
    """檔案讀不了，訊息直接給使用者看"""


_SKIP_HEAD = re.compile(r"合計|總|月|年|率|利潤|毛利|編號|序號|備註|日期", re.I)


def _norm(v: Any) -> str:
    return re.sub(r"\s+", "", str(v)) if v is not None else ""


def _find_columns(row: List[Any]) -> Dict[str, List[int]]:
    cols: Dict[str, List[int]] = {"name": [], "price": [], "cost": [], "units": []}
    for i, cell in enumerate(row):
        h = _norm(cell).lower()
        if not h or len(h) > 24 or _SKIP_HEAD.search(h):
            continue
        if re.search(r"成本|食材費|包材費|進價|cost", h):
            cols["cost"].append(i)
        elif re.search(r"售價|單價|定價|賣價|價格|價錢|客單|price", h):
            cols["price"].append(i)
        elif re.search(r"份數|銷量|數量|每天|每日|一天|幾份|qty|quantity|units", h):
            cols["units"].append(i)
        elif re.search(r"品名|商品|產品|名稱|品項|項目|菜名|餐點|口味|name|product|item", h):
            cols["name"].append(i)
    return cols


def _read_tables(data: bytes, filename: str) -> List[List[List[Any]]]:
    low = filename.lower()
    if len(data) > MAX_FILE_BYTES:
        raise SheetError("檔案太大了，請控制在 2 MB 以內。")
    if low.endswith(".csv"):
        for enc in ("utf-8-sig", "cp950"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise SheetError("這個 CSV 的文字編碼讀不出來，請另存成 .xlsx 再上傳。")
        return [list(csv.reader(io.StringIO(text)))[: MAX_ROWS + 20]]
    if not low.endswith((".xlsx", ".xlsm")):
        raise SheetError("只看得懂 .xlsx 或 .csv。舊版 .xls 或 Numbers 檔，請先另存成 .xlsx。")
    try:
        import openpyxl
    except ImportError:
        raise SheetError("這台主機還沒裝 Excel 讀取套件（openpyxl），可以先用表格手動填，或上傳 CSV。")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED_BYTES:
                raise SheetError("這個檔案解開後太大了，請只留商品那一頁再上傳。")
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        tables = []
        for ws in wb.worksheets[:10]:
            ws.reset_dimensions()
            tables.append([list(r[:40]) for r in ws.iter_rows(values_only=True, max_row=MAX_ROWS + 20)])
        wb.close()
        return tables
    except SheetError:
        raise
    except Exception:
        raise SheetError("這個檔案打不開，可能壞掉了或有設密碼。請重新另存成 .xlsx 再試一次。")


def parse_sheet(data: bytes, filename: str) -> Dict[str, Any]:
    """讀 Excel／CSV。看不懂的格子留空並註明原因，交給使用者補，不猜"""
    best = None
    for table in _read_tables(data, filename):
        for r, row in enumerate(table[:15]):
            cols = _find_columns(row)
            score = sum(bool(cols[k]) for k in ("name", "price", "cost"))
            if best is None or score > best[0]:
                best = (score, table, r, cols)
        if best and best[0] == 3:
            break
    if not best or best[0] < 2 or not best[3]["name"]:
        raise SheetError("找不到「商品、售價、成本」這幾個欄位。請確認標題列有寫，或下載範本照著填。")
    _, table, head, cols = best
    header = [_norm(c) for c in table[head]]
    name_c = cols["name"][0]
    price_c = cols["price"][0] if cols["price"] else None
    units_c = cols["units"][0] if cols["units"] else None
    cost_cs = cols["cost"]
    if len(cost_cs) > 1:
        # 食材、包材分開寫就相加；另外有一欄「成本」就只用那一欄
        whole = [c for c in cost_cs if not re.search(r"食材|包材|原料|包裝|人工", header[c])]
        cost_cs = whole[:1] or cost_cs

    cell = lambda row, c: row[c] if c is not None and c < len(row) else None
    rows: List[Dict[str, Any]] = []
    skipped = 0
    for n, row in enumerate(table[head + 1:], start=head + 2):
        name = str(cell(row, name_c) or "").strip()
        vals = [cell(row, price_c)] + [cell(row, c) for c in cost_cs] + [cell(row, units_c)]
        if not name and not any(_norm(v) for v in vals):
            continue
        if re.match(r"合計|總計|小計|平均|範例", name):
            skipped += 1
            continue
        price = to_number(cell(row, price_c))
        parts = [to_number(cell(row, c)) for c in cost_cs]
        cost = sum(parts) if parts and all(x is not None for x in parts) else None
        units = to_number(cell(row, units_c))
        why = []
        if not name:
            why.append("沒有品名")
        if price is None or price <= 0:
            price = None
            why.append("售價看不懂或沒填")
        if cost is None or cost < 0:
            cost = None
            why.append("成本看不懂或沒填")
        if _norm(cell(row, units_c)) and (units is None or units < 0):
            units = None
            why.append("份數看不懂")
        rows.append({"row": n, "name": name[:30], "price": price, "cost": cost, "units": units, "problem": "、".join(why)})
        if len(rows) > MAX_PRODUCTS:
            break
    if not rows:
        raise SheetError("有找到標題列，但下面沒有商品資料。")
    truncated = len(rows) > MAX_PRODUCTS
    return {
        "rows": rows[:MAX_PRODUCTS],
        "columns": {
            "品名": header[name_c],
            "售價": header[price_c] if price_c is not None else "",
            "成本": "＋".join(header[c] for c in cost_cs),
            "一天賣幾份": header[units_c] if units_c is not None else "",
        },
        "skipped": skipped,
        "truncated": truncated,
        "max": MAX_PRODUCTS,
    }


def build_template() -> bytes:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "商品表"
    ws.append(["品名", "售價", "每份成本", "一天賣幾份"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="4F46E5")
        c.alignment = Alignment(horizontal="center")
    ws.append(["範例：珍奶（這列不會被讀進去）", 60, 20, 50])
    for c in ws[2]:
        c.font = Font(italic=True, color="94A3B8")
    for col, width in zip("ABCD", (34, 12, 14, 16)):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"
    tip = wb.create_sheet("填寫說明")
    for line in (
        "一列填一樣商品，數字直接打就好，不用寫「元」。",
        "每份成本：一份的食材＋包材，不包含租金、水電和人力。",
        "一天賣幾份：還不知道可以先空著，我會先當作每樣賣一樣多。",
    ):
        tip.append([line])
    tip.column_dimensions["A"].width = 70
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
