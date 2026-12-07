# Administrator guide

## Prepare the installation

Run `python -m core.auth create-admin admin-address@your-configured-domain` against a selected working database from a trusted terminal. Choose an approved individual administrator account and store the password securely. Provide restricted moderation privileges separately with `python -m core.safety ADMIN_USER_ID` after verifying the numeric admin account locally. A transport administrator without that grant cannot read moderation reports.

## Campus operations

- Import an approved CSV using the exact header `identity_id,email,category,active`. Supported categories are student, faculty and staff. Use `1` or `0` for active status. The preview checks CSV structure, accepted domain and duplicates. Conflicts with existing identities fail transactionally. Omitted rows remain unchanged.
- Approve public residential stops in an existing zone and at least one campus point. Add coordinates only when verified. Deactivate retired points to preserve historical references.
- Record a vehicle and licence review separately and only after the relevant checks have been conducted. Enter the actual review expiry dates. An approval in the admin screen is a manual record.
- Add approved calendar entries. New holiday instances are skipped. Existing journeys affected by changes require a driver review and reconfirmation.
- Use the restricted queue to review reports, document outcomes and record approved temporary restrictions. Reports are allegations until reviewed.
- Use visible demand for planning. Cells below three are suppressed first. Published counts are rounded. A shuttle recommendation is eligible above 15 visible commuters in the relevant corridor and arrival bin. Pilot flags are planning designations.

## Database review and migration

Stop processes writing to the target database before migration and keep an independent backup. Create a consistent copy with `python -m core.migrations --snapshot-original --db data/review-copy.db`. Inspect the copy, compare key records and test application access. For other databases, use SQLite’s backup command or `core.migrations.copy_database` with source and destination paths.

Use `python -m core.migrations --db data/review-copy.db` to apply pending versions. Repeating it is safe. Streamlit also initializes its selected working database. If anything fails, keep the original untouched and restart from a fresh copy of the backup with the previous application build. There are no automatic down migrations.

After review, the owner can explicitly invoke `python -m core.migrations --db data/mobility.db --upgrade-original`. This modifies that file. Preserve an independent backup first. Normal application startup deliberately protects this particular bundled path. For operation, use a copy outside the reserved original location.

Preview routine cleanup with `python -m core.retention --read-notification-days 90`. Add `--apply` only after reviewing the installation's retention policy. This removes expired codes, stale issuance counters and read notifications older than the selected threshold from the configured working database.

