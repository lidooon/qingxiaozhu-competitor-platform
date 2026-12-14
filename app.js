/* 竞品信息平台前端逻辑：加载 JSON、筛选、详情、照片、人工添加。 */
(function () {
  "use strict";
  const CFG = window.PLATFORM_CONFIG || {};
  let DATA = { meta: {}, models: [], others: [] };

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
  const isMissing = (s) => String(s ?? "").includes("未公开/需核实");

  async function load() {
    try {
      const res = await fetch(CFG.dataUrl || "data/models.json", { cache: "no-store" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      DATA = await res.json();
      init();
    } catch (e) {
      $("metaLine").textContent = "数据加载失败：" + e.message + "。请通过本地服务器打开（不要直接双击 HTML）。";
    }
  }

  function init() {
    const m = DATA.meta || {};
    $("metaLine").textContent = `${m.scope || ""} ｜ 共 ${m.modelCount || DATA.models.length} 个主销型号、${m.otherCount || DATA.others.length} 条其他合规厂家 ｜ 更新于 ${m.updatedAt || "—"}`;
    $("footNote").textContent = m.disclaimer || "";

    const stats = [
      [m.modelCount || DATA.models.length, "主销型号"],
      [new Set(DATA.models.map(x => x.brand)).size, "品牌/厂商"],
      [DATA.models.filter(x => x.group === "ours").length, "我方型号"],
      [DATA.models.filter(x => x.hasMissing).length, "含待核实字段"]
    ];
    $("stats").innerHTML = stats.map(([n, l]) => `<div class="stat"><b>${n}</b><span>${l}</span></div>`).join("");

    fillSelect("fBrand", [...new Set(DATA.models.map(x => x.brand))].sort());
    fillSelect("fHeader", [...new Set(DATA.models.map(x => x.cuttingHeader).filter(Boolean))].sort());
    fillSelect("fProcessor", [...new Set(DATA.models.map(x => x.kernelProcessor).filter(Boolean))].sort());

    ["search","fBrand","fHeader","fProcessor","fOurs","fComplete","cutMin","cutMax"].forEach(id => {
      $(id).addEventListener("input", render);
    });
    $("btnReset").addEventListener("click", () => {
      $("search").value = ""; $("fBrand").value = ""; $("fHeader").value = ""; $("fProcessor").value = "";
      $("fOurs").checked = false; $("fComplete").checked = false;
      $("cutMin").value = 2600; $("cutMax").value = 3000; render();
    });
    $("btnExport").addEventListener("click", exportJson);
    $("btnOthers").addEventListener("click", toggleOthers);
    $("btnAdd").addEventListener("click", openModal);
    $("btnCloseModal").addEventListener("click", closeModal);
    $("modalMask").addEventListener("click", e => { if (e.target === $("modalMask")) closeModal(); });
    $("btnCloseDrawer").addEventListener("click", closeDrawer);
    $("drawerMask").addEventListener("click", closeDrawer);
    $("addForm").addEventListener("submit", submitForm);
    $("btnDraft").addEventListener("click", saveDraft);
    renderDrafts();
    render();
  }

  function fillSelect(id, values) {
    const el = $(id);
    values.forEach(v => { const o = document.createElement("option"); o.value = v; o.textContent = v; el.appendChild(o); });
  }

  function filtered() {
    const q = $("search").value.trim().toLowerCase();
    const brand = $("fBrand").value, header = $("fHeader").value, proc = $("fProcessor").value;
    const ours = $("fOurs").checked, complete = $("fComplete").checked;
    const lo = parseFloat($("cutMin").value) || 0, hi = parseFloat($("cutMax").value) || 99999;
    return DATA.models.filter(x => {
      if (brand && x.brand !== brand) return false;
      if (header && x.cuttingHeader !== header) return false;
      if (proc && x.kernelProcessor !== proc) return false;
      if (ours && x.group !== "ours") return false;
      if (complete && x.hasMissing) return false;
      if (x.cutWidth != null && (x.cutWidth < lo || x.cutWidth >= hi)) return false;
      if (q) {
        const hay = JSON.stringify(x).toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function render() {
    const list = filtered();
    $("resultCount").textContent = `共 ${list.length} 条结果`;
    $("tbody").innerHTML = list.map(x => {
      const photo = x.photos && x.photos[0]
        ? `<img class="photo-thumb" src="${esc(x.photos[0])}" alt="照片" loading="lazy" onerror="this.style.display='none'">`
        : `<span class="no-photo">无直链</span>`;
      const completeTag = x.hasMissing
        ? `<span class="tag tag-amber">含待核实</span>`
        : `<span class="tag tag-green">完整</span>`;
      const groupTag = x.group === "ours" ? `<span class="tag tag-blue">我方</span>` : "";
      return `<tr class="${x.group === 'ours' ? 'ours' : ''}">
        <td class="cell-strong">${esc(x.brand)} ${groupTag}</td>
        <td>${esc(x.model)}</td>
        <td>${x.cutWidth != null ? esc(x.cutWidth) : esc(x.cutWidthText)}</td>
        <td>${esc(x.engineBrand || "—")}<div class="cell-sub">${esc(x.powerKw || "—")} kW / ${esc(x.powerPs || "—")} Ps</div></td>
        <td>${esc(x.cuttingHeader || "—")}<div class="cell-sub">${esc(x.kernelProcessor || "—")}</div></td>
        <td>${isMissing(x.price) ? `<span class="missing">${esc(x.price)}</span>` : esc(x.price || "—")}</td>
        <td>${photo}</td>
        <td>${completeTag}</td>
        <td><button class="link-btn" data-id="${esc(x.id)}">详情 →</button></td>
      </tr>`;
    }).join("");
    document.querySelectorAll("#tbody .link-btn").forEach(b => b.addEventListener("click", () => openDetail(b.dataset.id)));

    // 其他合规厂家表
    $("tbodyOthers").innerHTML = DATA.others.map(x => `<tr>
      <td>${esc(x.maker)}</td>
      <td class="cell-strong">${esc(x.brand)}<div class="cell-sub">${esc(x.model)}</div></td>
      <td>${esc(x.cutWidthText)}</td>
      <td>${x.needVerify ? `<span class="tag tag-amber">${esc(x.evidence)}</span>` : `<span class="tag tag-green">${esc(x.evidence)}</span>`}</td>
      <td>${esc(x.keyParams)}</td>
      <td>${esc(x.price)}</td>
      <td>${(x.sources || []).slice(0,2).map(u => `<a href="${esc(u)}" target="_blank" rel="noopener">来源</a>`).join(" ")}</td>
    </tr>`).join("");
  }

  function toggleOthers() {
    const a = $("viewModels"), b = $("viewOthers");
    const showingOthers = !b.classList.contains("hidden");
    if (showingOthers) { b.classList.add("hidden"); a.classList.remove("hidden"); $("btnOthers").textContent = "其他合规厂家"; }
    else { a.classList.add("hidden"); b.classList.remove("hidden"); $("btnOthers").textContent = "返回主销型号"; }
  }

  function openDetail(id) {
    const x = DATA.models.find(m => m.id === id);
    if (!x) return;
    $("dBrand").textContent = x.brand + (x.group === "ours" ? " · 我方" : " · 竞品");
    $("dModel").textContent = x.model;

    let html = "";
    if (x.photos && x.photos.length) {
      html += `<div class="section-title">照片</div><div class="photo-strip">` +
        x.photos.map(u => `<img src="${esc(u)}" alt="整机照片" loading="lazy" onerror="this.style.display='none'">`).join("") + `</div>`;
    }
    html += `<div class="section-title">核心参数</div>`;
    const core = [
      ["割幅(mm)", x.cutWidthText], ["工作状态外形尺寸(mm)", x.dimensions], ["整机质量(kg)", x.mass],
      ["发动机品牌", x.engineBrand], ["功率 kW", x.powerKw], ["功率 Ps", x.powerPs],
      ["割台型式", x.cuttingHeader], ["喂入机构型式", x.feeding], ["籽粒破碎机构型式", x.kernelProcessor],
      ["驱动方式", x.drive], ["导向轮轮胎", x.guideTire], ["驱动轮轮胎", x.driveTire],
      ["料仓", x.bin], ["作业速度(km/h)", x.speed], ["设计切断长度(mm)", x.chopLength],
      ["终端参考价格", x.price]
    ];
    core.forEach(([k, v]) => {
      if (!v) v = "未公开/需核实";
      html += `<div class="field"><div class="field-name">${esc(k)}</div><div class="field-value ${isMissing(v) ? 'missing' : ''}">${esc(v)}</div>`;
      const fs = x.fieldSources && x.fieldSources[k];
      if (fs && fs.source) html += `<div class="field-src">来源：${esc(fs.category || "")} ${linkify(fs.source)}</div>`;
      html += `</div>`;
    });
    if (x.note) html += `<div class="field"><div class="field-name">备注 / 待核实</div><div class="field-value">${esc(x.note)}</div></div>`;
    html += `<div class="section-title">全部来源链接</div>`;
    const allSources = new Set();
    Object.values(x.fieldSources || {}).forEach(fs => fs.source && allSources.add(fs.source));
    (x.photos || []).forEach(u => allSources.add(u));
    html += `<div class="field-value">${allSources.size ? [...allSources].map(u => linkify(u)).join("<br>") : "未公开/需核实"}</div>`;

    $("dBody").innerHTML = html;
    $("drawer").classList.remove("hidden");
    $("drawerMask").classList.remove("hidden");
  }

  function linkify(text) {
    return String(text).split(/(https?:\/\/[^\s；;，,）)]+)/).map(part =>
      /^https?:\/\//.test(part) ? `<a href="${esc(part)}" target="_blank" rel="noopener">${esc(part)}</a>` : esc(part)
    ).join("");
  }

  function closeDrawer() { $("drawer").classList.add("hidden"); $("drawerMask").classList.add("hidden"); }
  function openModal() { $("modalMask").classList.remove("hidden"); renderDrafts(); }
  function closeModal() { $("modalMask").classList.add("hidden"); $("formMsg").textContent = ""; }

  function submitForm(e) {
    e.preventDefault();
    const form = e.target;
    const payload = Object.fromEntries(new FormData(form).entries());
    payload.submittedAt = new Date().toISOString();
    payload.target = "human-submission";

    if (CFG.formEndpoint) {
      fetch(CFG.formEndpoint, {
        method: "POST",
        headers: { "Accept": "application/json", "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      }).then(r => {
        $("formMsg").textContent = r.ok ? "已提交，等待审核合并。" : "提交失败（" + r.status + "），已存为本地草稿。";
        if (!r.ok) saveDraftObj(payload);
        form.reset();
      }).catch(() => { $("formMsg").textContent = "网络错误，已存为本地草稿。"; saveDraftObj(payload); });
    } else {
      saveDraftObj(payload);
      $("formMsg").textContent = "未配置表单服务，已存为本地草稿。配置 config.js 的 formEndpoint 后可一键提交。";
      form.reset();
    }
  }

  function saveDraft() {
    const payload = Object.fromEntries(new FormData($("addForm")).entries());
    payload.submittedAt = new Date().toISOString();
    saveDraftObj(payload);
    $("formMsg").textContent = "已存本地草稿。";
  }

  function saveDraftObj(obj) {
    const drafts = JSON.parse(localStorage.getItem("yf_drafts") || "[]");
    drafts.push(obj);
    localStorage.setItem("yf_drafts", JSON.stringify(drafts));
    renderDrafts();
  }

  function renderDrafts() {
    const drafts = JSON.parse(localStorage.getItem("yf_drafts") || "[]");
    $("draftsBox").innerHTML = `<div class="section-title">本地草稿（${drafts.length}）</div>` +
      (drafts.length ? drafts.map((d, i) => `<div class="draft-item"><span>${esc(d.brand)} ${esc(d.model)}</span><button class="link-btn" data-i="${i}">删除</button></div>`).join("")
        : `<div class="cell-sub">暂无草稿</div>`);
    $("draftsBox").querySelectorAll(".link-btn").forEach(b => b.addEventListener("click", () => {
      const arr = JSON.parse(localStorage.getItem("yf_drafts") || "[]");
      arr.splice(parseInt(b.dataset.i, 10), 1);
      localStorage.setItem("yf_drafts", JSON.stringify(arr));
      renderDrafts();
    }));
  }

  function exportJson() {
    const blob = new Blob([JSON.stringify(filtered(), null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "竞品筛选结果.json";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  load();
})();
