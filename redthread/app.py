import os
import re
from datetime import date
from pathlib import Path

from flask import Flask, abort, g, jsonify, request

from . import db
from .cities import CITIES, find_city
from .matching import (BLOOD_GROUPS, MAX_AGE, MIN_AGE, URGENCY, compatible_donors,
                       haversine_km, is_eligible, match_score)
from .predictor import Predictor

ROOT = Path(__file__).resolve().parent.parent
MAX_RESULTS = 30


class Invalid(ValueError):
    """Bad input; the message is shown to the person."""


# ---------- input checks ----------

def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise Invalid("Send a JSON object.")
    return data


def text(data, key, label, limit=80, required=True):
    value = data.get(key)
    value = " ".join(value.split()) if isinstance(value, str) else ""
    if required and not value:
        raise Invalid(f"{label} is required.")
    if len(value) > limit:
        raise Invalid(f"{label} is too long.")
    return value or None


def choice(data, key, label, options, default=None):
    value = data.get(key) or default
    if value not in options:
        raise Invalid(f"{label} must be one of: {', '.join(options)}.")
    return value


def whole(data, key, label, low, high):
    try:
        value = int(data.get(key))
    except (TypeError, ValueError):
        raise Invalid(f"{label} must be a whole number.") from None
    if not low <= value <= high:
        raise Invalid(f"{label} must be between {low} and {high}.")
    return value


def phone(data):
    value = re.sub(r"[\s()-]", "", str(data.get("phone") or ""))
    if not re.fullmatch(r"\+?\d{10,13}", value):
        raise Invalid("Enter a valid phone number.")
    return value


def location(data):
    """(label, lat, lon) from GPS coordinates if sent, otherwise from the city."""
    lat, lon = data.get("lat"), data.get("lon")
    if lat is not None and lon is not None:
        try:
            lat, lon = float(lat), float(lon)
        except (TypeError, ValueError):
            raise Invalid("Location coordinates are not valid.") from None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise Invalid("Location coordinates are not valid.")
        nearest = min(CITIES, key=lambda c: haversine_km(lat, lon, *CITIES[c]))
        return nearest, lat, lon
    found = find_city(data.get("city"))
    if not found:
        raise Invalid("We don't know that city yet. Pick one from the list or use GPS.")
    return found


def days_since(iso):
    return (date.today() - date.fromisoformat(iso)).days if iso else None


def history(donor):
    return {"recency": (days_since(donor["last_donation"]) or 0) / 30.44,
            "frequency": donor["donations"],
            "time": (days_since(donor["first_donation"]) or 0) / 30.44}


# ---------- app ----------

