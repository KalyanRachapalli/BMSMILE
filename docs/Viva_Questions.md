# Viva questions and answers
## Campus Mobility Matcher

### 1. What problem does the project solve?

It finds BMSIT&M commuters who can share part of a journey or coordinate a transit, walking, or cycling group. It uses a coarse residential zone and a time window so a first match requires little personal information.

### 2. What personal data do you store, and where?

The profile stores an alias, zone, commute windows, role, and travel and vehicle preferences. The user table stores a bcrypt password hash, app role and consent timestamp. The contact table stores the college email and phone number. Phone numbers are stored as plain text in SQLite, are not OTP-verified, and are visible only to the other participant after a driver accepts the ride request. The app collects no home address or GPS location.

### 3. What is a geohash, and why did you use named zones?

A geohash encodes a geographic region. Fewer characters give a coarser region, and five characters are one possible design choice. Named zones let users select a recognizable neighbourhood without sharing a coordinate and let the app encode a familiar corridor order. [PostGIS geohash documentation](https://postgis.net/docs/ST_GeoHash.html)

### 4. How does the app check college membership?

Registration validates the email format and the configured domain, which defaults to @bmsit.in. The prototype does not verify mailbox ownership. A campus pilot should use institutional sign-in or email verification.

### 5. What must happen before two commuters can see an email address?

The requester consents when sending and the recipient consents when accepting. The query checks that the viewer is a participant, that the request is accepted, and that both timestamps are present. Withdrawing consent closes future in-app access.

### 6. How do you compute the time overlap?

Subtract the later start from the earlier end and clamp the result to zero. The eligibility cutoff is 15 minutes. Windows of 08:30–09:00 and 08:45–09:15 overlap for 15 minutes. Windows touching at an endpoint overlap for zero minutes.

### 7. Why does the demo carpool score 70?

Hebbal to Jakkur is downstream on the South corridor, worth 30. Fifteen minutes out of a 30-minute window earns 15. Feasible roles earn 20. Seats earn 5, and neither sample commuter enabled willingness to switch. The total is 70.

### 8. How do corridor direction and adjacency work?

A corridor lists residential zones from its outer end toward campus. A rider downstream of a driver can meet along that modeled path. A neighbouring zone can also qualify for partial credit if a detour is possible. Both paths need real road-network verification.

### 9. How does the app choose a mode?

It checks carpool first, then walking or cycling for eligible zones within about 3 km estimated road distance, then applicable BMTC or metro feeder placeholders. Matching preferences and overlapping arrival times can produce group recommendations. A user can also retain their current mode.

### 10. How are the savings estimated?

The app multiplies straight-line centroid-to-campus distance by 1.3, then uses two trips per day over 22 days. Monthly distance divided by mileage gives solo fuel use. A carpool with n occupants saves (n − 1) / n of the baseline per occupant. Multiplying saved litres by price or the emission factor gives rupees or kilograms of avoided tailpipe CO₂.

### 11. What does the tree-years figure mean?

It divides avoided kilograms of CO₂ by an illustrative 60 kg per tree-year using an EPA urban-tree model. The figure is an equivalency. Actual sequestration varies with species, age, and site. [EPA calculation](https://www.epa.gov/energy/greenhouse-gas-equivalencies-calculator-calculations-and-references#trees)

### 12. How do you apply k-anonymity?

The dashboard groups profiles by zone and 30-minute arrival-start bin. It suppresses cells below k = 3 before every roll-up. Tables, the map and shuttle logic use the same visible cells. This protects against direct disclosure of small counts. Repeated releases and external information may still create inference risks.

### 13. How do shuttle suggestions and adoption work?

A corridor and arrival bin qualifies above 15 visible commuters, making 16 the first qualifying count. Zones shared by two corridors can contribute to both. Adoption divides visible reporting commuters by all visible commuters. Both the reporting and non-reporting groups must have at least three people.

### 14. What happens when someone deletes their account?

After password confirmation, SQLite deletes the user and cascades the deletion to the profile, contact, requests on either side and impact logs. Other accounts remain. Previously copied contact information is outside the app’s control.

### 15. What would you change for a larger deployment?

Filter candidates with indexes and page the ranked results. The current search scores the selected candidates and then sorts them, and SQLite serializes writes. A campus deployment would also benefit from durable database hosting, federated login, validated BMTC and routing data, shuttle scheduling and measured evaluation.
