/* 青贮装备竞品情报中心 · 前端逻辑
   数据加载 / KPI / 筛选 / 视图切换 / 详情抽屉 / 更新日志 / 人工录入 / 导出 */
(function () {
  "use strict";

  const CFG = window.PLATFORM_CONFIG || {};
  const DATA_URL = CFG.dataUrl || "data/models.json";
  const UPDATE_LOG_URL = CFG.updateLogUrl || "data/update_log.json";
  const MERGE_LOG_URL = CFG.mergeLogUrl || "data/merge_log.json";
  const MISSING = "未公开/需核实";
  const IMAGE_RE = /\.(?:jpe?g|png|webp|gif)(?:![^?#]*)?(?:[?#][^\s]*)?$/i;
  const BANDS = [
    { key: "2.0-2.6", label: "2米–2.6米（不含）", short: "2.0–2.6m", lo: 2000, hi: 2600 },
    { key: "2.6-3.0", label: "2.6米–3米（不含）", short: "2.6–3.0m", lo: 2600, hi: 3000 },
    { key: "3.0+", label: "3米以上", short: "≥3.0m", lo: 3000, hi: 99999 }
  ];

  const CORE = [
    ["品牌", "brand", ["品牌"]],
    ["型号", "model", ["型号"]],
    ["割幅（mm）", "cutWidthText", ["割幅（mm）", "割幅(mm)"]],
    ["工作状态外形尺寸（长×宽×高，mm）", "dimensions", ["工作状态外形尺寸（长×宽×高，mm）", "工作状态外形尺寸(mm)"]],
    ["整机质量（kg）", "mass", ["整机质量（kg）", "整机质量(kg)"]],
    ["发动机品牌", "engineBrand", ["发动机品牌"]],
    ["功率（kW）", "powerKw", ["发动机功率/马力（kW/Ps）", "功率(kW)"]],
    ["功率（Ps）", "powerPs", ["发动机功率/马力（kW/Ps）", "功率(Ps)"]],
    ["割台型式", "cuttingHeader", ["割台型式"]],
    ["喂入机构型式", "feeding", ["喂入机构型式"]],
    ["籽粒破碎机构型式", "kernelProcessor", ["籽粒破碎机构型式"]],
    ["驱动方式", "drive", ["驱动方式"]],
    ["四驱", "fourWheelDrive", ["四驱"]],
    ["导向轮轮胎规格", "guideTire", ["导向轮轮胎规格", "导向轮轮胎"]],
    ["驱动轮轮胎规格", "driveTire", ["驱动轮轮胎规格", "驱动轮轮胎"]],
    ["料仓（有/无，容积m³，卸料高度）", "bin", ["料仓（有/无，容积m³，卸料高度）", "料仓"]],
    ["作业速度范围（km/h）", "speed", ["作业速度范围（km/h）", "作业速度(km/h)"]],
    ["设计切断长度（mm，是否可调及范围）", "chopLength", ["设计切断长度（mm，是否可调及范围）", "设计切断长度(mm)"]],
    ["终端参考价格（万元，地区/年份/是否含补贴）", "price", ["终端参考价格（万元，地区/年份/是否含补贴）", "终端参考价格/口径"]]
  ];

  let DATA = { meta: {}, models: [], others: [] };
  let LOGS = [];
  let view = "models";
  let activeBand = "2.6-3.0";
  const collapsedGroups = new Set();
  const groupKeyOf = (x) => x.company || x.brand || "未标注厂商";

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[c]);
  const fmt = (v) => (v === undefined || v === null || String(v).trim() === "") ? MISSING : String(v);
  const short = (v, n) => { const s = fmt(v); return s.length > n ? s.slice(0, n) + "…" : s; };
  const isMissing = (s) => String(s ?? "").includes("未公开/需核实");
  const isImageUrl = (u) => IMAGE_RE.test(String(u || ""));
  const cutVal = (x) => {
    const n = parseFloat(x.cutWidth ?? x.cutWidthText);
    return Number.isFinite(n) ? n : null;
  };
  const cutLabel = (x) => x.cutWidthText || (x.cutWidth ?? MISSING);
  const firstImage = (x) => (x.photos || []).find(isImageUrl) || "";
  const firstPhoto = (x) => firstImage(x) || (x.photos || [])[0] || "";

  function setSync(ok, text) {
    const badge = $("syncBadge");
    badge.classList.toggle("error", !ok);
    badge.innerHTML = '<span class="dot"></span>' + esc(text);
  }

  async function loadJson(url) {
    const res = await fetch(url, { cache: "no-store" });
    if (!res.ok) throw new Error(url + " HTTP " + res.status);
    return res.json();
  }

  async function load() {
    setSync(false, "数据同步中");
    const results = await Promise.allSettled([
      loadJson(DATA_URL),
      loadJson(UPDATE_LOG_URL),
      loadJson(MERGE_LOG_URL)
    ]);
    if (results[0].status !== "fulfilled") {
      $("metaLine").textContent = "数据加载失败：" + results[0].reason.message + "。请通过本地服务器打开页面，不要直接双击 HTML。";
      $("footNote").textContent = "提示：在 competitor-platform 目录执行 python -m http.server 8000 后访问 http://localhost:8000/。";
      setSync(false, "数据同步失败");
      return;
    }
    DATA = results[0].value || { meta: {}, models: [], others: [] };
    LOGS = buildLogs(results[1], results[2]);
    init();
    setSync(true, "数据已同步");
  }

  function joinList(arr, max) {
    if (!arr || !arr.length) return "";
    const items = arr.map((x) => typeof x === "string" ? x : JSON.stringify(x));
    const head = items.slice(0, max || 8).join("；");
    return items.length > (max || 8) ? head + " 等 " + items.length + " 项" : head;
  }

  function buildLogs(updateRes, mergeRes) {
    const logs = [];
    if (updateRes.status === "fulfilled" && Array.isArray(updateRes.value)) {
      updateRes.value.forEach((e) => {
        const errors = e.errors || [];
        const changes = e.changes || [];
        const newModels = e.newModels || [];
        const lines = [];
        if (e.pagesDiscovered) lines.push("联网发现详情页：" + e.pagesDiscovered + " 个");
        if (newModels.length) lines.push("新增机型 " + newModels.length + " 个：" + joinList(newModels, 6));
        lines.push("字段与照片变更：" + (changes.length ? joinList(changes, 6) : "无"));
        errors.forEach((err) => lines.push("异常：" + err));
        logs.push({
          runAt: e.runAt || "",
          kind: errors.length ? "error" : "auto",
          title: "每日联网更新 · 检查 " + (e.sourcesChecked ?? 0) + " 个来源" +
            (newModels.length ? " · 新增 " + newModels.length + " 机型" : ""),
          lines: lines
        });
      });
    }
    if (mergeRes.status === "fulfilled" && Array.isArray(mergeRes.value)) {
      mergeRes.value.forEach((e) => {
        const kind = e.kind || "user";
        const lines = [];
        if (e.added && e.added.length) lines.push("新增 " + e.added.length + " 个：" + joinList(e.added, 12));
        if (e.updated && e.updated.length) lines.push("更新 " + e.updated.length + " 个：" + joinList(e.updated, 8));
        if (e.skipped && e.skipped.length) lines.push("跳过 " + e.skipped.length + " 个：" + joinList(e.skipped, 6));
        if (e.note) lines.push("说明：" + e.note);
        const titles = {
          web: "网络补充合并 · 新型号与照片",
          bands: "割幅区间扩展 · 新增 2米–2.6米 与 3米以上机型",
          combined: "机型库合并 · 主销机型与扩展机型统一展示"
        };
        logs.push({
          runAt: e.runAt || "",
          kind: kind,
          title: titles[kind] || "用户 Excel 合并 · 自有调研数据",
          lines: lines.length ? lines : ["无变更"]
        });
      });
    }
    return logs.sort((a, b) => String(b.runAt).localeCompare(String(a.runAt)));
  }

  function init() {
    const m = DATA.meta || {};
    const models = DATA.models || [];
    const others = DATA.others || [];
    const brands = new Set(models.map((x) => x.brand)).size;

    const merged = m.mergedOtherCount || 0;
    $("metaLine").textContent =
      (m.scope || "") + " ｜ " + (m.modelCount || models.length) + " 条竞品机型（原主销 " +
      ((m.modelCount || models.length) - merged) + " + 扩展 " + merged + "）｜ " + brands +
      " 个品牌 ｜ 更新于 " + (m.updatedAt || "—");
    $("footNote").textContent = (m.disclaimer || "") + " 自动采集每日执行；人工录入需配置表单服务后进入审核队列。";

    renderKpis();
    applyBandUi();
    fillSelect("fBrand", uniqueSorted(models.map((x) => x.brand)));
    fillSelect("fHeader", uniqueSorted(models.map((x) => x.cuttingHeader).filter(Boolean)));
    fillSelect("fProcessor", uniqueSorted(models.map((x) => x.kernelProcessor).filter(Boolean)));
    bindEvents();
    render();
  }

  function uniqueSorted(values) {
    return [...new Set(values.map((v) => String(v)))].sort((a, b) => a.localeCompare(b, "zh-CN"));
  }

  function fillSelect(id, values) {
    const el = $(id);
    values.forEach((v) => {
      const opt = document.createElement("option");
      opt.value = v;
      opt.textContent = v;
      el.appendChild(opt);
    });
  }

  function bandOf(x) {
    if (x.cutBand) return x.cutBand;
    const n = cutVal(x);
    if (n === null) return "";
    if (n < 2600) return "2.0-2.6";
    if (n < 3000) return "2.6-3.0";
    return "3.0+";
  }

  function bandCount(key) {
    return (DATA.models || []).filter((x) => bandOf(x) === key).length;
  }

  function bandText(key) {
    const b = BANDS.find((x) => x.key === key);
    return b ? b.label : key;
  }

  function renderKpis() {
    const models = DATA.models || [];
    const merged = DATA.meta.mergedOtherCount || 0;
    const items = [
      {
        n: DATA.meta.modelCount || models.length,
        label: "收录机型",
        sub: "主销 " + ((DATA.meta.modelCount || models.length) - merged) + " + 扩展 " + merged,
        key: "all"
      }
    ];
    BANDS.forEach((b) => {
      items.push({
        n: bandCount(b.key),
        label: b.label,
        sub: b.key === "3.0+" ? "割幅 ≥ 3000 mm" :
          (b.key === "2.0-2.6" ? "2000 ≤ 割幅 < 2600 mm" : "2600 ≤ 割幅 < 3000 mm"),
        key: b.key,
        clickable: true
      });
    });
    items.push(
      { n: models.filter((x) => x.group === "ours").length, label: "我方机型", sub: DATA.meta.ourBrand || "五征" },
      { n: models.filter((x) => (x.photos || []).length).length, label: "有照片/图文源", sub: "逐机型可追溯" },
      { n: models.filter((x) => x.hasMissing).length, label: "含待核实字段", sub: "字段级标注来源" }
    );
    $("kpis").innerHTML = items.map((it) =>
      '<div class="kpi' + (it.clickable ? ' kpi-clickable' : '') +
      (it.key === activeBand ? ' selected' : '') + '"' +
      (it.clickable ? ' data-band="' + esc(it.key) + '" role="button" tabindex="0"' : '') + '>' +
      '<div class="kpi-value">' + esc(it.n) + '</div><div class="kpi-label">' +
      esc(it.label) + '</div><div class="kpi-sub">' + esc(it.sub) + '</div></div>'
    ).join("");

    $("kpis").querySelectorAll("[data-band]").forEach((el) => {
      const go = () => {
        const b = BANDS.find((x) => x.key === el.dataset.band);
        if (b) setBand(b.key, b.lo, b.hi);
      };
      el.addEventListener("click", go);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
    });
  }

  function applyBandUi() {
    const b = BANDS.find((x) => x.key === activeBand);
    document.querySelectorAll("#bandTabs .band-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.band === activeBand);
    });
    const unknown = (DATA.models || []).filter((x) => !bandOf(x)).length;
    const extra = unknown ? "；另 " + unknown + " 条割幅未公开，仅在“全部机型”显示" : "";
    $("bandHint").textContent = (b
      ? ("当前区间：" + b.label + " · " + bandCount(b.key) + " 个机型")
      : "自定义割幅区间（未落入标准三区间）") + extra;
  }

  function setBand(key, lo, hi) {
    activeBand = key;
    $("cutMin").value = lo;
    $("cutMax").value = hi;
    applyBandUi();
    renderKpis();
    render();
  }

  function bindEvents() {
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => setView(btn.dataset.view));
    });
    document.querySelectorAll("#bandTabs .band-btn").forEach((btn) => {
      btn.addEventListener("click", () => setBand(btn.dataset.band, btn.dataset.lo, btn.dataset.hi));
    });
    ["search", "fBrand", "fHeader", "fProcessor", "fOurs", "fComplete", "fPhoto", "cutMin", "cutMax"].forEach((id) => {
      const el = $(id);
      el.addEventListener("input", render);
      el.addEventListener("change", render);
    });
    ["cutMin", "cutMax"].forEach((id) => {
      $(id).addEventListener("input", () => {
        activeBand = "";
        applyBandUi();
        renderKpis();
      });
      $(id).addEventListener("change", () => {
        activeBand = "";
        applyBandUi();
        renderKpis();
      });
    });
    $("btnReset").addEventListener("click", () => {
      $("search").value = "";
      $("fBrand").value = "";
      $("fHeader").value = "";
      $("fProcessor").value = "";
      $("fOurs").checked = false;
      $("fComplete").checked = false;
      $("fPhoto").checked = false;
      setBand("2.6-3.0", 2600, 3000);
    });
    $("btnExport").addEventListener("click", exportCurrent);
    $("btnToggleGroups").addEventListener("click", () => {
      const groups = new Set(filteredModels().map(groupKeyOf));
      if (groups.size && collapsedGroups.size >= groups.size) collapsedGroups.clear();
      else groups.forEach((g) => collapsedGroups.add(g));
      renderModels();
    });
    $("btnAdd").addEventListener("click", openModal);
    $("btnCloseModal").addEventListener("click", closeModal);
    $("modalMask").addEventListener("click", (e) => { if (e.target === $("modalMask")) closeModal(); });
    $("btnCloseDrawer").addEventListener("click", closeDrawer);
    $("drawerMask").addEventListener("click", closeDrawer);
    $("addForm").addEventListener("submit", submitForm);
    $("btnDraft").addEventListener("click", saveDraft);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { closeDrawer(); closeModal(); }
    });
  }

  function setView(next) {
    view = next;
    const map = { models: "viewModels", updates: "viewUpdates" };
    document.querySelectorAll(".nav-btn").forEach((btn) => btn.classList.toggle("active", btn.dataset.view === next));
    Object.values(map).forEach((id) => $(id).classList.remove("active"));
    $(map[next] || map.models).classList.add("active");
    render();
  }

  function rangeValues() {
    const lo = parseFloat($("cutMin").value);
    const hi = parseFloat($("cutMax").value);
    return {
      lo: Number.isFinite(lo) ? lo : 0,
      hi: Number.isFinite(hi) ? hi : 99999
    };
  }

  function inRange(x, lo, hi) {
    const n = cutVal(x);
    if (n !== null) return n >= lo && n < hi;
    // 未知割幅只在默认全区间展示，避免自定义区间时混入不确定数据
    return lo <= 2600 && hi >= 3000;
  }

  function filteredModels() {
    const q = $("search").value.trim().toLowerCase();
    const brand = $("fBrand").value;
    const header = $("fHeader").value;
    const proc = $("fProcessor").value;
    const ours = $("fOurs").checked;
    const complete = $("fComplete").checked;
    const photoOnly = $("fPhoto").checked;
    const { lo, hi } = rangeValues();

    return (DATA.models || []).filter((x) => {
      if (brand && x.brand !== brand) return false;
      if (header && x.cuttingHeader !== header) return false;
      if (proc && x.kernelProcessor !== proc) return false;
      if (ours && x.group !== "ours") return false;
      if (complete && x.hasMissing) return false;
      if (photoOnly && !(x.photos || []).length) return false;
      if (!inRange(x, lo, hi)) return false;
      if (q && JSON.stringify(x).toLowerCase().indexOf(q) === -1) return false;
      return true;
    });
  }

  function render() {
    if (view === "updates") renderUpdates();
    else renderModels();
  }

  function clampCell(value, title, n, lines) {
    const full = title === undefined ? value : title;
    return '<td class="clamp-cell" title="' + esc(full) + '"><div class="clamp-' + (lines || 2) + '">' +
      esc(short(value, n || 60)) + "</div></td>";
  }

  function photoCell(x, idx) {
    const u = (x.photos || [])[idx];
    if (!u) return '<span class="no-photo">—</span>';
    if (isImageUrl(u)) {
      return '<img class="photo-thumb" src="' + esc(u) + '" alt="' + esc(x.model) + '照片' + (idx + 1) + '" loading="lazy" data-zoom>';
    }
    return '<a class="photo-link" href="' + esc(u) + '" target="_blank" rel="noopener">图文</a>';
  }

  function wirePhotos(root) {
    root.querySelectorAll("[data-zoom]").forEach((img) => {
      img.addEventListener("click", () => window.open(img.src, "_blank", "noopener"));
      img.addEventListener("error", () => {
        const span = document.createElement("span");
        span.className = "no-photo";
        span.textContent = "链接失效";
        img.replaceWith(span);
      });
    });
  }

  function renderModels() {
    const list = filteredModels();
    const total = (DATA.models || []).length;
    const groups = new Map();
    list.forEach((x) => {
      const g = groupKeyOf(x);
      groups.set(g, (groups.get(g) || 0) + 1);
    });
    const ordered = [...list].sort((a, b) => {
      const ga = groupKeyOf(a);
      const gb = groupKeyOf(b);
      if (ga !== gb) {
        const oa = a.group === "ours" ? -1 : 1;
        const ob = b.group === "ours" ? -1 : 1;
        if (oa !== ob) return oa - ob;
        return ga.localeCompare(gb, "zh-CN");
      }
      return String(a.model || "").localeCompare(String(b.model || ""), "zh-CN");
    });

    $("resultCount").textContent = "共 " + list.length + " / " + total + " 条竞品，分 " + groups.size + " 个厂商";
    $("modelCountPill").textContent = list.length + " 条";
    $("btnToggleGroups").textContent = (groups.size && collapsedGroups.size >= groups.size) ? "全部展开" : "全部收起";
    const b = BANDS.find((x) => x.key === activeBand);
    $("tableScopeHint").textContent = "当前割幅：" + (b ? b.label : "自定义区间") +
      " ｜ 已按厂商分组，点击厂商行可折叠；共 " + total + " 条竞品（原主销 + 扩展已合并）";

    if (!list.length) {
      $("tbody").innerHTML = '<tr class="empty-row"><td colspan="20">没有匹配的机型，请放宽筛选条件。</td></tr>';
      return;
    }

    let lastGroup = null;
    let html = "";
    ordered.forEach((x) => {
      const g = groupKeyOf(x);
      if (g !== lastGroup) {
        const collapsed = collapsedGroups.has(g);
        html += '<tr class="group-row' + (collapsed ? " collapsed" : "") + '" data-group="' + esc(g) + '">' +
          '<td colspan="20"><span class="group-caret">▾</span><strong>' + esc(g) + "</strong>" +
          '<span class="group-count">' + groups.get(g) + " 条</span>" +
          (x.group === "ours" ? '<span class="group-ours">我方</span>' : "") + "</td></tr>";
        lastGroup = g;
      }
      const hidden = collapsedGroups.has(g) ? " group-collapsed" : "";
      const power = fmt(x.powerKw) + " / " + String(fmt(x.powerPs)).replace(/（按[^）]*）/g, "");
      const fourWheel = x.fourWheelDrive || MISSING;
      const sub = x.sourceKind === "others"
        ? '<div class="cell-sub">扩展机型 · ' + esc(x.evidence || "需核实") + "</div>" : "";
      html += '<tr class="' + (x.group === "ours" ? "ours" : "") + hidden + '">' +
        '<td class="col-brand cell-strong" title="' + esc(g) + '"><div class="clamp-2">' + esc(fmt(g)) + "</div>" +
          (x.group === "ours" ? '<div class="cell-sub">我方</div>' : "") + "</td>" +
        '<td class="cell-strong" title="' + esc(fmt(x.model)) + '"><div class="clamp-2">' + esc(fmt(x.model)) + "</div>" +
          sub +
          '<button class="link-btn model-detail" data-id="' + esc(x.id) + '">详情</button></td>' +
        clampCell(fmt(x.dimensions), x.dimensions, 44) +
        '<td class="num">' + esc(fmt(x.mass)) + "</td>" +
        clampCell(fmt(x.engineBrand), x.engineBrand, 60, 3) +
        clampCell(power, power, 30) +
        '<td class="num">' + esc(cutLabel(x)) + "</td>" +
        clampCell(fmt(x.cuttingHeader), x.cuttingHeader, 34) +
        clampCell(fmt(x.feeding), x.feeding, 30) +
        clampCell(fmt(x.kernelProcessor), x.kernelProcessor, 30) +
        clampCell(fmt(x.bin), x.bin, 30) +
        clampCell(fmt(x.guideTire), x.guideTire, 28) +
        clampCell(fmt(x.driveTire), x.driveTire, 28) +
        clampCell(fmt(x.speed), x.speed, 22) +
        clampCell(fourWheel, fourWheel, 18) +
        clampCell(fmt(x.chopLength), x.chopLength, 28) +
        clampCell(fmt(x.price), x.price, 38) +
        "<td>" + photoCell(x, 0) + "</td>" +
        "<td>" + photoCell(x, 1) + "</td>" +
        "<td>" + photoCell(x, 2) + "</td>" +
        "</tr>";
    });
    $("tbody").innerHTML = html;

    $("tbody").querySelectorAll(".group-row").forEach((row) => {
      row.addEventListener("click", () => {
        const g = row.dataset.group;
        if (collapsedGroups.has(g)) collapsedGroups.delete(g);
        else collapsedGroups.add(g);
        renderModels();
      });
    });
    $("tbody").querySelectorAll(".model-detail").forEach((btn) => {
      btn.addEventListener("click", () => openDetail(btn.dataset.id));
    });
    wirePhotos($("tbody"));
  }

  function renderUpdates() {
    $("resultCount").textContent = "共 " + LOGS.length + " 条更新记录";
    if (!LOGS.length) {
      $("logList").innerHTML = '<div class="empty-row">暂无更新日志。</div>';
      return;
    }
    $("logList").innerHTML = LOGS.map((log) => {
      const cls = (log.kind === "web" || log.kind === "bands" || log.kind === "combined") ? "web" : (log.kind === "error" ? "error" : "");
      const lines = log.lines.map((line) => "<li>" + esc(line) + "</li>").join("");
      return '<div class="log-item ' + cls + '">' +
        '<div class="log-time">' + esc(log.runAt || "时间未记录") + "</div>" +
        '<div class="log-title">' + esc(log.title) + "</div>" +
        '<div class="log-body"><ul>' + lines + "</ul></div>" +
        "</div>";
    }).join("");
  }

  function sourceFor(x, keys) {
    const fs = x.fieldSources || {};
    for (const key of keys) {
      if (fs[key] && fs[key].source) return fs[key];
    }
    return null;
  }

  function linkify(text) {
    return String(text || "").split(/(https?:\/\/[^\s；;，,）)]+)/).map((part) => {
      return /^https?:\/\//.test(part)
        ? '<a href="' + esc(part) + '" target="_blank" rel="noopener">' + esc(part) + "</a>"
        : esc(part);
    }).join("");
  }

  function openDetail(id) {
    const x = (DATA.models || []).find((m) => m.id === id);
    if (!x) return;

    $("dBrand").textContent = (x.company || x.brand) + (x.group === "ours" ? " · 我方品牌" : " · 竞品");
    $("dModel").textContent = x.model;
    $("dSub").textContent = "割幅 " + cutLabel(x) + " mm · " +
      (x.sourceKind === "others" ? "扩展机型 · " + (x.evidence || "需核实") + " · " : "") +
      (x.hasMissing ? "含待核实字段" : "参数完整");

    const direct = (x.photos || []).filter(isImageUrl);
    const pages = (x.photos || []).filter((u) => !isImageUrl(u));
    let html = "";

    if (direct.length || pages.length) {
      html += '<div class="section-title">照片 / 图文来源</div><div class="photo-strip">';
      direct.forEach((u) => {
        html += '<img class="detail-photo" src="' + esc(u) + '" alt="' + esc(x.model) + '照片" loading="lazy" data-zoom>';
      });
      pages.forEach((u) => {
        html += '<a class="photo-chip" href="' + esc(u) + '" target="_blank" rel="noopener" title="' + esc(u) + '">' + esc(short(u, 46)) + "</a>";
      });
      html += "</div>";
    }

    html += '<div class="section-title">核心参数与逐字段来源</div>';
    CORE.forEach(([label, prop, keys]) => {
      const value = fmt(x[prop]);
      const fs = sourceFor(x, keys);
      html += '<div class="field"><div class="field-name">' + esc(label) + "</div>" +
        '<div class="field-value' + (isMissing(value) ? " missing" : "") + '">' + esc(value) + "</div>";
      if (fs) {
        html += '<div class="field-src">来源：' + esc(fs.category || "公开信息") + " " + linkify(fs.source) + "</div>";
      }
      html += "</div>";
    });

    if (x.note) {
      html += '<div class="field"><div class="field-name">备注 / 待核实</div><div class="field-value">' + esc(x.note) + "</div></div>";
    }

    const allSources = new Set();
    Object.values(x.fieldSources || {}).forEach((fs) => { if (fs && fs.source) allSources.add(String(fs.source)); });
    (x.photos || []).forEach((u) => allSources.add(String(u)));
    html += '<div class="section-title">全部来源链接</div><div class="field"><div class="field-value">' +
      (allSources.size ? [...allSources].map((u) => linkify(u)).join("<br>") : esc(MISSING)) +
      "</div></div>";

    $("dBody").innerHTML = html;
    wirePhotos($("dBody"));
    $("drawer").classList.remove("hidden");
    $("drawerMask").classList.remove("hidden");
  }

  function closeDrawer() {
    $("drawer").classList.add("hidden");
    $("drawerMask").classList.add("hidden");
  }

  function openModal() {
    $("modalMask").classList.remove("hidden");
    renderDrafts();
  }

  function closeModal() {
    $("modalMask").classList.add("hidden");
    $("formMsg").textContent = "";
  }

  function readForm() {
    const payload = Object.fromEntries(new FormData($("addForm")).entries());
    payload.submittedAt = new Date().toISOString();
    payload.target = "human-submission";
    return payload;
  }

  function submitForm(e) {
    e.preventDefault();
    const form = e.target;
    const payload = readForm();
    if (CFG.formEndpoint) {
      fetch(CFG.formEndpoint, {
        method: "POST",
        headers: { "Accept": "application/json", "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      }).then((r) => {
        if (r.ok) {
          $("formMsg").textContent = "已提交，等待审核合并。";
          form.reset();
        } else {
          saveDraftObj(payload);
          $("formMsg").textContent = "提交失败（" + r.status + "），已存为本地草稿。";
        }
      }).catch(() => {
        saveDraftObj(payload);
        $("formMsg").textContent = "网络错误，已存为本地草稿。";
      });
    } else {
      saveDraftObj(payload);
      $("formMsg").textContent = "未配置表单服务，已存为本地草稿。配置 config.js 的 formEndpoint 后可一键提交。";
      form.reset();
    }
  }

  function saveDraft() {
    saveDraftObj(readForm());
    $("formMsg").textContent = "已存本地草稿。";
  }

  function loadDrafts() {
    try {
      const arr = JSON.parse(localStorage.getItem("yf_drafts") || "[]");
      return Array.isArray(arr) ? arr : [];
    } catch (e) {
      return [];
    }
  }

  function saveDraftObj(obj) {
    const drafts = loadDrafts();
    drafts.push(obj);
    try {
      localStorage.setItem("yf_drafts", JSON.stringify(drafts));
    } catch (e) {
      $("formMsg").textContent = "浏览器禁止本地存储，草稿未能保留。";
      return;
    }
    renderDrafts();
  }

  function renderDrafts() {
    const drafts = loadDrafts();
    $("draftsBox").innerHTML = '<div class="section-title">本地草稿（' + drafts.length + "）</div>" +
      (drafts.length
        ? drafts.map((d, i) => '<div class="draft-item"><span>' + esc(d.brand) + " " + esc(d.model) +
          '</span><button class="link-btn" data-i="' + i + '">删除</button></div>').join("")
        : '<div class="cell-sub">暂无草稿</div>');
    $("draftsBox").querySelectorAll(".link-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const arr = loadDrafts();
        arr.splice(parseInt(btn.dataset.i, 10), 1);
        localStorage.setItem("yf_drafts", JSON.stringify(arr));
        renderDrafts();
      });
    });
  }

  function exportCurrent() {
    let items;
    let name;
    if (view === "updates") {
      items = LOGS;
      name = "updates";
    } else {
      items = filteredModels();
      name = "models";
    }
    const b = BANDS.find((x) => x.key === activeBand);
    const out = {
      exportedAt: new Date().toISOString(),
      scope: DATA.meta.scope || "",
      band: b ? b.label : "自定义区间",
      view: name,
      count: items.length,
      items: items
    };
    const blob = new Blob([JSON.stringify(out, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "青贮竞品_" + name + "_" + new Date().toISOString().slice(0, 10) + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  load();
})();
