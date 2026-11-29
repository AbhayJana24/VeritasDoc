/**
 * VeritasDoc User-Friendly Frontend Controller
 * Features:
 * - 1-click visual Scenario Cards
 * - Plain-English Executive Summary Banner
 * - Numbered Callout Pins (#1, #2) syncing Document Canvas <-> Issue Cards
 * - Side-by-Side Forgery X-Ray comparison & Multi-Document Viewer (Invoice, PO, Contract)
 */

const state = {
  scenarios: [],
  currentScenarioId: "case_02_rate_and_po_overbilling",
  canvasMode: "grounded", // "grounded" | "compare" | "po" | "contract"
  zoomLevel: 1.0,
  auditData: null,
};

const SCENARIO_META = {
  case_01_compliant: {
    shortTitle: "Clean Approved Invoice",
    badge: "✅ Safe to Pay",
    tag: "All checks pass",
  },
  case_02_rate_and_po_overbilling: {
    shortTitle: "Rate & Quantity Overcharge",
    badge: "🛑 Save $4,200",
    tag: "Contract & PO mismatch",
  },
  case_03_visual_forgery_splice: {
    shortTitle: "Photoshop Tampered PDF",
    badge: "🔍 Forged Total",
    tag: "Pixel & font splice",
  },
  case_04_clause_and_tax_violation: {
    shortTitle: "Hidden Clause Violations",
    badge: "⚖️ Legal Conflict",
    tag: "Net-15 & 4.5% late fee",
  },
  case_05_math_and_phantom_item: {
    shortTitle: "Unapproved Item & Math",
    badge: "➕ Phantom SKU",
    tag: "$4,700 unapproved charge",
  },
  case_06_split_invoice_smurfing: {
    shortTitle: "Split-Billing Evasion",
    badge: "✂️ Threshold Bypass",
    tag: "Two bills evade $25k cap",
  },
};

const FRIENDLY_CATEGORY_NAMES = {
  RATE_CARD_OVERBILLING: "Unit Price Higher Than Contract",
  PO_QUANTITY_MISMATCH: "Quantity Exceeds Purchase Order",
  UNAPPROVED_LINE_ITEM: "Unapproved Item (Not on PO)",
  VISUAL_FORGERY: "Visual Pixel / Font Tampering",
  METADATA_TAMPERING: "Edited in Image/PDF Software",
  MATH_ERROR: "Invoice Calculation Error",
  PAYMENT_TERMS_VIOLATION: "Early Payment Demand Conflict",
  LATE_FEE_CLAUSE_VIOLATION: "Excessive Late Fee Penalty",
  TAX_SURCHARGE_VIOLATION: "Tax Rate Exceeds Contract Cap",
  SPLIT_INVOICE_EVASION: "Split Billing to Bypass Approval Limit",
  DUPLICATE_INVOICE: "Duplicate Invoice Submission",
};

document.addEventListener("DOMContentLoaded", async () => {
  initNavigation();
  initThemeToggle();
  initSettingsDrawer();
  initCanvasControls();
  initZoomControls();
  initDetailTabs();
  initUploadForm();

  await loadScenarios();
  await runScenarioAudit();
  await loadBenchmarkData();
});

/* --------------------------------------------------------------------------
   Navigation, Theme & Settings Drawer
   -------------------------------------------------------------------------- */
function initNavigation() {
  const navBtns = document.querySelectorAll(".nav-tab");
  navBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      navBtns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");

      const view = btn.dataset.view;
      document.querySelectorAll(".view-container").forEach((v) => v.classList.remove("active"));
      document.getElementById(`view-${view}`).classList.add("active");
    });
  });
}

function initThemeToggle() {
  const btn = document.getElementById("themeToggle");
  const label = document.getElementById("themeLabel");
  btn.addEventListener("click", () => {
    const html = document.documentElement;
    const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
    html.setAttribute("data-theme", next);
    label.textContent = next === "dark" ? "Light Mode" : "Dark Mode";
  });
}

function initSettingsDrawer() {
  const btn = document.getElementById("settingsToggleBtn");
  const drawer = document.getElementById("settingsDrawer");
  btn.addEventListener("click", () => {
    drawer.classList.toggle("hidden");
  });
}

/* --------------------------------------------------------------------------
   Scenario Cards Strip & Audit Trigger
   -------------------------------------------------------------------------- */
