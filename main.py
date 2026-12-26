"""The 6th Draft — Epochgate GPU FinOps Engine FastAPI Application."""

from __future__ import annotations

import os
import platform
import sqlite3
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

import db

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = (BASE_DIR / "public").resolve()

ALLOWED_CODE_FILES = {
    "main.py": "FastAPI control plane & API routes",
    "db.py": "SQLite schema, scrypt auth & seed engine",
    "pyproject.toml": "Python 3.14 & Vercel entrypoint manifest",
    "vercel.json": "Vercel deployment & CDN cache headers",
    ".python-version": "Pinned Python 3.14 runtime version",
    "requirements.txt": "Runtime dependency specification",
}

TECH_STACK = [
    {
        "layer": "Backend Runtime",
        "name": "Python 3.14",
        "role": "Target production runtime pinned via .python-version & pyproject.toml",
        "status": "configured",
    },
    {
        "layer": "API Framework",
        "name": "FastAPI + Pydantic v2",
        "role": "Typed ASGI endpoints, validation, and OpenAPI schema generation",
        "status": "active",
    },
    {
        "layer": "Database Storage",
        "name": "SQLite 3 (WAL Mode)",
        "role": "Embedded relational ledger for events, checkpoints, leads, and deploy logs",
        "status": "active",
    },
    {
        "layer": "Auth & Sessions",
        "name": "stdlib scrypt + HMAC-SHA256",
        "role": "Zero-dependency password hashing & signed HttpOnly session cookies",
        "status": "active",
    },
    {
        "layer": "Frontend UI",
        "name": "HTML5 + Vanilla CSS + ES6 JS",
        "role": "Sub-second CDN assets with neon brand logo watermark & glass panels",
        "status": "active",
    },
    {
        "layer": "Cloud Hosting",
        "name": "Vercel Fluid Compute",
        "role": "Zero-error Python 3.14 serverless deployment with public/ CDN promotion",
        "status": "ready",
    },
]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(
    title="The 6th Draft — Epochgate GPU FinOps Engine",
    version="1.0.0",
    lifespan=lifespan,
)


def _ensure_db() -> None:
    """Guarantee SQLite is initialized even if invoked without ASGI lifespan."""
    if not db.DB_PATH.exists():
        db.init_db()


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    _ensure_db()
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


# ─────────────────────────────── Pydantic Models ───────────────────────────────


class EarlyAccessPayload(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=180)
    company: str = Field(..., min_length=2, max_length=140)
    gpu_fleet: str = Field(default="8x H100", max_length=80)
    monthly_spend: int = Field(default=15000, ge=500, le=10000000)
    use_case: str = Field(default="", max_length=600)


class EarlyAccessStatusPayload(BaseModel):
    status: Literal["pending", "approved", "contacted", "archived"]


class PricingCalcPayload(BaseModel):
    monthly_gpu_spend: float = Field(..., ge=1000, le=5000000)
    waste_rate_pct: float = Field(default=28.0, ge=5.0, le=75.0)
    tier: Literal["startup", "growth", "enterprise"] = "growth"


class SimulatorPayload(BaseModel):
    scenario: str = Field(default="zombie")
    decision: Literal["terminated", "kept_running"] = "terminated"
    hourly_rate: float = Field(default=24.0, ge=1.0, le=500.0)
    remaining_hours: float = Field(default=48.0, ge=1.0, le=720.0)


class AdminSetupPayload(BaseModel):
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(default="Aditya Kiran .v", min_length=2, max_length=120)


class AdminLoginPayload(BaseModel):
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=1, max_length=128)


