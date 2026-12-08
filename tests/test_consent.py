from concurrent.futures import ThreadPoolExecutor

import pytest

import config
from core.auth import authenticate, delete_commuter, register_commuter
from core.consent import get_shared_email, list_requests, respond_to_request, send_request, withdraw_consent
from core.db import database
from core.impact import estimate_impact, get_monthly_impact, save_monthly_impact


@pytest.fixture
def pair(make_user, profile_factory):
    domain = config.COLLEGE_EMAIL_DOMAIN.strip()
    sender_email = f"driver.test@{domain}"
    recipient_email = f"rider.test@{domain}"
    sender = make_user(profile_factory(
        alias="Driver", current_mode="car", vehicle_type="car", fuel_type="petrol",
        mileage_km_per_litre=15.0, seats_offered=2,
    ), email=sender_email)
    recipient = make_user(profile_factory(alias="Rider", seats_needed=1), email=recipient_email)
    return sender, recipient, sender_email, recipient_email


def test_only_mutual_consent_and_participation_reveal_contact(pair, make_user, db_path):
    sender, recipient, sender_email, recipient_email = pair
    outsider = make_user()
    admin = make_user(admin=True)
    assert send_request(sender, recipient, db_path)
    request = list_requests(sender, db_path)[0]
    request_id = request["id"]
    assert request["status"] == "pending"
    assert "email" not in request.keys()
    for viewer in (sender, recipient, outsider, admin):
        assert get_shared_email(viewer, request_id, db_path) is None
    assert not respond_to_request(sender, request_id, True, db_path)
    assert not respond_to_request(outsider, request_id, True, db_path)
    assert respond_to_request(recipient, request_id, True, db_path)

    assert get_shared_email(sender, request_id, db_path) == recipient_email
    assert get_shared_email(recipient, request_id, db_path) == sender_email
    assert get_shared_email(outsider, request_id, db_path) is None
    assert get_shared_email(admin, request_id, db_path) is None
    assert withdraw_consent(sender, request_id, db_path)
    assert get_shared_email(sender, request_id, db_path) is None
    assert get_shared_email(recipient, request_id, db_path) is None


def test_rejection_never_reveals_contact(pair, db_path):
    sender, recipient, _, _ = pair
    assert send_request(sender, recipient, db_path)
    request_id = list_requests(recipient, db_path)[0]["id"]
    assert respond_to_request(recipient, request_id, False, db_path)
    assert not respond_to_request(recipient, request_id, True, db_path)
    assert list_requests(sender, db_path)[0]["status"] == "rejected"
    assert get_shared_email(sender, request_id, db_path) is None


def test_one_request_for_concurrent_reverse_sends(pair, db_path):
    sender, recipient, _, _ = pair
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(send_request, sender, recipient, db_path)
        second = pool.submit(send_request, recipient, sender, db_path)
        assert sum((first.result(), second.result())) == 1
    assert len(list_requests(sender, db_path)) == 1


def test_account_deletion_cascades_and_preserves_other_users(
    pair, make_user, profile_factory, test_password, db_path
):
    sender, recipient, _, recipient_email = pair
    another_rider = make_user(profile_factory(alias="Other rider"))
    # The account being deleted appears on both sides of different requests.
    assert send_request(sender, recipient, db_path)
    match_id = list_requests(recipient, db_path)[0]["id"]
    assert respond_to_request(recipient, match_id, True, db_path)
    assert send_request(recipient, another_rider, db_path)
    sample = estimate_impact(10, 20, "petrol", "bus")
    assert save_monthly_impact(recipient, "2026-12", sample, db_path)
    assert save_monthly_impact(sender, "2026-12", sample, db_path)

    assert not delete_commuter(recipient, "incorrect password", db_path)
    assert authenticate(recipient_email, test_password, db_path) == recipient
    assert delete_commuter(recipient, test_password, db_path)
    assert authenticate(recipient_email, test_password, db_path) is None
    assert get_shared_email(sender, match_id, db_path) is None
    assert not list_requests(another_rider, db_path)
    assert get_monthly_impact(sender, "2026-12", db_path) is not None
    with database(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 2
        for table in ("profiles", "contact_details", "impact_logs"):
            assert conn.execute(f"SELECT 1 FROM {table} WHERE user_id = ?", (recipient,)).fetchone() is None
        assert conn.execute(
            "SELECT 1 FROM match_requests WHERE recipient_id = ? OR requester_id = ?", (recipient, recipient)
        ).fetchone() is None
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_registration_rejects_wrong_domain_and_missing_consent(db_path, test_password):
    domain = config.COLLEGE_EMAIL_DOMAIN.strip()
    with pytest.raises(ValueError, match="college email"):
        register_commuter(f"demo@{domain}.invalid", test_password, True, db_path, phone="+919000000001")
    with pytest.raises(ValueError, match="privacy notice"):
        register_commuter(f"demo@{domain}", test_password, False, db_path, phone="+919000000001")
    with database(db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