async function loadScenarios() {
  const res = await fetch("/api/scenarios");
  state.scenarios = await res.json();

  const select = document.getElementById("scenarioSelect");
  select.innerHTML = "";
  state.scenarios.forEach((sc) => {
    const opt = document.createElement("option");
    opt.value = sc.id;
    opt.textContent = sc.name;
    if (sc.id === state.currentScenarioId) opt.selected = true;
    select.appendChild(opt);
  });

  renderScenarioCards();
  updateScenarioBrief();

  select.addEventListener("change", () => {
    state.currentScenarioId = select.value;
    renderScenarioCards();
    updateScenarioBrief();
    runScenarioAudit();
  });

  ["ragModeSelect", "toggleForensics", "toggleMath", "toggleRag"].forEach((id) => {
    document.getElementById(id).addEventListener("change", () => runScenarioAudit());
  });
}

function renderScenarioCards() {
  const track = document.getElementById("scenarioCardsTrack");
  track.innerHTML = "";

  state.scenarios.forEach((sc, idx) => {
    const meta = SCENARIO_META[sc.id] || {
      shortTitle: sc.name,
      badge: `Case ${idx + 1}`,
      tag: "",
    };

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `scenario-pill-card ${sc.id === state.currentScenarioId ? "active" : ""}`;
    btn.innerHTML = `
      <div class="sc-card-top">
        <span>Case ${idx + 1}</span>
        <span>${meta.badge}</span>
      </div>
      <div class="sc-card-title">${meta.shortTitle}</div>
      <div class="sc-card-tag">${meta.tag}</div>
    `;

    btn.addEventListener("click", () => {
      state.currentScenarioId = sc.id;
      document.getElementById("scenarioSelect").value = sc.id;
      renderScenarioCards();
      updateScenarioBrief();
      runScenarioAudit();
    });

    track.appendChild(btn);
  });
}

function updateScenarioBrief() {
  const sc = state.scenarios.find((s) => s.id === state.currentScenarioId);
  document.getElementById("scenarioBrief").textContent = sc ? sc.description : "";
}

