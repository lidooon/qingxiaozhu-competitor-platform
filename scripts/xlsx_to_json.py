# -*- coding: utf-8 -*-
"""把竞品分析 Excel 转换为网站数据源 data/models.json。
只读取本地 xlsx，不修改源文件。可重复运行。"""
import json
import os
import re
import sys
from datetime import datetime

try:
    import openpyxl
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "openpyxl>=3.1.0"])
    import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XLSX = os.path.join(os.path.dirname(ROOT), "自走式青饲料收获机竞品分析数据收集.xlsx")
OUT_DIR = os.path.join(ROOT, "data")
OUT = os.path.join(OUT_DIR, "models.json")

MISSING = "未公开/需核实"


def clean(v):
    if v is None:
        return ""
    return str(v).strip()


def split_url_note(text):
    """把照片列里的多个 URL 拆成数组，保留说明文字。"""
    urls = re.findall(r"https?://[^\s；;，,）)]+", text or "")
    return urls


def num(text):
    m = re.search(r"\d+(?:\.\d+)?", clean(text))
    return float(m.group()) if m else None


wb = openpyxl.load_workbook(XLSX, data_only=True)

# ---------- 1. 读取逐字段明细，构建 (品牌,型号) -> 字段来源 ----------
detail = {}
if "字段明细与来源" in wb.sheetnames:
    ws = wb["字段明细与来源"]
    for row in ws.iter_rows(min_row=3, values_only=True):
        brand, model, field, content, cat, src = [clean(x) for x in row[:6]]
        if not brand or not model:
            continue
        detail.setdefault((brand, model), {})[field] = {
            "content": content,
            "category": cat,
            "source": src,
        }

# ---------- 2. 读取横向对比汇总 ----------
models = []
ws = wb["横向对比汇总"]
headers = [clean(c.value) for c in ws[2]]
for row in ws.iter_rows(min_row=3, values_only=True):
    vals = [clean(x) for x in row]
    if not vals[2]:  # 型号为空跳过
        continue
    rec = dict(zip(headers, vals))
    brand, model = rec.get("品牌", ""), rec.get("型号", "")
    key = (brand, model)
    fdetail = detail.get(key, {})
    cut = num(rec.get("割幅(mm)", ""))
    photos = split_url_note(rec.get("照片链接", ""))
    is_ours = "五征" in brand
    models.append({
        "id": re.sub(r"[^A-Za-z0-9\u4e00-\u9fa5]+", "-", f"{brand}-{model}").strip("-"),
        "brand": brand,
        "model": model,
        "group": "ours" if is_ours else "competitor",
        "cutWidth": cut,
        "cutWidthText": rec.get("割幅(mm)", ""),
        "dimensions": rec.get("工作状态外形尺寸(mm)", ""),
        "mass": rec.get("整机质量(kg)", ""),
        "engineBrand": rec.get("发动机品牌", ""),
        "powerKw": rec.get("功率(kW)", ""),
        "powerPs": rec.get("功率(Ps)", ""),
        "cuttingHeader": rec.get("割台型式", ""),
        "feeding": rec.get("喂入机构型式", ""),
        "kernelProcessor": rec.get("籽粒破碎机构型式", ""),
        "drive": rec.get("驱动方式", ""),
        "guideTire": rec.get("导向轮轮胎", ""),
        "driveTire": rec.get("驱动轮轮胎", ""),
        "bin": rec.get("料仓", ""),
        "speed": rec.get("作业速度(km/h)", ""),
        "chopLength": rec.get("设计切断长度(mm)", ""),
        "price": rec.get("终端参考价格/口径", ""),
        "photos": photos,
        "note": rec.get("备注/待核实", ""),
        "hasMissing": any(MISSING in str(v) for v in vals),
        "fieldSources": fdetail,
    })

# ---------- 3. 读取其他合规厂家 ----------
others = []
if "其他合规厂家" in wb.sheetnames:
    ws2 = wb["其他合规厂家"]
    for row in ws2.iter_rows(min_row=2, values_only=True):
        vals = [clean(x) for x in row[:9]]
        if not any(vals):
            continue
        maker, brand, model, cutw, evidence, keyparams, price, source, note = vals
        urls = split_url_note(source)
        others.append({
            "id": re.sub(r"[^A-Za-z0-9\u4e00-\u9fa5]+", "-", f"other-{brand}-{model}").strip("-"),
            "maker": maker,
            "brand": brand,
            "model": model,
            "cutWidth": num(cutw),
            "cutWidthText": cutw,
            "evidence": evidence,
            "keyParams": keyparams,
            "price": price,
            "sources": urls,
            "note": note,
            "needVerify": "需核实" in evidence or "需核实" in note,
        })

payload = {
    "meta": {
        "title": "自走式青饲料收获机竞品信息平台",
        "scope": "割幅 2600 mm ≤ 割幅 < 3000 mm",
        "ourBrand": "五征",
        "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "modelCount": len(models),
        "otherCount": len(others),
        "missingMarker": MISSING,
        "disclaimer": "数据来自厂家官网、农机补贴目录/投档平台、行业媒体、经销商报价与照片链接；缺失字段标注“未公开/需核实”，不构成采购建议。",
    },
    "models": models,
    "others": others,
}

os.makedirs(OUT_DIR, exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False, indent=2)

print(f"wrote {OUT}")
print(f"models={len(models)} others={len(others)} detailKeys={len(detail)}")
