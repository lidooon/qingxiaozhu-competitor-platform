# -*- coding: utf-8 -*-
"""自动采集竞品信息：抓取指定来源页面，提取参数与照片，合并进 data/models.json。

设计原则：
- 只补充/更新“未公开/需核实”字段，不覆盖已有可靠数据；
- 人工添加（human-submission）优先级最高，采集脚本不覆盖；
- 每次运行写入 data/update_log.json 记录来源、时间、变更字段，便于追溯；
- 网络失败不抛异常中断，记录到日志后跳过该来源。

依赖：requests, beautifulsoup4（脚本会尝试自动安装）。
用法：python3 scripts/collect.py
"""
import json
import os
import re
import sys
import subprocess
from datetime import datetime, timezone, timedelta

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "requests", "beautifulsoup4"])
    import requests
    from bs4 import BeautifulSoup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "models.json")
LOG = os.path.join(ROOT, "data", "update_log.json")
SOURCES_FILE = os.path.join(ROOT, "data", "sources.json")
MISSING = "未公开/需核实"

CST = timezone(timedelta(hours=8))

FIELD_PATTERNS = {
    "整机质量(kg)": [r"(?:整机质量|结构质量)[^0-9]{0,12}(\d{3,6})\s*kg"],
    "功率(kW)": [r"(\d{2,4}(?:\.\d+)?)\s*kW"],
    "功率(Ps)": [r"(\d{2,4}(?:\.\d+)?)\s*(?:Ps|马力)"],
    "割幅(mm)": [r"(?:割幅|工作幅宽|幅宽)[^0-9]{0,12}(\d{3,5})\s*mm"],
    "作业速度(km/h)": [r"(?:作业速度|行驶速度)[^0-9]{0,12}(\d{1,3}(?:\.\d+)?)\s*(?:km/h|公里/小时)"],
    "设计切断长度(mm)": [r"(?:切断长度|切段长度)[^0-9]{0,12}(\d{1,4}(?:\.\d+)?)\s*mm"],
}


def load_sources():
    default = {
        "pages": [
            {"url": "https://www.nongjitong.com/product/ydqgjx_9qzs-2900_silage_harvester.html", "brand": "豫东", "model": "9QZS-2900(G4)"},
            {"url": "https://www.nongjitong.com/product/xjjxy_4qz_2600_corn_harvester.html", "brand": "牧神", "model": "4QZ-2600A(G4)"},
            {"url": "https://www.nongjitong.com/product/jotec_2400_corn_harvester.html", "brand": "九方泰禾（迪马牧王）", "model": "4QZ-2600"},
            {"url": "https://www.senruinz.com/products_details/82.html", "brand": "森睿", "model": "4QZ-2600"},
            {"url": "https://www.senruinz.com/product-details/63.html", "brand": "森睿", "model": "4QZ-2800A(G4)"},
            {"url": "http://www.xjjxy.com.cn/p2/1769921.html", "brand": "牧神", "model": "4QZ-2600A(G4)"},
            {"url": "https://item.nongji360.com/47226", "brand": "顶呱呱", "model": "9QZ-2600A(G4)"},
        ]
    }
    if os.path.exists(SOURCES_FILE):
        try:
            with open(SOURCES_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return default


def fetch(url, timeout=15):
    headers = {"User-Agent": "Mozilla/5.0 (compatible; CompetitorMonitor/1.0)"}
    r = requests.get(url, headers=headers, timeout=timeout)
    r.raise_for_status()
    r.encoding = r.apparent_encoding or r.encoding
    return r.text


def extract_fields(text):
    found = {}
    for field, pats in FIELD_PATTERNS.items():
        for p in pats:
            m = re.search(p, text, re.I)
            if m:
                found[field] = m.group(1)
                break
    return found


def extract_photos(soup, base_url):
    out = []
    from urllib.parse import urljoin
    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src") or ""
        if not src:
            continue
        u = urljoin(base_url, src)
        if re.search(r"\.(jpg|jpeg|png|webp)(\?|$)", u, re.I) and u not in out:
            out.append(u)
    return out[:5]


def main():
    with open(DATA, encoding="utf-8") as f:
        payload = json.load(f)
    models = payload["models"]
    index = {(m["brand"], m["model"]): m for m in models}

    log = {
        "runAt": datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S"),
        "sourcesChecked": 0,
        "changes": [],
        "errors": [],
    }

    for page in load_sources().get("pages", []):
        url = page.get("url")
        brand, model = page.get("brand"), page.get("model")
        target = index.get((brand, model))
        log["sourcesChecked"] += 1
        if not target:
            log["errors"].append(f"未匹配到型号：{brand} {model}（来源 {url}）")
            continue
        try:
            html = fetch(url)
        except Exception as e:
            log["errors"].append(f"抓取失败 {url}：{type(e).__name__}")
            continue

        soup = BeautifulSoup(html, "html.parser")
        text = soup.get_text(" ", strip=True)
        found = extract_fields(text)

        colmap = {
            "整机质量(kg)": "mass",
            "功率(kW)": "powerKw",
            "功率(Ps)": "powerPs",
            "割幅(mm)": "cutWidthText",
            "作业速度(km/h)": "speed",
            "设计切断长度(mm)": "chopLength",
        }
        for field, value in found.items():
            key = colmap[field]
            old = target.get(key, "")
            # 只补充缺失字段；不覆盖已有值，尤其不覆盖人工添加
            if not old or MISSING in str(old) or str(old).startswith("human:"):
                target[key] = value
                fs = target.setdefault("fieldSources", {}).setdefault(field, {})
                fs["content"] = value
                fs["category"] = "自动采集"
                fs["source"] = url
                log["changes"].append(f"{brand} {model} · {field}: {value} ← {url}")

        photos = extract_photos(soup, url)
        if photos and not target.get("photos"):
            target["photos"] = photos
            log["changes"].append(f"{brand} {model} · 新增照片 {len(photos)} 张 ← {url}")

    payload["meta"]["updatedAt"] = datetime.now(CST).strftime("%Y-%m-%d %H:%M")
    payload["meta"]["lastAutoCollect"] = log["runAt"]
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

    print(f"runAt={log['runAt']} checked={log['sourcesChecked']} changes={len(log['changes'])} errors={len(log['errors'])}")
    for c in log["changes"][:20]:
        print("  +", c)
    for e in log["errors"][:10]:
        print("  !", e)


if __name__ == "__main__":
    main()
