/* The 6th Draft — Public Site Interactions */

const fmtUsd = (val) => {
  const num = Number(val || 0);
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(num);
};

const escapeHtml = (str) =>
  String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");

// Subtle parallax drift on neon background logo
const neonBg = document.getElementById("neonBgLogo");
if (neonBg) {
  let ticking = false;
  window.addEventListener(
    "scroll",
    () => {
      if (!ticking) {
        window.requestAnimationFrame(() => {
          const y = Math.min(window.scrollY * 0.045, 70);
          const scale = 1 + Math.min(window.scrollY / 6000, 0.06);
          neonBg.style.transform = `translate(-50%, calc(-50% + ${y}px)) scale(${scale})`;
          ticking = false;
        });
        ticking = true;
      }
    },
    { passive: true }
  );
}

// Mobile menu toggle
const mobileToggle = document.getElementById("mobileToggle");
const navLinks = document.getElementById("navLinks");
if (mobileToggle && navLinks) {
  mobileToggle.addEventListener("click", () => {
    const open = navLinks.classList.toggle("open");
    mobileToggle.setAttribute("aria-expanded", String(open));
  });
  navLinks.querySelectorAll("a").forEach((a) => {
    a.addEventListener("click", () => {
      navLinks.classList.remove("open");
      mobileToggle.setAttribute("aria-expanded", "false");
    });
  });
}

// ── Load Public Overview from SQLite API ──────────────────────────────────

function renderMilestones(milestones) {
  const wrap = document.getElementById("milestonesContainer");
  if (!wrap || !Array.isArray(milestones)) return;
  wrap.innerHTML = milestones
    .map((m) => {
      const cls = m.kind === "pitch" ? "pitch" : m.kind === "build" ? "build" : "";
      return `
        <article class="glass milestone-item">
          <div class="milestone-top">
            <span class="stage-tag ${cls}">${escapeHtml(m.stage_label)}</span>
            <span class="milestone-date">${escapeHtml(m.event_date)}</span>
          </div>
          <h4>${escapeHtml(m.title)}</h4>
          <p>${escapeHtml(m.summary)}</p>
          <div class="milestone-highlight">${escapeHtml(m.highlight)}</div>
        </article>
      `;
    })
    .join("");
}

function decisionPill(decision) {
  if (decision === "terminated") return `<span class="pill pill-low">Terminated</span>`;
  if (decision === "kept_running") return `<span class="pill pill-medium">Kept Running</span>`;
  return `<span class="pill pill-high">Pending Gate</span>`;
}

function renderEvents(events) {
  const tbody = document.getElementById("publicEventsBody");
  if (!tbody) return;
  if (!events || events.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;padding:26px;">No governance events logged yet.</td></tr>`;
    return;
  }
  tbody.innerHTML = events
    .map(
      (ev) => `
      <tr>
        <td>
          <div class="mono" style="color:var(--text-primary);font-weight:600;">${escapeHtml(ev.event_code)}</div>
          <div style="font-size:0.78rem;color:var(--text-muted);">${escapeHtml(ev.job_name)}</div>
        </td>
        <td>
          <div style="color:var(--text-primary);">${escapeHtml(ev.cluster_name)}</div>
          <div class="mono" style="font-size:0.74rem;color:var(--text-muted);">${escapeHtml(ev.gpu_spec)}</div>
        </td>
        <td>
          <span class="pill pill-${escapeHtml(ev.severity)}">${escapeHtml(ev.severity)}</span>
          <div style="margin-top:4px;font-size:0.84rem;color:var(--text-primary);">${escapeHtml(ev.classification)}</div>
        </td>
        <td>${decisionPill(ev.checkpoint_decision)}</td>
        <td class="mono" style="color:var(--amber);">${fmtUsd(ev.disruptable_cost_usd)}</td>
        <td class="mono" style="color:var(--mint);">${fmtUsd(ev.checkpoint_decision === "terminated" ? ev.avoidable_cost_usd : 0)}</td>
      </tr>
    `
    )
    .join("");
}

async function loadOverview() {
  try {
    const res = await fetch("/api/public/overview");
    if (!res.ok) throw new Error("Failed to load overview");
    const data = await res.json();
    document.getElementById("kpi-disruptable").textContent = fmtUsd(data.metrics.total_disruptable_usd);
    document.getElementById("kpi-avoided").textContent = fmtUsd(data.metrics.total_avoided_usd);
    document.getElementById("kpi-pending").textContent = String(data.metrics.pending_checkpoints);
    document.getElementById("kpi-ea-count").textContent = String(data.metrics.early_access_count);
    renderMilestones(data.milestones);
    renderEvents(data.events);
  } catch (err) {
    console.error("Overview error:", err);
  }
}

// ── Interactive Governance Architecture Simulator ─────────────────────────

const simState = {
  scenario: "zombie",
  decision: "terminated",
  hourly_rate: 24,
  remaining_hours: 48,
};

async function runSimulator() {
  try {
    const res = await fetch("/api/simulator/decision", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(simState),
    });
    if (!res.ok) return;
    const data = await res.json();

    document.getElementById("simClassTitle").textContent = data.stage_1_warning.classification;
    const sevEl = document.getElementById("simSeverityBadge");
    sevEl.textContent = data.stage_1_warning.severity;
    sevEl.className = `pill pill-${data.stage_1_warning.severity}`;
    document.getElementById("simWarningText").textContent = data.stage_1_warning.message;

    const statusEl = document.getElementById("simCheckpointStatus");
    const labelPrefix = data.stage_2_checkpoint.decision === "terminated" ? "Terminated" : "Kept Running";
    statusEl.innerHTML = `Decision: <strong style="color:${data.stage_2_checkpoint.decision === "terminated" ? "var(--mint)" : "var(--cyan)"}">${labelPrefix}</strong> — ${escapeHtml(data.stage_2_checkpoint.action_label)}`;

    document.getElementById("simDisruptableCost").textContent = fmtUsd(data.stage_3_cost_impact.disruptable_cost_usd);
    document.getElementById("simAvoidableCost").textContent = fmtUsd(data.stage_3_cost_impact.avoidable_cost_usd);
    document.getElementById("simBurnCost").textContent = fmtUsd(data.stage_3_cost_impact.continued_burn_usd);
  } catch (err) {
    console.error("Simulator error:", err);
  }
}

