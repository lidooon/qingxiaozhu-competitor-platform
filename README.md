# 自走式青饲料收获机竞品信息平台

一个可部署到 GitHub Pages 的静态网站：竞品参数与照片展示、筛选搜索、人工添加（表单服务）、定时自动采集更新。

## 目录结构

```
competitor-platform/
├─ index.html              网站首页
├─ styles.css              样式
├─ app.js                  前端逻辑
├─ config.js               配置（表单服务地址、数据源、采集来源）
├─ data/
│  ├─ models.json          主数据：22 个主销型号 + 30 条其他合规厂家
│  ├─ sources.json         自动采集的来源页面清单
│  └─ update_log.json      每次自动采集的变更日志
├─ scripts/
│  ├─ xlsx_to_json.py      把 Excel 转换为网站数据（更新 Excel 后运行）
│  └─ collect.py           自动采集脚本
└─ .github/workflows/auto-update.yml   每天定时采集并提交
```

## 一、本地预览

不要直接双击 `index.html`，需要起一个本地服务器：

```bash
cd competitor-platform
python3 -m http.server 8765
```

浏览器打开 `http://localhost:8765` 。

## 二、推送到你的 GitHub

1. 在 GitHub 网页上新建一个仓库（建议设为 Public，GitHub Pages 免费版需要公开仓库）。
2. 在本机登录 GitHub（推荐 GitHub CLI 或 GitHub Desktop，不要在聊天里发密码）：
   ```bash
   gh auth login          # 按提示用浏览器完成登录
   ```
3. 在项目目录执行：
   ```bash
   cd competitor-platform
   git init
   git add .
   git commit -m "init: 竞品信息平台"
   gh repo create <你的仓库名> --public --source=. --remote=origin --push
   ```
   如果已用 GitHub Desktop，直接把该文件夹 Add 为仓库并 Publish 即可。
4. 开启 Pages：仓库 Settings → Pages → Source 选 `main` 分支 / `root` 目录 → Save。
   几分钟后访问 `https://<你的用户名>.github.io/<仓库名>/`。

## 三、自动采集（GitHub Actions）

- 推送后，`.github/workflows/auto-update.yml` 会**每天北京时间 08:00**自动运行 `scripts/collect.py`，把新抓到的字段和照片写回 `data/models.json`，并自动提交。
- 也可在仓库 Actions 页面点 **Run workflow** 手动触发一次。
- 采集来源在 `data/sources.json` 里配置，格式为 `{"url": 页面地址, "brand": 品牌, "model": 型号}`；型号名必须与 `data/models.json` 中的 `brand`/`model` **完全一致**，可在网站详情或 JSON 里核对。
- 采集脚本只补充“未公开/需核实”字段，**不覆盖**已有可靠数据和人工添加的数据；所有变更写入 `data/update_log.json`。
- 若某来源抓取失败（如 403/超时），脚本会跳过并记录，不影响其他来源。

## 四、人工添加（免费表单服务）

网站右上角“＋ 人工添加”会打开表单。要让它提交到线上：

1. 注册一个免费表单服务，例如 **Formspree**（https://formspree.io，免费额度每月 50 条）或 Getform。
2. 创建表单后获得一个提交地址，如 `https://formspree.io/f/xxxxxx`。
3. 把该地址填入 `config.js` 的 `formEndpoint`：
   ```js
   formEndpoint: "https://formspree.io/f/xxxxxx",
   ```
4. 重新推送。提交的数据会发到表单服务邮箱/后台；你把其中新竞品整理进 `data/models.json`，或扩展脚本读取表单接口自动合并。

> 未配置 `formEndpoint` 时，人工添加会存到浏览器 localStorage 草稿，不会发送到线上。

## 五、用 Excel 更新数据

以后更新了 `自走式青饲料收获机竞品分析数据收集.xlsx`（放在项目上一级目录），运行：

```bash
python3 scripts/xlsx_to_json.py
```

即可重新生成 `data/models.json`，网站刷新后生效。

## 数据口径

- 割幅区间：2600 mm ≤ 割幅 < 3000 mm。
- 来源类别：厂家官网 / 农机补贴目录（含投档平台） / 行业媒体 / 经销商报价 / 照片链接 / 政府采购公告 / 外贸B2B平台。
- 缺失字段标注“未公开/需核实”，不编造数据；价格已区分成交价、指导价、补贴额与报价口径。
