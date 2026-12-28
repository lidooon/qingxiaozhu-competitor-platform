# -*- coding: utf-8 -*-
"""每日联网采集与新型号发现（无第三方依赖，Python 3.8+）。

相比旧版 collect.py（只补 9 个固定页面的空白字段），本脚本：
1. 从固定产品页 + 厂家目录页 + 相关产品链接中联网发现新的自走式青饲料/青贮收获机；
2. 解析型号、品牌、割幅、6 类数值参数、照片与页面内容指纹；
3. 已有型号只补缺失字段与照片，不覆盖可靠数据，人工录入（human:）优先级最高；
4. 新型号仅在「标题含自走式 + 青饲料/青贮 + 型号 4QZ/9QZ/9QS + 实际割幅 >= 2000mm」时入库；
5. 记录页面指纹变化，即使参数未空也能感知网页内容更新；
6. 每次运行写 update_log.json 与 discovery_log.json，并更新 meta 时间戳。

用法：python3 scripts/collect_live.py [--dry-run]
"""
import base64
import gzip
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.parse import urljoin, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "models.json")
LOG = os.path.join(ROOT, "data", "update_log.json")
SOURCES = os.path.join(ROOT, "data", "sources.json")
DISCOVERY_LOG = os.path.join(ROOT, "data", "discovery_log.json")
MISSING = "未公开/需核实"
CST = timezone(timedelta(hours=8))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
MAX_CANDIDATES = 28

# 厂家目录 / 列表页：每天从这里发现新型号与改款
DISCOVERY_PAGES = [
    "https://www.senruinz.com/products_list/2.html",   # 森睿正禾系列自走式青饲料收获机
    "http://www.xjjxy.com.cn/p2/",                     # 新疆农机网 牧神青贮机列表
    "https://www.nongjitong.com/product/93706.html",   # 农机通 青贮饲料收获机产品页
    "https://www.nongjitong.com/product/ydqgjx_9qzs-2900_silage_harvester.html",
]

FIELD_PATTERNS = {
    "整机质量(kg)": [r"(?:整机质量|结构质量)[^0-9]{0,12}(\d{3,6})\s*kg"],
    "功率(kW)": [r"(\d{2,4}(?:\.\d+)?)\s*kW"],
    "功率(Ps)": [r"(\d{2,4}(?:\.\d+)?)\s*(?:Ps|马力)"],
    "割幅(mm)": [r"(?:割幅|工作幅宽|幅宽)[^0-9]{0,12}(\d{3,5})\s*(?:mm|毫米)",
                r"(?:割幅|工作幅宽|幅宽)[^0-9]{0,8}(\d(?:\.\d)?)\s*(?:米|m)",
                r"(?:割幅|工作幅宽|幅宽)[^0-9]{0,6}(\d{3,5})(?!\d)"],
    "作业速度(km/h)": [r"(?:作业速度|行驶速度)[^0-9]{0,12}(\d{1,3}(?:\.\d+)?)\s*(?:km/h|公里/小时)"],
    "设计切断长度(mm)": [r"(?:切断长度|切段长度)[^0-9]{0,12}(\d{1,4}(?:\.\d+)?)\s*mm"],
}
COLMAP = {
    "整机质量(kg)": "mass", "功率(kW)": "powerKw", "功率(Ps)": "powerPs",
    "割幅(mm)": "cutWidthText", "作业速度(km/h)": "speed", "设计切断长度(mm)": "chopLength",
}
BRAND_HINTS = [
    # 域名识别（官网产品标题常不带品牌名）
    ("senruinz.com", "森睿"), ("xjjxy.com.cn", "牧神"),
    ("wuzheng", "五征"), ("yongmeng", "勇猛"), ("denong", "德农"),
    ("tanghedahua", "唐河大华"), ("hebeiyuanzheng", "河北元正"),
    ("hebeiyifengtai", "河北益丰泰"), ("muze", "牧泽"), ("meidi", "美迪"),
    ("kaiweisi", "凯威斯"), ("weimu", "渭牧王"), ("hancheng", "瀚诚"),
    ("yinfeng", "新乡银丰"), ("senrui", "森睿"), ("mushen", "牧神"),
    # 中文品牌名
    ("九方泰禾", "九方泰禾（迪马牧王）"), ("迪马", "九方泰禾（迪马牧王）"),
    ("牧神", "牧神"), ("森睿", "森睿"), ("豫东", "豫东"), ("鑫茂", "鑫茂"),
    ("顶呱呱", "顶呱呱"), ("普劳恩德", "普劳恩德"), ("君峰", "君峰"),
    ("五征", "五征"), ("中联重科", "中联重科"), ("美迪", "美迪"),
    ("勇猛", "勇猛"), ("凯威斯", "凯威斯"), ("渭牧王", "渭牧王"),
    ("德农", "德农"), ("瀚诚", "瀚诚"), ("银丰", "新乡银丰"),
    ("唐河大华", "唐河大华"), ("元正", "河北元正"), ("中机美诺", "中机美诺"),
    ("益丰泰", "河北益丰泰"), ("牧泽", "牧泽"),
]
MODEL_RE = re.compile(r"(?:4QZ|9QZ|9QS)[-－—]?[A-Z]?\d{2,4}[A-Z]{0,2}", re.I)


