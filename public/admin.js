/* The 6th Draft — Founder Admin Console JS */

const fmtUsd = (val) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(Number(val || 0));

const escapeHtml = (str) =>
  String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");

let dashData = null;
let currentCodeText = "";

const toastEl = document.getElementById("toast");
let toastTimer = null;
function showToast(msg, isErr = false) {
  toastEl.textContent = msg;
  toastEl.className = `toast show ${isErr ? "err" : ""}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toastEl.classList.remove("show");
  }, 3200);
}

// ── Auth State & Routing ──────────────────────────────────────────────────

function showView(id) {
  ["authLoading", "authSetupView", "authLoginView", "adminConsole"].forEach((vid) => {
    document.getElementById(vid)?.classList.toggle("hidden", vid !== id);
  });
  document.getElementById("topLogoutBtn")?.classList.toggle("hidden", id !== "adminConsole");
}

async function checkAuthStatus() {
  try {
    const res = await fetch("/api/admin/status");
    const data = await res.json();
    if (data.authenticated) {
      showView("adminConsole");
      await loadDashboard();
    } else if (!data.initialized) {
      showView("authSetupView");
    } else {
      showView("authLoginView");
    }
  } catch (err) {
    showView("authLoginView");
    showToast("Could not connect to backend API.", true);
  }
}

async function safeJson(res) {
  const text = await res.text();
  try {
    return JSON.parse(text);
  } catch {
    return { detail: text.slice(0, 160) || `HTTP ${res.status}` };
  }
}

document.getElementById("setupForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const fb = document.getElementById("setupFeedback");
  fb.className = "form-feedback";
  try {
    const res = await fetch("/api/admin/setup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        full_name: document.getElementById("setup-name").value.trim(),
        email: document.getElementById("setup-email").value.trim(),
        password: document.getElementById("setup-password").value,
      }),
    });
    const data = await safeJson(res);
    if (!res.ok) throw new Error(data.detail || "Setup failed.");
    showToast("Admin account created in SQLite.");
    showView("adminConsole");
    await loadDashboard();
  } catch (err) {
    fb.className = "form-feedback err";
    fb.textContent = err.message;
  }
});

document.getElementById("loginForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const fb = document.getElementById("loginFeedback");
  fb.className = "form-feedback";
  try {
    const res = await fetch("/api/admin/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: document.getElementById("login-email").value.trim(),
        password: document.getElementById("login-password").value,
      }),
    });
    const data = await safeJson(res);
    if (!res.ok) throw new Error(data.detail || "Invalid credentials.");
    showToast("Welcome back, Aditya.");
    showView("adminConsole");
    await loadDashboard();
  } catch (err) {
    fb.className = "form-feedback err";
    fb.textContent = err.message;
  }
});

document.getElementById("topLogoutBtn")?.addEventListener("click", async () => {
  await fetch("/api/admin/logout", { method: "POST" });
  showToast("Signed out.");
  checkAuthStatus();
});

// ── Panel Switching ───────────────────────────────────────────────────────

const panelMeta = {
  overview: ["Command Overview", "Live visibility across Epochgate GPU events, early access leads, and Python 3.14 deployments."],
  leads: ["Early Access Requests", "Review, qualify, or archive leads submitted to SQLite from the landing page."],
  events: ["Governance Checkpoints", "Inspect Stage 1 warnings & classifications, rule on Stage 2 human checkpoints, and track Stage 3 cost impact."],
  code: ["Code, Tech Stack & Deployment", "Python 3.14 runtime status, live source code inspector, Vercel deployment logs, and SQLite query console."],
  settings: ["Founder Credentials", "Manage your admin email, password, and Vercel environment variables."],
};

function switchPanel(panelKey) {
  document.querySelectorAll(".side-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.panel === panelKey);
  });
  document.querySelectorAll(".admin-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `panel-${panelKey}`);
  });
  const [title, sub] = panelMeta[panelKey] || panelMeta.overview;
  document.getElementById("panelTitle").textContent = title;
  document.getElementById("panelSubtitle").textContent = sub;
}

document.querySelectorAll(".side-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchPanel(btn.dataset.panel));
});
document.querySelectorAll("[data-goto]").forEach((btn) => {
  btn.addEventListener("click", () => switchPanel(btn.dataset.goto));
});

// ── Dashboard Rendering ───────────────────────────────────────────────────

function decisionBadge(d) {
  if (d === "terminated") return `<span class="pill pill-low">Terminated</span>`;
  if (d === "kept_running") return `<span class="pill pill-medium">Kept Running</span>`;
  return `<span class="pill pill-high">Pending Gate</span>`;
}

async function loadDashboard() {
  try {
    const res = await fetch("/api/admin/dashboard");
    if (res.status === 401) {
      showView("authLoginView");
      return;
    }
    if (!res.ok) throw new Error("Failed to load dashboard.");
    dashData = await res.json();

    document.getElementById("sideFounderName").textContent = dashData.admin.full_name;
    document.getElementById("sideFounderEmail").textContent = dashData.admin.email;

    const k = dashData.kpis;
    document.getElementById("sideLeadsCount").textContent = String(k.early_access_total);
    document.getElementById("sidePendingCount").textContent = String(k.pending_checkpoints);
    document.getElementById("admKpiLeads").textContent = String(k.early_access_total);
    document.getElementById("admKpiLeadsPending").textContent = `${k.early_access_pending} awaiting review`;
    document.getElementById("admKpiPipeline").textContent = fmtUsd(k.pipeline_gpu_spend_usd);
    document.getElementById("admKpiPending").textContent = String(k.pending_checkpoints);
    document.getElementById("admKpiSaved").textContent = fmtUsd(k.total_avoided_usd);
    document.getElementById("admKpiDisruptable").textContent = `Out of ${fmtUsd(k.total_disruptable_usd)} disruptable`;

    renderOverviewPending(dashData.events);
    renderOverviewLeads(dashData.early_access);
    renderLeadsTable(dashData.early_access);
    renderEventsTable(dashData.events);
    renderTechStack(dashData.tech_stack);
    renderRuntime(dashData.runtime);
    renderCodeFiles(dashData.code_files);
    renderDeployLogs(dashData.deploy_logs);
  } catch (err) {
    showToast(err.message || "Error loading dashboard", true);
  }
}

function renderOverviewPending(events) {
  const tbody = document.getElementById("overviewPendingBody");
  const pending = events.filter((e) => e.checkpoint_decision === "pending");
  if (pending.length === 0) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;padding:22px;color:var(--mint);">All human checkpoints are cleared.</td></tr>`;
    return;
  }
  tbody.innerHTML = pending
    .map(
      (ev) => `
      <tr>
        <td>
          <div class="mono" style="color:var(--text-primary);font-weight:600;">${escapeHtml(ev.event_code)}</div>
          <div style="font-size:0.78rem;color:var(--text-muted);">${escapeHtml(ev.cluster_name)}</div>
        </td>
        <td>
          <span class="pill pill-${escapeHtml(ev.severity)}">${escapeHtml(ev.severity)}</span>
          <strong style="margin-left:6px;color:var(--text-primary);">${escapeHtml(ev.classification)}</strong>
          <div style="font-size:0.8rem;margin-top:4px;max-width:340px;">${escapeHtml(ev.warning_message)}</div>
        </td>
        <td class="mono" style="color:var(--amber);">${fmtUsd(ev.disruptable_cost_usd)}</td>
        <td class="mono" style="color:var(--mint);">${fmtUsd(ev.avoidable_cost_usd)}</td>
        <td>
          <div class="action-row">
            <button type="button" class="btn btn-crimson btn-sm" onclick="decideEvent(${ev.id}, 'terminated')">Terminate</button>
            <button type="button" class="btn btn-mint btn-sm" onclick="decideEvent(${ev.id}, 'kept_running')">Keep</button>
          </div>
        </td>
      </tr>
    `
    )
    .join("");
}

