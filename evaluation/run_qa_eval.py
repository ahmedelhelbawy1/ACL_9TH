"""Question-answering evaluation with stage-by-stage error analysis (Member 2).

    F1_DATA_PATH=data/ python -m evaluation.run_qa_eval                 # embedding classifier (deployed)
    F1_DATA_PATH=data/ python -m evaluation.run_qa_eval --intent rule   # rule-based classifier
    F1_DATA_PATH=data/ python -m evaluation.run_qa_eval --answer llm_layer:answer   # + Member 3's answers

For every item it runs the real pipeline — Member 1's `understand()` (intent + entities +
session cache), then `retrieve()` — and compares each stage with the expected values.
The GOLD rows are produced at evaluation time by running the expected template with the
expected parameters, so no number is hand-written.

Each failing item is assigned to the FIRST stage that went wrong:
  intent         wrong intent label (or "rephrase" when a label was expected)
  entity         wrong/missing entity, or asked/didn't ask a clarifying question wrongly
  query          wrong template, wrong parameters, or rows different from the gold rows
  misread        (needs --answer) the answer lacks a gold value it should state
  hallucination  (needs --answer) the answer contains a number or name not in the context
Outputs: evaluation/results/qa_eval.json and evaluation/results/error_analysis.md
"""
from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from retrieval import connect, retrieve, run_template  # noqa: E402
from retrieval.templates import TEMPLATES  # noqa: E402

TEST_SET = Path(__file__).with_name('qa_test_set.json')
OUT = Path(__file__).with_name('results')
STAGES = ['intent', 'entity', 'query', 'misread', 'hallucination']


# ---------------------------------------------------------------------------
def entity_view(e: dict | None) -> dict[str, Any]:
    e = e or {}
    return {'drivers': [d['driverId'] for d in e.get('drivers') or []],
            'constructors': [c['constructorId'] for c in e.get('constructors') or []],
            'circuits': [c['circuitId'] for c in e.get('circuits') or []],
            'races': list(e.get('races') or []),
            'year_from': e.get('year_from'), 'year_to': e.get('year_to')}


def entity_diffs(expected: dict, got: dict) -> list[str]:
    diffs = []
    for k in ('drivers', 'constructors', 'circuits', 'races', 'year_from', 'year_to'):
        want = expected.get(k, [] if k in ('drivers', 'constructors', 'circuits', 'races') else None)
        have = got.get(k)
        if k in ('drivers', 'constructors', 'circuits', 'races'):
            # circuits/races are interchangeable ways to name a race; only compare when expected
            if k in ('circuits', 'races') and k not in expected:
                continue
            if sorted(map(str, want)) != sorted(map(str, have or [])):
                diffs.append(f'{k}: expected {want}, got {have}')
        elif want != have:
            diffs.append(f'{k}: expected {want}, got {have}')
    return diffs


def _norm_rows(rows):
    def n(v):
        if isinstance(v, float) and v.is_integer():
            return int(v)
        if isinstance(v, float):
            return round(v, 3)
        if isinstance(v, list):
            return [n(x) for x in v]
        return v
    return [{k: n(v) for k, v in r.items()} for r in rows]


NUM = re.compile(r'(?<![\w.])\d+(?:\.\d+)?(?![\w])')


def _numbers_in(obj) -> set[str]:
    out = set()
    for tok in NUM.findall(json.dumps(obj, ensure_ascii=False)):
        out.add(tok)
        try:
            f = float(tok)
            out |= {str(int(f)) if f.is_integer() else tok, f'{f:g}', f'{f:.1f}', f'{f:.2f}',
                    f'{f * 100:.1f}', f'{f * 100:.0f}'}
        except ValueError:
            pass
    return out


def answer_checks(answer: str, question: str, rows: list[dict], must: list[str], known_names: set[str]):
    """Return (misread_problems, hallucination_problems)."""
    misread, halluc = [], []
    text = answer.lower()
    for col in must:
        vals = [r.get(col) for r in rows[:1]]
        for v in vals:
            if v is None:
                continue
            cands = {str(v).lower()} | ({f'{float(v):g}'} if isinstance(v, (int, float)) else set())
            if isinstance(v, list):
                cands = {str(x).lower().split(' (')[0] for x in v[:1]}
            if not any(c in text for c in cands):
                misread.append(f'{col}={v} not stated')
    allowed = _numbers_in(rows) | _numbers_in(question) | {str(len(rows))}     # "3 drivers" = row count
    for tok in NUM.findall(answer):
        if tok not in allowed and not (len(tok) == 4 and tok.startswith(('19', '20')) and tok in json.dumps(rows)):
            halluc.append(f'number {tok} not in the context')
    ctx = json.dumps(rows, ensure_ascii=False).lower() + question.lower()
    for name in known_names:
        if name.lower() in text and name.lower() not in ctx:
            halluc.append(f'name "{name}" not in the context')
    return misread, halluc


