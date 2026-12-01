"""Export the Milestone 1 podium model and everything the app needs to explain it.

Run ONCE, outside the application (the app never trains):

    F1_DATA_PATH=path/to/csvs python -m prediction.export_model

M1.ipynb kept the trained model only in memory, so this script reproduces M1's
training exactly — same feature table, same split, same three gradient-boosting
settings, the setting chosen by validation PR-AUC, the F1-optimal threshold on
validation — and saves it with joblib. With the same CSVs and seed the result is the
same model M1 explains (it prints the M1 validation PR-AUC and threshold to compare:
0.716 and 0.79 in M1.ipynb).

Writes to prediction/artifacts/ (or F1_MODEL_DIR):
  podium_model.joblib      sklearn Pipeline (impute + scale + HistGradientBoosting)
  model_meta.json          features, threshold, chosen setting, metrics, versions,
                           per-feature training stats (form ranges and defaults),
                           SHAP global importance (mean |SHAP|, M1 setup)
  shap_background.csv      the 100 training rows M1 uses as SHAP background
  lime_training.csv        M1's LIME training data (train rows, median-filled)
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .m1_features import FEATURES, SEED, TARGET, build_feature_table, splits

ARTIFACTS = Path(os.environ.get('F1_MODEL_DIR', Path(__file__).resolve().parent / 'artifacts'))


def make_preprocessor():                                   # M1 cell 55
    return Pipeline([
        ("impute", SimpleImputer(strategy="median", add_indicator=True)),
        ("scale", StandardScaler()),
    ])


def best_threshold(y_true, proba):                         # M1 cell 55
    thresholds = np.arange(0.05, 0.96, 0.01)
    scores = [f1_score(y_true, proba >= t) for t in thresholds]
    return thresholds[int(np.argmax(scores))]


def main() -> int:
    feat = build_feature_table()
    model_df, train, val, test = splits(feat)
    X_train, y_train = train[FEATURES], train[TARGET]
    X_val, y_val = val[FEATURES], val[TARGET]
    X_test, y_test = test[FEATURES], test[TARGET]
    print('rows train/val/test:', len(train), len(val), len(test), '(M1: 6827 / 780 / 1359)')

    # M1 cell 61: three settings, keep the best VALIDATION PR-AUC
    settings = {
        "default": {},
        "depth 3": {"max_depth": 3},
        "depth 3 + slower learning": {"max_depth": 3, "learning_rate": 0.05},
    }
    tuning = []
    for name, params in settings.items():
        m = Pipeline([("prep", make_preprocessor()),
                      ("model", HistGradientBoostingClassifier(class_weight="balanced", random_state=SEED, **params))])
        m.fit(X_train, y_train)
        tuning.append((name, average_precision_score(y_val, m.predict_proba(X_val)[:, 1]), m))
        print(f'  {name:28s} validation PR-AUC {tuning[-1][1]:.3f}')
    chosen, val_prauc, model = max(tuning, key=lambda x: x[1])

    # M1 cell 81: threshold chosen on validation only
    threshold = float(round(best_threshold(y_val, model.predict_proba(X_val)[:, 1]), 2))
    p_test = model.predict_proba(X_test)[:, 1]
    metrics = {
        'validation_pr_auc': round(float(val_prauc), 4),
        'test_roc_auc': round(float(roc_auc_score(y_test, p_test)), 4),
        'test_pr_auc': round(float(average_precision_score(y_test, p_test)), 4),
        'test_f1': round(float(f1_score(y_test, p_test >= threshold)), 4),
    }
    print('chosen:', chosen, '| threshold', threshold, '| metrics', metrics, '(M1: 0.716, 0.79)')
    if round(val_prauc, 3) == 0.716 and threshold == 0.79 and chosen == 'depth 3 + slower learning':
        print('OK: identical to the Milestone 1 model (validation PR-AUC 0.716, threshold 0.79).')
    else:
        print('WARNING: differs from Milestone 1 (0.716 / 0.79). Check the CSVs are Kaggle version 24 and '
              'that scikit-learn is the pinned version (requirements_member2.txt); scikit-learn 1.9 '
              'gives 0.718 / 0.80.')

    # M1 cell 86: SHAP global importance — same model-agnostic explainer and samples
    import shap

    def podium_proba(X):
        return model.predict_proba(pd.DataFrame(X, columns=FEATURES))[:, 1]

    background = X_train.sample(100, random_state=SEED)
    explainer = shap.Explainer(podium_proba, background, seed=SEED)
    sv = explainer(X_test.sample(300, random_state=SEED), silent=True)
    mean_abs = np.abs(sv.values).mean(axis=0)
    global_importance = sorted(({'feature': f, 'mean_abs_shap': round(float(v), 4)}
                                for f, v in zip(FEATURES, mean_abs)), key=lambda d: -d['mean_abs_shap'])

    # Training statistics: the valid input ranges and the defaults of the prediction form
    stats = {}
    for f in FEATURES:
        col = X_train[f].dropna()
        stats[f] = {'min': float(col.min()), 'max': float(col.max()),
                    'p01': float(col.quantile(0.01)), 'p99': float(col.quantile(0.99)),
                    'median': float(col.median()), 'missing_rate': round(float(X_train[f].isna().mean()), 4)}
    stats['_max_field_size'] = int(model_df.groupby('raceId')['driverId'].count().max())

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, ARTIFACTS / 'podium_model.joblib')
    background.to_csv(ARTIFACTS / 'shap_background.csv', index=False)
    X_train.fillna(X_train.median()).to_csv(ARTIFACTS / 'lime_training.csv', index=False)   # M1 cell 91
    meta = {
        'features': FEATURES, 'threshold': threshold, 'chosen_setting': chosen, 'seed': SEED,
        'model': 'HistGradientBoostingClassifier (class_weight=balanced) in Pipeline(impute median + '
                 'missing indicators, standard scaling)',
        'split': {'train': '2003-2019', 'validation': '2020-2021', 'test': '2022-2024'},
        'metrics': metrics, 'feature_stats': stats, 'shap_global_importance': global_importance,
        'shap_base_value': round(float(np.mean(sv.base_values)), 4),
        'versions': {'python': sys.version.split()[0], 'sklearn': sklearn.__version__,
                     'shap': shap.__version__, 'pandas': pd.__version__},
    }
    (ARTIFACTS / 'model_meta.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
    print('saved to', ARTIFACTS)
    return 0


if __name__ == '__main__':
    sys.exit(main())
