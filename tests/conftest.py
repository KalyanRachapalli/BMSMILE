"""Isolated SQLite fixtures shared by the project tests."""

from dataclasses import replace
from itertools import count
import os
from pathlib import Path
from tempfile import TemporaryDirectory

_isolated_defaults = TemporaryDirectory(prefix="bmsmiles-tests-")
os.environ["MOBILITY_DB_PATH"] = str(Path(_isolated_defaults.name) / "default.db")

import bcrypt
import pytest

import config
from core.auth import create_admin, register_commuter
from core.db import initialize_database
from core.profiles import CommuteProfile, save_profile
from core.zones import CommuteNetwork, load_network

TEST_PASSWORD = "Synthetic-Test-Password!"


@pytest.fixture
def network():
    return CommuteNetwork.from_config(*load_network())


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "mobility.db"
    initialize_database(path)
    return path


@pytest.fixture
def profile_factory():
    def make(**changes):
        default = CommuteProfile(
            alias="Test commuter", campus_role="student", zone_id="hebbal",
            arrival_start=510, arrival_end=540, departure_start=960,
            departure_end=990, current_mode="bus",
        )
        return replace(default, **changes)
    return make


@pytest.fixture
def make_user(db_path, monkeypatch):
    # Keep the application default bcrypt cost unchanged. Tests create many
    # disposable accounts and use the minimum cost only inside this fixture.
    gensalt = bcrypt.gensalt
    monkeypatch.setattr(bcrypt, "gensalt", lambda: gensalt(rounds=4))
    ids = count(1)

    def make(profile=None, *, admin=False, email=None):
        if email is None:
            email = f"test{next(ids)}@{config.COLLEGE_EMAIL_DOMAIN.strip()}"
        register = create_admin if admin else register_commuter
        user_id = (register(email, TEST_PASSWORD, True, db_path) if admin else
                   register(email, TEST_PASSWORD, True, db_path, phone="+919000000001"))
        if profile is not None:
            save_profile(user_id, profile, db_path)
        return user_id

    return make


@pytest.fixture
def test_password():
    return TEST_PASSWORD