def load_answer_fn(spec: str | None) -> Callable | None:
    """--answer module:function, called as fn(question, intent, entities, result) -> str."""
    if not spec:
        return None
    mod, fn = spec.split(':')
    return getattr(importlib.import_module(mod), fn)


# ---------------------------------------------------------------------------
def run(intent_mode: str = 'embedding', answer_spec: str | None = None) -> dict[str, Any]:
    import intent_entities as ie            # Member 1
    if intent_mode == 'rule':
        ie.embedding_intent = lambda q: (ie.rule_based_intent(q), 1.0)
    answer_fn = load_answer_fn(answer_spec)
    graph = connect()
    known_names = set(ie.drivers['forename'] + ' ' + ie.drivers['surname']) | set(ie.constructors['name'])
    known_names = {n for n in known_names if isinstance(n, str) and len(n) > 4}
    items = json.loads(TEST_SET.read_text(encoding='utf-8'))['items']

    caches: dict[str, dict] = {}
    plans: dict[str, Any] = {}
    results = []
    for it in items:
        conv = it['conversation'] or it['id']
        cache = caches.setdefault(conv, ie.new_cache())
        exp = it['expected']
        rec: dict[str, Any] = {'id': it['id'], 'group': it['group'], 'kind': it['kind'],
                               'question': it['question'], 'expected': exp, 'stage_failed': None, 'problems': []}

        u = ie.understand(it['question'], cache)
        got_status = {'rephrase': 'rephrase', 'refuse': 'refuse', 'ask': 'ask'}.get(u['status'])
        rec.update(intent=u['intent'], member1_status=u['status'], member1_message=u['message'],
                   entities=entity_view(u['entities']))
        result = None
        if u['status'] == 'ok':
            result = retrieve(graph, u['intent'], u['entities'], it['question'], previous=plans.get(conv))
            if result.plan is not None:
                plans[conv] = result.plan
            got_status = {'ok': 'ok', 'empty': 'empty', 'prediction': 'prediction', 'clarify': 'ask',
                          'out_of_scope': 'refuse', 'error': 'error'}[result.status]
            rec.update(template=result.template_id, params=result.params, rows=result.rows,
                       retrieval_status=result.status, retrieval_message=result.message,
                       fallback_from=result.fallback_from, elapsed_ms=result.elapsed_ms)
        rec['status'] = got_status

        # ---- stage 1: intent
        if u['status'] == 'rephrase' or u['intent'] != exp['intent']:
            rec['stage_failed'] = 'intent'
            rec['problems'].append(f"intent: expected {exp['intent']}, got {u['intent'] or u['status']}")
        # ---- stage 2: entities / clarification
        elif exp['status'] == 'ask' or got_status == 'ask':
            if got_status != exp['status']:
                rec['stage_failed'] = 'entity'
                rec['problems'].append(f"expected status {exp['status']}, got {got_status} "
                                       f"({u['message'] or (result.message if result else '')})")
        elif exp['status'] in ('ok', 'empty', 'prediction') and exp.get('entities'):
            d = entity_diffs(exp['entities'], rec['entities'])
            if d:
                rec['stage_failed'] = 'entity'
                rec['problems'] += d
        if rec['stage_failed'] is None and exp['status'] == 'refuse' and got_status != 'refuse':
            rec['stage_failed'] = 'intent'
            rec['problems'].append(f'expected a refusal, got {got_status}')
        # ---- stage 3: query (template, params, rows vs gold)
        if rec['stage_failed'] is None and 'template' in exp:
            gold_rows, _ = run_template(graph, exp['template'], [exp['params']])
            tmpl = TEMPLATES[exp['template']]
            gold_empty = not gold_rows or (tmpl.coverage_column and not any(r.get(tmpl.coverage_column) for r in gold_rows))
            rec['gold_rows'] = [] if gold_empty else gold_rows
            if result is None or result.template_id != exp['template']:
                rec['stage_failed'] = 'query'
                rec['problems'].append(f"template: expected {exp['template']}, got {result and result.template_id}")
            elif result.params and {k: v for k, v in result.params[0].items()} != exp['params']:
                rec['stage_failed'] = 'query'
                rec['problems'].append(f"params: expected {exp['params']}, got {result.params[0]}")
            elif _norm_rows(result.rows) != _norm_rows(rec['gold_rows']):
                rec['stage_failed'] = 'query'
                rec['problems'].append('rows differ from gold rows')
            elif got_status != exp['status']:
                rec['stage_failed'] = 'query'
                rec['problems'].append(f"status: expected {exp['status']}, got {got_status}")
        elif rec['stage_failed'] is None and got_status != exp['status']:
            rec['stage_failed'] = 'query' if exp['status'] in ('ok', 'empty') else 'intent'
            rec['problems'].append(f"status: expected {exp['status']}, got {got_status}")
        # ---- stages 4–5: the language model's answer
        if answer_fn and result is not None and result.status in ('ok', 'empty'):
            try:
                answer = answer_fn(it['question'], u['intent'], u['entities'], result)
            except Exception as exc:  # noqa: BLE001
                answer = f'API connection error ({type(exc).__name__})'
            rec['answer'] = answer
            if rec['stage_failed'] is None and result.status == 'ok':
                misread, halluc = answer_checks(answer, it['question'], result.rows,
                                                it.get('answer_must_contain', []), known_names)
                if misread:
                    rec['stage_failed'] = 'misread'
                    rec['problems'] += misread
                elif halluc:
                    rec['stage_failed'] = 'hallucination'
                    rec['problems'] += halluc
        results.append(rec)

    summary = summarise(results, intent_mode, bool(answer_fn))
    OUT.mkdir(exist_ok=True)
    (OUT / f'qa_eval_{intent_mode}.json').write_text(
        json.dumps({'summary': summary, 'items': results}, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
    (OUT / f'error_analysis_{intent_mode}.md').write_text(report(summary, results), encoding='utf-8')
    return {'summary': summary, 'items': results}


def summarise(results, intent_mode, with_answers):
    n = len(results)
    by_stage = Counter(r['stage_failed'] for r in results if r['stage_failed'])
    by_kind = defaultdict(lambda: [0, 0])
    for r in results:
        by_kind[r['kind']][0] += r['stage_failed'] is None
        by_kind[r['kind']][1] += 1
    return {'intent_classifier': intent_mode, 'answers_checked': with_answers, 'items': n,
            'passed': sum(r['stage_failed'] is None for r in results),
            'end_to_end_accuracy': round(sum(r['stage_failed'] is None for r in results) / n, 3),
            'failures_by_stage': {s: by_stage.get(s, 0) for s in STAGES},
            'pass_rate_by_kind': {k: f'{a}/{b}' for k, (a, b) in sorted(by_kind.items())}}


def report(summary, results) -> str:
    lines = ['# QA evaluation — error analysis', '',
             f"Intent classifier: **{summary['intent_classifier']}** · items: {summary['items']} · "
             f"passed end-to-end: {summary['passed']} ({summary['end_to_end_accuracy']:.0%})"
             + ('' if summary['answers_checked'] else ' · language-model answers not checked in this run'), '',
             '## Failures by stage (first failing stage)', '', '| Stage | Failures |', '|---|---|']
    lines += [f'| {s} | {c} |' for s, c in summary['failures_by_stage'].items()]
    lines += ['', '## Pass rate by item kind', '', '| Kind | Passed |', '|---|---|']
    lines += [f'| {k} | {v} |' for k, v in summary['pass_rate_by_kind'].items()]
    for stage in STAGES:
        bad = [r for r in results if r['stage_failed'] == stage]
        if not bad:
            continue
        lines += ['', f'## Stage: {stage} ({len(bad)})', '']
        for r in bad:
            lines.append(f"- **{r['id']}** “{r['question']}” — " + '; '.join(r['problems']))
    lines += ['', '## All items', '', '| ID | Kind | Intent | Template | Status | Result |', '|---|---|---|---|---|---|']
    for r in results:
        lines.append(f"| {r['id']} | {r['kind']} | {r['intent']} | {r.get('template') or '–'} | {r['status']} | "
                     f"{'pass' if r['stage_failed'] is None else 'FAIL: ' + r['stage_failed']} |")
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--intent', choices=['embedding', 'rule'], default='embedding')
    ap.add_argument('--answer', help='module:function producing the LLM answer (Member 3)')
    args = ap.parse_args()
    out = run(args.intent, args.answer)
    print(json.dumps(out['summary'], indent=1))
    print('written:', OUT)


if __name__ == '__main__':
    main()
