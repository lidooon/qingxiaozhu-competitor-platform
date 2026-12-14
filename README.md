# 青贮装备竞品情报中心

一个面向自走式青饲料/青贮收获机的静态竞品情报站：参数看板、筛选检索、照片与来源追溯、主销机型/扩展机型/更新日志三视图、人工录入，以及每日定时自动采集。

线上地址：https://lidooon.github.io/qingxiaozhu-competitor-platform/

## 目录结构

```
competitor-platform/
├─ index.html              网站首页（青贮主题界面）
├─ styles.css              样式（深绿 + 琥珀金）
├─ app.js                  前端逻辑（KPI / 筛选 / 详情 / 录入 / 导出）
├─ config.js               配置（表单服务地址、数据/日志路径、采集来源）
├─ data/
│  ├─ models.json          主数据：40 个区间内机型 + 30 条扩展机型
│  ├─ sources.json         自动采集的来源页面清单
│  ├─ update_log.json      自动采集变更日志
│  └─ merge_log.json       用户 Excel 与网络补充合并日志
├─ scripts/
│  ├─ xlsx_to_json.py      把原始 Excel 转换为网站数据
│  ├─ merge_user_xlsx.py   合并用户自收集 Excel（按品牌/型号去重）
│  ├─ merge_web.py         合并网络补充机型与照片
│  ├─ collect.py           自动采集脚本（只补空缺，不覆盖可靠数据）
│  └─ push_via_api.py      Git 协议不可用时的 REST API 上传脚本
└─ .github/workflows/auto-update.yml   每天定时采集并提交
```

## 一、本地预览

不要直接双击 `index.html`，需要起一个本地服务器：

```bash
cd competitor-platform
python -m http.server 8000
```

浏览器打开 `http://localhost:8000/`。

## 二、页面功能

- **竞品机型**：40 个主销/区间内型号，支持品牌、割台、籽粒破碎、割幅区间、关键词、只看我方、参数完整、有照片等筛选。
- **扩展机型**：30 条其他合规厂家机型，标注证据等级与来源。
- **更新日志**：自动采集、用户 Excel 合并、网络补充合并的时间线。
- **详情抽屉**：逐字段参数 + 逐字段来源链接 + 全部来源汇总；照片直链可点开，非图片链接以“图文来源”卡片呈现。
- **录入竞品**：填写后提交；配置表单服务则进入待审核队列，未配置则保存为浏览器本地草稿。
- **导出**：按当前视图导出筛选结果为 JSON。

## 三、推送到 GitHub

当前仓库：`lidooon/qingxiaozhu-competitor-platform`，Pages 已开启。

Git 协议连不上 `github.com` 时，可使用本机 Git 凭据管理器中的授权，通过 API 上传：

```bash
python scripts/push_via_api.py
```

该脚本不会把密码或 token 写入任何文件，且会跳过本地备份 `data/models.backup.json`。

## 四、自动采集（GitHub Actions）

- `.github/workflows/auto-update.yml` 每天北京时间 08:00 运行 `scripts/collect.py`，把新抓到的字段和照片写回 `data/models.json`，并自动提交。
- 采集来源在 `data/sources.json` 中配置，格式为 `{"url": 页面地址, "brand": 品牌, "model": 型号}`；品牌/型号必须与 `data/models.json` 一致。
- 采集脚本只补充“未公开/需核实”字段，不覆盖已有可靠数据和用户自有调研数据；变更写入 `data/update_log.json`。
- 来源抓取失败（403/超时/型号未匹配）会跳过并记录，不影响其他来源。

## 五、人工添加（免费表单服务）

网站右上角“＋ 录入竞品”打开表单。要让它提交到线上：

1. 注册免费表单服务，例如 Formspree（https://formspree.io）或 Getform。
2. 创建表单后获得提交地址，如 `https://formspree.io/f/xxxxxx`。
3. 填入 `config.js`：
   ```js
   formEndpoint: "https://formspree.io/f/xxxxxx",
   ```
4. 重新推送。提交数据进入表单服务后台，审核后再合并进 `data/models.json`。

> 未配置 `formEndpoint` 时，人工添加仅保存浏览器本地草稿。

## 六、用 Excel 更新数据

用户自收集文件：`E:/2026文件/竞品分析/竞品分析.xlsx`。

```bash
python scripts/merge_user_xlsx.py   # 合并自有调研，品牌/型号归一化去重
python scripts/merge_web.py         # 合并网络补充机型与照片
```

合并结果写入 `data/models.json` 与 `data/merge_log.json`，推送后网站刷新生效。

## 数据口径

- 割幅区间：2600 mm ≤ 割幅 < 3000 mm。
- 品类：自走式青饲料/青贮收获机；行业里“青贮机”常作为同类俗称。
- 来源类别：厂家官网 / 农机补贴目录（含投档平台） / 行业媒体 / 经销商报价 / 照片链接 / 政府采购公告 / 外贸B2B平台。
- 缺失字段标注“未公开/需核实”，不编造数据；价格已区分成交价、指导价、补贴额与报价口径。
- 品牌归属说明：迪马/迪马牧王属于九方泰禾；巨明属于山东巨明机械，不属于九方泰禾。
