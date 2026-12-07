# Campus Mobility Matcher
## 11-slide PowerPoint outline with speaker notes

Use the figures in the project report for the architecture, ER diagram and data flows. Capture any screens using the synthetic demo.

### Slide 1 — Title

**On slide**

- Campus Mobility Matcher
- A Privacy-Preserving Commute Optimization System
- BMS Institute of Technology and Management, Yelahanka, Bengaluru
- Presenter name, USN and guide

**Speaker notes**

“I built a campus commute matcher that ranks compatible journeys using residential zones and arrival windows. It also gives the transport committee an aggregate view for planning shuttle trials.”

### Slide 2 — Problem and objectives

**On slide**

- Solo trips can overlap by arrival time and corridor
- Exact home or live location adds a disclosure concern
- Match by zone and arrival window
- Recommend modes and model savings

**Speaker notes**

“The project asks whether coarse information is enough to start a conversation about a shared trip. The campus is the common destination. The evaluation uses synthetic data, so its results describe the demo rather than measured demand at BMSIT&M.”

### Slide 3 — Existing services and design choice

**On slide**

- Quick Ride supports ride sharing using pickup and drop information
- BlaBlaCar’s policy describes phone sharing with travel companions
- Campus users select predefined residential zones
- College email is shared after mutual consent

**Speaker notes**

“Commercial products support detailed trip coordination. Quick Ride’s policy lists trip and device-location data, and BlaBlaCar describes telephone-number sharing for coordinating a booked trip. Our campus use case starts with a zone, alias and arrival window.”  
[Quick Ride privacy policy](https://quickride.in/privacy-policy.php) · [BlaBlaCar India privacy policy](https://legal.blablacar.com/en-in/privacy-policy/)

### Slide 4 — Architecture

**On slide**

- Streamlit role-aware navigation
- Python matching, consent, impact and privacy services
- SQLite with a separate contact table
- Folium and Plotly for admin aggregates

**Speaker notes**

“Streamlit routes authenticated users to commuter or admin views. Python services run parameterized SQLite queries. The dashboard checks the admin role again before reading aggregates. The browser receives public routes and counts that pass the suppression rule.”

**Visual** — System architecture figure.

### Slide 5 — Data and consent

**On slide**

- Commuter profile stores alias, zone, schedule and preferences
- Contact table stores college email
- Requester consents when sending
- Recipient consents when accepting

**Speaker notes**

“Passwords are hashed with bcrypt. The contact query checks participation, accepted status, and both consent timestamps. Withdrawal blocks future in-app reveal. Account deletion cascades to linked profile, contact, request and impact rows.”

**Visual** — ER diagram or pending and accepted request screens.

### Slide 6 — Scoring and travel modes

| Category | Maximum |
|---|---:|
| Zone or corridor | 40 |
| Arrival overlap | 30 |
| Commuter compatibility | 20 |
| Seats and willingness | 10 |

**Speaker notes**

“A pair needs at least 15 minutes of arrival overlap. Hebbal to Jakkur works as a campus-bound pickup on the South corridor. The demo pair scores 30 plus 15 plus 20 plus 5, or 70. The recommender checks carpool, nearby walking or cycling, and placeholder bus or metro options.”

### Slide 7 — Personal impact

**On slide**

- Public centroid distance × 1.3
- 22 working days and two trips per day
- Fuel cost and tailpipe CO₂ against solo driving
- Carpool savings share of (n − 1) / n per occupant

**Speaker notes**

“For a one-way road estimate of 10 km and mileage of 20 km/L, one solo vehicle uses 22 litres per month. Two people sharing it allocate 11 litres to each. At the configured petrol assumptions, each avoids 11 litres, ₹1,122 and 25.41 kg of tailpipe CO₂.”

### Slide 8 — Admin privacy and shuttle planning

**On slide**

- Aggregate by zone and 30-minute arrival start
- Suppress cells with fewer than three commuters
- Reuse visible cells in tables, charts and maps
- Flag shuttle windows above 15 visible commuters

**Speaker notes**

“Suppression happens before roll-ups, so zone totals exclude their suppressed bins. A commuter can count toward more than one corridor when paths share a zone. A recommendation signals modeled demand for committee review.”

### Slide 9 — Verification

**On slide**

- 40 passing pytest cases
- Score, time overlap and threshold boundaries
- Consent, deletion, and aggregate suppression
- Hand-checked impact and reproducible seed data

**Speaker notes**

“Tests cover 14 versus 15 minutes of arrival overlap and 15 versus 16 visible commuters for a shuttle. The consent tests cover a third commuter and an admin. The deletion test checks that linked rows disappear while other accounts remain.”

### Slide 10 — Synthetic demo results

**On slide**

- 180 profiles, 13 zones and four corridors
- 168 visible commuters and five shuttle windows
- 66 visible reports out of 70 generated
- 39.3% reported adoption among visible commuters

**Speaker notes**

“With the default seed, South 08:30–09:00 has 44 visible commuters. The December 2026 snapshot estimates 1,465.1 litres of private fuel and 3,400.3 kg of tailpipe CO₂ avoided across visible reports. These are modeled sample figures.”

### Slide 11 — Limitations and next steps

**On slide**

- Approximate centroids, schematic corridors, and transit placeholders
- Current signup checks the email domain
- Future routing, verified BMTC data, and shuttle scheduling
- Campus sign-in and a field pilot

**Speaker notes**

“The model uses approximate distance and self-reported adoption. A future pilot would verify routes and transit services, use the college identity provider, and compare the modeled results with measured journeys.”
