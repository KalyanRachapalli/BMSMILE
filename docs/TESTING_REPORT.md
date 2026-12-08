# BMSMiles testing report

Historical report: this walkthrough predates removal of vehicle and licence review. The current application does not require or expose administrator reviews for those details.

## Automated results

| Check | Environment | Result |
|---|---|---|
| Original repository baseline | Windows, CPython 3.14.8 | 58 passed in 53.54 seconds |
| Final test suite | Windows, isolated CPython 3.10.22 | 62 passed in 52.83 seconds |
| Final test suite | Windows, isolated CPython 3.12.16 | 62 passed in 52.92 seconds |
| Final test suite | Windows, isolated CPython 3.14.8 | 62 passed in 50.18 seconds |
| Frontend TypeScript and build | Node 24.22.3, Vite 7.3.8 | Passed |
| Frontend unit tests | Node 24.22.3, Vitest 4.1.12 | 4 passed |
| Frontend dependency audit | npm 11.6.2 | 0 reported vulnerabilities after dependency updates |
| Python dependency metadata checks | All three isolated environments | Compatible |
| Production-style local start from built assets | FastAPI/Uvicorn, port 8501 | Passed |
| Docker and hosted CI | Configuration provided | Execution not verified in this environment |

The 58 existing tests are unchanged. Four additional HTTP tests cover registration, session cookies and CSRF, protected role checks, verification and replay, dated seat requests, contribution acceptance, pairwise contact and pickup-message rules, and saved-search ownership. The suite still covers original matching, consent, privacy, scheduling and concurrent booking. Versions above are the ones that actually ran. The API test runner emits a Starlette HTTP client deprecation warning. The Python 3.10 run also emits a telemetry dependency warning. The frontend build emits harmless annotations warnings in Zod dependencies.

## Browser verification

The final Microsoft Edge Chromium walkthrough passed using a disposable synthetic database. It exercised registration, onboarding, fictional institutional ID and code verification, vehicle review, recurring offer, discovery, details, booking, mutual consent and withdrawal, boarding, arrival, private rating, block/report, impact and administration. It checked overflow at 360, 390, 768, 1024 and 1440 CSS pixels and verified the rendered commuter home and mobile navigation at 390 px. This is browser emulation. Formal accessibility conformance and physical-device testing remain unverified. [Screen captures](SCREENSHOTS.md)

Visual review improved the landing headline fit, replaced a flat map fallback with a labeled schematic view, and reduced duplicate map mounts on mobile. During end-to-end work a registration redirect was fixed, and a browser fixture was corrected to respect the declared passenger capacity.

## Database and runtime

Original SHA-256 is `996679f8d213aec88a0af3e7314be86c2e24090971301876aec9b9eacbb57465` before and after. The original, prior working database, and new web database each returned SQLite integrity OK and no foreign key violations. The web copy preserves every row in all 35 prior application tables, including 182 user records. Schema versions 12 and 13 add web sessions, identity proofs, saved searches and pickup messages without replacing prior records.

Eight sequential local samples gave median server response times around 8.8 ms for the HTML shell, 8.0 ms for health, and 10.0 ms for public network data. Initial entry JavaScript is 144.81 kB gzip. The map, auth and analytics bundles load on demand. These are local measurements without device throttling or sustained concurrent load.

## Security review

Server-derived identities and roles, password hashing and lockouts, hashed session IDs, expiry/epoch checks, origin and CSRF checks, cached response headers, synthetic OTP separation, participant ownership, duplicate capacity protections, and aggregate-only admin response fields were inspected or covered by tests. Approvals and operations for a real campus deployment still require institutional review, a TLS configuration check, real email delivery tests, and production load and monitoring validation.

