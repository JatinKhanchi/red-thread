"""Train and evaluate the "will this donor donate again?" model.

Usage: python -m ml.train

The evaluation is built to avoid three easy mistakes:
* The classes are imbalanced (~24% positive), so accuracy is always shown next
  to a majority-class baseline, and models are chosen by ROC AUC.
* About a third of the rows repeat another row's donation history, so splits
  are grouped: identical histories never land in both train and test.
* Models are chosen and scored on different rows (nested cross-validation).
"""
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.compose import make_column_transformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import (GradientBoostingClassifier, RandomForestClassifier,
                              VotingClassifier)
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score,
                             brier_score_loss, roc_auc_score)
from sklearn.model_selection import StratifiedGroupKFold, cross_val_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import SVC

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "donors_raw.csv"
MODEL = ROOT / "ml" / "model.joblib"
METRICS = ROOT / "ml" / "metrics.json"
COLUMNS = ["recency", "frequency", "monetary", "time", "donated",
           "blood_group", "age", "city"]
# monetary is always frequency * 250, so it carries no extra information.
FEATURES = ["recency", "frequency", "time"]
SEED = 42


def load_data():
    df = pd.read_csv(DATA, skiprows=1)  # row 1 is a second, descriptive header
    df.columns = COLUMNS
    return df


def candidates():
    members = {
        "logistic_regression": LogisticRegression(max_iter=1000),
        "random_forest": RandomForestClassifier(200, max_depth=4, random_state=SEED),
        "gradient_boosting": GradientBoostingClassifier(
            n_estimators=100, learning_rate=0.05, max_depth=2, random_state=SEED),
        "knn": KNeighborsClassifier(25),
        "svm": SVC(probability=True, random_state=SEED),
    }
    return {
        "majority_baseline": DummyClassifier(strategy="prior"),
        **members,
        "voting_ensemble": VotingClassifier(list(members.items()), voting="soft"),
    }


def scores(y, p):
    return {
        "roc_auc": round(roc_auc_score(y, p), 3),
        "average_precision": round(average_precision_score(y, p), 3),
        "brier": round(brier_score_loss(y, p), 3),
        "accuracy": round(accuracy_score(y, p >= 0.5), 3),
    }


def pipeline(name):
    return make_pipeline(StandardScaler(), candidates()[name])


def cv_auc(model, X, y, groups):
    folds = StratifiedGroupKFold(5, shuffle=True, random_state=SEED)
    return cross_val_score(model, X, y, groups=groups, cv=folds, scoring="roc_auc")


def select(X, y, groups):
    """Return the candidate with the best cross-validated AUC, and all scores."""
    table = {}
    for name in candidates():
        s = cv_auc(pipeline(name), X, y, groups)
        table[name] = {"mean": round(s.mean(), 3), "std": round(s.std(), 3)}
    return max(table, key=lambda n: table[n]["mean"]), table


def summary(folds):
    frame = pd.DataFrame(folds).drop(columns="model")
    return {c: {"mean": round(frame[c].mean(), 3), "std": round(frame[c].std(ddof=0), 3)}
            for c in frame}


def main():
    df = load_data()
    y = df["donated"]
    groups = df.groupby(FEATURES).ngroup()

    # Nested cross-validation: every outer fold picks its own model using only
    # its training part, then is scored once on rows that choice never saw.
    # One 150-row test split is too noisy to quote on its own.
    folds, baseline = [], []
    outer = StratifiedGroupKFold(5, shuffle=True, random_state=SEED)
    for train, test in outer.split(df, y, groups):
        part, target = df.iloc[train], y.iloc[train]
        name, _ = select(part[FEATURES], target, groups.iloc[train])
        for model, out in ((name, folds), ("majority_baseline", baseline)):
            fitted = pipeline(model).fit(part[FEATURES], target)
            p = fitted.predict_proba(df[FEATURES].iloc[test])[:, 1]
            out.append({"model": model, **scores(y.iloc[test], p)})

    # Final choice, made on all rows. These scores are for comparing models.
    best, comparison = select(df[FEATURES], y, groups)

    # Do age, blood group and city help? (They were added to the original data.)
    extra = make_column_transformer(
        (StandardScaler(), FEATURES + ["age"]),
        (OneHotEncoder(handle_unknown="ignore"), ["blood_group", "city"]))
    ablation = cv_auc(make_pipeline(extra, candidates()[best]), df, y, groups)

    metrics = {
        "rows": len(df),
        "positive_rate": round(float(y.mean()), 3),
        "features": FEATURES,
        "nested_cv": summary(folds),
        "nested_cv_majority_baseline": summary(baseline),
        "nested_cv_folds": folds,
        "selected_model": best,
        "model_comparison_roc_auc": comparison,
        "selected_model_with_age_blood_group_city_roc_auc": round(ablation.mean(), 3),
    }
    METRICS.write_text(json.dumps(metrics, indent=2) + "\n")

    final = pipeline(best).fit(df[FEATURES], y)
    joblib.dump(final, MODEL)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
