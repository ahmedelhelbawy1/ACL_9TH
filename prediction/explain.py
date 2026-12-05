"""Explanation context and prompt for the podium explainer (Section 4.c).

The language model receives only:
  * the feature values (and which ones are defaults the user did not supply),
  * the strongest positive and negative local SHAP contributions, in percentage points,
  * the SHAP global-importance findings from Milestone 1,
  * pre-race graph facts from the Cypher templates, restricted to races strictly before
    the scored race's date.
It must not call a contribution a cause, and must not add any feature, value or fact.

Member 3 sends `build_prompt(context)` to the chosen models; if a call fails, the UI
shows "API connection error" and `fallback_explanation(context)` instead.
"""
from __future__ import annotations

import json
import re
from typing import Any

from retrieval.retriever import run_template
from retrieval.templates import TEMPLATES

from .features import FEATURE_INFO, Prefill
from .predictor import PodiumModel, Prediction

M1_GLOBAL_FINDINGS = (
    'Across many test races (Milestone 1 SHAP global importance), the model leans most on recent form '
    '(team and driver podium rates), on qualifying/grid position and on championship standing; '
    'pit-lane starts and grid penalties are rare and matter little on average.')


def _p(name: str, **kw):
    params = {k: None for k in TEMPLATES[name].params}
    params.update(kw)
    return params


def graph_facts(graph, pre: Prefill, availability_notes=None) -> list[dict[str, Any]]:
    """Pre-race facts from the knowledge graph (all before the scored race date)."""
    if graph is None or pre.race_date is None:
        if availability_notes is not None:
            availability_notes.append('Historical graph facts unavailable: connection or verified race date is missing.')
        return []
    facts = []
    jobs = []
    if pre.circuit_id is not None:
        jobs.append(('pre_driver_at_circuit', _p('pre_driver_at_circuit', driver_id=pre.driver_id,
                                                  circuit_id=pre.circuit_id, before_date=pre.race_date)))
    if pre.year is not None:
        jobs.append(('pre_driver_season', _p('pre_driver_season', driver_id=pre.driver_id, year=pre.year,
                                              before_date=pre.race_date)))
        if pre.constructor_id is not None:
            jobs.append(('pre_constructor_reliability', _p('pre_constructor_reliability',
                                                            constructor_id=pre.constructor_id, year=pre.year,
                                                            before_date=pre.race_date)))
    for tid, params in jobs:
        try:
            rows, _ = run_template(graph, tid, [params])
        except Exception:                          # explain without inventing facts
            if availability_notes is not None:
                availability_notes.append('Historical graph facts unavailable for ' + tid + '.')
            continue
        cov = TEMPLATES[tid].coverage_column
        rows = [r for r in rows if not cov or r.get(cov)]
        if rows:
            facts.append({'template': tid, 'scope': TEMPLATES[tid].scope, 'cypher': TEMPLATES[tid].cypher.strip(),
                          'params': params, 'rows': rows})
    return facts


def build_context(model: PodiumModel, pred: Prediction, pre: Prefill, graph=None,
                  actual: dict | None = None, k: int = 3) -> dict[str, Any]:
    def c(item):
        return {'feature': item.label, 'value': _show(item.feature, item.value),
                'effect_percentage_points': item.points}
    defaults = [FEATURE_INFO[f]['label'] for f in pre.defaults]
    availability_notes = []
    facts = graph_facts(graph, pre, availability_notes)
    return {
        'availability_notes': availability_notes,
        'driver': pre.driver_name,
        'race': pre.race_label,
        'race_date': pre.race_date,
        'predicted_podium_probability_percent': round(pred.probability * 100, 1),
        'decision_threshold_percent': round(pred.threshold * 100, 1),
        'predicted_class': pred.predicted_class,
        'average_prediction_percent': round(pred.base_value * 100, 1),
        'feature_values': {FEATURE_INFO[f]['label']: _show(f, v) for f, v in pred.record.items()},
        'values_not_supplied_defaults_used': defaults,
        'values_not_available_before_race': [FEATURE_INFO[f]['label'] for f in pre.unavailable],
        'pushed_probability_up': [c(x) for x in pred.top('up', k)],
        'pushed_probability_down': [c(x) for x in pred.top('down', k)],
        'global_importance_m1': [{'feature': FEATURE_INFO[g['feature']]['label'],
                                  'mean_abs_effect_points': round(g['mean_abs_shap'] * 100, 1)}
                                 for g in model.meta['shap_global_importance'][:5]],
        'global_findings_m1': M1_GLOBAL_FINDINGS,
        'graph_facts_before_race': [{'source': f['template'], 'scope': f['scope'], 'facts': f['rows']}
                                    for f in facts],
        'actual_result_if_known': actual,
    }


def _show(feature: str, value: float) -> Any:
    if value is None or value != value:                  # NaN
        return 'not available before this race'
    kind = FEATURE_INFO[feature]['kind']
    if kind == 'bool':
        return 'yes' if value >= 0.5 else 'no'
    if kind == 'int':
        return int(round(value))
    return round(value, 2)


