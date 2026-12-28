"""Wraps the trained model that estimates how likely a donor is to return."""
import json
from pathlib import Path

import joblib
import pandas as pd

ML = Path(__file__).resolve().parent.parent / "ml"


class Predictor:
    def __init__(self, model_path=ML / "model.joblib", metrics_path=ML / "metrics.json"):
        self.model = joblib.load(model_path)
        metrics = json.loads(Path(metrics_path).read_text())
        self.features = metrics["features"]
        self.base_rate = metrics["positive_rate"]

    def likelihood(self, histories):
        """Probability per donor. histories: dicts with recency, frequency, time.

        The training data has no first-time donors, so for them the model has
        nothing to say: they get the average rate instead of a made-up score.
        """
        result = [self.base_rate] * len(histories)
        known = [i for i, h in enumerate(histories) if h["frequency"] > 0]
        if known:
            X = pd.DataFrame([histories[i] for i in known])[self.features]
            for i, p in zip(known, self.model.predict_proba(X)[:, 1]):
                result[i] = float(p)
        return result

    def relative(self, probability):
        """Map a probability to 0-1, where an average donor is 0.5."""
        return probability / (probability + self.base_rate)
