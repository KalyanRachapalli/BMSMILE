# Privacy and consent

Commuters use an alias, zone, approved meeting stop, and time window. Registration stores a phone number in the account database as plain text (not encrypted at the application layer); no OTP or SMS is sent. Exact home addresses, live GPS, registration documents, and bank credentials are unnecessary. Public ride responses contain no private college emails or registration identifiers.

A new dated booking and contact consent are separate. The two participants must both consent before the API can return the other college email. After the driver accepts a ride request, the API returns each participant’s phone number only to the other booking participant; no phone OTP or SMS is sent. Pickup updates require the same participant, state, consent and block checks. Withdrawal clears email consent. Blocking ends in-app contact and prevents matching or messages where eligibility is checked. A recipient can retain information already seen.

Admin transport results only use publishable groups. Restricted reports are separately restricted. The account deletion control verifies the password before deleting account-linked personal data. Reports retained for moderation may keep records with deleted identities detached. See [draft operating policies](DRAFT_POLICIES.md) for topics needing campus approval.

