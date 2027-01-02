# Local Development Quickstart (With or Without Docker)

## Option A — No Docker / No GitHub App (SQLite + 1-Click Dev Sign-in)

1. Set environment variables (Windows PowerShell):
   ```powershell
   $env:ENV="development"
   $env:MACCS_DEV_SEED="true"
   $env:DATABASE_URL="sqlite+aiosqlite:///./maccs_dev.db"
   ```
2. Initialize schema & start backend (`backend/`):
   ```powershell
   cd backend
   uv sync --dev
   uv run alembic upgrade head
   uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. Start frontend (`frontend/`):
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
4. Open **http://localhost:3000** and click **Dev Sign-in (Demo)**.
   - Automatically provisions `dev-owner` + `maccs-dev`, indexes `sample_ts_repo`, and seeds sample contexts, a conflict, and a checkpoint.
   - Use **Connect Repository** with any local folder path (`C:/path/to/ts-repo`) to parse and index local TS/JS projects without a GitHub App (`ENV=development` only).

## Option B — Full Docker Compose (PostgreSQL 17 + API + Worker + Frontend)

```powershell
Copy-Item .env.example .env
# Fill in GITHUB_CLIENT_ID / GITHUB_CLIENT_SECRET (and optional GitHub App keys)
docker compose -f infra/compose/docker-compose.yml up --build
```
