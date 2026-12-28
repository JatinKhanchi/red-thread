import pytest

from redthread.app import create_app

DONOR = {"name": "Asha Rao", "age": 28, "gender": "female", "bloodGroup": "O-",
         "phone": "9000000001", "city": "Delhi", "donations": 0}
ASK = {"name": "Ravi", "phone": "9000000002", "bloodGroup": "A+", "hospital": "City Hospital"}


@pytest.fixture
def client(tmp_path):
    return create_app(tmp_path / "test.db", seed=False).test_client()


def register(client, **changes):
    r = client.post("/api/donors", json={**DONOR, **changes})
    assert r.status_code == 201, r.get_json()
    return {"X-Donor-Token": r.get_json()["token"]}


def search(client, **changes):
    r = client.post("/api/search", json={"bloodGroup": "A+", "city": "Delhi", **changes})
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def test_search_finds_compatible_donors_and_hides_phone(client):
    register(client)
    register(client, name="Wrong Group", bloodGroup="B+")
    result = search(client)
    assert [d["name"] for d in result["donors"]] == ["Asha Rao"]
    assert "phone" not in result["donors"][0]
    assert "9000000001" not in str(result)


def test_search_is_repeatable(client):
    register(client)
    assert search(client) == search(client)


def test_search_radius_shrinks_with_urgency(client):
    register(client, city="Faridabad")          # about 25 km from Delhi
    register(client, name="Far", city="Mumbai")
    assert [d["name"] for d in search(client)["donors"]] == ["Asha Rao"]
    assert search(client, lat=28.9, lon=77.0, urgency="critical")["total"] == 0


def test_recent_donor_is_hidden(client):
    register(client, donations=3, monthsSinceLast=1, monthsSinceFirst=20)
    assert search(client)["total"] == 0


def test_paused_donor_is_hidden(client):
    key = register(client)
    assert client.patch("/api/me", json={"available": False}, headers=key).status_code == 200
    assert search(client)["total"] == 0


@pytest.mark.parametrize("changes", [
    {"name": " "}, {"age": 17}, {"age": "abc"}, {"bloodGroup": "C+"}, {"phone": "12"},
    {"city": "Atlantis"}, {"lat": 999, "lon": 0}, {"lat": "nan", "lon": "nan"},
    {"donations": 2, "monthsSinceLast": 10, "monthsSinceFirst": 5}, {"donations": 2},
])
def test_register_rejects_bad_input(client, changes):
    r = client.post("/api/donors", json={**DONOR, **changes})
    assert r.status_code == 400 and r.get_json()["error"]


def test_non_json_body_is_a_400(client):
    assert client.post("/api/search", data="hello").status_code == 400
    assert client.post("/api/search", json=[1]).status_code == 400


@pytest.mark.parametrize("reply", ["accepted", "declined"])
def test_phone_numbers_need_consent(client, reply):
    key = register(client)
    donor = search(client)["donors"][0]["id"]
    token = client.post("/api/requests", json={**ASK, "donorId": donor}).get_json()["token"]
    mine = {"X-Request-Token": token}

    assert client.get("/api/requests/mine", headers=mine).get_json()["phone"] is None
    request = client.get("/api/me", headers=key).get_json()["requests"][0]
    assert request["status"] == "pending" and request["phone"] is None

    url = f"/api/me/requests/{request['id']}"
    assert client.post(url, json={"status": reply}, headers=key).status_code == 200
    shared = reply == "accepted"
    after = client.get("/api/requests/mine", headers=mine).get_json()
    assert after["phone"] == ("9000000001" if shared else None)
    seen = client.get("/api/me", headers=key).get_json()["requests"][0]
    assert seen["phone"] == ("9000000002" if shared else None)
    # An answer is final.
    assert client.post(url, json={"status": "accepted"}, headers=key).status_code == 404


def test_donor_cannot_answer_someone_elses_request(client):
    register(client)
    other = register(client, name="Other", bloodGroup="B-")
    donor = search(client)["donors"][0]["id"]
    client.post("/api/requests", json={**ASK, "donorId": donor})
    r = client.post("/api/me/requests/1", json={"status": "accepted"}, headers=other)
    assert r.status_code == 404


def test_incompatible_request_is_rejected(client):
    register(client, bloodGroup="AB+")
    r = client.post("/api/requests", json={**ASK, "donorId": 1, "bloodGroup": "O-"})
    assert r.status_code == 400


def test_bad_key_is_rejected(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"X-Donor-Token": "nope"}).status_code == 401


def test_delete_removes_donor_and_requests(client):
    key = register(client)
    client.post("/api/requests", json={**ASK, "donorId": 1})
    assert client.delete("/api/me", headers=key).status_code == 204
    stats = client.get("/api/stats").get_json()
    assert stats["donors"] == stats["requests"] == 0


def test_demo_data(tmp_path):
    client = create_app(tmp_path / "demo.db").test_client()
    stats = client.get("/api/stats").get_json()
    assert stats["donors"] == stats["demoDonors"] == sum(stats["byGroup"].values()) == 748
    result = search(client)
    ranks = [d["score"] for d in result["donors"]]
    assert ranks and ranks == sorted(ranks, reverse=True)
    r = client.post("/api/requests", json={**ASK, "donorId": result["donors"][0]["id"]})
    assert r.status_code == 400
    # Restarting must not add the demo donors again.
    again = create_app(tmp_path / "demo.db").test_client()
    assert again.get("/api/stats").get_json()["donors"] == 748


@pytest.mark.parametrize("page", ["", "find-blood.html", "register.html", "donor.html",
                                  "dashboard.html", "about.html", "script.js", "styles.css"])
def test_pages_load(client, page):
    assert client.get("/" + page).status_code == 200
