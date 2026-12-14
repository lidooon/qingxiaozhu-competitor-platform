# -*- coding: utf-8 -*-
"""把用户自收集 Excel 中 H系列（2.6-3米）的型号合并进 data/models.json。

规则：
- 只处理割幅 2600 ≤ x < 3000 的行；
- 已有(品牌,型号) -> 用用户数据校正参数，并标注来源=用户自有调研；
- 新型号 -> 新增，group 按是否五征判断；
- 用户数据优先于网络自动采集（采集脚本不会覆盖来源=用户自有调研的字段）；
- 保留原始来源链接，缺失注明。
"""
import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta

try:
    import openpyxl
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "openpyxl>=3.1.0"])
    import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XLSX = r"E:\2026文件\竞品分析\竞品分析.xlsx"
DATA = os.path.join(ROOT, "data", "models.json")
MERGE_LOG = os.path.join(ROOT, "data", "merge_log.json")
CST = timezone(timedelta(hours=8))


def clean(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def num(text):
    m = re.search(r"\d+(?:\.\d+)?", clean(text))
    return float(m.group()) if m else None


def to_kw_ps(text):
    """功率列原文可能是 320 / 320马力 / 240，统一返回 (kW, Ps)。
    用户表中该列多为马力数值，按 1马力≈0.735kW 换算，标注来源。"""
    t = clean(text)
    m = re.search(r"(\d+(?:\.\d+)?)", t)
    if not m:
        return "", ""
    v = float(m.group(1))
    if "kw" in t.lower():
        return str(int(v) if v.is_integer() else v), str(round(v * 1.36))
    # 默认是马力
    return str(round(v * 0.735, 1)), str(int(v) if v.is_integer() else v)


def parse_row(vals, inherit_brand):
    """按表头顺序解析 H系列（2.6-3米）表的一行。"""
    # 列: 0品牌 1型号 2尺寸 3质量 4发动机品牌 5功率 6割幅 7割台 8喂入 9破碎
    #      10料仓 11导向轮 12驱动轮 13速度 14四驱 15切断长度 16价格 17-19照片
    brand = clean(vals[0]) or inherit_brand
    model = clean(vals[1])
    # 处理错位行：品牌列写作“方锐9QZ-2650A”，型号列只有割幅
    if brand and not model and re.search(r"\d", brand):
        m = re.match(r"^([^\d]+?)(4QZ|9QZ|H\d|\d)", brand)
        if m:
            brand, model = m.group(1).strip(), brand[m.start(2):]
    cut = num(vals[6])
    if cut is None or not (2600 <= cut < 3000):
        return None
    # 错位修复：如果品牌列含型号且型号列是纯数字割幅
    if re.search(r"(4QZ|9QZ|H\d)", brand):
        m = re.search(r"((?:4QZ|9QZ|H\d)[^\s]*)", brand)
        if m and (not model or str(int(cut)) in model):
            model = m.group(1)
            brand = re.sub(r"(?:4QZ|9QZ|H\d)[^\s]*", "", brand).strip() or brand
    if not brand or not model:
        return None
    # 质量列误填发动机品牌时置空
    mass = clean(vals[3])
    if mass and not re.search(r"\d", mass):
        mass = ""
    kw, ps = to_kw_ps(vals[5])
    photos = [u for u in (clean(x) for x in vals[17:20]) if u.startswith("http")]
    return {
        "brand": brand,
        "model": model,
        "dimensions": clean(vals[2]).lstrip("：:"),
        "mass": mass,
        "engineBrand": clean(vals[4]),
        "powerKw": kw,
        "powerPs": ps,
        "cutWidth": cut,
        "cuttingHeader": clean(vals[7]),
        "feeding": clean(vals[8]),
        "kernelProcessor": clean(vals[9]),
        "bin": clean(vals[10]),
        "guideTire": clean(vals[11]),
        "driveTire": clean(vals[12]),
        "speed": clean(vals[13]),
        "drive4wd": clean(vals[14]),
        "chopLength": clean(vals[15]),
        "price": clean(vals[16]),
        "photos": photos,
    }


# 品牌归一：用户表中的写法 -> 平台已有品牌名
BRAND_ALIAS = {
    "五征高北": "五征",
    "豫东轻工": "豫东",
    "新疆牧神": "牧神",
    "河北顶呱呱": "顶呱呱",
    "九方泰禾": "九方泰禾（迪马）",
}

# 型号归一：去掉版本后缀后再匹配
def norm_model(s):
    s = clean(s)
    s = re.sub(r"[（(](?:国四|G4|穗茎兼收)[）)]", "", s, flags=re.I)
    return s.strip()


def main():
    wb = openpyxl.load_workbook(XLSX, data_only=True)
    ws = wb["H系列（2.6-3米）"]
    rows = []
    inherit = ""
    for r in ws.iter_rows(min_row=3, values_only=True):
        vals = list(r[:20]) + [""] * (20 - len(r))
        item = parse_row(vals, inherit)
        if clean(vals[0]):
            inherit = clean(vals[0])
        if item:
            rows.append(item)

    with open(DATA, encoding="utf-8") as f:
        payload = json.load(f)
    models = payload["models"]
    idx = {(m["brand"], norm_model(m["model"])): m for m in models}
    log = {"runAt": datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S"), "updated": [], "added": [], "skipped": []}

    field_map = {
        "dimensions": "工作状态外形尺寸(mm)",
        "mass": "整机质量(kg)",
        "engineBrand": "发动机品牌",
        "powerKw": "功率(kW)",
        "powerPs": "功率(Ps)",
        "cuttingHeader": "割台型式",
        "feeding": "喂入机构型式",
        "kernelProcessor": "籽粒破碎机构型式",
        "bin": "料仓",
        "guideTire": "导向轮轮胎",
        "driveTire": "驱动轮轮胎",
        "speed": "作业速度(km/h)",
        "chopLength": "设计切断长度(mm)",
        "price": "终端参考价格/口径",
    }

    for item in rows:
        brand = BRAND_ALIAS.get(item["brand"], item["brand"])
        model_norm = norm_model(item["model"])
        key = (brand, model_norm)
        target = idx.get(key)
        if target is None:
            new = {
                "id": re.sub(r"[^A-Za-z0-9\u4e00-\u9fa5]+", "-", f"{item['brand']}-{item['model']}").strip("-"),
                "brand": item["brand"],
                "model": item["model"],
                "group": "ours" if "五征" in item["brand"] else "competitor",
                "cutWidth": item["cutWidth"],
                "cutWidthText": str(int(item["cutWidth"])),
                "fieldSources": {},
                "photos": item["photos"],
                "note": "数据来源：用户自有调研表（竞品分析.xlsx / H系列2.6-3米）",
                "hasMissing": False,
            }
            for k, fname in field_map.items():
                if item.get(k):
                    new[k] = item[k]
                    new["fieldSources"][fname] = {
                        "content": str(item[k]),
                        "category": "用户自有调研",
                        "source": "竞品分析.xlsx · H系列（2.6-3米）",
                    }
            if item.get("drive4wd"):
                new["drive"] = item["drive4wd"]
                new["fieldSources"]["驱动方式"] = {
                    "content": item["drive4wd"], "category": "用户自有调研",
                    "source": "竞品分析.xlsx · H系列（2.6-3米）",
                }
            models.append(new)
            idx[key] = new
            log["added"].append(f"{item['brand']} {item['model']} 割幅{int(item['cutWidth'])}")
            continue

        # 已存在：用用户数据校正（用户自有调研优先）
        target["cutWidth"] = item["cutWidth"]
        target["cutWidthText"] = str(int(item["cutWidth"]))
        changed = []
        for k, fname in field_map.items():
            if not item.get(k):
                continue
            old = str(target.get(k, ""))
            newv = str(item[k])
            # 不覆盖用户已有调研数据；覆盖“未公开/需核实”或空值
            fs = target.setdefault("fieldSources", {}).get(fname, {})
            if fs.get("category") == "用户自有调研":
                continue
            if not old or "未公开/需核实" in old or old.startswith("human:"):
                target[k] = item[k]
                target["fieldSources"][fname] = {
                    "content": newv, "category": "用户自有调研",
                    "source": "竞品分析.xlsx · H系列（2.6-3米）",
                }
                changed.append(fname)
        if item.get("drive4wd"):
            target["drive"] = item["drive4wd"]
            target.setdefault("fieldSources", {})["驱动方式"] = {
                "content": item["drive4wd"], "category": "用户自有调研",
                "source": "竞品分析.xlsx · H系列（2.6-3米）",
            }
        if item["photos"] and not target.get("photos"):
            target["photos"] = item["photos"]
            changed.append("照片")
        target["hasMissing"] = any("未公开/需核实" in str(v) for v in target.values() if isinstance(v, str))
        log["updated"].append(f"{item['brand']} {item['model']}: {', '.join(changed) if changed else '割幅已核对'}")

    payload["meta"]["modelCount"] = len(models)
    payload["meta"]["updatedAt"] = datetime.now(CST).strftime("%Y-%m-%d %H:%M")
    payload["meta"]["lastUserMerge"] = log["runAt"]
    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    hist = []
    if os.path.exists(MERGE_LOG):
        try:
            hist = json.load(open(MERGE_LOG, encoding="utf-8"))
        except Exception:
            hist = []
    hist.insert(0, log)
    with open(MERGE_LOG, "w", encoding="utf-8") as f:
        json.dump(hist[:20], f, ensure_ascii=False, indent=2)

    print(f"解析到 {len(rows)} 条区间内机型；新增 {len(log['added'])}，更新 {len(log['updated'])}")
    for x in log["added"]:
        print("  +", x)
    for x in log["updated"]:
        print("  ~", x)


if __name__ == "__main__":
    main()
