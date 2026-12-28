import pytest

from redthread.matching import (compatible_donors, haversine_km, is_eligible,
                                match_score)


@pytest.mark.parametrize("recipient, donors", [
    ("O-", {"O-"}),
    ("O+", {"O-", "O+"}),
    ("A-", {"O-", "A-"}),
    ("A+", {"O-", "O+", "A-", "A+"}),
    ("B-", {"O-", "B-"}),
    ("B+", {"O-", "O+", "B-", "B+"}),
    ("AB-", {"O-", "A-", "B-", "AB-"}),
    ("AB+", {"O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"}),
])
def test_compatibility_table(recipient, donors):
    assert set(compatible_donors(recipient)) == donors


def test_distance_delhi_to_mumbai():
    assert haversine_km(28.6139, 77.2090, 19.0760, 72.8777) == pytest.approx(1150, abs=15)
    assert haversine_km(10, 20, 10, 20) == 0


@pytest.mark.parametrize("age, gender, days, expected", [
    (17, "male", None, False), (18, "male", None, True),
    (65, "male", None, True), (66, "male", None, False),
    (30, "male", 89, False), (30, "male", 90, True),
    (30, "female", 90, False), (30, "female", 120, True),
    (30, None, 90, False),
])
def test_eligibility(age, gender, days, expected):
    assert is_eligible(age, gender, days) is expected


def test_score_order():
    assert match_score(.5, 2, "normal", True) > match_score(.5, 30, "normal", True)
    assert match_score(.8, 5, "normal", True) > match_score(.2, 5, "normal", True)
    assert match_score(.5, 5, "normal", True) > match_score(.5, 5, "normal", False)
    assert match_score(1, 0, "critical", True) == 100


def test_urgency_makes_distance_matter_more():
    def gap(urgency):
        near_unlikely = match_score(.3, 2, urgency, True)
        far_likely = match_score(.8, 20, urgency, True)
        return near_unlikely - far_likely
    assert gap("critical") > gap("urgent") > gap("normal")
