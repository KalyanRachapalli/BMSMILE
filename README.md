# BMSMiles

**Your campus. Your community. Your ride.**

BMSMiles helps BMSIT&M students, faculty, and staff coordinate carpool and bikepool journeys through approved campus points. Search for a seat, offer an individual or recurring ride, manage requests, and confirm boarding and arrival. Live operation requires approved institutional data and configuration.

## Run locally

Install Node.js 24 LTS with npm and Python 3.10 or newer. From this directory on Windows:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8501 --no-access-log
```

On Linux or macOS, use .venv/bin/python and npm in the same commands. Open [BMSMiles locally](http://localhost:8501). The production frontend build and API run from the same server. For frontend development, run the Python command in one terminal and npm --prefix frontend run dev in another, then open [Vite](http://localhost:5173).

## Data and configuration

The new application uses data/bmsmiles-web.db by default. This workspace contains a transactionally consistent copy of the prior working database. Use MOBILITY_DB_PATH for another copy or a new database. Keep data/mobility.db as the original. See the [migration guide](docs/DATABASE_MIGRATIONS.md).

- Follow the [synthetic demonstration](docs/DEMO.md) for working rider and driver workflows.
- The prior synthetic snapshot is not a source of reusable demo credentials. Create a fresh walkthrough database using the procedure in docs/DEMO.md; it generates random one-time passwords.
- For approved account provisioning, point MOBILITY_DB_PATH at the intended database and run `python -m core.auth create-admin admin-address@your-configured-domain`. See the [administrator guide](docs/ADMIN_GUIDE.md).
- Copy environment settings selectively from [.env.example](.env.example). Supply stable random secrets on real deployments. BMSMILES_ENABLE_REAL_TRIPS defaults to off.
- Docker instructions and required HTTPS configuration are in the [deployment guide](docs/DEPLOYMENT.md).

## Verification

```powershell
python -m pip install -r requirements-test.txt
python -m pytest -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
python -m pip install playwright
python -m playwright install chromium
python scripts/web_smoke.py --screenshots artifacts/screenshots
```

The Playwright script opens a disposable labelled synthetic database. Use `--channel msedge` to run with installed Microsoft Edge. The root requirements and production image use FastAPI. The former Streamlit interface is archived at [archive/streamlit_app](archive/streamlit_app/README.md) and is not imported by the active FastAPI app.

## Reference

- [User guide](docs/USER_GUIDE.md) and [Demo walkthrough](docs/DEMO.md)
- [Architecture](docs/ARCHITECTURE.md), [API](docs/API_REFERENCE.md), and [Matching](docs/MATCHING_ALGORITHM.md)
- [Security](SECURITY.md) and [privacy and consent](docs/PRIVACY_AND_CONSENT.md)
- [Feature status](docs/IMPLEMENTATION_STATUS.md), [test report](docs/TESTING_REPORT.md), and [limitations](docs/LIMITATIONS.md)

