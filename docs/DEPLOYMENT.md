# VOLT — Production Deployment Architecture & Guide

## 1. Live Free-Tier Stack

- **Frontend (SPA)**: Vercel Hobby (`https://volt-derivatives.vercel.app`) — Root directory `frontend`, build command `npm run build`, output directory `dist`, SPA rewrite rules in [`frontend/vercel.json`](../frontend/vercel.json).
- **Backend (API)**: Render Free Web Service (`https://volt-derivatives-api.onrender.com`, Oregon US West) — Root directory `backend`, Python `3.10` pinned via [`backend/.python-version`](../backend/.python-version) and [`render.yaml`](../render.yaml).
- **Database**: Neon Free PostgreSQL 16 (`volt-derivatives`, AWS US West 2 Oregon) with SSL connection string (`VOLT_DATABASE_URL`, normalized automatically from `postgresql://` to `postgresql+psycopg2://`).
- **Local Development / Containers**: Local runs and [`docker-compose.yml`](../docker-compose.yml) continue to support SQLite (`sqlite:///./volt.db`) cleanly.

---

## 2. Build, Start & Health Verification

- **Backend Build**: `pip install -r requirements.txt`
- **Backend Start**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Liveness**: `GET /api/v1/health` → `{"status": "ok", ...}`
- **Readiness (DB check)**: `GET /api/v1/ready` → `{"status": "ready", "database_dialect": "postgresql", ...}` (`503` if database query fails)
- **OpenAPI Swagger**: `GET /docs`

---

## 3. Environment Variable Reference (Names Only)

### Render Backend
- `VOLT_ENV`: `production`
- `VOLT_LOG_LEVEL`: `INFO`
- `VOLT_DATABASE_URL`: Neon PostgreSQL SSL connection string
- `VOLT_CORS_ORIGINS`: `https://volt-derivatives.vercel.app` (explicit origin, wildcard `*` rejected)

### Vercel Frontend
- `VITE_API_BASE_URL`: `https://volt-derivatives-api.onrender.com/api/v1`

### GitHub Actions (`deploy.yml`)
- **Secrets**: `RENDER_DEPLOY_HOOK_URL`, `VERCEL_DEPLOY_HOOK_URL`
- **Variables**: `BACKEND_PUBLIC_URL`, `FRONTEND_PUBLIC_URL`

---

## 4. Known Free-Tier Limitations
- **Render Free Web Service** (512 MB RAM, 0.1 CPU) spins down after ~15 minutes of inactivity; the first request after idle incurs a ~30–60s cold-start delay while Uvicorn wakes and reconnects to Neon.
- **Neon Free PostgreSQL** scales compute to zero on inactivity (~300–500ms wakeup latency; handled safely via SQLAlchemy `pool_pre_ping=True`).