PERSONA = ('You are a Formula 1 race-strategy analyst who explains a statistical podium model to '
           'fans in plain, friendly language. You are careful with numbers and never overstate '
           'what a model can know.')

TASK = """Write a short explanation (4–7 sentences) for a non-technical Formula 1 fan.
Rules:
1. Start with the predicted podium probability and the decision (podium / no podium) using the threshold.
2. Say which features pushed the probability UP and which pushed it DOWN, and roughly by how much,
   using the percentage points given. Mention at least the largest one in each direction if present.
3. Describe contributions as what the model relies on ("the model gives weight to…", "this pushed the
   estimate up"). NEVER say a feature causes, guarantees or leads to a podium.
4. You may add the graph facts as supporting context (they are from races before this one).
5. If some values were not supplied and defaults were used, or were not available before the race
   (e.g. no standings before round 1), say so in one short sentence.
6. Use ONLY the context. Do not invent any feature, value, race result or fact. Quote numbers as given.
7. If an actual result is given, you may state it at the end, without claiming the model "knew" it."""


def build_prompt(context: dict[str, Any]) -> list[dict[str, str]]:
    """Three-part prompt (persona / context / task) as chat messages."""
    ctx = {k: v for k, v in context.items() if v not in (None, [], {})}
    return [
        {'role': 'system', 'content': PERSONA},
        {'role': 'user', 'content': 'CONTEXT (JSON):\n' + json.dumps(ctx, ensure_ascii=False, indent=1)
                                    + '\n\nTASK:\n' + TASK},
    ]


def fallback_explanation(context: dict[str, Any]) -> str:
    """Deterministic explanation shown when the language-model call fails."""
    lines = [f"The model gives {context['driver']} a podium probability of "
             f"{context['predicted_podium_probability_percent']}% for the {context['race']} (decision threshold "
             f"{context['decision_threshold_percent']}%), so it predicts: {context['predicted_class']}."]
    up = context['pushed_probability_up']
    down = context['pushed_probability_down']
    if up:
        lines.append('Pushed the estimate up: ' + '; '.join(
            f"{c['feature']} = {c['value']} (+{c['effect_percentage_points']} percentage points of probability)" for c in up) + '.')
    if down:
        lines.append('Pushed it down: ' + '; '.join(
            f"{c['feature']} = {c['value']} ({c['effect_percentage_points']} percentage points of probability)" for c in down) + '.')
    lines.append('These are what the model relies on for this estimate, not causes of a podium.')
    if context['values_not_supplied_defaults_used']:
        lines.append('Defaults were used for: ' + ', '.join(context['values_not_supplied_defaults_used']) + '.')
    if context.get('values_not_available_before_race'):
        lines.append('Not available before this race (handled as missing, as in training): '
                     + ', '.join(context['values_not_available_before_race']) + '.')
    return ' '.join(lines)


# --------------------------------------------------------------------------
# Checks used in the evaluation (explanation fidelity, causal wording)
# --------------------------------------------------------------------------
_ALIASES = {
    'quali_position': ['qualif'], 'quali_gap_pct': ['gap', 'q1', 'pace'],
    'grid_pos': ['grid', 'start'], 'pit_lane_start': ['pit lane', 'pit-lane'],
    'grid_penalty': ['penalt', 'places lost'],
    'driver_avg_finish_3': ['average finish', 'recent finish', 'finished on average', 'last 3', 'last three'],
    'driver_podium_rate_5': ['podium rate', 'recent podium', 'last 5', 'last five'],
    'team_avg_finish_3': ['team', 'teammate'], 'team_podium_rate_5': ['team', 'car'],
    'rank_before': ['championship', 'standings', 'rank'], 'points_share_before': ['points', 'leader'],
}
CAUSAL = re.compile(r"\b(because (of )?(his|her|their|the) |caus(e|es|ed|ing)\b|leads? to|led to|"
                    r"results? in|guarantee|ensur(e|es|ed)|due to|thanks to|makes? (him|her) (finish|win))",
                    re.I)


def explanation_fidelity(text: str, pred: Prediction, k: int = 3) -> dict[str, Any]:
    """Share of the top-k local contributions (by |SHAP|) that the explanation mentions."""
    low = text.lower()
    top = pred.contributions[:k]
    hit = [c.feature for c in top if any(a in low for a in _ALIASES[c.feature] + [c.label.lower()])]
    return {'top_features': [c.feature for c in top], 'mentioned': hit, 'fidelity': round(len(hit) / len(top), 3)}


_NEGATED = re.compile(r"[^.]*\b(not|never|no|isn't|aren't|doesn't|don't)\b[^.]*\bcaus[^.]*\.?", re.I)


def causal_flag(text: str) -> bool:
    """True if the text presents a contribution as a cause. Negated mentions
    ("not a cause of a podium") are fine and are ignored."""
    return bool(CAUSAL.search(_NEGATED.sub(' ', text or '')))
