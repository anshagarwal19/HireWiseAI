# HireWise AI

A hiring platform powered by AI for candidate analysis, interview scheduling, and onboarding.

## 📦 One-Click Setup

### Prerequisites & Versions

- **OS**: Windows 10/11
- **Node.js**: >= 18 (LTS)
- **Python**: >= 3.10
- **MongoDB**: >= 6.0 (local or Atlas cloud)
- **Git**: >= 2.0

### start_hirewise.bat Script

Run `start_hirewise.bat` from the project root to:

1. Check that Python, Node.js, and npm are available.
2. Create missing `.env` files from the examples.
3. Install backend and frontend dependencies.
4. Start FastAPI at `http://localhost:8000` and Vite at `http://localhost:5173` in separate windows.
5. Open the frontend in your browser.

The backend health endpoint works without MongoDB or AI credentials. Configure `MONGODB_URI`
and `GEMINI_API_KEY` in `backend\.env` to enable database-backed and AI features.
The backend root (`http://localhost:8000/`) returns API information; use
`http://localhost:5173/` for the frontend and `http://localhost:8000/docs` for API documentation.

#### Prerequisites

- **Python >= 3.10** from https://python.org (add to PATH during installation)
- **Node.js >= 18** and **npm** from https://nodejs.org
- **MongoDB** - either local (Community Edition, service running) or Atlas cloud cluster
- **Git** - optional for cloning, but the script assumes the project is already on disk

#### MongoDB Setup

- **Local**: Install MongoDB Community Edition, start the service, use connection string `mongodb://localhost:27017/hirewise`
- **Cloud (Atlas)**: 
  1. Go to [mongodb.com/atlas](https://www.mongodb.com/atlas)
  2. Create a free cluster
  2. Click "Connect" → "Driver" → "Python"
  3. Copy the connection string (replace `<password>` with your secure password)
  3. Set `MONGODB_URI` in `backend\.env`

#### Running the Script

1. Double-click `start_hirewise.bat` or run it from a Command Prompt.
2. The script installs dependencies and starts both servers.
3. A browser window opens to `http://localhost:5173`.

You can also start the frontend from the project root with `npm run dev` and build it with
`npm run build`. Start the backend from `backend` with
`venv\Scripts\python.exe -m uvicorn app.main:app --reload`.

### Deploying Frontend and Backend

- Set `VITE_API_BASE_URL` in the frontend hosting provider's **build environment** to the
  public HTTPS origin of the deployed backend (for example, `https://api.example.com`).
  Vite embeds this value into the frontend build; do not use `localhost` or `127.0.0.1`
  for a public deployment.
- Set `FRONTEND_ORIGIN` in the backend environment to the frontend's exact public origin
  (for example, `https://hirewise.example.com`, with no path or trailing slash). The API
  uses this value for CORS.
- Rebuild and redeploy the frontend after changing `VITE_API_BASE_URL`. It is a public
  URL, not a secret.
- Configure Supabase Auth and set frontend build variables `VITE_SUPABASE_URL` and
  `VITE_SUPABASE_ANON_KEY` to the project's URL and publishable/anon key. Set backend
  `SUPABASE_URL` to the same project URL. The backend verifies bearer access tokens
  against Supabase signing keys and scopes MongoDB records by the verified Supabase user ID.
- For signup confirmation emails, set Supabase **Authentication → URL Configuration → Site URL**
  to `https://hire-wise-ai-45x3.vercel.app` and add that origin (and its `/` URL) to
  **Redirect URLs**. The production frontend sends this redirect explicitly; local development
  sends the current local origin. If you use another production domain, set the frontend
  build variable `VITE_AUTH_REDIRECT_URL` to that deployed URL and add it to Supabase's
  Redirect URLs, then rebuild. Keep the Supabase confirmation email template using
  `{{ .ConfirmationURL }}` so the requested redirect is honored.
- For a one-time migration of existing unowned records, set backend
  `LEGACY_DATA_OWNER_ID` to the intended HR user's Supabase Auth UUID and restart the API.
  Verify the migration log, then remove that variable and restart. Without this explicit
  migration, old records without an owner remain inaccessible to authenticated users.
- Existing globally unique candidate-email indexes are replaced at startup with
  per-account uniqueness. Ensure the backend database user has permission to drop/create
  indexes during the first authenticated deployment.

During local development, frontend requests stay on `/api` and Vite proxies them to the
backend URL in `frontend\.env` (default: `http://127.0.0.1:8000`).

#### Stopping the App

- Press **Ctrl+C** in the **Backend** server window (the one running uvicorn)
- Press **Ctrl+C** in the **Frontend** server window (the one running npm run dev)
- Both windows will close, and the platform will shut down gracefully

### Verifying the Script Works

- **First run**: The script creates `backend\venv`, installs packages, creates missing environment files, and starts both servers.
- **Later runs**: The script reuses the virtual environment and updates installed dependencies before starting both servers.

### Requirements File

- `backend\requirements.txt`: `fastapi`, `uvicorn`, `pydantic-settings`, `python-dotenv`

### License

MIT License - see accompanying LICENSE file for details.