import pytest
from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def clean():
    main.plants.clear()


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_create_and_get_plant():
    r = client.post("/plants", json={"name": "Cactus", "water_every_seconds": 60})
    assert r.status_code == 201
    pid = r.json()["id"]
    assert client.get(f"/plants/{pid}").json()["status"] == "ok"


def test_plant_gets_thirsty_then_dies():
    pid = client.post("/plants", json={"name": "Fern", "water_every_seconds": 10}).json()["id"]
    main.plants[pid]["last_watered"] -= 15
    assert client.get(f"/plants/{pid}").json()["status"] == "thirsty"
    main.plants[pid]["last_watered"] -= 100
    assert client.get(f"/plants/{pid}").json()["status"] == "dead"
    assert client.post(f"/plants/{pid}/water").status_code == 409


def test_water_and_delete():
    pid = client.post("/plants", json={"name": "Basil"}).json()["id"]
    assert client.post(f"/plants/{pid}/water").status_code == 200
    assert client.delete(f"/plants/{pid}").status_code == 204
    assert client.get(f"/plants/{pid}").status_code == 404


def test_metrics_exposed():
    client.post("/plants", json={"name": "Rose"})
    body = client.get("/metrics").text
    assert "plants_alive" in body and "http_requests_total" in body