class AdminAccountUpdatePayload(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_email: str | None = Field(default=None, min_length=5, max_length=180)
    new_password: str | None = Field(default=None, min_length=8, max_length=128)


class GovernanceEventCreatePayload(BaseModel):
    cluster_name: str = Field(..., min_length=2, max_length=100)
    job_name: str = Field(..., min_length=2, max_length=120)
    gpu_spec: str = Field(..., min_length=2, max_length=100)
    severity: Literal["critical", "high", "medium", "low"] = "high"
    classification: str = Field(..., min_length=3, max_length=120)
    warning_message: str = Field(..., min_length=8, max_length=600)
    disruptable_cost_usd: float = Field(..., ge=0.0, le=1000000.0)
    avoidable_cost_usd: float = Field(..., ge=0.0, le=1000000.0)
    monthly_runrate_usd: float = Field(default=12000.0, ge=0.0, le=5000000.0)


class CheckpointDecisionPayload(BaseModel):
    decision: Literal["terminated", "kept_running", "pending"]


class SqlQueryPayload(BaseModel):
    query: str = Field(..., min_length=3, max_length=1200)


class DeployLogPayload(BaseModel):
    commit_ref: str = Field(default="main@manual", max_length=80)
    environment: Literal["production", "preview", "staging", "local"] = "production"
    message: str = Field(..., min_length=4, max_length=400)


# ───────────────────────────────── Helpers ─────────────────────────────────────


def _validate_email(email: str) -> str:
    cleaned = email.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    return cleaned


def _pricing_math(monthly_gpu_spend: float, waste_rate_pct: float, tier: str) -> dict[str, Any]:
    tier_map = {
        "startup": {"label": "Launch", "monthly_fee": 299.0, "savings_share_pct": 12.0, "clusters": "Up to 2 clusters"},
        "growth": {"label": "Scale", "monthly_fee": 799.0, "savings_share_pct": 15.0, "clusters": "Up to 10 clusters"},
        "enterprise": {"label": "Custom Fleet", "monthly_fee": 1999.0, "savings_share_pct": 10.0, "clusters": "Unlimited clusters"},
    }
    cfg = tier_map[tier]
    gross_waste = monthly_gpu_spend * (waste_rate_pct / 100.0)
    # Human-checkpoint governance typically avoids ~78% of detected disruptable waste
    avoided_savings = round(gross_waste * 0.78, 2)
    savings_share_fee = round(avoided_savings * (cfg["savings_share_pct"] / 100.0), 2)
    total_epochgate_fee = round(cfg["monthly_fee"] + savings_share_fee, 2)
    net_customer_savings = round(avoided_savings - total_epochgate_fee, 2)
    roi_multiple = round(avoided_savings / total_epochgate_fee, 2) if total_epochgate_fee > 0 else 0.0

    return {
        "tier": tier,
        "tier_label": cfg["label"],
        "clusters_included": cfg["clusters"],
        "monthly_fee_usd": cfg["monthly_fee"],
        "savings_share_pct": cfg["savings_share_pct"],
        "monthly_gpu_spend_usd": round(monthly_gpu_spend, 2),
        "gross_disruptable_waste_usd": round(gross_waste, 2),
        "estimated_avoidable_savings_usd": avoided_savings,
        "savings_share_fee_usd": savings_share_fee,
        "total_epochgate_cost_usd": total_epochgate_fee,
        "net_monthly_savings_usd": net_customer_savings,
        "roi_multiple": roi_multiple,
    }


def _set_session_cookie(response: Response, request: Request, token: str) -> None:
    is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(
        key=db.SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        secure=is_https,
        max_age=db.SESSION_TTL_SECONDS,
        path="/",
    )


def get_current_admin(request: Request) -> dict[str, Any]:
    token = request.cookies.get(db.SESSION_COOKIE)
    payload = db.verify_session_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Admin authentication required.")
    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT id, email, full_name, role, created_at, updated_at FROM admin_users WHERE id = ?",
            (payload["uid"],),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Admin session no longer valid.")
    return dict(row)


def _get_db_schema_info(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    summary: list[dict[str, Any]] = []
    for t in tables:
        name = t["name"]
        cols = conn.execute(f"PRAGMA table_info('{name}')").fetchall()
        cnt = conn.execute(f"SELECT COUNT(*) FROM '{name}'").fetchone()[0]
        summary.append(
            {
                "table": name,
                "row_count": cnt,
                "columns": [{"name": c["name"], "type": c["type"], "pk": bool(c["pk"])} for c in cols],
            }
        )
    return summary


# ─────────────────────────────── Public Routes ─────────────────────────────────


@app.get("/api/health")
def health_check():
    with db.get_conn() as conn:
        tables = _get_db_schema_info(conn)
        sqlite_version = conn.execute("SELECT sqlite_version()").fetchone()[0]
    return {
        "status": "ok",
        "company": "The 6th Draft",
        "product": "Epochgate GPU FinOps Engine",
        "runtime_python_active": platform.python_version(),
        "target_python_runtime": "3.14",
        "sqlite_version": sqlite_version,
        "db_path": str(db.DB_PATH),
        "is_vercel": bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV")),
        "tables": {t["table"]: t["row_count"] for t in tables},
        "timestamp": db.utc_now_iso(),
    }


@app.get("/api/public/overview")
def public_overview():
    with db.get_conn() as conn:
        events_rows = conn.execute(
            "SELECT * FROM governance_events ORDER BY id DESC LIMIT 6"
        ).fetchall()
        milestone_rows = conn.execute("SELECT * FROM milestones ORDER BY id ASC").fetchall()
        early_count = conn.execute("SELECT COUNT(*) FROM early_access_requests").fetchone()[0]
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS total_events,
                COALESCE(SUM(disruptable_cost_usd), 0) AS total_disruptable,
                COALESCE(SUM(CASE WHEN checkpoint_decision = 'terminated' THEN avoidable_cost_usd ELSE 0 END), 0) AS total_avoided,
                SUM(CASE WHEN checkpoint_decision = 'pending' THEN 1 ELSE 0 END) AS pending_checkpoints
            FROM governance_events
            """
        ).fetchone()

    return {
        "company": {
            "name": "The 6th Draft",
            "product": "Epochgate",
            "subtitle": "GPU FinOps Engine",
            "founder": "Aditya Kiran .v",
            "founder_role": "Solo Founder, Engineer & Architect",
            "business_model": "Savings Share + Monthly Fee",
            "database": "SQLite 3",
            "target_stack": "Python 3.14 · FastAPI · SQLite · Vercel",
        },
        "metrics": {
            "total_events": int(totals["total_events"] or 0),
            "pending_checkpoints": int(totals["pending_checkpoints"] or 0),
            "total_disruptable_usd": round(float(totals["total_disruptable"] or 0), 2),
            "total_avoided_usd": round(float(totals["total_avoided"] or 0), 2),
            "early_access_count": int(early_count),
        },
        "events": [db.row_to_dict(r) for r in events_rows],
        "milestones": [dict(r) for r in milestone_rows],
        "default_pricing": _pricing_math(45000.0, 28.0, "growth"),
    }


@app.post("/api/early-access", status_code=201)
def submit_early_access(payload: EarlyAccessPayload):
    email = _validate_email(payload.email)
    with db.get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM early_access_requests WHERE lower(email) = ?", (email,)
        ).fetchone()
        if existing:
            return {
                "ok": True,
                "duplicate": True,
                "message": "You are already on the Epochgate early access list. Aditya will reach out soon.",
            }
        cur = conn.execute(
            """
            INSERT INTO early_access_requests (
                name, email, company, gpu_fleet, monthly_spend, use_case, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (
                payload.name.strip(),
                email,
                payload.company.strip(),
                payload.gpu_fleet.strip(),
                int(payload.monthly_spend),
                payload.use_case.strip(),
                db.utc_now_iso(),
            ),
        )
        req_id = cur.lastrowid

    return {
        "ok": True,
        "id": req_id,
        "message": "Early access request saved to SQLite. You're in the queue!",
    }


@app.post("/api/pricing/calculate")
def calculate_pricing(payload: PricingCalcPayload):
    return _pricing_math(payload.monthly_gpu_spend, payload.waste_rate_pct, payload.tier)


@app.post("/api/simulator/decision")
def simulate_governance_decision(payload: SimulatorPayload):
    scenarios = {
        "zombie": {
            "classification": "Zombie Training Run",
            "severity": "critical",
            "warning": "Loss plateaued for 400+ steps with rank-5 NCCL spin-lock burning idle SXM tensor cores.",
        },
        "oom": {
            "classification": "OOM Thrash Loop",
            "severity": "high",
            "warning": "Pod hit 11 consecutive CUDA OOM restarts inside 38 minutes without flushing checkpoints.",
        },
        "idle": {
            "classification": "Idle Reservation Drift",
            "severity": "medium",
            "warning": "Interactive notebook holds 4 reserved GPUs at 0% kernel compute for over 3 hours.",
        },
    }
    meta = scenarios.get(payload.scenario, scenarios["zombie"])
    disruptable_cost = round(payload.hourly_rate * payload.remaining_hours, 2)
    avoidable_cost = round(disruptable_cost * 0.88, 2) if payload.decision == "terminated" else 0.0
    retained_burn = 0.0 if payload.decision == "terminated" else disruptable_cost

    return {
        "stage_1_warning": {
            "severity": meta["severity"],
            "classification": meta["classification"],
            "message": meta["warning"],
        },
        "stage_2_checkpoint": {
            "decision": payload.decision,
            "action_label": (
                "Job Terminated — Clean checkpoint saved before SIGTERM"
                if payload.decision == "terminated"
                else "Job Kept Running — Audit override logged for review"
            ),
        },
        "stage_3_cost_impact": {
            "disruptable_cost_usd": disruptable_cost,
            "avoidable_cost_usd": avoidable_cost,
            "continued_burn_usd": retained_burn,
        },
    }


# ────────────────────────────── Admin Auth Routes ──────────────────────────────


@app.get("/api/admin/status")
def admin_auth_status(request: Request):
    with db.get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) FROM admin_users").fetchone()[0]
    token = request.cookies.get(db.SESSION_COOKIE)
    payload = db.verify_session_token(token)
    user = None
    if payload:
        with db.get_conn() as conn:
            row = conn.execute(
                "SELECT id, email, full_name, role FROM admin_users WHERE id = ?",
                (payload["uid"],),
            ).fetchone()
            if row:
                user = dict(row)
    return {
        "initialized": count > 0,
        "authenticated": user is not None,
        "user": user,
    }


@app.post("/api/admin/setup", status_code=201)
def admin_initial_setup(payload: AdminSetupPayload, request: Request, response: Response):
    email = _validate_email(payload.email)
    with db.get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) FROM admin_users").fetchone()[0]
        if count > 0:
            raise HTTPException(
                status_code=409,
                detail="Admin account is already configured. Please sign in instead.",
            )
        now = db.utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO admin_users (email, password_hash, full_name, role, created_at, updated_at)
            VALUES (?, ?, ?, 'Solo Founder & Admin', ?, ?)
            """,
            (email, db.hash_password(payload.password), payload.full_name.strip(), now, now),
        )
        uid = int(cur.lastrowid)

    token = db.create_session_token(uid, email)
    _set_session_cookie(response, request, token)
    return {
        "ok": True,
        "user": {
            "id": uid,
            "email": email,
            "full_name": payload.full_name.strip(),
            "role": "Solo Founder & Admin",
        },
    }


@app.post("/api/admin/login")
def admin_login(payload: AdminLoginPayload, request: Request, response: Response):
    email = _validate_email(payload.email)
    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT id, email, password_hash, full_name, role FROM admin_users WHERE lower(email) = ?",
            (email,),
        ).fetchone()
    if not row or not db.verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = db.create_session_token(int(row["id"]), row["email"])
    _set_session_cookie(response, request, token)
    return {
        "ok": True,
        "user": {
            "id": int(row["id"]),
            "email": row["email"],
            "full_name": row["full_name"],
            "role": row["role"],
        },
    }


@app.post("/api/admin/logout")
def admin_logout(response: Response):
    response.delete_cookie(key=db.SESSION_COOKIE, path="/")
    return {"ok": True}


# ─────────────────────────── Protected Admin Routes ────────────────────────────


@app.get("/api/admin/dashboard")
def admin_dashboard(admin: dict[str, Any] = Depends(get_current_admin)):
    with db.get_conn() as conn:
        leads = conn.execute(
            "SELECT * FROM early_access_requests ORDER BY id DESC"
        ).fetchall()
        events = conn.execute(
            "SELECT * FROM governance_events ORDER BY id DESC"
        ).fetchall()
        logs = conn.execute(
            "SELECT * FROM deploy_logs ORDER BY id DESC LIMIT 20"
        ).fetchall()
        schema = _get_db_schema_info(conn)
        sqlite_version = conn.execute("SELECT sqlite_version()").fetchone()[0]

    events_list = [db.row_to_dict(r) for r in events]
    leads_list = [dict(r) for r in leads]

    total_disruptable = sum(float(e["disruptable_cost_usd"]) for e in events_list)
    total_avoidable = sum(
        float(e["avoidable_cost_usd"])
        for e in events_list
        if e["checkpoint_decision"] == "terminated"
    )
    pending_checkpoints = sum(1 for e in events_list if e["checkpoint_decision"] == "pending")
    pipeline_spend = sum(int(l["monthly_spend"]) for l in leads_list if l["status"] != "archived")

    code_files = [
        {"filename": name, "description": desc, "exists": (BASE_DIR / name).exists()}
        for name, desc in ALLOWED_CODE_FILES.items()
    ]

    db_size_bytes = db.DB_PATH.stat().st_size if db.DB_PATH.exists() else 0

    return {
        "admin": admin,
        "kpis": {
            "early_access_total": len(leads_list),
            "early_access_pending": sum(1 for l in leads_list if l["status"] == "pending"),
            "pipeline_gpu_spend_usd": pipeline_spend,
            "total_events": len(events_list),
            "pending_checkpoints": pending_checkpoints,
            "total_disruptable_usd": round(total_disruptable, 2),
            "total_avoided_usd": round(total_avoidable, 2),
        },
        "early_access": leads_list,
        "events": events_list,
        "deploy_logs": [dict(r) for r in logs],
        "tech_stack": TECH_STACK,
        "code_files": code_files,
        "runtime": {
            "target_python": "Python 3.14",
            "active_python": f"Python {platform.python_version()}",
            "python_executable": sys.executable,
            "sqlite_version": sqlite_version,
            "db_path": str(db.DB_PATH),
            "db_size_kb": round(db_size_bytes / 1024.0, 1),
            "is_vercel": bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV")),
            "vercel_env": os.getenv("VERCEL_ENV", "local"),
            "env_admin_configured": bool(os.getenv("ADMIN_EMAIL") and os.getenv("ADMIN_PASSWORD")),
            "env_session_secret": bool(os.getenv("SESSION_SECRET")),
        },
        "schema": schema,
    }


@app.patch("/api/admin/early-access/{req_id}")
def update_early_access_status(
    req_id: int,
    payload: EarlyAccessStatusPayload,
    _admin: dict[str, Any] = Depends(get_current_admin),
):
    with db.get_conn() as conn:
        cur = conn.execute(
            "UPDATE early_access_requests SET status = ? WHERE id = ?",
            (payload.status, req_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Early access request not found.")
    return {"ok": True, "id": req_id, "status": payload.status}


@app.delete("/api/admin/early-access/{req_id}")
def delete_early_access_request(
    req_id: int,
    _admin: dict[str, Any] = Depends(get_current_admin),
):
    with db.get_conn() as conn:
        cur = conn.execute("DELETE FROM early_access_requests WHERE id = ?", (req_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Early access request not found.")
    return {"ok": True, "id": req_id}


@app.post("/api/admin/events", status_code=201)
def create_governance_event(
    payload: GovernanceEventCreatePayload,
    _admin: dict[str, Any] = Depends(get_current_admin),
):
    now = db.utc_now_iso()
    code = f"EG-{int(time.time()) % 100000}"
    with db.get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO governance_events (
                event_code, cluster_name, job_name, gpu_spec, stage, severity,
                classification, warning_message, checkpoint_decision,
                disruptable_cost_usd, avoidable_cost_usd, monthly_runrate_usd,
                telemetry_json, created_at
            ) VALUES (?, ?, ?, ?, 2, ?, ?, ?, 'pending', ?, ?, ?, ?, ?)
            """,
            (
                code,
                payload.cluster_name.strip(),
                payload.job_name.strip(),
                payload.gpu_spec.strip(),
                payload.severity,
                payload.classification.strip(),
                payload.warning_message.strip(),
                round(payload.disruptable_cost_usd, 2),
                round(payload.avoidable_cost_usd, 2),
                round(payload.monthly_runrate_usd, 2),
                "{}",
                now,
            ),
        )
        new_id = int(cur.lastrowid)
        row = conn.execute("SELECT * FROM governance_events WHERE id = ?", (new_id,)).fetchone()
    return {"ok": True, "event": db.row_to_dict(row)}


