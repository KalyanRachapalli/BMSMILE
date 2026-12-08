# Security and privacy

The browser uses an opaque HttpOnly SameSite=Lax cookie. Store a stable random BMSMILES_SESSION_SECRET and use BMSMILES_ENV=production behind HTTPS so cookies are Secure. The server stores a digest with an expiry and checks the account session generation. Logout removes the session. Password changes and deactivation invalidate earlier sessions.

Write requests verify their Origin. Protected writes also check a signed session CSRF token. Protected API responses use no-store. Auth input errors exclude raw request values. Only use the configured origin and keep APIs and the frontend same-origin in production.

Accounts use bcrypt, configurable institutional domain checks and a five-minute lockout after five failed sign-ins. OTP codes use protected hashes, attempts, expiry and cooldown. Generated demo codes are available only in a marked synthetic installation. Campus roster administration is restricted to admins. Vehicle and licence information is self-reported and is not verified by the app.

Participant actions use server-owned identity, capacity and booking state. Contact and pickup-message APIs recheck mutual consent, roles and blocks. Admin data uses suppression and rounding. Reports are separately authorized. Review [privacy and consent](docs/PRIVACY_AND_CONSENT.md) and the [test report](docs/TESTING_REPORT.md) before enabling real data access.

Report issues privately to the installation operator. Keep database files and backups out of source control and container builds.

