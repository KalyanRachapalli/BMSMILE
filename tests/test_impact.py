import pytest

from core.impact import get_monthly_impact, estimate_impact, save_monthly_impact
from core.zones import haversine_km


def test_haversine_and_road_factor(network):
    assert haversine_km(0, 0, 0, 0) == 0
    # One degree along the equator equals one 360th of a 6371-km sphere's circumference.
    assert haversine_km(0, 0, 0, 1) == pytest.approx(111.194927)
    zone = network.zones["hebbal"]
    campus = network.campus
    straight_line = haversine_km(zone["lat"], zone["lon"], campus["lat"], campus["lon"])
    assert network.distance_km("hebbal") == pytest.approx(straight_line * 1.3)


def test_two_person_carpool_with_hand_calculated_expected_values():
    # 10 km × 2 trips × 22 days = 440 km. At 20 km/L solo uses 22 L.
    # Half the solo fuel is saved: 11 L × ₹102 = ₹1122 and 11 L × 2.31 = 25.41 kg.
    result = estimate_impact(10, 20, "petrol", "carpool", 2)
    assert result.monthly_km == pytest.approx(440)
    assert result.baseline_fuel_litres == pytest.approx(22)
    assert result.savings_fraction == pytest.approx(0.5)
    assert result.fuel_saved_litres == pytest.approx(11)
    assert result.savings_inr == pytest.approx(1122)
    assert result.co2_saved_kg == pytest.approx(25.41)
    assert result.tree_years == pytest.approx(0.4235)


def test_diesel_transit_switch_with_hand_calculated_expected_values():
    # 440 km ÷ 20 km/L saves 22 L. At ₹90/L and 2.68 kg/L this is ₹1980 and 58.96 kg.
    result = estimate_impact(10, 20, "diesel", "bus")
    assert result.fuel_saved_litres == pytest.approx(22)
    assert result.savings_inr == pytest.approx(1980)
    assert result.co2_saved_kg == pytest.approx(58.96)


@pytest.mark.parametrize(
    "arguments",
    [(10, 0, "petrol", "bus"), (10, 20, "petrol", "carpool", 1), (-1, 20, "petrol", "bus")],
)
def test_impact_rejects_invalid_scenarios(arguments):
    with pytest.raises(ValueError):
        estimate_impact(*arguments)


def test_one_impact_report_per_user_and_month(make_user, profile_factory, db_path):
    month = "2026-12"
    commuter = make_user(profile_factory())
    previous = estimate_impact(10, 20, "petrol", "carpool")
    updated = estimate_impact(10, 20, "diesel", "bus")
    assert save_monthly_impact(commuter, month, previous, db_path)
    assert save_monthly_impact(commuter, month, updated, db_path)
    saved = get_monthly_impact(commuter, month, db_path)
    assert (saved["adopted_mode"], saved["savings_inr"]) == ("bus", 1980)
    assert get_monthly_impact(commuter, "2027-01", db_path) is None
