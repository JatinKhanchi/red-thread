# Red Thread

[![tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)

A web app that finds compatible blood donors nearby and ranks them by distance and by how likely they are to donate. Built with Flask, SQLite, scikit-learn and plain JavaScript.

![Search results](docs/search.jpg)

> This is a student project with demo donors. It isn't a medical service. It began as a university project by a team of three and was later rebuilt.

## What it does

- **Finds every compatible donor.** An A+ patient can receive from A+, A-, O+ and O-, so all four are searched.
- **Skips donors who can't donate yet.** They must be 18 to 65 and past the minimum gap since their last donation (90 days for men, 120 for women).
- **Ranks by distance and likelihood.** Distance is the haversine distance between coordinates. Likelihood comes from the model below. The more urgent the search, the smaller the radius and the more distance counts.
- **Shares phone numbers only with consent.** The requester and donor see each other's number only after the donor accepts.
- **Leaves donors in control.** They can pause or delete their profile with a private key. Only a hash of the key is stored.

## Run it

Needs Python 3.12 or newer.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m redthread.app     # http://localhost:5000
pytest                      # run the tests
python -m ml.train          # retrain and re-evaluate the model
```

The first run creates `redthread.db` with 748 demo donors. If port 5000 is taken (macOS AirPlay uses it), run `PORT=5050 python -m redthread.app`.

## The model

It predicts whether a past donor will donate again from three features: months since the last donation, number of donations, and months since the first.

| Nested 5-fold cross-validation | Model | Always predict "no" |
|---|---|---|
| ROC AUC | **0.745** ± 0.054 | 0.500 |
| Average precision | **0.499** ± 0.074 | 0.238 |
| Brier score (lower is better) | **0.155** ± 0.009 | 0.181 |
| Accuracy | 0.778 ± 0.011 | 0.762 |

- **Accuracy is misleading here.** Only 24% of donors returned, so always answering "no" already scores 76%. The app ranks donors, so ROC AUC decides which model is used.
- **Splits are grouped.** About a third of the rows repeat another donor's history. Identical histories stay on the same side of each split.
- **A voting ensemble of five models is used**, but it only just beats logistic regression (0.749 against 0.745), which is well within the noise.
- **Age, blood group and city are left out.** Adding them lowered ROC AUC to 0.737.
- **First-time donors get the average rate**, because the training data has none.

All the numbers are in [`ml/metrics.json`](ml/metrics.json).

## Data

Donation histories come from the [Blood Transfusion Service Center dataset](https://archive.ics.uci.edu/dataset/176/blood+transfusion+service+center) (UCI, I-Cheng Yeh, 748 donors in Taiwan). The age, blood group and city columns aren't in the original data. Demo names and exact positions are generated.

## Layout

```
redthread/   Flask API, matching rules, model wrapper, SQLite
ml/          training script, saved model, metrics
frontend/    HTML, CSS and JavaScript, served by Flask
tests/       matching, API and model tests
```

## Limits

- Donors aren't notified. They have to open their donor page to see a request.
- Phone numbers and blood groups aren't verified, and requests aren't rate limited. Both are needed before real use.
- A typed city uses the city centre. GPS positions are rounded to about 1 km.
