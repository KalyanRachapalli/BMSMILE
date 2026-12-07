# Architecture

```text
Browser -> React Router -> TanStack Query -> same-origin FastAPI /api/v1
                           |                      |
      Form validation, view state          Role, CSRF, payload validation
                                                  |
                                     Existing core Python services
                                     SQLite transaction boundaries
                                                  |
                          web sessions (SQLAlchemy Core) + original tables
```

React owns navigation, forms, Leaflet maps and Recharts. Layout, dialogs and controls share local components built with Tailwind and Radix primitives. Route, chart and map chunks load when needed. Vite proxies the API in development. FastAPI serves the built app in the standard local launch.

FastAPI obtains account identity from an opaque session cookie. Only a token digest is stored. Session expiry and the account's session epoch are checked at request time. Middleware enforces the configured web origin for write requests and protected write endpoints also check the session CSRF value. Production requires TLS and a stable secret.

The platform reuses profile, roster, safety, booking, impact and demand logic. The core SQLite services still own capacity, scheduling and consent transactions. SQLAlchemy Core manages the session service against the same versioned schema. The existing migrator is the schema authority.

Dated offer → filtered candidate → seat request → driver acceptance → rider confirmation → rider code verified by driver → both confirm arrival → completed. The participant pair gives and may withdraw consent independently of those state transitions. The legacy profile match request remains separately accessible.

Admin demand groups profile zone and 30-minute arrivals, filters out small cells, computes authorized aggregates, evaluates shuttle threshold, then rounds released counts. Only rounded demand and permitted totals leave the analytics endpoint. Moderation uses a separate grant and endpoints.

External SMTP is optional. Maps can show public tiles when available. Local approximate distances and curated stops support the core when tiles or live routing are unavailable.

