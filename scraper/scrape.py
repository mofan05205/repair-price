#!/usr/bin/env python3
"""抓取各家維修報價 -> docs/data.json。單一來源失敗時保留舊資料並標記 stale。"""
import csv, io, json, re, sys, datetime, pathlib
import requests
from bs4 import BeautifulSoup

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs" / "data.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; price-compare-bot)"}
SHEET = "https://docs.google.com/spreadsheets/d/1-7xeM1y80unFb8XBMJRci1K22XyK-sXYgPYT5H3DX9Q"

SOURCES = [
    dict(key="bwz_fake", name="保衛站", quality="副廠", brand="apple", kind="html",
         url="https://www.guardstation.com.tw/pages/iphone-repair-price"),
    dict(key="bwz_oem", name="保衛站", quality="原廠", brand="apple", kind="html",
         url="https://www.guardstation.com.tw/pages/irp-repair-price"),
    dict(key="qg", name="Q哥", quality="副廠", brand="apple", kind="csv",
         url=SHEET + "/export?format=csv&gid=0", page=SHEET + "/edit?gid=0"),
    dict(key="gphone", name="機刻救援", quality="副廠", brand="apple", kind="html",
         url="https://g-phone.com.tw/price/fix-iprice/"),
    dict(key="samsung", name="三星", quality="原廠", brand="samsung", kind="html",
         url="https://www.samsung.com/tw/support/repair-cost/"),
]

# 各家零件名稱不同，統一成同一個「標準項目」（由上而下，先中先用）
RULES = [
    (r"後鏡頭玻璃|鏡頭外蓋玻璃", "後鏡頭玻璃"),
    (r"(背板|背蓋|被蓋).*中框|中框.*(背板|背蓋)", "背板+中框"),
    (r"^中框$", "中框"),
    (r"黏合", "背板黏合"),
    (r"背板", "背板"),
    (r"螢幕|液晶", "螢幕"),
    (r"電池", "電池"),
    (r"前鏡頭", "前鏡頭"),
    (r"後鏡頭", "後鏡頭"),
    (r"尾插|尾部充電|充電孔", "充電孔(尾插)"),
    (r"聽筒", "聽筒"),
    (r"臉部|Face ?ID", "臉部辨識"),
    (r"(?i)wifi", "WiFi模組"),
    (r"藍芽|藍牙", "藍芽模組"),
    (r"揚聲器|喇叭", "揚聲器"),
    (r"震動器|振動器", "震動器"),
    (r"主機板搬板", "主機板搬板"),
    (r"主機板維修", "主機板維修"),
    (r"泡水", "泡水清潔"),
]

def clean(t):
    return re.sub(r"\s+", " ", t or "").strip()

def canon(raw):
    for pat, name in RULES:
        if re.search(pat, raw):
            return name
    return clean(re.sub(r"[\(（].*?[\)）]", "", raw)) or raw

def norm_model(s, brand):
    s = clean(s)
    if brand != "apple":
        return s
    s = re.sub(r"(?i)^iphone\s*", "", s)
    s = re.sub(r"(?i)(SE\d)(?:st|nd|rd|th)\b", r"\1", s)
    if not re.match(r"(?i)^(\d|SE|X|Air)", s):
        return None
    s = re.sub(r"(?i)^(\d+)\s*e$", r"\1e", s)
    s = re.sub(r"(?i)^17\s*air$", "Air", s)
    s = re.sub(r"(?i)pro\s*max", "Pro Max", s)
    s = re.sub(r"(?i)\bpro\b", "Pro", s)
    s = re.sub(r"(?i)\bplus\b", "Plus", s)
    s = re.sub(r"(?i)\bmini\b", "mini", s)
    return "iPhone " + s

def parse_price(t):
    t = clean(t)
    m = re.match(r"\d[\d,，.\s]*", t)
    if not m:
        return None
    v = int(re.sub(r"\D", "", m.group()))
    return v if 100 <= v <= 100000 else None

def quality_of(raw, default):
    if "副廠" in raw:
        return "副廠"
    if "原廠" in raw:
        return "原廠"
    return default

def block_to_records(src, models, rows):
    recs = []
    models = [norm_model(m, src["brand"]) if m else None for m in models]
    for cells in rows:
        raw = clean(cells[0])
        if not raw:
            continue
        for model, cell in zip(models, cells[1:]):
            price = parse_price(cell)
            if model and price:
                recs.append(dict(source=src["key"], quality=quality_of(raw, src["quality"]),
                                 model=model, item=canon(raw), raw=raw, price=price))
    return recs

def block_transposed(src, items, rows):
    recs = []
    for cells in rows:
        model = norm_model(cells[0], src["brand"])
        if not model:
            continue
        for raw, cell in zip(items, cells[1:]):
            raw = clean(raw)
            price = parse_price(cell)
            if raw and price:
                recs.append(dict(source=src["key"], quality=quality_of(raw, src["quality"]),
                                 model=model, item=canon(raw), raw=raw, price=price))
    return recs

def parse_html(src, html):
    soup = BeautifulSoup(html, "html.parser")
    recs = []
    for table in soup.find_all("table"):
        rows = [[c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                for tr in table.find_all("tr")]
        rows = [r for r in rows if r]
        if len(rows) < 2 or not re.search(r"機型|型號|項目", rows[0][0]):
            continue
        first = [r[0] for r in rows[1:] if r]
        if first and sum(bool(re.match(r"(?i)iphone", c)) for c in first) >= len(first) / 2:
            recs += block_transposed(src, rows[0][1:], rows[1:])   # 機型在左欄
        else:
            recs += block_to_records(src, rows[0][1:], rows[1:])   # 機型在上列
    return recs

def parse_csv(src, text):
    recs, models, body = [], None, []
    def flush():
        if models and body:
            recs.extend(block_to_records(src, models, body))
    for r in csv.reader(io.StringIO(text)):
        a = clean(r[0]) if r else ""
        if a == "維修項目":
            flush(); models, body = r[1:], []
        elif models is not None:
            if a: body.append(r)
            else: flush(); models, body = None, []
    flush()
    return recs

def fetch(src):
    r = requests.get(src["url"], headers=UA, timeout=40)
    r.raise_for_status()
    return parse_csv(src, r.content.decode("utf-8-sig")) if src["kind"] == "csv" \
        else parse_html(src, r.content)

def main():
    old = {}
    if OUT.exists():
        try: old = json.loads(OUT.read_text("utf-8"))
        except Exception: pass
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec="minutes")
    records, status = [], {}
    for src in SOURCES:
        info = dict(name=src["name"], quality=src["quality"], url=src.get("page", src["url"]))
        try:
            recs = fetch(src)
            if not recs:
                raise ValueError("找不到價格表（網站改版或需要 JS 渲染）")
            info.update(status="ok", count=len(recs), fetched=now)
        except Exception as e:
            recs = [r for r in old.get("records", []) if r["source"] == src["key"]]
            prev = old.get("sources", {}).get(src["key"], {})
            info.update(status="stale" if recs else "failed", error=str(e)[:200],
                        count=len(recs), fetched=prev.get("fetched"))
            print(f"[WARN] {src['key']}: {e}", file=sys.stderr)
        records += recs
        status[src["key"]] = info
        print(f"{src['key']}: {info['status']} ({info['count']})")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(dict(generated=now, sources=status, records=records),
                              ensure_ascii=False, separators=(",", ":")), "utf-8")

if __name__ == "__main__":
    main()
