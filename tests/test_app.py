"""End-to-end tests through the HTTP routes, each on its own empty database."""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app as screenfit  # noqa: E402
import database  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE", str(tmp_path / "test.db"))
    database.init_db()
    client = screenfit.app.test_client()
    client.post("/register", data={"username": "jo", "password": "pw"})
    client.post("/budget", data={"category": ["Social"], "minutes": ["30"]})
    return client


def log_session(minutes):
    """Insert a finished session of a given length for today."""
    db = database.get_db()
    start = datetime.now() - timedelta(minutes=minutes)
    db.execute(
        "INSERT INTO sessions (user_id, category, started_at, ended_at, duration_minutes, date)"
        " VALUES (1, 'Social', ?, ?, ?, ?)",
        (start.isoformat(), datetime.now().isoformat(), minutes, date.today().isoformat()),
    )
    db.commit()
    db.close()


def complied():
    db = database.get_db()
    row = db.execute("SELECT complied FROM checkins").fetchone()
    db.close()
    return row["complied"]


@pytest.mark.parametrize("actual, budget, score", [(10, 30, 100), (30, 30, 100), (60, 30, 50), (5, 0, 100)])
def test_category_score(actual, budget, score):
    assert screenfit.category_score(actual, budget) == score


def test_pages_need_a_login():
    response = screenfit.app.test_client().get("/home")
    assert response.status_code == 302 and "/login" in response.location


def test_wrong_password_is_rejected(client):
    client.get("/logout")
    response = client.post("/login", data={"username": "jo", "password": "nope"})
    assert b"Invalid username or password" in response.data


def test_checkin_records_a_day_within_budget(client):
    log_session(20)
    client.post("/checkin")
    assert complied() == 1


def test_checkin_records_a_day_over_budget(client):
    log_session(45)
    client.post("/checkin")
    assert complied() == 0


def test_starting_a_session_stops_the_previous_one(client):
    client.post("/start", data={"category": "Social"})
    client.post("/start", data={"category": "Social"})
    db = database.get_db()
    running = db.execute("SELECT COUNT(*) FROM sessions WHERE ended_at IS NULL").fetchone()[0]
    db.close()
    assert running == 1