function renderOverviewLeads(leads) {
  const tbody = document.getElementById("overviewLeadsBody");
  const recent = leads.slice(0, 4);
  if (recent.length === 0) {
    tbody.innerHTML = `<tr><td colspan="4" style="text-align:center;padding:20px;">No early access requests yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = recent
    .map(
      (l) => `
      <tr>
        <td>
          <div style="color:var(--text-primary);font-weight:500;">${escapeHtml(l.name)}</div>
          <div class="mono" style="font-size:0.76rem;color:var(--text-muted);">${escapeHtml(l.email)}</div>
        </td>
        <td>
          <div style="color:var(--text-primary);">${escapeHtml(l.company)}</div>
          <div class="mono" style="font-size:0.75rem;color:var(--cyan);">${escapeHtml(l.gpu_fleet)}</div>
        </td>
        <td class="mono">${fmtUsd(l.monthly_spend)}</td>
        <td><span class="pill pill-${l.status === "approved" ? "low" : l.status === "pending" ? "high" : "medium"}">${escapeHtml(l.status)}</span></td>
      </tr>
    `
    )
    .join("");
}

function renderLeadsTable(leads) {
  const tbody = document.getElementById("leadsTableBody");
  if (!leads.length) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;padding:24px;">No leads stored in SQLite yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = leads
    .map(
      (l) => `
      <tr>
        <td>
          <div style="color:var(--text-primary);font-weight:600;">${escapeHtml(l.name)}</div>
          <div class="mono" style="font-size:0.75rem;color:var(--text-muted);">${escapeHtml(l.email)}</div>
        </td>
        <td>
          <div style="color:var(--text-primary);">${escapeHtml(l.company)}</div>
          <div class="mono" style="font-size:0.74rem;color:var(--cyan);">${escapeHtml(l.gpu_fleet)}</div>
        </td>
        <td class="mono">${fmtUsd(l.monthly_spend)}/mo</td>
        <td style="max-width:260px;font-size:0.84rem;">${escapeHtml(l.use_case || "—")}</td>
        <td>
          <select class="status-select" onchange="updateLeadStatus(${l.id}, this.value)">
            ${["pending", "contacted", "approved", "archived"]
              .map((s) => `<option value="${s}" ${l.status === s ? "selected" : ""}>${s}</option>`)
              .join("")}
          </select>
        </td>
        <td>
          <button type="button" class="btn btn-crimson btn-sm" onclick="deleteLead(${l.id})">Delete</button>
        </td>
      </tr>
    `
    )
    .join("");
}

function renderEventsTable(events) {
  const tbody = document.getElementById("eventsTableBody");
  tbody.innerHTML = events
    .map(
      (ev) => `
      <tr>
        <td>
          <div class="mono" style="color:var(--text-primary);font-weight:600;">${escapeHtml(ev.event_code)}</div>
          <div style="font-size:0.82rem;color:var(--text-primary);">${escapeHtml(ev.cluster_name)}</div>
          <div class="mono" style="font-size:0.72rem;color:var(--text-muted);">${escapeHtml(ev.job_name)} · ${escapeHtml(ev.gpu_spec)}</div>
        </td>
        <td style="max-width:300px;">
          <span class="pill pill-${escapeHtml(ev.severity)}">${escapeHtml(ev.severity)}</span>
          <strong style="margin-left:6px;color:var(--text-primary);font-size:0.86rem;">${escapeHtml(ev.classification)}</strong>
          <div style="margin-top:5px;font-size:0.8rem;line-height:1.45;">${escapeHtml(ev.warning_message)}</div>
        </td>
        <td>
          ${decisionBadge(ev.checkpoint_decision)}
          ${ev.decided_by ? `<div class="mono" style="font-size:0.7rem;color:var(--text-muted);margin-top:5px;">by ${escapeHtml(ev.decided_by)}</div>` : ""}
        </td>
        <td class="mono" style="font-size:0.82rem;">
          <div style="color:var(--amber);">D: ${fmtUsd(ev.disruptable_cost_usd)}</div>
          <div style="color:var(--mint);">A: ${fmtUsd(ev.checkpoint_decision === "terminated" ? ev.avoidable_cost_usd : 0)}</div>
        </td>
        <td>
          <div class="action-row">
            <button type="button" class="btn btn-crimson btn-sm" onclick="decideEvent(${ev.id}, 'terminated')">Terminate</button>
            <button type="button" class="btn btn-mint btn-sm" onclick="decideEvent(${ev.id}, 'kept_running')">Keep</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="decideEvent(${ev.id}, 'pending')">Reset</button>
          </div>
        </td>
      </tr>
    `
    )
    .join("");
}

function renderTechStack(stack) {
  const grid = document.getElementById("techStackGrid");
  grid.innerHTML = stack
    .map(
      (item) => `
      <div class="stack-card ${item.name.includes("3.14") ? "highlight" : ""}">
        <span class="stack-layer">${escapeHtml(item.layer)}</span>
        <div class="stack-name">${escapeHtml(item.name)}</div>
        <div class="stack-role">${escapeHtml(item.role)}</div>
      </div>
    `
    )
    .join("");
}

function renderRuntime(rt) {
  const grid = document.getElementById("runtimeGrid");
  const items = [
    ["Target Python Runtime", rt.target_python],
    ["Active Interpreter", rt.active_python],
    ["SQLite Version", `SQLite ${rt.sqlite_version}`],
    ["Database File", rt.db_path],
    ["DB Size", `${rt.db_size_kb} KB`],
    ["Deployment Target", rt.is_vercel ? `Vercel (${rt.vercel_env})` : "Local Uvicorn Dev"],
  ];
  grid.innerHTML = items
    .map(
      ([lbl, val]) => `
      <div class="runtime-item">
        <div class="r-lbl">${escapeHtml(lbl)}</div>
        <div class="r-val">${escapeHtml(val)}</div>
      </div>
    `
    )
    .join("");
}

function renderCodeFiles(files) {
  const list = document.getElementById("codeFileList");
  list.innerHTML = files
    .map(
      (f, idx) => `
      <button type="button" class="code-file-btn ${idx === 0 ? "active" : ""}" data-file="${escapeHtml(f.filename)}">
        <strong>${escapeHtml(f.filename)}</strong>
        <span>${escapeHtml(f.description)}</span>
      </button>
    `
    )
    .join("");

  list.querySelectorAll(".code-file-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      list.querySelectorAll(".code-file-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      loadCodeFile(btn.dataset.file);
    });
  });

  if (files.length > 0) loadCodeFile(files[0].filename);
}

async function loadCodeFile(filename) {
  try {
    const res = await fetch(`/api/admin/code/${encodeURIComponent(filename)}`);
    if (!res.ok) throw new Error("Failed to load file.");
    const d = await res.json();
    currentCodeText = d.content;
    document.getElementById("codeViewerTitle").textContent = d.filename;
    document.getElementById("codeViewerMeta").textContent = `${d.lines} lines · ${d.description}`;
    document.getElementById("codeViewerPre").textContent = d.content;
  } catch (err) {
    showToast(err.message, true);
  }
}

document.getElementById("copyCodeBtn")?.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(currentCodeText);
    showToast("Code copied to clipboard.");
  } catch {
    showToast("Copy blocked by browser permissions.", true);
  }
});

function renderDeployLogs(logs) {
  const tbody = document.getElementById("deployLogsBody");
  tbody.innerHTML = logs
    .map(
      (l) => `
      <tr>
        <td class="mono" style="color:var(--cyan);font-weight:600;">${escapeHtml(l.commit_ref)}</td>
        <td><span class="pill pill-low">${escapeHtml(l.environment)}</span></td>
        <td class="mono" style="font-size:0.78rem;">${escapeHtml(l.runtime)}</td>
        <td style="font-size:0.86rem;">${escapeHtml(l.message)}</td>
        <td class="mono" style="font-size:0.74rem;color:var(--text-muted);white-space:nowrap;">${escapeHtml(l.created_at)}</td>
      </tr>
    `
    )
    .join("");
}

// ── Admin Actions ─────────────────────────────────────────────────────────

window.updateLeadStatus = async (id, status) => {
  try {
    const res = await fetch(`/api/admin/early-access/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    if (!res.ok) throw new Error("Failed to update status.");
    showToast(`Lead #${id} marked as ${status}.`);
    await loadDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
};

window.deleteLead = async (id) => {
  if (!confirm(`Delete early access lead #${id} from SQLite?`)) return;
  try {
    const res = await fetch(`/api/admin/early-access/${id}`, { method: "DELETE" });
    if (!res.ok) throw new Error("Failed to delete lead.");
    showToast(`Lead #${id} deleted.`);
    await loadDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
};

window.decideEvent = async (id, decision) => {
  try {
    const res = await fetch(`/api/admin/events/${id}/checkpoint`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision }),
    });
    if (!res.ok) throw new Error("Checkpoint update failed.");
    showToast(`Checkpoint ruling saved: ${decision.replace("_", " ")}.`);
    await loadDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
};

