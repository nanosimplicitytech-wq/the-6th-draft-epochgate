# The 6th Draft — Epochgate (GPU FinOps Engine)

Official website, interactive governance simulator, pricing calculator, early access portal, and founder admin console for **The 6th Draft** — solo-founded by **Aditya Kiran .v**.

## Highlights

- **Brand & Neon Backdrop**: Uses the official **The 6th Draft** stencil logo processed into crisp transparent white, glowing neon cyan/mint, and outline watermark variants.
- **About & Presentation Stages**: Explains what The 6th Draft builds and highlights its **Hackathon** and **Pitch Stage** milestones.
- **Governance Architecture (3 Stages)**:
  1. **Warning & Event Classification** (e.g., Zombie Training Run, OOM Thrash Loop, Idle Reservation Drift)
  2. **Human Checkpoint** (explicit Terminate vs. Keep Running ruling)
  3. **Disruptable & Avoidable Cost** accounting
- **Business Model Calculator**: Splits pricing into **Monthly Base Fee + Savings Share %** with live ROI math.
- **SQLite 3 Storage**: Embedded relational database (`data/epochgate.db` locally, `/tmp/epochgate.db` automatically on Vercel serverless) with WAL mode and auto-seeded schema.
- **Founder Admin Console (`/admin`)**:
  - Self-service first-time setup where Aditya chooses his own **email and password** (salted `scrypt` hash + HMAC-SHA256 HttpOnly cookie).
  - Manage **Early Access** leads stored in SQLite.
  - Review warnings and rule on **Human Checkpoints**.
  - **Code & Deployment** section displaying the **Python 3.14** tech stack, runtime health check, live source code viewer, deployment logs, and read-only SQLite query console.

## Local Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Open:
- Public site: `http://localhost:8000`
- Founder Admin Console: `http://localhost:8000/admin`
- Health endpoint: `http://localhost:8000/api/health`

## Vercel Deployment (Python 3.14)

This repo is pre-configured for zero-error Vercel FastAPI deployment:
- `.python-version` pins `3.14`
- `pyproject.toml` sets `requires-python = ">=3.14,<3.15"` and `[tool.vercel] entrypoint = "main:app"`
- `public/` serves static assets directly from Vercel's CDN
- `db.py` detects `VERCEL` and writes SQLite safely to `/tmp/epochgate.db`

### Optional Vercel Environment Variables

| Variable | Purpose |
| --- | --- |
| `ADMIN_EMAIL` | Pre-bootstrap founder admin email on cold starts |
| `ADMIN_PASSWORD` | Pre-bootstrap founder admin password (min 8 chars) |
| `SESSION_SECRET` | Random secret (min 16 chars) so sessions survive cold starts |
| `SQLITE_DB_PATH` | Override SQLite path (defaults to `/tmp/epochgate.db` on Vercel) |

> Note: On serverless platforms like Vercel, `/tmp/epochgate.db` is ephemeral across cold starts and separate function instances. Setting `ADMIN_EMAIL` and `ADMIN_PASSWORD` ensures deterministic login, and the database schema auto-initializes cleanly whenever a fresh instance boots.
