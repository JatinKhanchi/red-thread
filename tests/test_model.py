import json

from redthread.predictor import ML, Predictor


def test_predictions():
    p = Predictor()
    active, lapsed, new = p.likelihood([
        {"recency": 2, "frequency": 20, "time": 60},
        {"recency": 40, "frequency": 1, "time": 40},
        {"recency": 0, "frequency": 0, "time": 0},
    ])
    assert 0 <= lapsed < active <= 1
    assert new == p.base_rate
    assert p.relative(p.base_rate) == 0.5


def test_recorded_model_beats_baseline():
    m = json.loads((ML / "metrics.json").read_text())
    assert m["nested_cv"]["roc_auc"]["mean"] > 0.7
    assert m["nested_cv"]["brier"]["mean"] < m["nested_cv_majority_baseline"]["brier"]["mean"]
