# API reference

The API lives under /api/v1. Use /api/docs for the generated request schemas. /api/health tests SQLite responsiveness. Protected calls use the HttpOnly session cookie. State-changing requests must include the configured Origin and, after sign-in, the X-CSRF-Token value from /api/v1/auth/session. Frontend requests use same-origin URLs. Session, contact, booking, and verification responses use Cache-Control: no-store.

| Surface | Main endpoints |
|---|---|
| Entry | network, auth/session, auth/login, auth/register, auth/logout, auth/recovery, auth/reset |
| Verification and settings | verification/issue, verification/redeem, verification/identity, verification/adult, profile, profile/preferences, profile/setup, pickup-stops |
| Mobility | vehicles, rides, rides/search, rides/{id}/details, rides/{id}/request, rides/{id}/groups, schedule, interest |
| Bookings | trips, bookings/{id}/status, contact, consent, boarding-code, board, arrive, rating, block, report, settlement |
| Original matching | matches, matches/{peer}/request, requests and requests/{id}/contact |
| Account services | notifications, blocks, impact, impact/estimate, impact/report |
| Administration | admin/demand, admin/roster, admin/stops, admin/vehicles, admin/calendar, admin/pilots, admin/reports |

The core booking state starts at requested. The driver accepts or declines. The rider confirms an accepted request. Boarding requires the driver to verify the rider’s expiring code. The journey completes after both confirm arrival. Cancellation and no-show rules depend on the current state. Consent is separate. Pairwise consent remains separate from dated ride booking.

