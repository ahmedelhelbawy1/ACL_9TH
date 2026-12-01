"""Prediction path checks (Section 4).

    F1_DATA_PATH=data/ python -m unittest tests.test_prediction -v
(needs prediction/artifacts from `python -m prediction.export_model`)
"""
from __future__ import annotations

import unittest
import warnings

import numpy as np
import pandas as pd

from prediction import load_model, prefill, validate
from prediction.explain import causal_flag, explanation_fidelity
from prediction.features import _history_features, parse_message_features
from prediction.m1_features import FEATURES, build_feature_table

warnings.filterwarnings('ignore')


class Prediction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = load_model()

    def test_m1_demo_row(self):
        """Verstappen, 2023 Saudi GP: the pre-filled row equals the row printed in M1.ipynb."""
        pre = prefill(830, self.model.meta, race_name='Saudi Arabian Grand Prix', year=2023)
        m1 = {'quali_position': 15, 'quali_gap_pct': 0.0, 'grid_pos': 15, 'pit_lane_start': 0, 'grid_penalty': 0,
              'driver_avg_finish_3': 2.667, 'driver_podium_rate_5': 0.8, 'team_avg_finish_3': 3.333,
              'team_podium_rate_5': 0.7, 'rank_before': 1, 'points_share_before': 1.0}
        for f, v in m1.items():
            self.assertAlmostEqual(pre.values[f], v, places=3, msg=f)

    def test_history_builder_matches_m1_table(self):
        """Form and standings computed 'before the race' equal M1's shifted features."""
        feat = build_feature_table()
        for _, r in feat[feat.year >= 2003].sample(150, random_state=3).iterrows():
            h, _ = _history_features(int(r.driverId), int(r.constructorId), r.date, int(r.year), int(r.raceId))
            for c in ('driver_avg_finish_3', 'driver_podium_rate_5', 'team_avg_finish_3', 'team_podium_rate_5',
                      'rank_before', 'points_share_before'):
                a, b = r[c], h.get(c, np.nan)
                self.assertTrue((pd.isna(a) and pd.isna(b)) or abs(a - b) < 1e-9, (r.raceId, r.driverId, c, a, b))

    def test_refuses_missing_or_out_of_range(self):
        pre = prefill(830, self.model.meta, race_name='Saudi Arabian Grand Prix', year=2023)
        bad = dict(pre.values, grid_pos=40)
        out = self.model.predict(bad)
        self.assertFalse(out.ok)
        self.assertIsNone(out.probability)
        self.assertIn('grid_pos', out.errors)
        missing = {k: v for k, v in pre.values.items() if k != 'team_podium_rate_5'}
        self.assertIn('team_podium_rate_5', validate(missing, self.model.meta))
        self.assertIn('grid_penalty', validate(dict(pre.values, grid_penalty=3), self.model.meta))

    def test_threshold_and_shap_additivity(self):
        pre = prefill(844, self.model.meta, race_name='Monaco Grand Prix', year=2024)
        p = self.model.predict(pre.values)
        self.assertTrue(p.ok)
        self.assertEqual(p.predicted_class, 'Podium' if p.probability >= p.threshold else 'No podium')
        self.assertAlmostEqual(p.base_value + sum(c.shap for c in p.contributions), p.probability, places=2)

    def test_round_one_keeps_m1_missing_semantics(self):
        pre = prefill(4, self.model.meta, race_name='Bahrain Grand Prix', year=2023)
        self.assertIn('rank_before', pre.unavailable)
        self.assertFalse(self.model.predict(pre.values).ok)                       # manual: refused
        self.assertTrue(self.model.predict(pre.values, allow_missing=set(pre.unavailable)).ok)

    def test_message_parsing_and_defaults(self):
        self.assertEqual(parse_message_features('Predict Norris from P3 on the grid')['grid_pos'], 3)
        self.assertEqual(parse_message_features('if he starts 5th')['grid_pos'], 5)
        self.assertEqual(parse_message_features('starting from pole')['grid_pos'], 1)
        pre = prefill(844, self.model.meta, race_name='Monaco Grand Prix', year=2025, message='from pole')
        self.assertEqual(pre.source['grid_pos'], 'message')
        self.assertIn('quali_gap_pct', pre.defaults)
        self.assertEqual(set(pre.values), set(FEATURES))

    def test_checks(self):
        self.assertTrue(causal_flag('He got the podium because of his grid slot.'))
        self.assertFalse(causal_flag('The model relies on these; they are not causes of a podium.'))
        pre = prefill(830, self.model.meta, race_name='Saudi Arabian Grand Prix', year=2023)
        p = self.model.predict(pre.values)
        self.assertEqual(explanation_fidelity('team podium rate and recent podium rate, and the points share',
                                              p)['fidelity'], 1.0)


if __name__ == '__main__':
    unittest.main()
