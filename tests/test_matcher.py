from dataclasses import replace

import pytest

from core.matcher import find_matches, overlap_minutes, score_match
from core.recommender import recommend


@pytest.mark.parametrize(
    ("windows", "expected"),
    [
        ((510, 540, 510, 540), 30),
        ((510, 540, 499, 555), 30),
        ((510, 540, 525, 555), 15),
        ((510, 540, 526, 555), 14),
        ((510, 540, 540, 570), 0),
        ((510, 540, 550, 580), 0),
        ((1425, 1440, 1400, 1440), 15),
    ],
)
def test_overlap_edges(windows, expected):
    assert overlap_minutes(*windows) == expected


@pytest.fixture
def driver(profile_factory):
    return profile_factory(
        alias="Driver", current_mode="car", vehicle_type="car",
        fuel_type="petrol", mileage_km_per_litre=15.0, seats_offered=2,
    )


@pytest.mark.parametrize(
    ("driver_zone", "rider_zone", "rider_start", "seats_needed", "switch", "score"),
    [
        ("hebbal", "hebbal", 510, 1, True, 100),
        ("hebbal", "jakkur", 525, 1, False, 70),
        ("hebbal", "kodigehalli", 525, 1, False, 60),
        ("hebbal", "jakkur", 526, 1, False, None),
        ("yelahanka_old_town", "hebbal", 510, 1, False, None),
        ("hebbal", "jakkur", 525, 3, False, None),
        ("hebbal", "jakkur", 525, 0, False, None),
    ],
)
def test_carpool_score_and_eligibility(
    driver, profile_factory, network, driver_zone, rider_zone, rider_start, seats_needed, switch, score
):
    driver = replace(driver, zone_id=driver_zone, willing_to_switch=switch)
    rider = profile_factory(
        zone_id=rider_zone, arrival_start=rider_start, arrival_end=rider_start + 30,
        seats_needed=seats_needed, willing_to_switch=switch,
    )
    match = score_match(driver, rider, network)
    if score is None:
        assert match is None
    else:
        assert match.score == score
        assert match.mode == "carpool"
        assert len(match.reasons) == 4
        assert score_match(rider, driver, network) == match


@pytest.mark.parametrize("mode", ["bus", "metro", "walk", "cycle"])
def test_group_mode_compatibility(mode, profile_factory, network):
    zone = "doddaballapur_road" if mode in {"walk", "cycle"} else "hebbal"
    traveler = profile_factory(zone_id=zone, current_mode=mode)
    peer = profile_factory(zone_id=zone, current_mode=mode, alias="Peer")
    match = score_match(traveler, peer, network)
    assert match.mode == mode
    assert match.score == 95


def test_ranked_matches_and_recommendation(driver, profile_factory, make_user, db_path, network):
    viewer = make_user(driver)
    corridor = make_user(profile_factory(alias="Corridor rider", zone_id="jakkur", seats_needed=1))
    same = make_user(profile_factory(alias="Same zone rider", seats_needed=1))
    make_user(profile_factory(alias="Later rider", seats_needed=1, arrival_start=565, arrival_end=600))
    matches = find_matches(viewer, network, db_path)
    assert [match.user_id for match in matches] == [same, corridor]
    assert matches[0].assessment.score > matches[1].assessment.score
    assert "South corridor" in matches[1].assessment.reasons[0]
    assert recommend(driver, matches, network).title == "Carpool"


def test_transit_placeholder_and_nearby_recommendation(profile_factory, network):
    metro = profile_factory(current_mode="metro", zone_id="hebbal")
    assert recommend(metro, [], network).title == "Metro feeder · demo placeholder"
    near = profile_factory(current_mode="walk", zone_id="doddaballapur_road")
    assert recommend(near, [], network).title == "Walk"
