import pytest

from core.admin import load_dashboard
from core.auth import authenticate
from core.db import database
from core.matcher import find_matches
from core.zones import CommuteNetwork, load_network
from seed_data import (
    ADMIN_LOCAL_PART,
    DEFAULT_SEED,
    DRIVER_LOCAL_PART,
    RIDER_LOCAL_PART,
    demo_email,
    seed_database,
)

REPORT_MONTH = "2026-12"


@pytest.fixture(scope="module")
def seeded(tmp_path_factory):
    destination = tmp_path_factory.mktemp("seed") / "demo.db"
    summary = seed_database(destination, month=REPORT_MONTH)
    return destination, summary


def _snapshot(path):
    with database(path) as conn:
        profiles = conn.execute(
            "SELECT p.*, c.email FROM profiles AS p JOIN contact_details AS c USING (user_id) ORDER BY c.email"
        )
        profile_values = [tuple(row) for row in profiles]
        reports = conn.execute(
            """
            SELECT user_id, month, adopted_mode, fuel_saved_litres, savings_inr, co2_saved_kg
            FROM impact_logs ORDER BY user_id, month
            """
        )
        return profile_values, [tuple(row) for row in reports]


def test_seed_population_and_demo_flows(seeded):
    path, summary = seeded
    assert summary.commuters == 180
    assert summary.month == REPORT_MONTH
    with database(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0] == 180
        assert conn.execute("SELECT COUNT(DISTINCT zone_id) FROM profiles").fetchone()[0] == 13
        assert conn.execute("SELECT COUNT(*) FROM users WHERE account_role = 'admin'").fetchone()[0] == 1
        mode_values = {row["current_mode"] for row in conn.execute("SELECT DISTINCT current_mode FROM profiles")}
        assert {"car", "bike", "bus", "walk"} <= mode_values
        assert conn.execute("SELECT COUNT(*) FROM impact_logs").fetchone()[0] == summary.reports

    admin = authenticate(demo_email(ADMIN_LOCAL_PART), summary.demo_password, path)
    driver = authenticate(demo_email(DRIVER_LOCAL_PART), summary.demo_password, path)
    rider = authenticate(demo_email(RIDER_LOCAL_PART), summary.demo_password, path)
    assert all(user_id is not None for user_id in (admin, driver, rider))
    assert authenticate(demo_email("commuter001.demo"), summary.demo_password, path) is None

    network = CommuteNetwork.from_config(*load_network())
    dashboard = load_dashboard(admin, network, path, month=REPORT_MONTH)
    assert len(dashboard.zone_counts) == 13
    assert sum(dashboard.zone_counts.values()) < summary.commuters
    assert dashboard.impact.adoption_rate is not None
    assert any(shuttle.corridor_id == "south" and shuttle.window_start == 510 for shuttle in dashboard.shuttles)
    assert any(match.user_id == rider and match.assessment.score == 70 for match in find_matches(driver, network, path))


def test_seed_reproducibility(seeded, tmp_path):
    original, first = seeded
    duplicate = tmp_path / "second.db"
    second = seed_database(duplicate, seed=DEFAULT_SEED, month=REPORT_MONTH)
    assert second == first
    assert _snapshot(original) == _snapshot(duplicate)


def test_seed_preserves_existing_destination(seeded):
    path, _ = seeded
    before = path.read_bytes()
    with pytest.raises(FileExistsError, match="already exists"):
        seed_database(path, month=REPORT_MONTH)
    assert path.read_bytes() == before


def test_invalid_seed_month_creates_no_database(tmp_path):
    path = tmp_path / "invalid.db"
    with pytest.raises(ValueError, match="YYYY-MM"):
        seed_database(path, month="2026-13")
    assert not path.exists()