document.getElementById("newEventForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const payload = {
      cluster_name: document.getElementById("ev-cluster").value.trim(),
      job_name: document.getElementById("ev-job").value.trim(),
      gpu_spec: document.getElementById("ev-gpu").value.trim(),
      severity: document.getElementById("ev-severity").value,
      classification: document.getElementById("ev-class").value.trim(),
      warning_message: document.getElementById("ev-warning").value.trim(),
      disruptable_cost_usd: Number(document.getElementById("ev-disruptable").value),
      avoidable_cost_usd: Number(document.getElementById("ev-avoidable").value),
    };
    const res = await fetch("/api/admin/events", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not create event.");
    showToast(`Event ${data.event.event_code} logged to SQLite.`);
    e.target.reset();
    document.getElementById("ev-gpu").value = "8x NVIDIA H100 80GB SXM";
    document.getElementById("ev-disruptable").value = "960";
    document.getElementById("ev-avoidable").value = "820";
    await loadDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
});

// SQLite Read-Only Query Console
document.querySelectorAll(".sql-presets .tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.getElementById("sqlInput").value = btn.dataset.sql;
    runSqlQuery();
  });
});

async function runSqlQuery() {
  const query = document.getElementById("sqlInput").value.trim();
  const meta = document.getElementById("sqlMeta");
  const wrap = document.getElementById("sqlResultsWrap");
  meta.textContent = "Running…";
  try {
    const res = await fetch("/api/admin/sql", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "SQL error.");
    meta.textContent = `${data.row_count} rows · ${data.elapsed_ms} ms`;
    if (!data.columns.length) {
      wrap.innerHTML = `<div class="mono" style="color:var(--text-muted);font-size:0.82rem;">Query returned no columns.</div>`;
      return;
    }
    wrap.innerHTML = `
      <table class="data-table">
        <thead><tr>${data.columns.map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr></thead>
        <tbody>
          ${data.rows
            .map(
              (r) =>
                `<tr>${r
                  .map((v) => `<td class="mono" style="font-size:0.78rem;max-width:340px;word-break:break-word;">${escapeHtml(v)}</td>`)
                  .join("")}</tr>`
            )
            .join("")}
        </tbody>
      </table>
    `;
  } catch (err) {
    meta.textContent = "";
    wrap.innerHTML = `<div class="form-feedback err" style="display:block;">${escapeHtml(err.message)}</div>`;
  }
}

