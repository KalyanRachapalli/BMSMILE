# Phase 5 test cases

Run `python -m pytest -q` from the project directory. The latest recorded run on Python 3.12 passed **40 automated cases**, including parameterized cases.

| ID | Input | Expected output | Status |
|---|---|---|---|
| M01 | Same-zone, downstream-corridor, and adjacent-zone pair fixtures | Scores of 100, 70, and 60 with explanations | Pass |
| M02 | Reverse-order corridor pickup, insufficient seats, or rider with no seat request and no willingness to switch | Pair is ineligible for a carpool | Pass |
| M03 | Compatible pairs using bus, metro, walking, or cycling | Each receives the correct group mode | Pass |
| T01 | Identical, nested, touching, disjoint, and midnight-ending windows | Exact intersection in minutes, including zero for touching or disjoint windows | Pass |
| T02 | Arrival overlaps of 14 and 15 minutes | 14 is excluded and 15 is eligible | Pass |
| P01 | One three-person cell and two two-person cells | Only the three-person cell contributes to tables, histogram, and map counts | Pass |
| P02 | 15 and then 16 visible commuters in one corridor and arrival bin | Default threshold flags the bin at 16 | Pass |
| P03 | Two visible reporters plus two suppressed reporters, then three visible reporters | Impact totals appear at three visible reporters. Adoption requires three people on both sides | Pass |
| I01 | 10 km one way, 20 km/L petrol, two-person carpool, 22 days | 11 L, ₹1,122, 25.41 kg CO₂ and 0.4235 tree-years saved | Pass |
| I02 | 10 km one way, 20 km/L diesel, switch to bus, 22 days | 22 L, ₹1,980 and 58.96 kg CO₂ saved | Pass |
| C01 | Pending request, outsider or admin reads, mutual acceptance, and later withdrawal | Email appears only to the two participants during mutual consent | Pass |
| C02 | Two commuters send requests to each other simultaneously | One request row persists | Pass |
| D01 | Wrong password, then valid account deletion with profile, requests, and impact log | Wrong password preserves data. Valid deletion removes linked rows and preserves other accounts | Pass |
| S01 | Two fresh databases using the same seed and report month | Identical profile and impact report values. Both cover all 13 zones | Pass |
| S02 | Existing output file or invalid seed month | Existing file is preserved and invalid input creates no database | Pass |
