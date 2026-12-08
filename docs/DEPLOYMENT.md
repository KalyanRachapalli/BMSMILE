# Deployment

See the README for local Windows and Linux commands. To build and run the production stack from source with a persistent volume:

```sh
docker compose up --build
```

Open localhost:8501. The multi-stage image builds React with Node 24, runs FastAPI as a non-root user and excludes the original SQLite file. The named volume holds the working DB and configured uploads directory. The health check calls /api/health. Run exactly one Uvicorn worker for a database: maintenance and queued mail delivery are hosted in the web process. For horizontal scaling, first move these scheduled tasks into a single separately coordinated worker.

For an approved HTTPS deployment set BMSMILES_ENV=production, BMSMILES_DEMO=0, exact BMSMILES_ORIGINS, random stable BMSMILES_SESSION_SECRET and BMSMILES_SECRET values of at least 32 bytes, and writable persistent MOBILITY_DB_PATH and BMSMILES_UPLOADS_DIR paths. Production refuses startup with demo mode enabled or a database marked synthetic. Set a request body limit at ingress and keep access logging free of credentials. Real-date rides require institutional approval, an authorized roster and verified locations. Use a separate production database. Configure SMTP if mail ownership validation is approved. No roster bypass is implemented.

