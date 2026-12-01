"""Run the driver-and-race explanation cases (Section 4 test set, Member 2).

    F1_DATA_PATH=data/ python -m evaluation.run_explanation_cases
    F1_DATA_PATH=data/ python -m evaluation.run_explanation_cases --explain llm_layer:explain

For each case: chat pre-fill -> saved M1 model -> live SHAP (+ LIME) -> explanation
context with pre-race graph facts -> explanation. Without --explain the deterministic
fallback text is used. With --explain, Member 3's function is called as
fn(messages, context) -> str for each model they configure, and every explanation is
scored for fidelity (top-3 local contributions mentioned) and flagged for causal wording.

Writes evaluation/results/explanation_cases.json, explanation_cases.md and one local
SHAP plot per case (evaluation/results/plots/E*.png).
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
warnings.filterwarnings('ignore')

from prediction import (actual_finish, build_context, build_prompt, causal_flag,  # noqa: E402
                        explanation_fidelity, fallback_explanation, load_model, prefill)
from retrieval import connect  # noqa: E402

CASES = Path(__file__).with_name('explanation_cases.json')
OUT = Path(__file__).with_name('results')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--explain', help='module:function(messages, context) -> str (Member 3)')
    args = ap.parse_args()
    explain_fn = None
    if args.explain:
        mod, fn = args.explain.split(':')
        explain_fn = getattr(importlib.import_module(mod), fn)

    model = load_model()
    try:
        graph = connect()
    except Exception:  # noqa: BLE001 — explain without graph facts if Neo4j is down
        graph = None
    (OUT / 'plots').mkdir(parents=True, exist_ok=True)
    rows, md = [], ['# Explanation cases', '', '| Case | Driver / race | Probability | Predicted | Actual | '
                    'Top push up | Top push down | Defaults | Fidelity | Causal wording |',
                    '|---|---|---|---|---|---|---|---|---|---|']
    for case in json.loads(CASES.read_text(encoding='utf-8'))['cases']:
        pre = prefill(case['driver_id'], model.meta, race_name=case['race_name'], year=case['year'],
                      message=case['message'])
        pred = model.predict(pre.values, with_lime=True, allow_missing=set(pre.unavailable))
        actual = actual_finish(case['driver_id'], pre.race_id)
        ctx = build_context(model, pred, pre, graph, actual)
        text = explain_fn(build_prompt(ctx), ctx) if explain_fn else fallback_explanation(ctx)
        fid = explanation_fidelity(text, pred)
        fig = model.plot(pred, f"{case['id']}: {pre.driver_name}, {pre.race_label} — {pred.probability:.0%}")
        fig.savefig(OUT / 'plots' / f"{case['id']}.png", dpi=130)
        up, down = pred.top('up', 1), pred.top('down', 1)
        rows.append({'case': case, 'features': pre.values, 'feature_source': pre.source, 'notes': pre.notes,
                     'probability': pred.probability, 'threshold': pred.threshold,
                     'predicted_class': pred.predicted_class, 'actual': actual,
                     'contributions': [(c.feature, c.value, c.points) for c in pred.contributions],
                     'lime': pred.lime, 'context': ctx, 'prompt': build_prompt(ctx),
                     'explanation': text, 'fidelity': fid, 'causal_language': causal_flag(text)})
        up_txt = f"{up[0].label} ({up[0].points:+.1f})" if up else '–'
        down_txt = f"{down[0].label} ({down[0].points:+.1f})" if down else '–'
        gray = ', '.join(pre.defaults + [f + ' (n/a)' for f in pre.unavailable]) or 'none'
        md.append(f"| {case['id']} | {pre.driver_name}, {pre.race_label} | {pred.probability:.1%} | "
                  f"{pred.predicted_class} | {actual['finish_position'] if actual else 'not in data'} | "
                  f"{up_txt} | {down_txt} | {gray} | {fid['fidelity']:.2f} | {causal_flag(text)} |")
    md += ['', '## Explanations', '']
    for r in rows:
        md += [f"**{r['case']['id']}** — {r['case']['why']}", '', '> ' + r['explanation'], '']
    OUT.mkdir(exist_ok=True)
    (OUT / 'explanation_cases.json').write_text(json.dumps(rows, indent=1, default=str, ensure_ascii=False),
                                                encoding='utf-8')
    (OUT / 'explanation_cases.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    print('\n'.join(md[:len(rows) + 4]))


if __name__ == '__main__':
    main()
