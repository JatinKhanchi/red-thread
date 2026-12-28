import hashlib
import secrets
import sqlite3
from datetime import date, timedelta

SCHEMA = """
CREATE TABLE IF NOT EXISTS donors (
    id INTEGER PRIMARY KEY,
    token_hash TEXT UNIQUE,              -- NULL for demo donors
    name TEXT NOT NULL,
    age INTEGER NOT NULL,
    gender TEXT,
    blood_group TEXT NOT NULL,
    city TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    phone TEXT,
    donations INTEGER NOT NULL,
    first_donation TEXT,
    last_donation TEXT,
    available INTEGER NOT NULL DEFAULT 1,
    is_demo INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS donors_group ON donors (blood_group, available);
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    donor_id INTEGER NOT NULL REFERENCES donors(id) ON DELETE CASCADE,
    requester_name TEXT NOT NULL,
    requester_phone TEXT NOT NULL,
    blood_group TEXT NOT NULL,
    hospital TEXT,
    urgency TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'declined')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

FIRST = ["Rahul", "Priya", "Amit", "Sneha", "Vikram", "Neha", "Ravi", "Pooja",
         "Arjun", "Kavita", "Aditya", "Roshni", "Karan", "Anjali", "Meera", "Nisha"]
LAST = ["Sharma", "Verma", "Singh", "Patel", "Kumar", "Gupta", "Desai", "Joshi",
        "Iyer", "Nair", "Reddy", "Menon", "Bose", "Das", "Kapoor", "Malhotra"]


def connect(path):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def new_token():
    """Return (token for the person, hash to store)."""
    token = secrets.token_urlsafe(24)
    return token, hash_token(token)


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def months_ago(months, today=None):
    return ((today or date.today()) - timedelta(days=round(months * 30.44))).isoformat()


def seed_demo(con):
    """Fill an empty database with demo donors built from the training data.

    Donation histories come from the dataset. Names and exact positions are
    invented, which is why every one of these rows is marked is_demo.
    """
    import random

    from ml.train import load_data

    from .cities import find_city

    if con.execute("SELECT 1 FROM donors LIMIT 1").fetchone():
        return 0
    rng = random.Random(7)
    rows = []
    for r in load_data().itertuples():
        city, lat, lon = find_city(r.city)
        rows.append((f"{rng.choice(FIRST)} {rng.choice(LAST)}", int(r.age), r.blood_group,
                     city, lat + rng.gauss(0, 0.08), lon + rng.gauss(0, 0.08),
                     int(r.frequency), months_ago(int(r.time)), months_ago(int(r.recency))))
    con.executemany(
        """INSERT INTO donors (name, age, blood_group, city, lat, lon, donations,
           first_donation, last_donation, is_demo) VALUES (?,?,?,?,?,?,?,?,?,1)""", rows)
    con.commit()
    return len(rows)
