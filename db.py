"""SQLite storage, auth helpers, and seed data for The 6th Draft / Epochgate."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parent


def get_db_path() -> Path:
    """Resolve a writable SQLite path for both local dev and Vercel serverless."""
    override = os.getenv("SQLITE_DB_PATH", "").strip()
    if override:
        target = Path(override)
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    if os.getenv("VERCEL") or os.getenv("VERCEL_ENV"):
        return Path("/tmp/epochgate.db")

    local_dir = BASE_DIR / "data"
    local_dir.mkdir(parents=True, exist_ok=True)
    return local_dir / "epochgate.db"


DB_PATH: Path = get_db_path()
SESSION_COOKIE = "epochgate_session"
SESSION_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with foreign keys and Row dict access."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def hash_password(password: str) -> str:
    """Hash password with stdlib scrypt (zero C-extension dependency issues on Python 3.14)."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=32,
    )
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(derived).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt_b64, hash_b64 = stored_hash.split("$", 2)
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        candidate = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=2**14,
            r=8,
            p=1,
            dklen=len(expected),
        )
        return hmac.compare_digest(candidate, expected)
    except Exception:
        return False


def get_session_secret() -> str:
    env_secret = os.getenv("SESSION_SECRET", "").strip()
    if len(env_secret) >= 16:
        return env_secret

    with get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM app_settings WHERE key = 'session_secret'"
        ).fetchone()
        if row and row["value"]:
            return str(row["value"])
        generated = secrets.token_hex(32)
        conn.execute(
            "INSERT OR REPLACE INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)",
            ("session_secret", generated, utc_now_iso()),
        )
        return generated


