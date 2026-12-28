"""City-centre coordinates, used when a person types a city instead of using GPS."""
CITIES = {
    "Ahmedabad": (23.0225, 72.5714), "Bangalore": (12.9716, 77.5946),
    "Bhopal": (23.2599, 77.4126), "Bina": (24.1800, 78.2000),
    "Chandigarh": (30.7333, 76.7794), "Chennai": (13.0827, 80.2707),
    "Delhi": (28.6139, 77.2090), "Faridabad": (28.4089, 77.3178),
    "Ghaziabad": (28.6692, 77.4538), "Greater Noida": (28.4744, 77.5040),
    "Gurugram": (28.4595, 77.0266), "Hyderabad": (17.3850, 78.4867),
    "Indore": (22.7196, 75.8577), "Jaipur": (26.9124, 75.7873),
    "Kanpur": (26.4499, 80.3319), "Kolkata": (22.5726, 88.3639),
    "Lucknow": (26.8467, 80.9462), "Mumbai": (19.0760, 72.8777),
    "Nagpur": (21.1458, 79.0882), "Noida": (28.5355, 77.3910),
    "Pune": (18.5204, 73.8567), "Surat": (21.1702, 72.8311),
    "Thane": (19.2183, 72.9781),
}
ALIASES = {"bengaluru": "Bangalore", "new delhi": "Delhi", "gurgaon": "Gurugram",
           "bombay": "Mumbai", "calcutta": "Kolkata", "madras": "Chennai"}
_BY_KEY = {name.lower(): name for name in CITIES}


def find_city(text):
    """Return (name, lat, lon), or None if the city isn't known."""
    key = " ".join(str(text or "").lower().split())
    name = ALIASES.get(key) or _BY_KEY.get(key)
    return (name, *CITIES[name]) if name else None