document.querySelectorAll(".scenario-tabs .tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".scenario-tabs .tab-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    simState.scenario = btn.dataset.scenario;
    runSimulator();
  });
});

const simRate = document.getElementById("simRate");
const simHours = document.getElementById("simHours");
simRate?.addEventListener("input", () => {
  simState.hourly_rate = Number(simRate.value);
  document.getElementById("simRateLabel").textContent = `$${simRate.value}/hr`;
  runSimulator();
});
simHours?.addEventListener("input", () => {
  simState.remaining_hours = Number(simHours.value);
  document.getElementById("simHoursLabel").textContent = `${simHours.value}h`;
  runSimulator();
});
document.getElementById("simTerminateBtn")?.addEventListener("click", () => {
  simState.decision = "terminated";
  runSimulator();
});
document.getElementById("simKeepBtn")?.addEventListener("click", () => {
  simState.decision = "kept_running";
  runSimulator();
});

// ── Pricing Calculator (Monthly Fee + Savings Share) ──────────────────────

const pricingState = {
  monthly_gpu_spend: 45000,
  waste_rate_pct: 28,
  tier: "growth",
};

async function runPricingCalc() {
  try {
    const res = await fetch("/api/pricing/calculate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(pricingState),
    });
    if (!res.ok) return;
    const d = await res.json();
    document.getElementById("outMonthlyFee").textContent = fmtUsd(d.monthly_fee_usd);
    document.getElementById("outSavingsShare").textContent = fmtUsd(d.savings_share_fee_usd);
    document.getElementById("outSharePctHint").textContent = `${d.savings_share_pct}% of avoided savings`;
    document.getElementById("outGrossWaste").textContent = `${fmtUsd(d.gross_disruptable_waste_usd)}/mo`;
    document.getElementById("outAvoidable").textContent = `${fmtUsd(d.estimated_avoidable_savings_usd)}/mo`;
    document.getElementById("outTotalFee").textContent = `${fmtUsd(d.total_epochgate_cost_usd)}/mo`;
    document.getElementById("outNetSavings").textContent = `${fmtUsd(d.net_monthly_savings_usd)}/mo`;
    document.getElementById("outRoi").textContent = `${d.roi_multiple}x ROI`;
    document.getElementById("calcClustersNote").textContent =
      `${d.tier_label} tier · ${d.clusters_included}, full SQLite audit ledger, and founder-led onboarding.`;
  } catch (err) {
    console.error("Pricing error:", err);
  }
}

document.querySelectorAll("#tierPicker .tier-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#tierPicker .tier-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    pricingState.tier = btn.dataset.tier;
    runPricingCalc();
  });
});

const calcSpend = document.getElementById("calcSpend");
const calcWaste = document.getElementById("calcWaste");
calcSpend?.addEventListener("input", () => {
  pricingState.monthly_gpu_spend = Number(calcSpend.value);
  document.getElementById("calcSpendVal").textContent = fmtUsd(calcSpend.value);
  runPricingCalc();
});
calcWaste?.addEventListener("input", () => {
  pricingState.waste_rate_pct = Number(calcWaste.value);
  document.getElementById("calcWasteVal").textContent = `${calcWaste.value}%`;
  runPricingCalc();
});

// ── Early Access Form -> SQLite ───────────────────────────────────────────

const eaForm = document.getElementById("earlyAccessForm");
const eaFeedback = document.getElementById("eaFeedback");
const eaBtn = document.getElementById("ea-submit-btn");

eaForm?.addEventListener("submit", async (e) => {
  e.preventDefault();
  eaFeedback.className = "form-feedback";
  eaFeedback.textContent = "";

  const payload = {
    name: document.getElementById("ea-name").value.trim(),
    email: document.getElementById("ea-email").value.trim(),
    company: document.getElementById("ea-company").value.trim(),
    gpu_fleet: document.getElementById("ea-fleet").value,
    monthly_spend: Number(document.getElementById("ea-spend").value || 15000),
    use_case: document.getElementById("ea-usecase").value.trim(),
  };

  if (payload.name.length < 2 || !payload.email.includes("@") || payload.company.length < 2) {
    eaFeedback.className = "form-feedback err";
    eaFeedback.textContent = "Please enter your name, a valid work email, and your company name.";
    return;
  }

  eaBtn.disabled = true;
  eaBtn.textContent = "Saving to SQLite…";
  try {
    const res = await fetch("/api/early-access", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not submit request.");

    eaFeedback.className = "form-feedback ok";
    eaFeedback.textContent = data.message || "Early access request saved!";
    if (!data.duplicate) {
      eaForm.reset();
      document.getElementById("ea-spend").value = "20000";
      loadOverview();
    }
  } catch (err) {
    eaFeedback.className = "form-feedback err";
    eaFeedback.textContent = err.message || "Something went wrong. Please try again.";
  } finally {
    eaBtn.disabled = false;
    eaBtn.textContent = "Submit Early Access Request";
  }
});

// Initialize
loadOverview();
runSimulator();
runPricingCalc();