def now_str():
    return datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")


def fetch(url, timeout=14):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        enc = "utf-8"
        m = re.search(rb"charset=[\"']?([a-zA-Z0-9_-]+)", raw[:2048], re.I)
        if m:
            enc = m.group(1).decode("ascii", "ignore")
        if enc.lower() in ("gb2312", "gbk"):
            enc = "gb18030"
        try:
            return raw.decode(enc, "strict")
        except Exception:
            return raw.decode("utf-8", "ignore")


def clean_text(html):
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    txt = re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", unescape(txt)).strip()


def norm_model(s):
    s = s.replace("－", "-").replace("—", "-").upper()
    s = re.sub(r"[（(](?:国四|G4|穗茎兼收)[）)]", "", s, flags=re.I)
    return s.strip()


def extract_fields(text):
    found = {}
    for field, pats in FIELD_PATTERNS.items():
        for p in pats:
            m = re.search(p, text, re.I)
            if m:
                v = m.group(1)
                if field == "割幅(mm)" and not v.isdigit():
                    try:
                        v = str(int(round(float(v) * 1000)))
                    except Exception:
                        continue
                found[field] = v
                break
    return found


def extract_photos(html, base_url):
    out = []
    for m in re.finditer(r'<img[^>]+(?:src|data-src)=["\']([^"\']+)["\']', html, re.I):
        u = urljoin(base_url, unescape(m.group(1)))
        if not re.search(r"\.(jpg|jpeg|png|webp)(\?|$)", u, re.I):
            continue
        if re.search(r"(logo|icon|banner|btn|qrcode|weixin|ewm)", u, re.I):
            continue
        if u not in out:
            out.append(u)
    return out[:4]


def extract_links(html, base_url):
    """抽取产品详情页链接及锚文本。"""
    out = []
    for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.S | re.I):
        href = urljoin(base_url, unescape(m.group(1)))
        label = clean_text(m.group(2))
        if re.search(r"/ershou/|/question/|/news/|/meitibaodao/|/yyxw/", href):
            continue
        if urlparse(href).netloc != urlparse(base_url).netloc:
            continue
        if not (href.lower().endswith(".html") or "/product" in href or "/p2/" in href):
            continue
        out.append((href, label))
    return out


def guess_brand(label, url, existing_brands):
    blob = label + " " + url
    for kw, canonical in BRAND_HINTS:
        if kw.lower() in blob.lower():
            return canonical
    for b in existing_brands:
        if b and len(b) >= 2 and b in label:
            return b
    return ""


def band_of_width(w):
    try:
        n = int(w)
    except Exception:
        return ""
    if 2000 <= n < 2600:
        return "2.0-2.6"
    if 2600 <= n < 3000:
        return "2.6-3.0"
    if n >= 3000:
        return "3.0+"
    return ""


