# BMSMiles implementation and verification record

Historical record for the archived Streamlit build. The current FastAPI application does not require or expose administrator reviews for vehicle or licence details.

## Audit and baseline

This download had no Git metadata, versioned migrations, standalone branding assets or alternative frontend. Its Python and Streamlit code already supported sign-in, profiles, pairwise matching and consent, admin demand and individual impact. The original 40 pytest cases passed on Windows with Python 3.14.8 in 18.66 seconds. The new visual configuration uses a type wordmark and a maroon accent. No institution-supplied logo was available in the source.

The SQLite working copy was created via SQLite's backup API. It contains synthetic sample data. The original was not used as the new app or test database.

## Work by phase

| Phase | Changes and files | Verification |
|---|---|---|
| 0. Foundation | Added `core/migrations.py`, migration SQL, the original-path guard in `core/db.py`, and the isolated test default in `tests/conftest.py`. | Original baseline 40 passed. Backup and post-migration row comparison passed. |
| 1. Security and visual foundation | Updated `core/auth.py`, `app.py`, `pages/commuter/account.py` and `config.py`. Added `core/security.py` and `.streamlit/config.toml`. | Original regression suite passed after migration and login changes. Added lockout, code expiry, wrong attempts, reuse and sidebar sign-in coverage. |
| 2. Campus and vehicles | Added `core/campus.py` and `pages/admin/operations.py` for roster import, vehicle reviews, preferences and points. | Added roster and bike eligibility cases. |
| 3. Scheduling | Added `core/trips.py` and connected schedule and trip pages in `pages/commuter/mobility.py`. | Added idempotent creation, date/direction, holiday and reconfirmation cases. |
| 4. Matching and booking | Added `core/bookings.py` and `core/routing.py`. Connected dated trip and role filters and hardened legacy contact queries in `core/matcher.py`, `core/consent.py` and the existing match page. | Added 15-minute boundary, group availability and blocking, concurrent acceptance, cancellation and cost snapshot cases. Original matching tests retained. |
| 5. Costs and notifications | Added coordination schema, `core/notifications.py`, booking estimates, manual settlement and inbox screens. | Completed workflow checks cover confirmed snapshots and manual transitions. |
| 6. Safety | Added `core/safety.py` and booking-specific safety controls. | Tests cover one-time boarding, actor permissions, mutual arrival, contact withdrawal, moderation access and blocking. |
| 7. Analytics and impact | Updated `core/admin.py`, `core/privacy.py`, `core/impact.py`, dashboard/map/impact pages. Added wait-list and pilot operations. | Tests cover suppression, the 15/16 threshold, rounding, hidden exact percentages and detour estimates. |
| 8. Interface | Grouped navigation and screen flows in `app.py` and the new mobility/operations pages. Added `scripts/browser_smoke.py`. | Use the final verification section for browser coverage and limits. |
| 9. Optional services | Added SMTP provider and manual recording switches. Added `core/demo.py` for isolated synthetic walkthroughs. | Verification tests use a capture provider. No outside recipients or live services were contacted. |
| 10. Verification and handoff | Added deployment, demo, administrative, user, architecture, drafts and security documentation. Added dependency pins, Docker and CI configuration. | Use the final verification section for actual runtime and test results. |

During integration, the boarding fixture initially followed the real clock, the simulated Streamlit test used an incorrect entry point/database wrapper, and a changed map label broke a legacy rendering assertion. The boarding test now uses a fixed campus clock. The Streamlit test uses the repository entry point and isolated backing database. Legacy map helper callers retain their original label while the published dashboard explicitly marks rounded values as approximate. Original meaningful scenarios were kept.

## Migration results

| Version | Scope |
|---|---|
| 001 | Authentication counters, verification codes and consent versions |
| 002 | Campus roster, stops, vehicles, preferences and blocks |
| 003 | Recurrence, date exceptions, trips and calendar |
| 004 | Requests, seat bookings and commute interest |
| 005 | In-app notices and manual settlement records |
| 006 | Boarding, mutual arrival, reporting, review and ratings |
| 007 | Restricted moderator grants |
| 008 | Reminder preferences and pilot flags |
| 009 | Synthetic database provenance |
| 010 | Adult eligibility attestation |
| 011 | Stored passenger helmet and vehicle preferences |

The original SHA-256 before and after was `996679f8d213aec88a0af3e7314be86c2e24090971301876aec9b9eacbb57465`. Both databases passed SQLite integrity and foreign key checks. Full row comparisons matched across the nine legacy tables, including 181 users, 181 contacts, 180 profiles, zero existing requests and 70 impact reports. Migrations 1–11 were applied to the working copy. The regression tests include preservation of legacy consent lifecycle behavior, rollback and unsupported-version handling.