def create_session_token(user_id: int, email: str) -> str:
    payload = {
        "uid": user_id,
        "email": email,
        "exp": int(time.time()) + SESSION_TTL_SECONDS,
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()
    sig = hmac.new(get_session_secret().encode(), raw.encode(), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_session_token(token: str | None) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    try:
        raw, sig = token.rsplit(".", 1)
        expected_sig = hmac.new(
            get_session_secret().encode(), raw.encode(), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        payload = json.loads(base64.urlsafe_b64decode(raw.encode()).decode())
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS admin_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL DEFAULT 'Aditya Kiran .v',
    role TEXT NOT NULL DEFAULT 'Solo Founder & Admin',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS early_access_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    company TEXT NOT NULL,
    gpu_fleet TEXT NOT NULL DEFAULT '8x H100',
    monthly_spend INTEGER NOT NULL DEFAULT 15000,
    use_case TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS governance_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_code TEXT NOT NULL UNIQUE,
    cluster_name TEXT NOT NULL,
    job_name TEXT NOT NULL,
    gpu_spec TEXT NOT NULL,
    stage INTEGER NOT NULL DEFAULT 3,
    severity TEXT NOT NULL DEFAULT 'high',
    classification TEXT NOT NULL,
    warning_message TEXT NOT NULL,
    checkpoint_decision TEXT NOT NULL DEFAULT 'pending',
    decided_by TEXT DEFAULT NULL,
    decided_at TEXT DEFAULT NULL,
    disruptable_cost_usd REAL NOT NULL DEFAULT 0.0,
    avoidable_cost_usd REAL NOT NULL DEFAULT 0.0,
    monthly_runrate_usd REAL NOT NULL DEFAULT 0.0,
    telemetry_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS milestones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    stage_label TEXT NOT NULL,
    event_date TEXT NOT NULL,
    summary TEXT NOT NULL,
    highlight TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS deploy_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    commit_ref TEXT NOT NULL,
    environment TEXT NOT NULL,
    runtime TEXT NOT NULL,
    status TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _seed_initial_data(conn: sqlite3.Connection) -> None:
    now = utc_now_iso()

    # Optional env-var admin bootstrap for deterministic Vercel deploys
    env_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    env_password = os.getenv("ADMIN_PASSWORD", "").strip()
    admin_count = conn.execute("SELECT COUNT(*) FROM admin_users").fetchone()[0]
    if admin_count == 0 and env_email and len(env_password) >= 8:
        conn.execute(
            """
            INSERT INTO admin_users (email, password_hash, full_name, role, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                env_email,
                hash_password(env_password),
                "Aditya Kiran .v",
                "Solo Founder & Admin",
                now,
                now,
            ),
        )

    if conn.execute("SELECT COUNT(*) FROM governance_events").fetchone()[0] == 0:
        events = [
            (
                "EG-2041",
                "prod-us-east-h100-02",
                "llama3-ft-eval-retry-7",
                "8x NVIDIA H100 80GB SXM",
                2,
                "critical",
                "Zombie Training Run",
                "Loss plateaued across 420 consecutive steps while SM utilization spiked in a spin-lock wait loop on rank 5.",
                "pending",
                None,
                None,
                1480.0,
                1190.0,
                21600.0,
                json.dumps({"sm_util": 9, "mem_gb": 76.4, "idle_mins": 114, "hourly_rate": 24.0}),
                "2026-12-25T18:10:00Z",
            ),
            (
                "EG-2040",
                "ml-ap-south-a100-01",
                "vision-backbone-sweep-14",
                "4x NVIDIA A100 80GB PCIe",
                3,
                "high",
                "OOM Thrash Loop",
                "Container restarted 11 times in 38 minutes after CUDA out-of-memory errors without checkpoint flush.",
                "terminated",
                "Aditya Kiran .v",
                "2026-12-25T16:42:00Z",
                640.0,
                540.0,
                10800.0,
                json.dumps({"sm_util": 4, "mem_gb": 79.8, "idle_mins": 38, "hourly_rate": 10.4}),
                "2026-12-25T16:04:00Z",
            ),
            (
                "EG-2039",
                "research-eu-west-l40s",
                "rag-embed-batch-nightly",
                "4x NVIDIA L40S 48GB",
                2,
                "medium",
                "Idle Reservation Drift",
                "Interactive Jupyter notebook holds 4 dedicated GPUs with 0% kernel execution for 3 hours 12 minutes.",
                "pending",
                None,
                None,
                420.0,
                390.0,
                5200.0,
                json.dumps({"sm_util": 0, "mem_gb": 3.1, "idle_mins": 192, "hourly_rate": 5.6}),
                "2026-12-25T13:20:00Z",
            ),
            (
                "EG-2038",
                "prod-us-west-h200-01",
                "multimodal-ckpt-sync",
                "8x NVIDIA H200 141GB",
                3,
                "high",
                "Checkpoint Stall",
                "NFS object-store write stalled mid-epoch; GPUs burning full reserve rate awaiting rank-0 barrier release.",
                "kept_running",
                "Aditya Kiran .v",
                "2026-12-24T22:18:00Z",
                1920.0,
                0.0,
                28800.0,
                json.dumps({"sm_util": 2, "mem_gb": 118.0, "idle_mins": 47, "hourly_rate": 32.0}),
                "2026-12-24T21:30:00Z",
            ),
            (
                "EG-2037",
                "train-in-blr-a100-03",
                "synth-data-filter-v3",
                "2x NVIDIA A100 40GB",
                3,
                "low",
                "Underutilized NVLink Shard",
                "Single-stream Python dataloader bottlenecking GPU compute at 14% duty cycle; safe to resize or pause.",
                "terminated",
                "Aditya Kiran .v",
                "2026-12-24T14:55:00Z",
                295.0,
                240.0,
                4100.0,
                json.dumps({"sm_util": 14, "mem_gb": 18.2, "idle_mins": 85, "hourly_rate": 4.2}),
                "2026-12-24T13:12:00Z",
            ),
            (
                "EG-2036",
                "prod-us-east-h100-01",
                "reward-model-dpo-run",
                "8x NVIDIA H100 80GB SXM",
                3,
                "critical",
                "Diverged Loss Gradient",
                "Gradient norm hit NaN at epoch 2.4 and continued burning compute across 8 nodes for 64 minutes.",
                "terminated",
                "Aditya Kiran .v",
                "2026-12-23T20:06:00Z",
                2150.0,
                1980.0,
                21600.0,
                json.dumps({"sm_util": 98, "mem_gb": 78.9, "idle_mins": 64, "hourly_rate": 24.0}),
                "2026-12-23T19:02:00Z",
            ),
        ]
        conn.executemany(
            """
            INSERT INTO governance_events (
                event_code, cluster_name, job_name, gpu_spec, stage, severity,
                classification, warning_message, checkpoint_decision, decided_by,
                decided_at, disruptable_cost_usd, avoidable_cost_usd,
                monthly_runrate_usd, telemetry_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            events,
        )

    if conn.execute("SELECT COUNT(*) FROM milestones").fetchone()[0] == 0:
        milestones = [
            (
                "hackathon",
                "Hackathon Debut — Governance Engine Prototype",
                "Hackathon Stage",
                "2026 • Hackathon Showcase",
                "Built and demoed the first live loop of Epochgate: real-time GPU anomaly warnings, automatic event classification, human-in-the-loop termination checkpointing, and live disruptable vs. avoidable cost accounting.",
                "Live end-to-end GPU FinOps governance demo running on SQLite telemetry.",
            ),
            (
                "pitch",
                "Founder Pitch Stage — The 6th Draft Vision",
                "Pitch Stage",
                "2026 • Pitch Showcase",
                "Presented The 6th Draft and Epochgate's outcome-aligned business model — combining a predictable monthly platform fee with a transparent savings share — focused on eliminating silent GPU waste without risky blind auto-kills.",
                "Human-checkpointed cost control pitched directly to builders, mentors, and investors.",
            ),
            (
                "build",
                "Epochgate Core v1.0 — Solo-Built Architecture",
                "Production Milestone",
                "2026 • Current Release",
                "Architected and coded solo by Aditya Kiran .v with a Python 3.14 FastAPI control plane, lightweight embedded SQLite persistence, and zero-error Vercel deployment pipeline.",
                "From pitch deck straight to working code, admin console, and live telemetry.",
            ),
        ]
        conn.executemany(
            """
            INSERT INTO milestones (kind, title, stage_label, event_date, summary, highlight)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            milestones,
        )

    if conn.execute("SELECT COUNT(*) FROM early_access_requests").fetchone()[0] == 0:
        requests = [
            (
                "Rohan Mehta",
                "rohan@tensorforge.example",
                "TensorForge Labs",
                "16x H100",
                48000,
                "Eliminate zombie fine-tuning runs across multi-region training clusters with human approval gates.",
                "approved",
                "2026-12-23T11:20:00Z",
            ),
            (
                "Ananya Iyer",
                "ananya@kinetix-ai.example",
                "Kinetix AI",
                "8x A100",
                18500,
                "Audit idle notebook reservations and separate disruptable vs. avoidable GPU burn.",
                "contacted",
                "2026-12-24T09:45:00Z",
            ),
            (
                "David Park",
                "david@veridiancompute.example",
                "Veridian Compute",
                "32x L40S",
                36000,
                "Evaluating savings-share + monthly fee pricing before rolling out across 3 ML squads.",
                "pending",
                "2026-12-25T14:30:00Z",
            ),
        ]
        conn.executemany(
            """
            INSERT INTO early_access_requests (
                name, email, company, gpu_fleet, monthly_spend, use_case, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            requests,
        )

    if conn.execute("SELECT COUNT(*) FROM deploy_logs").fetchone()[0] == 0:
        logs = [
            (
                "main@v1.0.0",
                "production",
                "Python 3.14 / FastAPI",
                "ready",
                "Vercel zero-error build configured with .python-version (3.14), pyproject.toml, and public/ CDN assets.",
                "2026-12-25T19:00:00Z",
            ),
            (
                "main@v1.0.0",
                "production",
                "SQLite 3 (Embedded)",
                "ready",
                "Schema auto-migration active; writable /tmp/epochgate.db fallback enabled for Vercel serverless functions.",
                "2026-12-25T19:01:00Z",
            ),
            (
                "main@v0.9.4",
                "preview",
                "Python 3.14 / ASGI",
                "ready",
                "Human checkpoint decision workflow verified (pending → terminated / kept_running).",
                "2026-12-24T17:22:00Z",
            ),
            (
                "main@v0.9.0",
                "staging",
                "Python 3.14 / scrypt Auth",
                "ready",
                "Founder self-service admin email/password setup and HMAC-SHA256 HttpOnly cookie session active.",
                "2026-12-23T15:08:00Z",
            ),
        ]
        conn.executemany(
            """
            INSERT INTO deploy_logs (commit_ref, environment, runtime, status, message, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            logs,
        )


def init_db() -> None:
    """Initialize SQLite schema and seed initial data if empty."""
    global DB_PATH
    DB_PATH = get_db_path()
    with get_conn() as conn:
        conn.executescript(SCHEMA_SQL)
        _seed_initial_data(conn)


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    if "telemetry_json" in data and isinstance(data["telemetry_json"], str):
        try:
            data["telemetry"] = json.loads(data["telemetry_json"])
        except Exception:
            data["telemetry"] = {}
    return data
