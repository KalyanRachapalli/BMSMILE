# Matching and ranking

Dated discovery starts from open offers for the chosen residential stop, date and direction. It checks the selected campus point, vehicle availability and preferences, helmets for bikepool, clashes, both users’ ride eligibility, blocks, and available seats. It needs at least 15 common minutes across the proposed group and journey. Pending requests and confirming seats are rechecked against live capacity. Vehicle and licence details are self-reported and are not verified by the app.

Let overlap = max(0, min(end times) − max(start times)). The default dated score is 70 plus 30 times the overlap divided by the shorter window. The base points reward the selected pickup. The first pickup retains its full score, and each later position subtracts two points. All stops share the same seat capacity and campus scheduling window. Route order follows a configured corridor in the direction of travel. Best-match order uses score, overlap, time and ID. Other filters use actual window time, modeled contribution, estimated distance and open seats. Distance sorting is an approximation. Candidates using the same stop can have equal distances.

The older profile matcher remains available. It scores shared zones or corridors, arrival overlap, compatible roles and seats/switch preferences. The weighted rule is 40 + 30 + 20 + 10 with partial values. Carpool corridor order must lead toward campus, with neighboring zones as a fallback. Blocked pairs, ineligible peers and closed legacy requests are excluded.

Offline distance models use public centroids. Group compatibility is computed across selected members with a deterministic heuristic. There is no automatic live routing or machine learning. Ride-level arrival deadline and detour tolerance fields were removed because matching did not enforce them. Discovery only offers the driver's listed pickup stops and does not estimate road travel time.

