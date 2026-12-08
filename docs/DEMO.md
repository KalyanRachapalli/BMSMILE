# Synthetic demo for BMSMiles

Run after installing the backend requirements and building React. Use a new database filename.

```powershell
python -m core.demo --db data/web-walkthrough.db
$env:MOBILITY_DB_PATH = 'data/web-walkthrough.db'
$env:BMSMILES_DEMO = '1'
$env:BMSMILES_SECRET = python -c "import secrets; print(secrets.token_urlsafe(40))"
$env:BMSMILES_ORIGINS = 'http://localhost:8502,http://127.0.0.1:8502'
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8502 --no-access-log
```

Save the generated synthetic passwords from the interactive terminal. Open the site at [localhost:8502](http://localhost:8502). The synthetic driver roster ID is SYNTHETIC1 and the synthetic rider roster ID is SYNTHETIC2. Synthetic demo accounts use randomly generated one-time passwords; no shared password is built into the repository.

1. Register a fictional address to see commute setup immediately after sign-in. Use the seeded synthetic driver and rider in separate browser sessions to try the full trip.
2. Complete the five setup steps. The seeded driver and rider already have Hebbal profiles. Then open **Account → Ride access**, generate and redeem a demo code, and confirm the matching fictional campus ID to enable booking.
3. Add a fictional vehicle as driver. Use the synthetic admin account to record its vehicle and licence reviews. Use review dates covering the offer.
4. Publish an inbound recurring offer or one-time ride from the synthetic Hebbal meeting point to the synthetic campus point. For boarding during a live demonstration, pick a date/window containing the current campus time.
5. Search as rider with the same endpoint and a window with at least 15 common minutes. Review the ride and send one seat request.
6. The driver accepts in My trips → Requests. The rider confirms the contribution estimate. Check optional mutual consent and pickup updates.
7. Open the confirmed trip and generate a rider boarding code. Enter it in the driver's session. Both people must confirm arrival. Rate the completed trip if desired.
8. Submit a synthetic report and review it as the synthetic moderator. Explore blocking, the Safety centre and My impact.
9. The small synthetic cohort is intentionally suppressed in demand views. The separate browser smoke fixture adds clearly synthetic profiles to exercise the shuttle threshold and charts.

No actual mail, payment or emergency provider is used in this demonstration.