@app.patch("/api/admin/events/{event_id}/checkpoint")
def decide_checkpoint(
    event_id: int,
    payload: CheckpointDecisionPayload,
    admin: dict[str, Any] = Depends(get_current_admin),
):
    now = db.utc_now_iso()
    stage = 2 if payload.decision == "pending" else 3
    decided_by = None if payload.decision == "pending" else admin["full_name"]
    decided_at = None if payload.decision == "pending" else now

    with db.get_conn() as conn:
        cur = conn.execute(
            """
            UPDATE governance_events
            SET checkpoint_decision = ?, stage = ?, decided_by = ?, decided_at = ?
            WHERE id = ?
            """,
            (payload.decision, stage, decided_by, decided_at, event_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Governance event not found.")
        row = conn.execute("SELECT * FROM governance_events WHERE id = ?", (event_id,)).fetchone()

    return {"ok": True, "event": db.row_to_dict(row)}


@app.post("/api/admin/account")
def update_admin_account(
    payload: AdminAccountUpdatePayload,
    request: Request,
    response: Response,
    admin: dict[str, Any] = Depends(get_current_admin),
):
    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT id, email, password_hash FROM admin_users WHERE id = ?",
            (admin["id"],),
        ).fetchone()
        if not row or not db.verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(status_code=403, detail="Current password is incorrect.")

        updated_email = _validate_email(payload.new_email) if payload.new_email else row["email"]
        updated_hash = (
            db.hash_password(payload.new_password) if payload.new_password else row["password_hash"]
        )
        conn.execute(
            "UPDATE admin_users SET email = ?, password_hash = ?, updated_at = ? WHERE id = ?",
            (updated_email, updated_hash, db.utc_now_iso(), admin["id"]),
        )

    token = db.create_session_token(int(admin["id"]), updated_email)
    _set_session_cookie(response, request, token)
    return {"ok": True, "email": updated_email, "message": "Admin credentials updated in SQLite."}


@app.get("/api/admin/code/{filename}")
def get_code_preview(filename: str, _admin: dict[str, Any] = Depends(get_current_admin)):
    if filename not in ALLOWED_CODE_FILES:
        raise HTTPException(status_code=404, detail="File not in allowlist.")
    path = (BASE_DIR / filename).resolve()
    if not path.is_relative_to(BASE_DIR) or not path.is_file():
        raise HTTPException(status_code=404, detail="File not found.")
    content = path.read_text(encoding="utf-8", errors="replace")
    return {
        "filename": filename,
        "description": ALLOWED_CODE_FILES[filename],
        "lines": len(content.splitlines()),
        "content": content,
    }


@app.post("/api/admin/sql")
def run_readonly_sql(
    payload: SqlQueryPayload,
    _admin: dict[str, Any] = Depends(get_current_admin),
):
    raw = payload.query.strip().rstrip(";")
    upper = raw.upper()
    if not (upper.startswith("SELECT") or upper.startswith("PRAGMA")):
        raise HTTPException(
            status_code=400,
            detail="For safety, the inline SQLite console allows SELECT and PRAGMA queries only.",
        )
    if ";" in raw:
        raise HTTPException(status_code=400, detail="Only a single SQL statement is allowed.")

    started = time.perf_counter()
    try:
        with db.get_conn() as conn:
            cur = conn.execute(raw)
            cols = [d[0] for d in (cur.description or [])]
            rows = [list(r) for r in cur.fetchmany(100)]
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return {"ok": True, "columns": cols, "rows": rows, "row_count": len(rows), "elapsed_ms": elapsed_ms}
    except sqlite3.Error as exc:
        raise HTTPException(status_code=400, detail=f"SQLite error: {exc}") from exc


@app.post("/api/admin/deploy-logs", status_code=201)
def create_deploy_log(
    payload: DeployLogPayload,
    _admin: dict[str, Any] = Depends(get_current_admin),
):
    now = db.utc_now_iso()
    with db.get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO deploy_logs (commit_ref, environment, runtime, status, message, created_at)
            VALUES (?, ?, ?, 'ready', ?, ?)
            """,
            (
                payload.commit_ref.strip(),
                payload.environment,
                f"Python 3.14 target (active {platform.python_version()})",
                payload.message.strip(),
                now,
            ),
        )
        log_id = int(cur.lastrowid)
        row = conn.execute("SELECT * FROM deploy_logs WHERE id = ?", (log_id,)).fetchone()
    return {"ok": True, "log": dict(row)}


# ────────────────────────── Static Pages & Asset Routes ────────────────────────


def _safe_public_file(rel_path: str) -> Path:
    target = (PUBLIC_DIR / rel_path).resolve()
    if not target.is_relative_to(PUBLIC_DIR) or not target.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return target


@app.get("/", include_in_schema=False)
def serve_home():
    return FileResponse(_safe_public_file("index.html"))


@app.get("/admin", include_in_schema=False)
def serve_admin():
    return FileResponse(_safe_public_file("admin.html"))


@app.get("/admin/", include_in_schema=False)
def serve_admin_slash():
    return RedirectResponse("/admin", status_code=307)


@app.get("/favicon.ico", include_in_schema=False)
def serve_favicon():
    return RedirectResponse("/assets/favicon.png", status_code=307)


@app.get("/{file_path:path}", include_in_schema=False)
def serve_static_fallback(file_path: str):
    if file_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API route not found")
    return FileResponse(_safe_public_file(file_path))
