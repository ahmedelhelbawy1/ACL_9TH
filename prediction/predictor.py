"""Podium prediction + live local explanation (Section 4.b).

The saved Milestone 1 pipeline is loaded from file (never fitted here). The local
explanation uses exactly M1's explainer setup:
  * SHAP: shap.Explainer(podium_proba, 100 training rows sampled with seed 42, seed=42),
    explaining the podium PROBABILITY, so each SHAP value is in probability units
    (0.05 = +5 percentage points).
  * LIME: LimeTabularExplainer on the median-filled training rows, num_samples=5000, seed 42.
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from .features import FEATURE_INFO, validate

ARTIFACTS = Path(os.environ.get('F1_MODEL_DIR', Path(__file__).resolve().parent / 'artifacts'))
SEED = 42
# SHAP's permutation explainer seeds and then draws from NumPy's *global* random
# generator. In a multi-threaded app (Streamlit runs each session in a thread) a
# concurrent explanation would interleave draws and change the values. The lock keeps
# seed + explanation atomic for our explanations, and the previous global state is
# restored so other code is not affected.
_SHAP_LOCK = threading.Lock()


@dataclass
class Contribution:
    feature: str
    label: str
    value: float
    shap: float                     # probability units
    direction: str                  # 'up' | 'down'

    @property
    def points(self) -> float:      # percentage points
        return round(self.shap * 100, 1)


@dataclass
class Prediction:
    ok: bool
    errors: dict[str, str] = field(default_factory=dict)
    probability: float | None = None
    threshold: float | None = None
    predicted_class: str | None = None          # 'Podium' | 'No podium'
    base_value: float | None = None             # average model output on the SHAP background
    contributions: list[Contribution] = field(default_factory=list)   # sorted by |shap|
    lime: list[tuple[str, float]] | None = None
    record: dict[str, float] = field(default_factory=dict)

    def top(self, direction: str, k: int = 3) -> list[Contribution]:
        items = [c for c in self.contributions if c.direction == direction and abs(c.shap) >= 0.005]
        return items[:k]


class PodiumModel:
    def __init__(self, artifacts: Path | str = ARTIFACTS):
        artifacts = Path(artifacts)
        self.model = joblib.load(artifacts / 'podium_model.joblib')
        self.meta = json.loads((artifacts / 'model_meta.json').read_text(encoding='utf-8'))
        import sklearn
        saved = self.meta.get('versions', {}).get('sklearn')
        if saved and saved != sklearn.__version__:
            import warnings
            warnings.warn(f'podium_model.joblib was saved with scikit-learn {saved} but {sklearn.__version__} '
                          'is installed; install the pinned version (requirements_member2.txt) or re-export.')
        self.features: list[str] = self.meta['features']
        self.threshold: float = float(self.meta['threshold'])
        self.background = pd.read_csv(artifacts / 'shap_background.csv')[self.features]
        self._lime_train_path = artifacts / 'lime_training.csv'
        self._lime = None

    # -- model function used by both explainers (M1 cells 86 and 91) ---------
    def podium_proba(self, X) -> np.ndarray:
        return self.model.predict_proba(pd.DataFrame(X, columns=self.features))[:, 1]

    def _lime_predict(self, X) -> np.ndarray:
        return self.model.predict_proba(pd.DataFrame(X, columns=self.features))

    def shap_explainer(self):
        """A freshly seeded explainer per call (same algorithm, background and seed as M1), so the
        same row always gets the same explanation: a shared permutation explainer consumes its
        random state and would drift by up to ~1 point between identical calls."""
        import shap
        return shap.Explainer(self.podium_proba, self.background, seed=SEED)

    def lime_explainer(self):
        from lime.lime_tabular import LimeTabularExplainer
        if self._lime is None:
            self._lime = pd.read_csv(self._lime_train_path)[self.features].values
        return LimeTabularExplainer(training_data=self._lime, feature_names=self.features,
                                    class_names=['No podium', 'Podium'], mode='classification',
                                    random_state=SEED)

    # -- public API ------------------------------------------------------------
    def predict(self, record: dict[str, Any], with_lime: bool = False,
                allow_missing: frozenset | set = frozenset()) -> Prediction:
        """Manual input: allow_missing empty (missing -> refused). Chat pre-fill: pass
        Prefill.unavailable so values that do not exist before the race go in as missing."""
        errors = validate(record, self.meta, allow_missing)
        if errors:                                  # refused: no probability is returned
            return Prediction(ok=False, errors=errors)
        row = pd.DataFrame([{f: (np.nan if record.get(f) in (None, '') else float(record[f]))
                             for f in self.features}])[self.features]
        proba = float(self.model.predict_proba(row)[0, 1])
        with _SHAP_LOCK:
            saved_state = np.random.get_state()
            try:
                sv = self.shap_explainer()(row, silent=True)
            finally:
                np.random.set_state(saved_state)
        values = sv.values[0]
        contribs = [Contribution(f, FEATURE_INFO[f]['label'], float(row[f].iloc[0]), float(v),
                                 'up' if v > 0 else 'down') for f, v in zip(self.features, values)]
        contribs.sort(key=lambda c: -abs(c.shap))
        lime_weights = None
        if with_lime and not row.isna().any(axis=None):      # LIME (as in M1) needs complete rows
            exp = self.lime_explainer().explain_instance(row.values[0], self._lime_predict,
                                                       num_features=len(self.features), num_samples=5000)
            lime_weights = [(rule, float(w)) for rule, w in exp.as_list()]
        return Prediction(ok=True, probability=round(proba, 4), threshold=self.threshold,
                          predicted_class='Podium' if proba >= self.threshold else 'No podium',
                          base_value=round(float(sv.base_values[0]), 4), contributions=contribs,
                          lime=lime_weights, record={f: float(row[f].iloc[0]) for f in self.features})

    def plot(self, pred: Prediction, title: str = ''):
        """Local SHAP bar chart (probability points), for the prediction view."""
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        items = list(reversed(pred.contributions))
        fig, ax = plt.subplots(figsize=(7.5, 4.6))
        colors = ['#2a9d8f' if c.shap > 0 else '#e76f51' for c in items]
        ax.barh([f'{c.label} = ' + ('n/a' if np.isnan(c.value) else f'{c.value:.3g}') for c in items],
                [c.points for c in items], color=colors)
        ax.axvline(0, color='#555', lw=0.8)
        ax.set_xlabel('Contribution to podium probability (percentage points)')
        ax.set_title(title or f'Local SHAP: {pred.probability:.0%} (average {pred.base_value:.0%}, '
                              f'threshold {pred.threshold:.0%})', fontsize=10)
        for spine in ('top', 'right'):
            ax.spines[spine].set_visible(False)
        ax.tick_params(axis='y', labelsize=8)
        fig.tight_layout()
        return fig


@lru_cache(maxsize=1)
def load_model() -> PodiumModel:
    return PodiumModel()
