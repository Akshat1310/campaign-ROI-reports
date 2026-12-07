"""Uplift models and targeting baselines (docs/decisions.md D39), fitted on `train` only.

Each function returns a score for every row of `x_score`: for uplift models, the predicted
effect of the SMS on purchase probability; for baselines, the quantity marketing ranks by.
"""

from __future__ import annotations

import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.model_selection import GridSearchCV, StratifiedKFold

from uplift import SEED

GRID = {
    "learning_rate": [0.05, 0.1],
    "max_leaf_nodes": [15, 31],
    "min_samples_leaf": [200, 1000],
}
FOREST_TREES = 1000
FOREST_GRID = {"min_samples_leaf": [20, 100, 500], "max_features": [0.33, 1.0]}


def _booster(seed: int = SEED) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        max_iter=1000, early_stopping=True, n_iter_no_change=20, random_state=seed
    )


def tuned_classifier(
    x: np.ndarray, y: np.ndarray, seed: int = SEED, n_jobs: int = -1
) -> tuple[HistGradientBoostingClassifier, dict]:
    """Booster with hyperparameters chosen by 5-fold cross-validated log loss, refitted on
    all of x."""
    search = GridSearchCV(
        _booster(seed),
        GRID,
        scoring="neg_log_loss",
        cv=StratifiedKFold(5, shuffle=True, random_state=seed),
        n_jobs=n_jobs,
    )
    search.fit(x, y)
    return search.best_estimator_, search.best_params_


def t_learner(x, y, t, x_score, seed: int = SEED) -> tuple[np.ndarray, dict]:
    """Two models: P(buy | SMS, x) - P(buy | no SMS, x), each arm tuned separately."""
    t = np.asarray(t).astype(bool)
    m1, p1 = tuned_classifier(x[t], y[t], seed)
    m0, p0 = tuned_classifier(x[~t], y[~t], seed)
    score = m1.predict_proba(x_score)[:, 1] - m0.predict_proba(x_score)[:, 1]
    return score, {"sms_arm": p1, "control_arm": p0}


def class_transformation(x, y, t, x_score, seed: int = SEED) -> tuple[np.ndarray, dict]:
    """Jaskowski & Jaroszewicz (2012): Z = 1 when (SMS and bought) or (no SMS and did not
    buy). With a 50/50 split, uplift(x) = 2 P(Z = 1 | x) - 1."""
    z = (np.asarray(y) == np.asarray(t)).astype(int)
    model, params = tuned_classifier(x, z, seed)
    return 2 * model.predict_proba(x_score)[:, 1] - 1, params


def causal_forest(x, y, t, x_score, seed: int = SEED) -> tuple[np.ndarray, dict]:
    """Honest generalized random forest on residualized outcomes (econml CausalForestDML).
    Assignment is randomized, so the treatment nuisance is the constant arm share."""
    from econml.dml import CausalForestDML

    forest = CausalForestDML(
        model_y=HistGradientBoostingRegressor(
            max_iter=1000, early_stopping=True, n_iter_no_change=20, random_state=seed
        ),
        model_t=DummyClassifier(strategy="prior"),
        discrete_treatment=True,
        cv=5,
        n_estimators=FOREST_TREES,
        random_state=seed,
    )
    forest.tune(np.asarray(y, float), np.asarray(t), X=x, params=FOREST_GRID)
    forest.fit(np.asarray(y, float), np.asarray(t), X=x)
    params = {k: getattr(forest, k) for k in FOREST_GRID}
    return forest.effect(x_score).ravel(), params


def purchase_probability(x, y, x_score, seed: int = SEED) -> tuple[np.ndarray, dict]:
    """The usual 'propensity to buy' model: purchase on features, arms pooled, SMS ignored."""
    model, params = tuned_classifier(x, y, seed)
    return model.predict_proba(x_score)[:, 1], params


def cross_fit(x, y, t, n_folds: int = 5, seed: int = SEED) -> dict[str, np.ndarray]:
    """Out-of-fold scores for every client (D43): folds stratified by treatment x purchase;
    each fold is scored by models trained, with the same tuning, on the other folds."""
    y, t = np.asarray(y), np.asarray(t)
    names = ["t_learner", "class_transformation", "causal_forest", "purchase_probability"]
    out = {name: np.empty(len(y)) for name in names}
    folds = StratifiedKFold(n_folds, shuffle=True, random_state=seed).split(x, 2 * t + y)
    for train, held in folds:
        xtr, ytr, ttr, xho = x[train], y[train], t[train], x[held]
        out["t_learner"][held] = t_learner(xtr, ytr, ttr, xho, seed)[0]
        out["class_transformation"][held] = class_transformation(xtr, ytr, ttr, xho, seed)[0]
        out["causal_forest"][held] = causal_forest(xtr, ytr, ttr, xho, seed)[0]
        out["purchase_probability"][held] = purchase_probability(xtr, ytr, xho, seed)[0]
    return out
