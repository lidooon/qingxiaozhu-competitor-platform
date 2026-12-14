# -*- coding: utf-8 -*-
"""合并网络补充检索到的型号与照片到 data/models.json。可重复运行（按 brand+model 幂等）。"""
import json
import os
import re
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "models.json")
CST = timezone(timedelta(hours=8))
MISSING = "未公开/需核实"

# 网络新增型号（来源：厂家页/农机通/投档平台，2026-12 检索）
NEW = [
    dict(brand="渭牧王", model="4QZ-2650", cut=2650, dims="7000×2700×3400", kw=242, ps=325,
         engine="上柴 SC9DF330.1G3", header="直切割台", kernel="对辊式（破碎率90%以上）",
         photos=["https://a.img.s105.cn/UploadFiles/product/2018/5/201805181334403989.jpg!content.jpg"],
         note="双圆盘；来源：农机通产品页", src="https://www.nongjitong.com/product/wnslnmcjx_4qz-2650_silage_harvester.html"),
    dict(brand="凯威斯", model="4QZ-2650", cut=2650, dims="7350×2960×5160", kw=154, ps=209,
         header="直切割台（圆盘刀）", note="国四；来源：农机通/投档", ps_note="换算值",
         photos=["https://a.img.s105.cn/UploadFiles/product/2022/4/202204211348458491.jpg!content.jpg"],
         src="https://www.nongjitong.com/product/huojiakasiwei_4qz-2650_silage_harvester.html"),
    dict(brand="凯威斯", model="4QZ-2700", cut=2700, cut_text="2700（型号推定/宣传幅宽80–270cm，需核实）",
         drive="静液压驱动", note="割幅依据宣传幅宽，需向厂家核实",
         src="https://www.b2b168.com/news/c1-i35577581.html"),
    dict(brand="勇猛", model="9QS-280", cut=2800, dims="6750×3135×4000", kw=192, ps=257,
         engine="上柴 SC9D260G2", header="直切割台",
         photos=["https://storage.nongjitong.com/UploadFiles/product/2015/1/201501191312536597.jpg!content.jpg"],
         note="来源：农机通产品页", src="https://www.nongjitong.com/product/yongmeng_9qs_280_silage_harvester.html"),
    dict(brand="美迪", model="9QZ-2800", cut=2850, cut_text="2850（官网割台幅面）", kw=162, ps=220,
         mass=7200, chop="10–45mm", header="直切割台",
         photos=["https://img.nongji360.com/n/zyd/product/2015/10/22/182828492595_600x450.jpg"],
         note="来源：农机通/厂家官网", src="https://www.nongjitong.com/product/meidi_9qz-2800_forage_harvester.html"),
    dict(brand="美迪", model="9QZ-2900A", cut=2930, kw=228, ps=310, header="往复式割台",
         kernel="籽粒破碎+二次抛送", note="来源：厂家官网", src="https://www.meidijixie.com/chanpingjieshao/9qz-3000a.html"),
    dict(brand="美迪", model="9QZ-2900B", cut=2910, kw=228, ps=310, header="往复式割台",
         kernel="籽粒破碎+二次抛送", note="来源：厂家官网", src="https://www.meidijixie.com/chanpingjieshao/9qz-3000a.html"),
    dict(brand="美迪", model="9QZ-3000", cut=2960, kw=228, ps=310, header="圆盘割台", feeding="8喂入辊",
         note="型号3000但官网割幅2960mm，落在区间内；来源：厂家官网", src="https://www.meidijixie.com/chanpingjieshao/9qz-3000a.html"),
    dict(brand="德农", model="4QZ-2800", cut=2620, dims="7050×2830×4770", kw=191, ps=260,
         note="投档割幅2620；来源：投档平台/农机通", src="https://toutiao.nongjitong.com/product/denong_4qz-2800_silage_harvester.html"),
    dict(brand="瀚诚", model="4QZ-2700", cut=2700, dims="7080×2820×4700", mass=6680, kw=202.5, ps=275,
         header="自走圆盘式",
         photos=["https://img4.nongji360.com/n/zyd/product/2024/0320/160228182305.png"],
         note="来源：农机360投档参数", src="https://wd.nongji360.com/product/view?id=107533&type=20"),
    dict(brand="新乡银丰", model="4QZ-2650", cut=2650, dims="6350×2650×3350", ps=210,
         feeding="5喂入辊", note="来源：农机通产品页",
         photos=["https://a.img.s105.cn/UploadFiles/product/2018/1/201801171623322261.jpg!content.jpg"],
         src="https://www.nongjitong.com/product/xxyinfeng_4qz-2650_silage_harvester.html"),
    dict(brand="待核实厂家", model="4QZ-12A(G4)", cut=2650, dims="6700×2700×4500", kw=199, ps=270,
         note="河南鉴定割幅2650，厂家未公开；需核实", src="https://td.sxwhkj.com/mebmgr/MachineInfoPush/BTPubDetails?Id=2421387"),
]