## Feature completion matrix

| Requirement | Status | Boundaries |
|---|---|---|
| Preserve existing app and database | Completed and verified | Working copy only. Legacy connections remain visibly separate. New published matching requires verification. |
| Account hardening, roster gate and role checks | Completed and verified | Synthetic credentials are generated for a new demo. Common-password rejection uses a small local list. |
| SMTP and recovery | Disabled pending configuration | Provider tests use test doubles. No real sender or recipient has been verified. |
| Campus profile and approved pickup network | Implemented but not fully verified | Faculty is represented by roster category. Saved waiting and no-smoking preferences are informational. Department and hostel preferences are absent. |
| Reviewed car and bike vehicles | Completed and verified | Administrative reviews record an actual manual action. No licence/registration service. |
| Recurring and one-off scheduling | Completed and verified | On-activity generation. Stop or replace a template to change its future generation. Existing dated commitments remain separate. |
| Discovery and group matching | Partially completed | Same-stop groups, shared windows, role, capacity and block checks work. Live multi-stop routing, deadline guarantees and reliability weighting are absent. |
| Booking and consent | Completed and verified | Immediate transactions protect allocation. Group inclusion never authorizes someone else's contact. |
| Price estimates and manual payment records | Completed and verified | Currency estimates use a fixed occupancy basis. No payment intent, money movement, receipt verification or price increases. Real use needs approval. |
| Boarding, completion, blocks and reports | Completed and verified | One-time code and restricted moderation. No automated emergency action. |
| Ratings and reliability | Partially completed | Private post-completion ratings are write-only. Public rating averages, multi-category reviews and reliability scoring are absent. |
| Notifications and cold-start support | Partially completed | In-app updates, on-activity reminders, interest and pilot flags. No push, SMS, background schedules, referrals or rewards. |
| Admin analytics and environmental impact | Partially completed | Rounded demand and shuttle suggestions, wait-list summaries, completed personal journeys and per-person estimated impact ranges. No utilization trends, broad filter builder or routed emissions. |
| Responsive UI and accessibility | Implemented but not fully verified | Desktop and mobile-width smoke checks cover selected journeys. No WCAG certification or physical iOS/Android device sweep. |
| Safety integrations, real rollout and payments | Requires institutional approval | Obtain a real roster, approved stops, calendar, operating policies, insurance and legal review before enabling a real rollout. |
| Live routing, trusted-contact messaging, share links, tracking, emergency alerts and offline booking sync | Not implemented | The app identifies unavailable functions. A routing protocol exists for a future configured provider. |
| Deployment and observability | Implemented but not fully verified | Dockerfile and CI are provided. No cloud deployment, Docker execution, or hosted CI run is claimed. |
| Retention and governance | Partially completed | Manual tool for expired codes and old read notices. Broader institutional retention, offline backup policy and formal privacy assessment are pending. |

## Final verification

- Baseline was 40 passed. Added 18 cases in `tests/test_platform.py`; existing assertions were preserved.
- Final pytest results were 58 passed, zero failed and zero skipped on each version. Python 3.10.22 took 50.87 seconds, 3.12.16 took 51.51 seconds and 3.14.8 took 47.64 seconds.
- Local dependency installation and dependency metadata checks succeeded on Windows with Python 3.10.22, 3.12.16 and 3.14.8.
- Headless Microsoft Edge desktop smoke at 1440 × 900 passed commuter sign-in, synthetic verification, vehicle creation, admin dashboard access and manual vehicle review. At 390 × 844 with touch emulation, it passed sign-in, the empty home state, navigation, the ride verification gate and a horizontal overflow check. The full booking and boarding flow was verified in the service integration tests.
- Thirty read-only calls on the bundled 180-profile synthetic data gave median backend times of 7.51 ms for legacy match ranking and 5.13 ms for the published admin dashboard. This measures only this local dataset, without rendering or concurrent load.
- The working server responds successfully at `http://localhost:8501/_stcore/health`.

## Remaining work

An approved owner needs to provide the real roster and any institutional domains, public campus stop definitions, academic calendar and operational contacts. Real rides, adult eligibility handling, insurance, cost-sharing, emergency response and data retention require institutional review. Use a separate real installation and configure an approved SMTP sender before enabling live verification. Run deployment, restore, accessibility, device and concurrent-load qualification before inviting real commuters. Provider work for live routing and messaging is optional and requires approved services and testing.

