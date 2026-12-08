# BMSMiles full-stack migration

## Executive summary

BMSMiles has a React and TypeScript web application and a FastAPI API. It runs locally from one server and preserves the prior SQLite data and business services. Commuters register with a college-domain email, manage profiles and vehicles, offer and find campus rides, and complete a booking from seat request through arrival. Ride access does not require a campus roster match, institutional ID or ride verification code. Vehicle and licence details are self-reported, and admins examine privacy-filtered analytics.

This checkout had no Git metadata or standalone brand asset. The original BMSMiles name remains, with a new route mark and the requested proposed navy and red palette. Experience references were reviewed for route-first input, verified communities and scheduled shared rides. [HOPR](https://hopr.mobi/) · [Uber](https://www.uber.com/in/en/ride/) · [BlaBlaCar](https://www.blablacar.in/)

## Phase and parity record

| Phase / feature | Status | Files and evidence |
|---|---|---|
| Inspection and data safety | Completed and verified | The baseline had 58 passing cases. Backed up the previous working database with SQLite's backup API. The original SHA-256 is recorded in the testing report. |
| Architecture and startup | Completed and verified | frontend/, backend/, requirements-web.txt and core/migrations/012_web_sessions.sql. Existing services remain in core/. Previous Streamlit UI is kept for explicit legacy use. |
| Landing, sign-in and onboarding | Completed and verified in synthetic mode | frontend/src/Public.tsx, Auth.tsx, Account.tsx, backend/accounts.py. Registration requires the configured college email domain. Ride access requires a commute profile and enabled rides; separate email, roster, institutional ID and age verification gates are removed. |
| Profiles, preferences, vehicles and scheduling | Completed and verified for core scenarios | Account.tsx, Rides.tsx, backend/journey.py and core campus/trip services. Dated, recurring, edit, skip and stop-generation controls shipped. Browser journey used a recurring carpool. Two-wheeler limits and helmets are covered by backend regression tests. |
| Discovery and matching | Completed and verified for eligible same-stop trips | Rides.tsx and core/bookings.py. Results use real records. Search supports date, direction, stop, campus point, vehicle, cost, open seats and sorting. Legacy compatibility remains in Commute matches. Live detour calculation is unavailable. |
| Booking lifecycle and privacy | Completed and verified | Journeys.tsx, backend/journey.py and core/bookings.py. The browser journey covered request, acceptance, cost acknowledgement, confirmation, consent, withdrawal, boarding and mutual arrival. |
| Cost estimates and payments | Estimates completed and verified. External payments disabled | Fixed forecast and accepted cost snapshot. Optional manual states reuse existing core logic. Actual payment or UPI dispatch needs an approved provider and policy. |
| Safety, private ratings and moderation | Completed and verified for booking controls | Journeys.tsx, core/safety.py and admin restricted reports. Live emergency dispatch, live sharing, trusted contacts and external notifications are unavailable. |
| Notifications and commute convenience | Implemented. Backend authorization verified | In-app inbox, reminder preferences, saved searches, preset pickup messages and a manual shareable trip summary. Migration 013 adds search and messaging tables. Message access stops on consent withdrawal. |
| Administrative transport insights | Completed and verified for preserved views | Analytics.tsx, backend/operations.py and existing core analytics. Demand, maps, shuttle, calendar, roster and impact are accessible with backend role gates. No vehicle/licence approval workflow, direct ride intervention UI or utilization trend dashboard. |
| Personal impact | Completed and verified | Existing estimate methodology with assumptions and detour range, plus completed trip counts. |
| Responsive presentation and PWA | Core interface verified. Installation not fully verified | Mobile bottom navigation, desktop map view, collapsible controls, offline public fallback and route splitting. Browser viewport and screenshots in testing report. Physical devices and formal accessibility audit remain untested. |
| Deployment and approvals | Local launch verified. Hosted and Docker execution not verified | Dockerfile, compose, CI workflow and environment example provided. Live alerts, production integrations and external rollout remain gated. |

## Remaining work and resumption

The new web application runs locally. If extending it, start with an institutionally approved roster, approved points and real SMTP provider verification, then perform a scoped production deployment and accessibility review. Optional infrastructure and incomplete product features are listed in [Limitations](LIMITATIONS.md). [Prior Streamlit implementation record](STREAMLIT_IMPLEMENTATION_STATUS.md)