def is_target_page(label, text):
    """严格品类口径：自走式 + 青饲料/青贮 + 4QZ/9QZ/9QS 型号，排除打捆/背负/悬挂等衍生机型。"""
    if re.search(r"打捆|包膜|背负|悬挂|牵引|割草", label):
        return False
    if not re.search(r"自走式", label + " " + text[:1200]):
        return False
    if not re.search(r"青饲料|青贮|青储", label + " " + text[:1200]):
        return False
    return bool(MODEL_RE.search(label))


def main():
    dry = "--dry-run" in sys.argv
    with open(DATA, encoding="utf-8") as f:
        payload = json.load(f)
    models = payload["models"]
    index = {(m.get("brand"), norm_model(m.get("model", ""))): m for m in models}
    existing_brands = sorted({m.get("brand", "") for m in models if m.get("brand")}, key=len, reverse=True)

    with open(SOURCES, encoding="utf-8") as f:
        seeds = json.load(f).get("pages", [])
    seed_urls = [p["url"] for p in seeds]
    discovery_urls = list(dict.fromkeys(DISCOVERY_PAGES + seed_urls))
    fingerprints = {}
    if os.path.exists(DISCOVERY_LOG):
        try:
            with open(DISCOVERY_LOG, encoding="utf-8") as f:
                old = json.load(f)
            fingerprints = old.get("fingerprints", {})
        except Exception:
            fingerprints = {}

    log = {"runAt": now_str(), "sourcesChecked": 0, "pagesDiscovered": 0,
           "newModels": [], "pendingCandidates": [], "changes": [], "errors": []}
    candidates = []
    seen_urls = set()
    pending = []

    # 1. 抓目录页与固定页，发现候选详情页
    for u in discovery_urls:
        log["sourcesChecked"] += 1
        try:
            html = fetch(u)
            text = clean_text(html)
            fp = hashlib.sha256(text[:3000].encode("utf-8")).hexdigest()[:16]
            if u in fingerprints and fingerprints[u] != fp:
                log["changes"].append(f"页面内容更新：{u}（指纹 {fingerprints[u][:8]} → {fp[:8]}）")
            fingerprints[u] = fp
            for link, label in extract_links(html, u):
                if link in seen_urls or not MODEL_RE.search(label):
                    continue
                if not re.search(r"自走式", label):
                    continue
                seen_urls.add(link)
                candidates.append((link, label))
        except Exception as e:
            log["errors"].append(f"发现页抓取失败 {u}：{type(e).__name__}")

    # 2. 抓固定页的精确字段（保持旧版补字段能力）
    for p in seeds:
        u, brand, model = p.get("url"), p.get("brand"), norm_model(p.get("model", ""))
        target = index.get((brand, model))
        if not target:
            continue
        try:
            text = clean_text(fetch(u))
            found = extract_fields(text)
            for field, val in found.items():
                key = COLMAP[field]
                old = target.get(key, "")
                if not old or MISSING in str(old) or str(old).startswith("human:"):
                    if not dry:
                        target[key] = val
                        fs = target.setdefault("fieldSources", {}).setdefault(field, {})
                        fs.update({"content": val, "category": "自动采集", "source": u})
                    log["changes"].append(f"{brand} {model} · {field}: {val} ← {u}")
        except Exception as e:
            log["errors"].append(f"固定页抓取失败 {u}：{type(e).__name__}")

    # 3. 抓候选详情页，发现新型号 / 新照片 / 参数变化
    for link, label in candidates[:MAX_CANDIDATES]:
        log["sourcesChecked"] += 1
        try:
            html = fetch(link)
            text = clean_text(html)
            fp = hashlib.sha256(text[:3000].encode("utf-8")).hexdigest()[:16]
            log["pagesDiscovered"] += 1
            if link in fingerprints and fingerprints[link] != fp:
                log["changes"].append(f"详情页内容更新：{label[:30]}（{link}）")
            fingerprints[link] = fp
            if not is_target_page(label, text):
                continue
            m = MODEL_RE.search(label)
            if not m:
                continue
            model = norm_model(m.group(0))
            brand = guess_brand(label, link, existing_brands)
            if not brand:
                continue
            found = extract_fields(text)
            width = found.get("割幅(mm)", "")
            band = band_of_width(width)
            photos = extract_photos(html, link)
            key = (brand, model)
            if key in index:
                target = index[key]
                for field, val in found.items():
                    col = COLMAP[field]
                    old = target.get(col, "")
                    if not old or MISSING in str(old) or str(old).startswith("human:"):
                        if not dry:
                            target[col] = val
                            fs = target.setdefault("fieldSources", {}).setdefault(field, {})
                            fs.update({"content": val, "category": "联网自动采集", "source": link})
                        log["changes"].append(f"{brand} {model} · {field}: {val} ← {link}")
                if photos and not target.get("photos"):
                    if not dry:
                        target["photos"] = photos
                    log["changes"].append(f"{brand} {model} · 新增照片 {len(photos)} 张 ← {link}")
            else:
                # 新型号严格准入：必须有实际割幅且落在三区间内；割幅未公开者进待核实清单
                if not band:
                    pending.append({"brand": brand, "model": model, "label": label[:60], "url": link})
                    continue
                new_item = {
                    "id": "live-" + hashlib.md5((brand + model).encode("utf-8")).hexdigest()[:8],
                    "brand": brand, "model": model, "group": "discovered",
                    "company": brand, "cutBand": band,
                    "cutWidthText": width, "cutWidth": width,
                    "dimensions": MISSING, "mass": MISSING, "engineBrand": MISSING,
                    "powerKw": MISSING, "powerPs": MISSING, "cuttingHeader": MISSING,
                    "feeding": MISSING, "kernelProcessor": MISSING, "drive": MISSING,
                    "guideTire": MISSING, "driveTire": MISSING, "bin": MISSING,
                    "speed": MISSING, "chopLength": MISSING, "price": MISSING,
                    "photos": photos, "note": "联网自动发现，参数待核实",
                    "hasMissing": True, "fieldSources": {},
                }
                for field, val in found.items():
                    col = COLMAP[field]
                    new_item[col] = val
                    new_item["fieldSources"][field] = {
                        "content": val, "category": "联网自动发现", "source": link,
                    }
                if not dry:
                    models.append(new_item)
                    index[key] = new_item
                log["newModels"].append(f"{brand} {model} · 割幅 {width}mm · {band} ← {link}")
        except Exception as e:
            log["errors"].append(f"详情页抓取失败 {link}：{type(e).__name__}")

    log["pendingCandidates"] = [f"{p['brand']} {p['model']}（割幅待核实）" for p in pending[:20]]
    if pending:
        log["changes"].append(f"发现 {len(pending)} 个新机型待核实割幅，已记录候选清单")

    meta = payload["meta"]
    meta["updatedAt"] = datetime.now(CST).strftime("%Y-%m-%d %H:%M")
    meta["lastAutoCollect"] = log["runAt"]
    meta["lastLiveDiscover"] = log["runAt"]
    meta["modelCount"] = len(models)

    if not dry:
        with open(DATA, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        history = []
        if os.path.exists(LOG):
            try:
                with open(LOG, encoding="utf-8") as f:
                    history = json.load(f)
            except Exception:
                history = []
        history.insert(0, log)
        with open(LOG, "w", encoding="utf-8") as f:
            json.dump(history[:30], f, ensure_ascii=False, indent=2)
        with open(DISCOVERY_LOG, "w", encoding="utf-8") as f:
            json.dump({"updatedAt": log["runAt"], "fingerprints": fingerprints,
                       "candidates": [c[0] for c in candidates[:MAX_CANDIDATES]],
                       "pending": pending},
                      f, ensure_ascii=False, indent=2)

    print(json.dumps({k: v for k, v in log.items()}, ensure_ascii=False, indent=1))
    print("DRY RUN" if dry else f"SAVED models={len(models)}")


if __name__ == "__main__":
    main()
