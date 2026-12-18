from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app import db, main

NOW = datetime(2026, 12, 18, 10, 0)


@pytest.fixture
def client(tmp_path):
    conn = db.connect(tmp_path / "test.db")
    db.init_db(conn)
    main.app.dependency_overrides[main.get_conn] = lambda: conn
    main.app.dependency_overrides[main.get_now] = lambda: NOW
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()
    conn.close()


def make_med(client, **kw):
    pet = client.post("/api/pets", json={"name": "Rex"}).json()
    body = {"name": "Medicine A", "pills_per_dose": 1, "times": "07:00,19:00",
            "stock": 10, "start_date": "2026-12-01"} | kw
    r = client.post(f"/api/pets/{pet['id']}/medications", json=body)
    assert r.status_code == 201, r.text
    return pet, r.json()


def test_new_medication_shows_due_and_next(client):
    _, med = make_med(client)
    # at 10:00, 07:00 today (and 19:00 yesterday) were not recorded -> due
    assert med["due"] == ["2026-12-17T19:00:00", "2026-12-18T07:00:00"]
    assert med["next_dose"] == "2026-12-18T19:00:00"
    assert med["forecast"]["doses_left"] == 10


def test_taken_dose_uses_pills_and_clears_due(client):
    pet, med = make_med(client)
    r = client.post(f"/api/medications/{med['id']}/doses",
                    json={"scheduled_for": "2026-12-18T07:00:00", "status": "taken"})
    assert r.status_code == 201
    meds = client.get(f"/api/pets/{pet['id']}/medications").json()
    assert meds[0]["stock"] == 9
    assert "2026-12-18T07:00:00" not in meds[0]["due"]


def test_spat_out_uses_pill_skipped_does_not(client):
    pet, med = make_med(client)
    client.post(f"/api/medications/{med['id']}/doses",
                json={"scheduled_for": "2026-12-17T19:00:00", "status": "spat_out"})
    client.post(f"/api/medications/{med['id']}/doses",
                json={"scheduled_for": "2026-12-18T07:00:00", "status": "skipped"})
    assert client.get(f"/api/pets/{pet['id']}/medications").json()[0]["stock"] == 9


def test_same_dose_twice_is_rejected(client):
    _, med = make_med(client)
    body = {"scheduled_for": "2026-12-18T07:00:00", "status": "taken"}
    assert client.post(f"/api/medications/{med['id']}/doses", json=body).status_code == 201
    assert client.post(f"/api/medications/{med['id']}/doses", json=body).status_code == 409


def test_wrong_time_and_far_future_rejected(client):
    _, med = make_med(client)
    url = f"/api/medications/{med['id']}/doses"
    assert client.post(url, json={"scheduled_for": "2026-12-18T08:00:00",
                                  "status": "taken"}).status_code == 422
    assert client.post(url, json={"scheduled_for": "2026-12-19T07:00:00",
                                  "status": "taken"}).status_code == 422


def test_not_enough_stock(client):
    _, med = make_med(client, stock=0.5)
    r = client.post(f"/api/medications/{med['id']}/doses",
                    json={"scheduled_for": "2026-12-18T07:00:00", "status": "taken"})
    assert r.status_code == 409


def test_undo_returns_pills(client):
    pet, med = make_med(client, pills_per_dose=1.25)
    dose = client.post(f"/api/medications/{med['id']}/doses",
                       json={"scheduled_for": "2026-12-18T07:00:00", "status": "taken"}).json()
    assert client.delete(f"/api/doses/{dose['id']}").status_code == 200
    assert client.get(f"/api/pets/{pet['id']}/medications").json()[0]["stock"] == 10


def test_restock_and_correction(client):
    _, med = make_med(client)
    url = f"/api/medications/{med['id']}/stock"
    assert client.post(url, json={"kind": "restock", "pills": 30}).json()["stock"] == 40
    assert client.post(url, json={"kind": "correction", "pills": 37}).json()["stock"] == 37


def test_history_lists_doses_newest_first(client):
    pet, med = make_med(client)
    for slot in ("2026-12-17T19:00:00", "2026-12-18T07:00:00"):
        client.post(f"/api/medications/{med['id']}/doses",
                    json={"scheduled_for": slot, "status": "taken"})
    hist = client.get(f"/api/pets/{pet['id']}/doses").json()
    assert [d["scheduled_for"] for d in hist] == ["2026-12-18T07:00:00", "2026-12-17T19:00:00"]
    assert hist[0]["medication_name"] == "Medicine A"


def test_invalid_times_and_dates(client):
    pet = client.post("/api/pets", json={"name": "Rex"}).json()
    url = f"/api/pets/{pet['id']}/medications"
    base = {"name": "X", "pills_per_dose": 1, "stock": 5}
    assert client.post(url, json=base | {"times": "7am"}).status_code == 422
    assert client.post(url, json=base | {"times": "07:00", "start_date": "2026-12-10",
                                         "end_date": "2026-12-01"}).status_code == 422