# 已知型号照片补充
PHOTO_PATCH = {
    ("巨明", "4QZ-2600"): ["https://a.img.s105.cn/UploadFiles/product/2020/9/202009211557058597.jpg!content.jpg"],
    ("利裕丰", "9QZ-2600B"): ["https://a.img.s105.cn/UploadFiles/product/2018/3/201803051337164192.png!content.jpg"],
    ("奥特丰", "9QZ-2650"): ["https://img.nongji360.com/n/zyd/product/2017/03/16/184806327494.jpg"],
}


def norm(s):
    s = str(s or "")
    return re.sub(r"[（(](?:国四|G4|穗茎兼收)[）)]", "", s).strip()


def main():
    with open(DATA, encoding="utf-8") as f:
        payload = json.load(f)
    models = payload["models"]
    idx = {(norm(m["brand"]), norm(m["model"])): m for m in models}
    added, updated = [], []

    for it in NEW:
        key = (norm(it["brand"]), norm(it["model"]))
        if key in idx:
            updated.append(f"已存在，跳过：{it['brand']} {it['model']}")
            continue
        src = it.get("src", "")
        fs = {}
        mapping = {
            "工作状态外形尺寸(mm)": it.get("dims"), "整机质量(kg)": it.get("mass"),
            "发动机品牌": it.get("engine"), "功率(kW)": it.get("kw"), "功率(Ps)": it.get("ps"),
            "割台型式": it.get("header"), "喂入机构型式": it.get("feeding"),
            "籽粒破碎机构型式": it.get("kernel"), "驱动方式": it.get("drive"),
            "设计切断长度(mm)": it.get("chop"),
        }
        for fname, val in mapping.items():
            if val not in (None, ""):
                fs[fname] = {"content": str(val), "category": "行业媒体/厂家官网", "source": src}
        kw = "" if it.get("kw") in (None, "") else str(it["kw"])
        ps = "" if it.get("ps") in (None, "") else str(it["ps"])
        m = {
            "id": re.sub(r"[^A-Za-z0-9\u4e00-\u9fa5]+", "-", f"{it['brand']}-{it['model']}").strip("-"),
            "brand": it["brand"], "model": it["model"], "group": "competitor",
            "cutWidth": float(it["cut"]),
            "cutWidthText": it.get("cut_text", str(it["cut"])),
            "dimensions": it.get("dims", ""), "mass": str(it.get("mass", "")),
            "engineBrand": it.get("engine", ""), "powerKw": kw, "powerPs": ps,
            "cuttingHeader": it.get("header", ""), "feeding": it.get("feeding", ""),
            "kernelProcessor": it.get("kernel", ""), "drive": it.get("drive", ""),
            "guideTire": "", "driveTire": "", "bin": "", "speed": "",
            "chopLength": it.get("chop", ""), "price": MISSING,
            "photos": it.get("photos", []),
            "note": it.get("note", "") + ("；照片/参数来自网络采集，需复核" if not it.get("photos") else ""),
            "hasMissing": True, "fieldSources": fs,
        }
        models.append(m)
        idx[key] = m
        added.append(f"{it['brand']} {it['model']} 割幅{it['cut']}")

    for (brand, model), photos in PHOTO_PATCH.items():
        target = idx.get((norm(brand), norm(model)))
        if target and photos and not target.get("photos"):
            target["photos"] = photos
            target.setdefault("fieldSources", {})["照片"] = {
                "content": "照片", "category": "行业媒体图片库", "source": photos[0]
            }
            updated.append(f"补照片：{brand} {model}")

    payload["meta"]["modelCount"] = len(models)
    payload["meta"]["updatedAt"] = datetime.now(CST).strftime("%Y-%m-%d %H:%M")
    payload["meta"]["lastWebCollect"] = datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S")
    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"新增 {len(added)}，更新 {len([u for u in updated if u.startswith('补照片')])}")
    for x in added: print("  +", x)
    for x in updated: print("  ~", x)


if __name__ == "__main__":
    main()
