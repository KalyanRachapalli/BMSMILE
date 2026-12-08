import pytest

import config
from core.admin import load_dashboard
from core.impact import estimate_impact, save_monthly_impact
from archive.streamlit_app.pages.admin.dashboard import build_arrival_histogram
from archive.streamlit_app.pages.admin.map import build_commute_map


def test_small_zone_time_cells_are_absent_from_all_views(make_user, profile_factory, db_path, network):
    admin = make_user(admin=True)
    for _ in range(3):
        make_user(profile_factory(zone_id="hebbal"))
    for _ in range(2):
        # Same zone in a different, suppressed time bin.
        make_user(profile_factory(zone_id="hebbal", arrival_start=540, arrival_end=570))
        # Same arrival bin in a different, suppressed zone on another corridor.
        make_user(profile_factory(zone_id="kodigehalli"))

    data = load_dashboard(admin, network, db_path)
    assert [(cell.zone_id, cell.window_start, cell.commuters) for cell in data.cells] == [("hebbal", 510, 3)]
    assert data.zone_counts == {"hebbal": 3}
    assert data.corridor_counts == {"south": 3}
    assert data.arrival_counts == {510: 3}
    assert list(build_arrival_histogram(data.arrival_counts, data.window_minutes).data[0].y) == [3]
    html = build_commute_map(network, data.zone_counts).get_root().render()
    assert "Hebbal · 3 visible commuters" in html
    assert "Kodigehalli ·" not in html
    assert "Test commuter" not in html and "@bmsit.in" not in html
    assert "Visible commuter density" in html


def test_dashboard_requires_admin(make_user, db_path, network):
    commuter = make_user()
    with pytest.raises(PermissionError):
        load_dashboard(commuter, network, db_path)


def test_shuttle_threshold_is_exclusive_and_configurable(make_user, profile_factory, db_path, network, monkeypatch):
    monkeypatch.setattr(config, "SHUTTLE_THRESHOLD", 15)
    admin = make_user(admin=True)
    for _ in range(15):
        make_user(profile_factory())
    assert not load_dashboard(admin, network, db_path).shuttles

    make_user(profile_factory())
    result = load_dashboard(admin, network, db_path).shuttles
    assert [(route.corridor_id, route.window_start, route.commuters) for route in result] == [("south", 510, 16)]
    monkeypatch.setattr(config, "SHUTTLE_THRESHOLD", 16)
    assert not load_dashboard(admin, network, db_path).shuttles


def test_impact_report_and_adoption_suppression(make_user, profile_factory, db_path, network):
    month = "2026-12"
    admin = make_user(admin=True)
    visible = [make_user(profile_factory()) for _ in range(3)]
    hidden = [make_user(profile_factory(zone_id="kodigehalli")) for _ in range(2)]
    sample = estimate_impact(10, 20, "petrol", "carpool")
    for user in hidden + visible[:2]:
        assert save_monthly_impact(user, month, sample, db_path)
    suppressed = load_dashboard(admin, network, db_path, month=month).impact
    assert suppressed.adoption_rate is None and suppressed.fuel_saved_litres is None

    assert save_monthly_impact(visible[2], month, sample, db_path)
    summary = load_dashboard(admin, network, db_path, month=month).impact
    assert summary.fuel_saved_litres == pytest.approx(33)
    assert summary.savings_inr == pytest.approx(3366)
    assert summary.co2_saved_kg == pytest.approx(76.23)
    assert summary.adoption_rate is None

    for _ in range(3):
        make_user(profile_factory())
    assert load_dashboard(admin, network, db_path, month=month).impact.adoption_rate == pytest.approx(0.5)