def create_app(database=None, seed=True):
    app = Flask(__name__, static_folder=str(ROOT / "frontend"), static_url_path="")
    app.json.sort_keys = False  # keep charts in the order we send
    path = str(database or os.environ.get("REDTHREAD_DB") or ROOT / "redthread.db")
    predictor = Predictor()

    con = db.connect(path)
    con.executescript(db.SCHEMA)
    if seed:
        db.seed_demo(con)
    con.close()

    def con():
        if "db" not in g:
            g.db = db.connect(path)
        return g.db

    @app.teardown_appcontext
    def close(_):
        if "db" in g:
            g.pop("db").close()

    @app.errorhandler(Invalid)
    def invalid(e):
        return jsonify(error=str(e)), 400

    @app.errorhandler(401)
    def unauthorised(_):
        return jsonify(error="That donor key isn't valid."), 401

    @app.errorhandler(404)
    def missing(_):
        return jsonify(error="Not found."), 404

    def current_donor():
        token = request.headers.get("X-Donor-Token", "")
        row = con().execute("SELECT * FROM donors WHERE token_hash = ?",
                            (db.hash_token(token),)).fetchone()
        if not row:
            abort(401)
        return row

    @app.get("/")
    def home():
        return app.send_static_file("index.html")

    @app.get("/api/cities")
    def cities():
        return jsonify(sorted(CITIES))

    @app.post("/api/search")
    def search():
        data = body()
        group = choice(data, "bloodGroup", "Blood group", BLOOD_GROUPS)
        urgency = choice(data, "urgency", "Urgency", list(URGENCY), "normal")
        place, lat, lon = location(data)
        radius = URGENCY[urgency]["radius_km"]
        groups = compatible_donors(group)

        rows = con().execute(
            f"SELECT * FROM donors WHERE available = 1 AND blood_group IN "
            f"({','.join('?' * len(groups))})", groups).fetchall()
        nearby = []
        for d in rows:
            km = haversine_km(lat, lon, d["lat"], d["lon"])
            if km <= radius and is_eligible(d["age"], d["gender"],
                                            days_since(d["last_donation"])):
                nearby.append((d, km))

        chances = predictor.likelihood([history(d) for d, _ in nearby])
        donors = [{
            "id": d["id"],
            "name": d["name"],
            "bloodGroup": d["blood_group"],
            "exactMatch": d["blood_group"] == group,
            "city": d["city"],
            "distanceKm": round(km, 1),
            "donations": d["donations"],
            "daysSinceDonation": days_since(d["last_donation"]),
            "score": match_score(predictor.relative(p), km, urgency,
                                 d["blood_group"] == group),
            "isDemo": bool(d["is_demo"]),
        } for (d, km), p in zip(nearby, chances)]
        donors.sort(key=lambda d: (-d["score"], d["distanceKm"]))
        return jsonify(place=place, radiusKm=radius, compatibleGroups=groups,
                       total=len(donors), donors=donors[:MAX_RESULTS])

    @app.post("/api/donors")
    def register():
        data = body()
        name = text(data, "name", "Name")
        age = whole(data, "age", "Age", MIN_AGE, MAX_AGE)
        gender = choice(data, "gender", "Gender", ["male", "female", "other", "unspecified"],
                        "unspecified")
        group = choice(data, "bloodGroup", "Blood group", BLOOD_GROUPS)
        number = phone(data)
        city, lat, lon = location(data)
        donations = whole(data, "donations", "Number of donations", 0, 200)
        first = last = None
        if donations:
            since_last = whole(data, "monthsSinceLast", "Months since last donation", 0, 600)
            since_first = whole(data, "monthsSinceFirst", "Months since first donation", 0, 600)
            if since_first < since_last:
                raise Invalid("Your first donation can't be after your last one.")
            first, last = db.months_ago(since_first), db.months_ago(since_last)
        token, hashed = db.new_token()
        con().execute(
            """INSERT INTO donors (token_hash, name, age, gender, blood_group, city, lat, lon,
               phone, donations, first_donation, last_donation)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (hashed, name, age, gender, group, city, lat, lon, number, donations, first, last))
        con().commit()
        return jsonify(token=token, name=name, city=city,
                       eligibleNow=is_eligible(age, gender, days_since(last))), 201

    @app.get("/api/me")
    def me():
        d = current_donor()
        rows = con().execute("SELECT * FROM requests WHERE donor_id = ? ORDER BY id DESC",
                             (d["id"],)).fetchall()
        return jsonify(
            name=d["name"], bloodGroup=d["blood_group"], city=d["city"],
            available=bool(d["available"]),
            eligibleNow=is_eligible(d["age"], d["gender"], days_since(d["last_donation"])),
            requests=[{
                "id": r["id"], "name": r["requester_name"], "bloodGroup": r["blood_group"],
                "hospital": r["hospital"], "urgency": r["urgency"], "status": r["status"],
                # The donor sees the number only after agreeing to help.
                "phone": r["requester_phone"] if r["status"] == "accepted" else None,
            } for r in rows])

    @app.patch("/api/me")
    def update_me():
        d = current_donor()
        available = body().get("available")
        if not isinstance(available, bool):
            raise Invalid("available must be true or false.")
        con().execute("UPDATE donors SET available = ? WHERE id = ?", (available, d["id"]))
        con().commit()
        return jsonify(available=available)

    @app.delete("/api/me")
    def delete_me():
        con().execute("DELETE FROM donors WHERE id = ?", (current_donor()["id"],))
        con().commit()
        return "", 204

    @app.post("/api/requests")
    def ask():
        data = body()
        donor_id = whole(data, "donorId", "Donor", 1, 2**53)
        name = text(data, "name", "Your name")
        number = phone(data)
        group = choice(data, "bloodGroup", "Blood group", BLOOD_GROUPS)
        urgency = choice(data, "urgency", "Urgency", list(URGENCY), "normal")
        hospital = text(data, "hospital", "Hospital", 120, required=False)
        d = con().execute("SELECT * FROM donors WHERE id = ? AND available = 1",
                          (donor_id,)).fetchone()
        if not d:
            raise Invalid("That donor is no longer available.")
        if d["is_demo"]:
            raise Invalid("This is a demo profile, so it can't be contacted.")
        if d["blood_group"] not in compatible_donors(group):
            raise Invalid("That donor's blood group isn't compatible.")
        token, hashed = db.new_token()
        con().execute(
            """INSERT INTO requests (token_hash, donor_id, requester_name, requester_phone,
               blood_group, hospital, urgency) VALUES (?,?,?,?,?,?,?)""",
            (hashed, donor_id, name, number, group, hospital, urgency))
        con().commit()
        return jsonify(token=token, status="pending"), 201

    @app.get("/api/requests/mine")
    def request_status():
        token = request.headers.get("X-Request-Token", "")
        r = con().execute(
            """SELECT r.status, r.blood_group, d.name, d.phone FROM requests r
               JOIN donors d ON d.id = r.donor_id WHERE r.token_hash = ?""",
            (db.hash_token(token),)).fetchone()
        if not r:
            abort(404)
        # The donor's number is released only with their consent.
        return jsonify(status=r["status"], donor=r["name"], bloodGroup=r["blood_group"],
                       phone=r["phone"] if r["status"] == "accepted" else None)

    @app.post("/api/me/requests/<int:request_id>")
    def answer(request_id):
        d = current_donor()
        status = choice(body(), "status", "Answer", ["accepted", "declined"])
        done = con().execute(
            """UPDATE requests SET status = ?
               WHERE id = ? AND donor_id = ? AND status = 'pending'""",
            (status, request_id, d["id"]))
        con().commit()
        if not done.rowcount:
            abort(404)
        return jsonify(status=status)

    @app.get("/api/stats")
    def stats():
        rows = con().execute("SELECT * FROM donors").fetchall()
        by_group = dict.fromkeys(BLOOD_GROUPS, 0)
        by_city = {}
        ready = 0
        for d in rows:
            by_group[d["blood_group"]] += 1
            by_city[d["city"]] = by_city.get(d["city"], 0) + 1
            ready += bool(d["available"]) and is_eligible(
                d["age"], d["gender"], days_since(d["last_donation"]))
        return jsonify(
            donors=len(rows), demoDonors=sum(d["is_demo"] for d in rows), readyNow=ready,
            donations=sum(d["donations"] for d in rows),
            requests=con().execute("SELECT COUNT(*) FROM requests").fetchone()[0],
            byGroup=by_group,
            byCity=dict(sorted(by_city.items(), key=lambda kv: -kv[1])[:8]))

    return app


if __name__ == "__main__":
    create_app().run(port=int(os.environ.get("PORT", 5000)))
