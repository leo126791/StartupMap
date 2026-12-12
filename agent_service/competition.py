"""競爭雷達（safari 分支新增）

依「營業登記資料」算出某條街上，跟你同類的店有幾家，並跟同一區其他街比較，
判斷競爭程度，再給出換地點或做出差異的建議。

只讀取既有資料（data/street_shops.json、data/food_types.json），
沿用 market_answer 的路名比對與 type_answer 的店種判斷，不修改它們。
"""
import asyncio
import math
import re
from statistics import median
from typing import Any, Dict, List, Optional, Tuple

import httpx

from agent_service import market_answer, type_answer

# 地標附近：用 OpenStreetMap 把地標換成座標，再找半徑內的路名，加總這些路的店家數
NOMINATIM = "https://nominatim.openstreetmap.org/search"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter"]
NOMINATIM_REVERSE = "https://nominatim.openstreetmap.org/reverse"
HEADERS = {"User-Agent": "StartupCompass/1.0 (student project; competition radar)"}
RADIUS_M = 500
_ROAD_RE = re.compile(r"[\u4e00-\u9fff]{1,10}?(?:大道|路|街)(?:[一二三四五六七八九十]段)?")
_place_cache: Dict[str, Any] = {}


def _same_count(v: List[int], kinds: List[str], street_kinds: List[str]) -> int:
    return sum(v[kinds.index(k)] for k in street_kinds if k in kinds)


# 路名全市不重複的縣市：同一個路名出現在好幾區，就是同一條路跨區
UNIQUE_ROAD_CITIES = {"臺北市"}


