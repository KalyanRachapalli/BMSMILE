# Deployment

See the README for local Windows and Linux commands. To build and run the production stack from source with a persistent volume:

```sh
docker compose up --build
```

Open localhost:8501. The multi-stage image builds React with Node 24, runs FastAPI as a non-root user and excludes the original SQLite file. The named volume holds the working DB. The health check calls /api/health.

For an approved HTTPS deployment set BMSMILES_ENV=production, exact BMSMILES_ORIGINS, random stable BMSMILES_SESSION_SECRET, random BMSMILES_SECRET, and a writable persistent SQLite path. Set a request body limit at the ingress and keep access logging free of credentials. Real-date rides require institutional approval, an authorized roster and verified locations. Use a separate production database. Configure SMTP if mail ownership validation is approved. Do not share test credentials with real users.