document.getElementById("runSqlBtn")?.addEventListener("click", runSqlQuery);

document.getElementById("deployLogForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await fetch("/api/admin/deploy-logs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        commit_ref: document.getElementById("dl-ref").value.trim(),
        environment: document.getElementById("dl-env").value,
        message: document.getElementById("dl-msg").value.trim(),
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed to add log.");
    document.getElementById("dl-msg").value = "";
    showToast("Deployment log saved to SQLite.");
    await loadDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById("updateAccountForm")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const fb = document.getElementById("accountFeedback");
  fb.className = "form-feedback";
  const newEmail = document.getElementById("acc-email").value.trim();
  const newPassword = document.getElementById("acc-password").value;
  try {
    const res = await fetch("/api/admin/account", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        current_password: document.getElementById("acc-current").value,
        new_email: newEmail || null,
        new_password: newPassword || null,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not update account.");
    fb.className = "form-feedback ok";
    fb.textContent = data.message;
    e.target.reset();
    await loadDashboard();
  } catch (err) {
    fb.className = "form-feedback err";
    fb.textContent = err.message;
  }
});

document.getElementById("refreshDashboardBtn")?.addEventListener("click", () => {
  loadDashboard();
  showToast("Refreshed from SQLite.");
});

document.getElementById("healthPingBtn")?.addEventListener("click", async () => {
  try {
    const res = await fetch("/api/health");
    const d = await res.json();
    showToast(`Healthy · Active Python ${d.runtime_python_active} (Target ${d.target_python_runtime}) · SQLite ${d.sqlite_version}`);
  } catch {
    showToast("Health check failed.", true);
  }
});

// Init
checkAuthStatus();
