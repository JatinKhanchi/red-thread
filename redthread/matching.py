"""Matching rules: who can give to whom, who may donate now, and who comes first."""
from math import asin, cos, exp, radians, sin, sqrt

BLOOD_GROUPS = ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"]
MIN_AGE, MAX_AGE = 18, 65
# Minimum gap between whole-blood donations: 3 months for men, 4 for women.
# When gender isn't given, the longer gap is used.
GAP_DAYS = {"male": 90, "female": 120}
DEFAULT_GAP_DAYS = 120

# How far to look, how quickly the score falls with distance, and how much
# distance counts compared with likelihood to donate.
URGENCY = {
    "normal": {"radius_km": 100, "scale_km": 40, "distance_weight": 0.5},
    "urgent": {"radius_km": 50, "scale_km": 20, "distance_weight": 0.65},
    "critical": {"radius_km": 25, "scale_km": 10, "distance_weight": 0.8},
}
SAME_GROUP_BONUS = 5  # prefer an exact match, keeping O- for those who need it


def can_donate(donor, recipient):
    """Red-cell compatibility: every donor antigen must exist in the recipient."""
    def antigens(group):
        return {c for c in group if c in "AB+"}
    return antigens(donor) <= antigens(recipient)


def compatible_donors(recipient):
    return [g for g in BLOOD_GROUPS if can_donate(g, recipient)]


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    h = (sin((lat2 - lat1) / 2) ** 2
         + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2)
    return 2 * 6371 * asin(sqrt(min(1, h)))


def is_eligible(age, gender, days_since_donation):
    if not MIN_AGE <= age <= MAX_AGE:
        return False
    gap = GAP_DAYS.get(gender, DEFAULT_GAP_DAYS)
    return days_since_donation is None or days_since_donation >= gap


def match_score(relative_likelihood, distance_km, urgency, same_group):
    """0-100. relative_likelihood is 0-1, from Predictor.relative."""
    rule = URGENCY[urgency]
    w = rule["distance_weight"]
    nearness = exp(-distance_km / rule["scale_km"])
    score = 100 * (w * nearness + (1 - w) * relative_likelihood)
    return min(100, round(score + (SAME_GROUP_BONUS if same_group else 0)))