async function runScenarioAudit() {
  const payload = {
    scenario_id: state.currentScenarioId,
    rag_mode: document.getElementById("ragModeSelect").value,
    enable_forensics: document.getElementById("toggleForensics").checked,
    enable_math: document.getElementById("toggleMath").checked,
    enable_rag: document.getElementById("toggleRag").checked,
  };

  const res = await fetch("/api/audit/scenario", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  state.auditData = await res.json();
  renderWorkbench();
}

/* --------------------------------------------------------------------------
   Workbench & Plain-English Summary Rendering
   -------------------------------------------------------------------------- */
function fmtUSD(num) {
  return "$" + Number(num || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function buildPlainEnglishSummary(report, invoice) {
  const count = report.findings.length;
  if (count === 0) {
    return {
      verdictLabel: "APPROVED · SAFE TO PAY",
      headline: `All checks passed — Authorize payment of ${fmtUSD(report.total_verified_usd)}`,
      subtext: `Invoice ${invoice.invoice_number} matches your Purchase Order quantities, obeys Master Contract rate caps, and passed visual forgery scans.`,
      bannerClass: "banner-approved",
      dotClass: "approved",
    };
  }

  const friendlyTypes = [...new Set(report.findings.map((f) => FRIENDLY_CATEGORY_NAMES[f.category] || f.category))];
  const savingsText =
    report.total_discrepancy_usd > 0
      ? `Preventing ${fmtUSD(report.total_discrepancy_usd)} in overcharges`
      : `Contract policy conflict requires correction`;

  if (report.overall_status === "REJECTED_CRITICAL") {
    return {
      verdictLabel: "HOLD PAYMENT · CRITICAL ISSUE",
      headline: `${count} compliance ${count === 1 ? "issue" : "issues"} detected — ${savingsText}`,
      subtext: `Detected: ${friendlyTypes.join(" · ")}. Click any numbered issue on the right to see the exact location on the invoice.`,
      bannerClass: "banner-rejected",
      dotClass: "rejected",
    };
  }

  return {
    verdictLabel: "NEEDS REVIEW · POLICY CONFLICT",
    headline: `${count} contract ${count === 1 ? "discrepancy" : "discrepancies"} flagged for review`,
    subtext: `Detected: ${friendlyTypes.join(" · ")}. Review the contract clause comparison on the right before approving.`,
    bannerClass: "banner-flagged",
    dotClass: "flagged",
  };
}

function renderWorkbench() {
  const data = state.auditData;
  if (!data) return;

  const { report, invoice } = data;
  const summary = buildPlainEnglishSummary(report, invoice);

  // 1. Plain-English Executive Banner
  const bannerEl = document.getElementById("executiveBanner");
  bannerEl.className = `executive-banner ${summary.bannerClass}`;
  document.getElementById("statusDot").className = `status-dot ${summary.dotClass}`;
  document.getElementById("metricStatus").textContent = summary.verdictLabel;
  document.getElementById("execHeadline").textContent = summary.headline;
  document.getElementById("execPlainSummary").textContent = summary.subtext;

  document.getElementById("metricBilled").textContent = fmtUSD(report.total_billed_usd);
  document.getElementById("metricVerified").textContent = fmtUSD(report.total_verified_usd);
  document.getElementById("metricDiscrepancy").textContent = fmtUSD(report.total_discrepancy_usd);
  document.getElementById("metricRisk").textContent = `${report.risk_score.toFixed(0)} / 100`;
  document.getElementById("metricForgery").textContent = `${(report.forensics.overall_forgery_probability * 100).toFixed(0)}%`;

  document.getElementById("docMetaSubtitle").textContent =
    `${invoice.invoice_number} · PO ${invoice.po_number} · MSA ${invoice.contract_id}`;

  document.getElementById("forensicsQuickStats").textContent =
    `ELA Anomaly: ${report.forensics.ela_max_zscore}σ · Metadata Alerts: ${report.forensics.metadata_flags.length}`;

  // 2. Render Document Viewer & Numbered Pins
  renderCanvas();

  // 3. Render Friendly Findings Cards
  renderFindings(report.findings);

  // 4. Render 3-Way Match Table
  renderThreeWayMatrix(data.three_way_matrix);

  // 5. Render Contract RAG & Entailment
  renderContractRag(report.retrieved_clauses);

  // 6. Render Forensics Trace
  renderForensicsTrace(report.forensics);

  // 7. Canonical JSON
  const jsonStr = JSON.stringify(report, null, 2);
  document.getElementById("jsonViewer").textContent = jsonStr;
  document.getElementById("downloadJsonBtn").onclick = () => {
    const blob = new Blob([jsonStr], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `veritas_audit_${invoice.invoice_number}.json`;
    a.click();
  };
}

/* --------------------------------------------------------------------------
   Multi-Document Canvas, Side-by-Side Forgery X-Ray & Zoom
   -------------------------------------------------------------------------- */
function initCanvasControls() {
  const btns = document.querySelectorAll("#canvasModeGroup .seg-btn");
  btns.forEach((btn) => {
    btn.addEventListener("click", () => {
      btns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.canvasMode = btn.dataset.canvas;
      renderCanvas();
    });
  });
}

function initZoomControls() {
  const updateZoom = () => {
    document.getElementById("zoomLabel").textContent = `${Math.round(state.zoomLevel * 100)}%`;
    document.getElementById("canvasWrapper").style.transform = `scale(${state.zoomLevel})`;
  };
  document.getElementById("zoomInBtn").addEventListener("click", () => {
    state.zoomLevel = Math.min(1.5, state.zoomLevel + 0.15);
    updateZoom();
  });
  document.getElementById("zoomOutBtn").addEventListener("click", () => {
    state.zoomLevel = Math.max(0.7, state.zoomLevel - 0.15);
    updateZoom();
  });
}

function renderCanvas() {
  const data = state.auditData;
  if (!data) return;

  const singleWrapper = document.getElementById("canvasWrapper");
  const compareWrapper = document.getElementById("compareWrapper");
  const helperText = document.getElementById("canvasHelperText");
  const imgEl = document.getElementById("docImage");
  const svgEl = document.getElementById("bboxOverlay");
  const { width, height } = data.image_dimensions;

  if (state.canvasMode === "compare") {
    singleWrapper.classList.add("hidden");
    compareWrapper.classList.remove("hidden");
    document.getElementById("compareOrigImg").src = `data:image/png;base64,${data.images.invoice_b64}`;
    document.getElementById("compareElaImg").src = `data:image/png;base64,${data.images.ela_b64}`;
    helperText.textContent =
      "🔍 Side-by-Side Forgery X-Ray: Bright glowing boxes on the right indicate spliced pixels or altered numbers.";
    return;
  }

  singleWrapper.classList.remove("hidden");
  compareWrapper.classList.add("hidden");

  if (state.canvasMode === "po" && data.images.po_b64) {
    imgEl.src = `data:image/png;base64,${data.images.po_b64}`;
    svgEl.innerHTML = "";
    helperText.textContent = "📋 Viewing Authorized Purchase Order (PO) — Shows the approved items and quantities.";
    return;
  }

  if (state.canvasMode === "contract" && data.images.contract_b64) {
    imgEl.src = `data:image/png;base64,${data.images.contract_b64}`;
    svgEl.innerHTML = "";
    helperText.textContent = "⚖️ Viewing Master Service Agreement (MSA) — Shows rate card caps and governing payment clauses.";
    return;
  }

  // Default: Grounded Invoice view with numbered callout pins
  imgEl.src = `data:image/png;base64,${data.images.invoice_b64}`;
  helperText.textContent =
    "💡 Tip: Hover or click any numbered pin (#1, #2) on the invoice—or click 'Highlight on Invoice' on any issue card.";

  svgEl.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svgEl.innerHTML = "";

  data.report.findings.forEach((f, idx) => {
    if (!f.invoice_bbox) return;
    const b = f.invoice_bbox;
    const pad = 6;
    const x = Math.max(0, b.x0 - pad);
    const y = Math.max(0, b.y0 - pad);
    const w = Math.max(24, Math.min(width - x, b.x1 - b.x0 + pad * 2));
    const h = Math.max(20, Math.min(height - y, b.y1 - b.y0 + pad * 2));

    const group = document.createElementNS("http://www.w3.org/2000/svg", "g");
    group.dataset.findingId = f.finding_id;

    const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    rect.setAttribute("x", x);
    rect.setAttribute("y", y);
    rect.setAttribute("width", w);
    rect.setAttribute("height", h);
    rect.setAttribute("rx", "4");
    rect.setAttribute("class", `bbox-rect ${f.severity}`);
    rect.dataset.findingId = f.finding_id;

    // Numbered callout badge (#1, #2...) at the top-left of the bounding box
    const badgeW = 44;
    const badgeH = 28;
    const badgeX = Math.max(0, x - badgeW - 4);
    const badgeY = y;

    const badgeBg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    badgeBg.setAttribute("x", badgeX);
    badgeBg.setAttribute("y", badgeY);
    badgeBg.setAttribute("width", badgeW);
    badgeBg.setAttribute("height", badgeH);
    badgeBg.setAttribute("rx", "5");
    badgeBg.setAttribute("class", "bbox-badge-bg");

    const badgeTxt = document.createElementNS("http://www.w3.org/2000/svg", "text");
    badgeTxt.setAttribute("x", badgeX + badgeW / 2);
    badgeTxt.setAttribute("y", badgeY + 20);
    badgeTxt.setAttribute("text-anchor", "middle");
    badgeTxt.setAttribute("class", "bbox-badge-text");
    badgeTxt.textContent = `#${idx + 1}`;

    [rect, badgeBg, badgeTxt].forEach((el) => {
      el.addEventListener("mouseenter", () => highlightFinding(f.finding_id, true));
      el.addEventListener("mouseleave", () => highlightFinding(f.finding_id, false));
      el.addEventListener("click", () => scrollToFinding(f.finding_id));
    });

    group.appendChild(rect);
    group.appendChild(badgeBg);
    group.appendChild(badgeTxt);
    svgEl.appendChild(group);
  });
}

function renderFindings(findings) {
  document.getElementById("findingCountBadge").textContent = findings.length;
  const container = document.getElementById("findingsList");
  container.innerHTML = "";

  if (findings.length === 0) {
    container.innerHTML = `
      <div class="empty-state">
        ✅ No issues found! This invoice matches the Purchase Order, obeys all Master Contract pricing and payment rules, and passed visual forgery checks.
      </div>`;
    return;
  }

  findings.forEach((f, idx) => {
    const card = document.createElement("div");
    card.className = "finding-card";
    card.id = `card-${f.finding_id}`;

    const friendlyCategory = FRIENDLY_CATEGORY_NAMES[f.category] || f.category;
    const isForgery = f.category === "VISUAL_FORGERY" || f.category === "METADATA_TAMPERING";
    const actionBtnLabel = isForgery ? "🔍 View Forgery X-Ray" : "🎯 Highlight on Invoice";

    card.innerHTML = `
      <div class="finding-top">
        <div class="finding-badges">
          <span class="issue-num-badge">Issue #${idx + 1}</span>
          <span class="sev-pill ${f.severity}">${f.severity}</span>
          <span class="friendly-cat-tag">${friendlyCategory}</span>
        </div>
        <span class="finding-impact">${f.financial_impact_usd > 0 ? "Overcharge: " + fmtUSD(f.financial_impact_usd) : "Contract Conflict"}</span>
      </div>
      <div class="finding-title">${f.title}</div>
      <div class="finding-desc">${f.description}</div>
      <div class="evidence-grid">
        <div class="ev-box ev-wrong">
          <span class="ev-box-label">❌ What Vendor Billed on Invoice</span>
          <span class="mono">${f.invoice_evidence}</span>
        </div>
        <div class="ev-box ev-right">
          <span class="ev-box-label">✅ What You Agreed To (Contract / PO)</span>
          <span class="mono">${f.reference_evidence}</span>
        </div>
      </div>
      <div class="card-action-row">
        <button type="button" class="locate-btn">${actionBtnLabel}</button>
      </div>
    `;

    card.addEventListener("mouseenter", () => highlightFinding(f.finding_id, true));
    card.addEventListener("mouseleave", () => highlightFinding(f.finding_id, false));

    card.querySelector(".locate-btn").addEventListener("click", (e) => {
      e.stopPropagation();
      if (isForgery) {
        document.querySelector('#canvasModeGroup .seg-btn[data-canvas="compare"]').click();
      } else {
        document.querySelector('#canvasModeGroup .seg-btn[data-canvas="grounded"]').click();
        highlightFinding(f.finding_id, true);
      }
    });

    container.appendChild(card);
  });
}

function highlightFinding(findingId, active) {
  const card = document.getElementById(`card-${findingId}`);
  if (card) card.classList.toggle("active-card", active);

  document.querySelectorAll(`.bbox-rect[data-finding-id="${findingId}"]`).forEach((r) => {
    r.classList.toggle("active-highlight", active);
  });
}

function scrollToFinding(findingId) {
  const card = document.getElementById(`card-${findingId}`);
  if (card) {
    document.querySelector('#detailTabGroup .seg-btn[data-tab="findings"]').click();
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
    highlightFinding(findingId, true);
  }
}

function renderThreeWayMatrix(rows) {
  const tbody = document.querySelector("#matrixTable tbody");
  tbody.innerHTML = "";
  rows.forEach((r) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td class="mono">${r.sku}</td>
      <td>${r.description}</td>
      <td class="num">${r.msa_cap !== null ? fmtUSD(r.msa_cap) : "Not in Contract"}</td>
      <td class="num">${r.po_qty !== null ? r.po_qty : "Not on PO"}</td>
      <td class="num">${r.inv_qty}</td>
      <td class="num">${fmtUSD(r.unit_price)}</td>
      <td class="num">${fmtUSD(r.line_total)}</td>
      <td><span class="verdict-chip ${r.is_compliant ? "ok" : "warn"}">${r.is_compliant ? "✓ Matches" : "⚠ " + r.verdict}</span></td>
    `;
    tbody.appendChild(tr);
  });
}

function renderContractRag(clauses) {
  const container = document.getElementById("ragList");
  container.innerHTML = "";

  if (!clauses || clauses.length === 0) {
    container.innerHTML = `<div class="muted-small">Contract Clause Reader is currently turned off in AI Settings.</div>`;
    return;
  }

  clauses.forEach((c) => {
    const div = document.createElement("div");
    div.className = "rag-card";
    div.innerHTML = `
      <div class="rag-header">
        <span>📜 ${c.clause_id} — ${c.category}</span>
        <span class="mono muted-small">Checked against: "${c.query}"</span>
      </div>
      <div class="finding-desc" style="margin-bottom:0">${c.text}</div>
    `;
    container.appendChild(div);
  });
}

function renderForensicsTrace(forensics) {
  const box = document.getElementById("forensicsDetailBox");
  const flagsHtml = forensics.metadata_flags.length
    ? forensics.metadata_flags.map((m) => `<li>⚠️ ${m}</li>`).join("")
    : "<li>✅ Clean digital signature — No Photoshop or PDF editor tampering found in file metadata.</li>";

  const regionsHtml = forensics.suspicious_regions.length
    ? forensics.suspicious_regions
        .map((r) => `<li>🚨 <b>[${r.method}]</b> (Anomaly Score: ${r.anomaly_score}) — ${r.description}</li>`)
        .join("")
    : "<li>✅ Uniform pixel compression — No spliced numbers or mismatched fonts detected.</li>";

  box.innerHTML = `
    <div class="rag-card" style="margin-bottom:12px">
      <div class="rag-header">
        <span>1. PDF File Metadata &amp; Software History</span>
        <span class="mono">${forensics.metadata_flags.length} alerts</span>
      </div>
      <ul style="padding-left:18px;font-size:12.5px;color:var(--text-secondary)">${flagsHtml}</ul>
    </div>
    <div class="rag-card">
      <div class="rag-header">
        <span>2. Visual Pixel &amp; Font Tampering Scan (Error Level Analysis)</span>
        <span class="mono">Max Anomaly: ${forensics.ela_max_zscore}σ</span>
      </div>
      <ul style="padding-left:18px;font-size:12.5px;color:var(--text-secondary)">${regionsHtml}</ul>
    </div>
  `;
}

function initDetailTabs() {
  const btns = document.querySelectorAll("#detailTabGroup .seg-btn");
  btns.forEach((btn) => {
    btn.addEventListener("click", () => {
      btns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const tab = btn.dataset.tab;
      document.querySelectorAll(".subtab").forEach((s) => s.classList.remove("active"));
      document.getElementById(`tab-${tab}`).classList.add("active");
    });
  });
}

/* --------------------------------------------------------------------------
   Benchmark & Custom Upload
   -------------------------------------------------------------------------- */
async function loadBenchmarkData() {
  const res = await fetch("/api/benchmark");
  if (!res.ok) return;
  const data = await res.json();

  const tbody = document.querySelector("#ablationTable tbody");
  tbody.innerHTML = "";
  data.ablation_results.forEach((r) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td style="font-weight:600">${r.configuration}</td>
      <td class="num">${(r.precision * 100).toFixed(1)}%</td>
      <td class="num">${(r.recall * 100).toFixed(1)}%</td>
      <td class="num" style="font-weight:700">${(r.f1_score * 100).toFixed(1)}%</td>
      <td class="num">${(r.exact_triplet_accuracy * 100).toFixed(1)}%</td>
      <td class="num">${r.forgery_roc_auc.toFixed(3)}</td>
      <td class="num">${r.avg_latency_ms.toFixed(1)} ms</td>
    `;
    tbody.appendChild(tr);
  });

  const catContainer = document.getElementById("categoryBars");
  catContainer.innerHTML = "";
  data.full_system_per_category.forEach((c) => {
    const pct = (c.f1 * 100).toFixed(0);
    const friendlyName = FRIENDLY_CATEGORY_NAMES[c.category] || c.category;
    const div = document.createElement("div");
    div.className = "cat-metric-card";
    div.innerHTML = `
      <div class="cat-metric-top">
        <span>${friendlyName}</span>
        <span class="mono">F1: ${pct}%</span>
      </div>
      <div class="bar-track">
        <div class="bar-fill" style="width:${pct}%"></div>
      </div>
    `;
    catContainer.appendChild(div);
  });
}

function initUploadForm() {
  const bindFileLabel = (inputId, labelId) => {
    const input = document.getElementById(inputId);
    const label = document.getElementById(labelId);
    if (!input || !label) return;
    input.addEventListener("change", () => {
      label.textContent = input.files.length ? `✓ ${input.files[0].name}` : "No file chosen";
    });
  };
  bindFileLabel("fileContract", "nameContract");
  bindFileLabel("filePo", "namePo");
  bindFileLabel("fileInv", "nameInv");

  const form = document.getElementById("uploadForm");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const submitBtn = document.getElementById("uploadSubmitBtn");
    submitBtn.textContent = "⏳ Auditing Documents...";

    const formData = new FormData(form);
    formData.append("rag_mode", document.getElementById("ragModeSelect").value);
    formData.append("enable_forensics", document.getElementById("toggleForensics").checked);
    formData.append("enable_math", document.getElementById("toggleMath").checked);
    formData.append("enable_rag", document.getElementById("toggleRag").checked);

    const res = await fetch("/api/audit/upload", {
      method: "POST",
      body: formData,
    });
    submitBtn.textContent = "🔍 Run Full AI Compliance & Forgery Audit";

    if (res.ok) {
      state.auditData = await res.json();
      renderWorkbench();
      document.querySelector('.nav-tab[data-view="workbench"]').click();
    }
  });
}