def analyze(road: str, district: str = "", profile: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    profile = profile or {}
    road = (road or "").strip()
    if not road:
        return {"ok": False, "reason": "empty", "message": "請輸入路名，例如「師大路」或「忠孝東路四段」。"}

    data = market_answer._streets()
    kinds: List[str] = data["kinds"]
    city_hint = str(profile.get("city") or "")
    query = f"{city_hint}{district}{road}"
    found = market_answer._find_road(query, profile)
    if not found:
        return {"ok": False, "reason": "not_found",
                "message": f"在營業登記資料裡找不到「{road}」。請確認路名，或換一條附近的大路試試。"}
    city, name, ds, others = found
    if not ds:
        return {"ok": False, "reason": "ambiguous", "road": name, "cities": others[:6],
                "message": f"「{name}」在好幾個縣市都有，請在前面加上縣市或區，例如「{(others or [''])[0]}{name}」。"}
    if len(ds) > 1 and city not in UNIQUE_ROAD_CITIES:
        # 縣市合併後，很多區各有自己的同名路（例如新北市三芝、八里、板橋、樹林、永和都有「中山路一段」），
        # 加在一起會讓數字變大又不準，所以請使用者選一區。
        # 臺北市的路名全市不重複，跨區的是同一條路（例如師大路橫跨大安、中正），照舊整條加總。
        options = sorted(({"district": d, "all": v[-1]} for d, v in ds.items()), key=lambda o: -o["all"])
        return {"ok": False, "reason": "pick_district", "city": city, "road": name, "options": options,
                "message": f"{city}有 {len(ds)} 個區都有「{name}」。不同區的同名路可能是不同的路，加在一起會不準，請選你要查的那一區："}

    types = type_answer.types_of("", profile)
    t = types[0] if types else None
    street_kinds: List[str] = list(t["street"]) if t else []

    total = [sum(v[i] for v in ds.values()) for i in range(len(kinds) + 1)]
    all_food = total[-1]
    same = _same_count(total, kinds, street_kinds) if t else None

    # 同一區（或路經過的幾區）其他有餐飲店的街，當作比較基準
    peers = []
    for d in ds:
        for rname, v in data["streets"][city][d].items():
            if v[-1] > 0:
                peers.append({"district": d, "road": rname, "all": v[-1],
                              "same": _same_count(v, kinds, street_kinds) if t else 0})
    peer_same = [p["same"] for p in peers]
    avg_same = round(sum(peer_same) / len(peer_same), 1) if peers else 0
    rank_pct = round(100 * sum(1 for x in peer_same if x < (same or 0)) / len(peer_same)) if peers and t else None

    level = "unknown"
    if t is not None:
        ratio = (same or 0) / max(avg_same, 0.5)
        if same == 0:
            level = "none"
        elif ratio >= 2 or (rank_pct is not None and rank_pct >= 90):
            level = "high"
        elif ratio >= 1:
            level = "mid"
        else:
            level = "low"

    # 換地點參考：同區裡「餐飲店不少（有人潮）但同類較少」的街
    alternatives = []
    if t and peers:
        busy_line = median(p["all"] for p in peers)
        cand = [p for p in peers if p["road"] != name and not p["road"].startswith(name)
                and p["all"] >= max(busy_line, 3) and p["same"] <= max(avg_same / 2, (same or 0) / 3)]
        cand.sort(key=lambda p: (-p["all"], p["same"]))
        alternatives = [{"district": p["district"], "road": p["road"], "all": p["all"], "same": p["same"]} for p in cand[:3]]

    # 同類佔比：大馬路本來店就多，所以也看「每 100 家餐飲店裡有幾家同類」
    share = round(100 * same / all_food, 1) if t and all_food else None
    peer_all = sum(p["all"] for p in peers)
    district_share = round(100 * sum(peer_same) / peer_all, 1) if t and peer_all else None

    # 同類店很多、但佔比比同區低：代表這條街整體很熱鬧，歸為「熱鬧型」
    if level == "high" and share is not None and district_share and share < district_share:
        level = "busy"

    top = sorted(((n, k) for n, k in zip(total, kinds) if n), reverse=True)[:4]
    label = market_answer._LABEL
    src = market_answer.DOCS.get("street-shops", {})
    return {
        "ok": True,
        "as_of": data.get("as_of", ""),
        "source": {"agency": src.get("agency", ""), "title": src.get("law_article", "").split("，")[0],
                   "url": src.get("official_url", ""), "checked": src.get("verified_at", "")},
        "city": city,
        "districts": list(ds.keys()),
        "road": name,
        "type": {"id": t["id"], "name": t["name"], "registered_as": [label.get(k, k) for k in street_kinds]} if t else None,
        "all_food": all_food,
        "same": same,
        "district_avg_same": avg_same,
        "peer_roads": len(peers),
        "rank_pct": rank_pct,
        "share": share,
        "district_share": district_share,
        "level": level,
        "risk": t.get("risk", "") if t else "",
        "brand_tips": list(t.get("brand", []))[:3] if t else [],
        "top_kinds": [{"kind": label.get(k, k), "count": n} for n, k in top],
        "alternatives": alternatives,
    }


# ------------------------------------------------------------------ 地標附近

def _norm_city(c: str) -> str:
    return (c or "").replace("台", "臺")


def _base_road(name: str) -> str:
    """「指南路二段64巷」→「指南路二段」；阿拉伯數字的段換成國字"""
    t = re.sub(r"([1-9])段", lambda m: "一二三四五六七八九"[int(m.group(1)) - 1] + "段", name or "")
    m = _ROAD_RE.search(t)
    return m.group(0) if m else ""


async def _geocode(place: str, city_hint: str) -> Optional[Dict[str, Any]]:
    q = place if (city_hint and city_hint[:2] in _norm_city(place)) or not city_hint else f"{place} {city_hint}"
    params = {"q": q, "format": "json", "countrycodes": "tw", "limit": 1, "addressdetails": 1, "accept-language": "zh-TW"}
    async with httpx.AsyncClient(timeout=15, headers=HEADERS) as c:
        r = await c.get(NOMINATIM, params=params)
        r.raise_for_status()
        rows = r.json()
        if not rows and q != place:   # 加上縣市找不到，就不加再試一次
            params["q"] = place
            r = await c.get(NOMINATIM, params=params)
            r.raise_for_status()
            rows = r.json()
    if not rows:
        return None
    a = rows[0].get("address", {})
    return {
        "lat": float(rows[0]["lat"]), "lon": float(rows[0]["lon"]),
        "name": rows[0].get("name") or place,
        "city": _norm_city(a.get("city") or a.get("county") or a.get("state") or ""),
        "district": a.get("city_district") or a.get("suburb") or a.get("town") or a.get("district") or "",
        "own_road": _base_road(a.get("road", "")),   # 地標本身地址上的路（例如北科大→忠孝東路三段）
    }


async def _roads_near(lat: float, lon: float, radius: int = RADIUS_M) -> List[str]:
    query = f'[out:json][timeout:7];way(around:{radius},{lat},{lon})["highway"]["name"];out tags;'
    last: Optional[Exception] = None
    # 公開的 Overpass 伺服器常常很忙，每台最多等 8 秒，不行就換下一台或改用備案，免得使用者等太久
    async with httpx.AsyncClient(timeout=8, headers=HEADERS) as c:
        for url in OVERPASS:
            try:
                r = await c.post(url, data={"data": query})
                r.raise_for_status()
                names = {_base_road(e.get("tags", {}).get("name", "")) for e in r.json().get("elements", [])}
                return sorted(n for n in names if n)
            except (httpx.HTTPError, ValueError) as e:
                print(f"[競爭雷達] Overpass {url} 失敗：{type(e).__name__} {e}", flush=True)
                last = e
    raise httpx.HTTPError(f"所有 Overpass 伺服器都失敗：{last}")


async def _roads_by_reverse(lat: float, lon: float, radius: int = RADIUS_M) -> Tuple[List[str], List[str]]:
    """在中心點和八個方向各一點，問 Nominatim「最近的路是哪條」。
    比較粗略，可能漏掉幾條路。Nominatim 規定每秒最多一次，所以每次之間休息 1 秒。"""
    d = radius * 0.6
    dlat = d / 111_000
    dlon = d / (111_000 * max(math.cos(math.radians(lat)), 0.1))
    # 中心＋八個方向（東西南北和四個斜角），比只問四個方向不容易漏掉大馬路
    points = [(lat, lon)] + [(lat + dlat * math.cos(math.radians(a)), lon + dlon * math.sin(math.radians(a)))
                             for a in range(0, 360, 45)]
    names = set()
    districts = set()
    async with httpx.AsyncClient(timeout=15, headers=HEADERS) as c:
        for i, (la, lo) in enumerate(points):
            if i:
                await asyncio.sleep(1.1)
            try:
                r = await c.get(NOMINATIM_REVERSE, params={"lat": la, "lon": lo, "format": "json", "zoom": 17,
                                                          "addressdetails": 1, "accept-language": "zh-TW"})
                r.raise_for_status()
                addr = r.json().get("address") or {}
                dist = addr.get("city_district") or addr.get("suburb") or addr.get("town") or addr.get("district") or ""
                if dist:
                    districts.add(dist)
                road = _base_road(addr.get("road", ""))
                if road:
                    names.add(road)
                    print(f"[競爭雷達] 備案找到附近道路：{road}", flush=True)
            except (httpx.HTTPError, ValueError) as e:
                print(f"[競爭雷達] 反查道路失敗：{type(e).__name__} {e}", flush=True)
    if not names:
        raise httpx.HTTPError("反查道路也失敗")
    # 地圖有時只回「羅斯福路」沒寫段，照字面會把一～四段全算進去；已經找到某一段時就不要它
    names = {n for n in names if re.search(r"段$", n) or not any(m != n and m.startswith(n) for m in names)}
    return sorted(names), sorted(districts)


def _match_road(city: str, district, road: str, width: int) -> List[Tuple[str, str, List[int]]]:
    """在這個縣市找這條路；同名的路在好幾區都有時，只取地標附近碰得到的那幾區
    （例如師大路跨中正、大安兩區，台電大樓附近兩邊都算；新北好幾區都有的中山路，則只算附近那區）"""
    allowed = None if district is None else ({district} if isinstance(district, str) else set(district))
    data = market_answer._streets()["streets"].get(city, {})
    hits = []
    for d, rs in data.items():
        for name, v in rs.items():
            if name == road or (not re.search(r"段$", road) and name.startswith(road)
                                and re.fullmatch(r"[一二三四五六七八九十]段", name[len(road):])):
                hits.append((d, name, v))
    ds = {h[0] for h in hits}
    if len(ds) > 1 and allowed is not None:
        hits = [h for h in hits if h[0] in allowed] if ds & allowed else []
    # 沒寫段、卻對到好幾段：路太長，整條算進去會嚴重偏多，所以先不算（使用者可以點路名或自己輸入某一段來查）
    if not re.search(r"段$", road) and len({h[1] for h in hits}) > 1:
        hits = []
    return hits


def _km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


_seg_cache: Dict[str, Optional[Tuple[float, float]]] = {}


async def _segment_point(city: str, district: str, road: str) -> Optional[Tuple[float, float]]:
    """查某區那一段路在地圖上的位置（Nominatim 每秒最多一次，所以先休息 1 秒）"""
    key = f"{city}{district}{road}"
    if key in _seg_cache:
        return _seg_cache[key]
    await asyncio.sleep(1.1)
    pt = None
    try:
        async with httpx.AsyncClient(timeout=15, headers=HEADERS) as c:
            r = await c.get(NOMINATIM, params={"q": f"{road}, {district}, {city}", "format": "json",
                                               "countrycodes": "tw", "limit": 1, "accept-language": "zh-TW"})
            r.raise_for_status()
            rows = r.json()
            if rows:
                pt = (float(rows[0]["lat"]), float(rows[0]["lon"]))
    except (httpx.HTTPError, ValueError, KeyError) as e:
        print(f"[競爭雷達] 查路段位置失敗：{key} {type(e).__name__} {e}", flush=True)
    _seg_cache[key] = pt
    return pt


async def analyze_place(place: str, profile: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    profile = profile or {}
    place = (place or "").strip()
    city_hint = _norm_city(str(profile.get("city") or ""))
    key = f"{city_hint}|{place}"
    try:
        geo = _place_cache.get(key) or await _geocode(place, city_hint)
        if not geo:
            return {"ok": False, "reason": "not_found",
                    "message": f"在地圖上找不到「{place}」。可以換個寫法（例如加上縣市），或直接輸入附近的路名。"}
        approx = geo.get("approx", False)
        roads = geo.get("roads")
        if not roads:
            # 公開的 Overpass 伺服器實測幾乎都忙到回不了，改成直接用 Nominatim 反查（約 5 秒）。
            # 之後如果有穩定的 Overpass 可用，再把 _roads_near 接回來。
            (roads, near_ds), approx = await _roads_by_reverse(geo["lat"], geo["lon"]), True
            if geo.get("own_road") and geo["own_road"] not in roads:
                roads = sorted(set(roads) | {geo["own_road"]})
                roads = [n for n in roads if re.search(r"段$", n) or not any(m != n and m.startswith(n) for m in roads)]
            geo["near_districts"] = near_ds
        geo["roads"], geo["approx"] = roads, approx
        _place_cache[key] = geo
    except (httpx.HTTPError, ValueError, KeyError) as e:
        # 把真正的原因印在跑網站的視窗裡，方便除錯
        try:
            where = str(e.request.url)
        except Exception:
            where = ""
        try:
            code = e.response.status_code
        except Exception:
            code = ""
        print(f"[競爭雷達] 地圖服務連線失敗：{type(e).__name__} {code} {where} {e}", flush=True)
        return {"ok": False, "reason": "offline",
                "message": "查地標附近需要連上網路地圖，現在連不到。可以稍後再試，或直接輸入附近的路名，例如「指南路二段」。"}

    city = geo["city"] if geo["city"] in market_answer._streets()["streets"] else city_hint
    kinds: List[str] = market_answer._streets()["kinds"]
    width = len(kinds) + 1
    matched: List[Tuple[str, str, List[int]]] = []
    seen = set()
    near = {geo["district"], *geo.get("near_districts", [])} - {""}
    for road in roads:
        hits = _match_road(city, None, road, width)
        ds = {d for d, _, _ in hits}
        if len(ds) > 1:
            # 同名的路在好幾區都有：附近碰得到的區直接算；其他區要查那一段在哪裡，1.5 公里內才算
            # （例如羅斯福路四段跨大安、中正兩區要兩邊都算；新北好幾區都有的中山路一段則只算附近那條）
            keep = ds & near
            for d in sorted(ds - near):
                pt = await _segment_point(city, d, road)
                if pt and _km(geo["lat"], geo["lon"], pt[0], pt[1]) <= 1.5:
                    keep.add(d)
            hits = [h for h in hits if h[0] in keep]
        for d, name, v in hits:
            if (d, name) not in seen:
                seen.add((d, name))
                matched.append((d, name, v))
    if not matched:
        return {"ok": False, "reason": "no_roads",
                "message": f"找到「{geo['name']}」了，但附近 {RADIUS_M} 公尺內的路，在營業登記資料裡都沒有餐飲店。可以換一個地標或路名試試。"}

    types = type_answer.types_of("", profile)
    t = types[0] if types else None
    street_kinds: List[str] = list(t["street"]) if t else []
    total = [sum(v[i] for _, _, v in matched) for i in range(width)]
    all_food = total[-1]
    same = _same_count(total, kinds, street_kinds) if t else None

    districts = sorted({d for d, _, _ in matched})
    data = market_answer._streets()["streets"][city]
    peers = [{"district": d, "road": n, "all": v[-1], "same": _same_count(v, kinds, street_kinds) if t else 0}
             for d in districts for n, v in data[d].items() if v[-1] > 0]
    peer_same = [p["same"] for p in peers]
    avg_same = round(sum(peer_same) / len(peer_same), 1) if peers else 0
    per_road = round((same or 0) / len({n for _, n, _ in matched}), 1) if t else None  # 同一條路跨區只算一條
    share = round(100 * same / all_food, 1) if t and all_food else None
    peer_all = sum(p["all"] for p in peers)
    district_share = round(100 * sum(peer_same) / peer_all, 1) if t and peer_all else None

    level = "unknown"
    if t is not None:
        ratio = (per_road or 0) / max(avg_same, 0.5)
        if same == 0:
            level = "none"
        elif ratio >= 2:
            level = "high"
        elif ratio >= 1:
            level = "mid"
        else:
            level = "low"
        if level == "high" and share is not None and district_share and share < district_share:
            level = "busy"

    # 同一條路跨兩區（例如路的兩側分屬不同區）時，合併成一列顯示
    merged: Dict[str, Dict[str, Any]] = {}
    for d, n, v in matched:
        row = merged.setdefault(n, {"road": n, "districts": [], "all": 0, "same": 0})
        row["districts"].append(d)
        row["all"] += v[-1]
        row["same"] += _same_count(v, kinds, street_kinds) if t else 0
    road_rows = sorted(merged.values(), key=lambda r: (-r["same"], -r["all"]))
    label = market_answer._LABEL
    src = market_answer.DOCS.get("street-shops", {})
    top = sorted(((n, k) for n, k in zip(total, kinds) if n), reverse=True)[:4]
    return {
        "ok": True,
        "mode": "place",
        "place": geo["name"],
        "radius": RADIUS_M,
        "as_of": market_answer._streets().get("as_of", ""),
        "source": {"agency": src.get("agency", ""), "title": src.get("law_article", "").split("，")[0],
                   "url": src.get("official_url", ""), "checked": src.get("verified_at", "")},
        "map_source": "OpenStreetMap",
        "approx": bool(geo.get("approx")),
        "city": city,
        "districts": districts,
        "road": geo["name"],
        "roads": road_rows,
        "type": {"id": t["id"], "name": t["name"], "registered_as": [label.get(k, k) for k in street_kinds]} if t else None,
        "all_food": all_food,
        "same": same,
        "per_road": per_road,
        "district_avg_same": avg_same,
        "peer_roads": len(peers),
        "rank_pct": None,
        "share": share,
        "district_share": district_share,
        "level": level,
        "risk": t.get("risk", "") if t else "",
        "brand_tips": list(t.get("brand", []))[:3] if t else [],
        "top_kinds": [{"kind": label.get(k, k), "count": n} for n, k in top],
        "alternatives": [],
    }
