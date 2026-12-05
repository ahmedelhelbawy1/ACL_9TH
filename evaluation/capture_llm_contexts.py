"""Step 1 of the LLM evaluation (Member 3): save the retrieved context of every test item ONCE.

    F1_DATA_PATH=<MS2 folder>/ python -m evaluation.capture_llm_contexts

Needs Neo4j (like Member 2's scripts). It writes evaluation/llm_contexts.json, which holds, for each
item of Member 2's QA test set, the question, intent, entities and the retrieved rows exactly as the
prompt receives them, plus the 7 explanation cases (feature values, SHAP contributions, graph facts).

Why a saved file: the brief asks to compare the models "on the same prompts and the same retrieved
context". With the contexts frozen in one file, every model and every prompt style reads exactly the
same rows, and step 2 (run_llm_eval) runs without Neo4j.

Which rows are saved: the GOLD rows, i.e. the result of the correct template with the correct
parameters (the brief: "the gold facts are the results returned by the correct template at
evaluation time"). Upstream mistakes of the classifier or the extractor are measured by Member 2's
run_qa_eval; here we isolate what the language model does with correct rows.
"""
from __future__ import annotations

import json
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
warnings.filterwarnings('ignore')

from retrieval import connect  # noqa: E402
from retrieval.retriever import NO_DATA, OUT_OF_SCOPE, RetrievalResult, _is_empty, run_template  # noqa: E402
from retrieval.templates import TEMPLATES  # noqa: E402

TEST_SET = ROOT / 'evaluation' / 'qa_test_set.json'
CASES = ROOT / 'evaluation' / 'explanation_cases.json'
OUT = ROOT / 'evaluation' / 'llm_contexts.json'


def gold_result(graph, intent: str, template_id: str, params: dict) -> RetrievalResult:
    t = TEMPLATES[template_id]
    rows, _ = run_template(graph, template_id, [params])
    empty = _is_empty(t, rows)
    return RetrievalResult(status='empty' if empty else 'ok', intent=intent, message=NO_DATA if empty else '',
                           template_id=t.id, description=t.description, cypher=t.cypher.strip(),
                           params=[params], rows=[] if empty else rows, columns=list(rows[0]) if rows else [],
                           result_type=t.result_type, scope=t.scope)


def entity_names(exp_entities: dict, ie) -> dict:
    """Expected entities (ids) -> the same shape Member 1 returns, with names."""
    def driver(i):
        row = ie.drivers[ie.drivers['driverId'] == i]
        return {'driverId': i, 'name': (row['forename'] + ' ' + row['surname']).iloc[0] if len(row) else str(i)}

    def team(i):
        row = ie.constructors[ie.constructors['constructorId'] == i]
        return {'constructorId': i, 'name': row['name'].iloc[0] if len(row) else str(i)}

    def circuit(i):
        row = ie.circuits[ie.circuits['circuitId'] == i] if hasattr(ie, 'circuits') else []
        return {'circuitId': i, 'name': row['name'].iloc[0] if len(row) else str(i)}

    e = exp_entities or {}
    return {'drivers': [driver(i) for i in e.get('drivers', [])],
            'constructors': [team(i) for i in e.get('constructors', [])],
            'circuits': [circuit(i) for i in e.get('circuits', [])],
            'races': e.get('races', []), 'year_from': e.get('year_from'), 'year_to': e.get('year_to')}


def capture_qa(graph, ie) -> list[dict]:
    items = json.loads(TEST_SET.read_text(encoding='utf-8'))['items']
    out = []
    for it in items:
        exp = it['expected']
        if exp['status'] in ('ask', 'prediction'):       # clarification / prediction view: no grounded answer
            continue
        if exp['status'] == 'refuse':
            result = RetrievalResult('out_of_scope', 'out_of_scope', OUT_OF_SCOPE)
            intent, entities = 'out_of_scope', {}
        elif 'template' not in exp:
            print(f"{it['id']:5s} skipped (no gold template in the test set)")
            continue
        else:
            intent = exp['intent']
            result = gold_result(graph, intent, exp['template'], exp['params'])
            entities = entity_names(exp.get('entities'), ie)
        out.append({'id': it['id'], 'group': it['group'], 'kind': it['kind'], 'question': it['question'],
                    'intent': intent, 'entities': entities, 'status': result.status, 'message': result.message,
                    'context': result.to_context(), 'direct_reading': result.direct_reading(),
                    'answer_must_contain': it.get('answer_must_contain', []), 'note': it.get('note')})
        print(f"{it['id']:5s} {result.status:12s} {len(result.rows):3d} rows  {it['question']}")
    return out


def capture_explanations(graph) -> list[dict]:
    from prediction import actual_finish, build_context, build_prompt, load_model, prefill
    model = load_model()
    out = []
    for case in json.loads(CASES.read_text(encoding='utf-8'))['cases']:
        pre = prefill(case['driver_id'], model.meta, race_name=case['race_name'], year=case['year'],
                      message=case['message'])
        pred = model.predict(pre.values, allow_missing=set(pre.unavailable))
        ctx = build_context(model, pred, pre, graph, actual_finish(case['driver_id'], pre.race_id))
        out.append({'id': case['id'], 'why': case['why'], 'message': case['message'],
                    'probability': pred.probability, 'predicted_class': pred.predicted_class,
                    'contributions': [{'feature': c.feature, 'label': c.label, 'points': c.points}
                                      for c in pred.contributions],
                    'context': ctx, 'prompt': build_prompt(ctx)})
        print(f"{case['id']}  {pred.probability:.3f} {pred.predicted_class:12s} {case['message']}")
    return out


def main():
    import intent_entities as ie                 # Member 1 (driver / team names for the checks)
    graph = connect()
    names = set(ie.drivers['forename'] + ' ' + ie.drivers['surname']) | set(ie.constructors['name'])
    data = {'created': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'note': 'Gold retrieved contexts for the LLM comparison (same rows for every model and style).',
            'known_names': sorted(n for n in names if isinstance(n, str) and len(n) > 4),
            'qa': capture_qa(graph, ie),
            'explanations': capture_explanations(graph)}
    report_changes(data)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    print(f"\nSaved {len(data['qa'])} QA contexts and {len(data['explanations'])} explanation contexts to {OUT}")


def report_changes(new: dict) -> None:
    """Compare with the previous capture. Items whose prompt input changed lose their cached answers,
    so run_llm_eval asks the models again for them (and only for them)."""
    if not OUT.exists():
        return
    old = json.loads(OUT.read_text(encoding='utf-8'))
    def fp(item, part):
        keep = ('question', 'intent', 'entities', 'context') if part == 'qa' else ('prompt',)
        return json.dumps({k: item.get(k) for k in keep}, ensure_ascii=False, sort_keys=True, default=str)
    stale = []
    for part, prefix in (('qa', 'qa|'), ('explanations', 'expl|')):
        before = {i['id']: fp(i, part) for i in old.get(part, [])}
        after = {i['id']: fp(i, part) for i in new[part]}
        added = sorted(set(after) - set(before))
        removed = sorted(set(before) - set(after))
        changed = sorted(i for i in set(after) & set(before) if after[i] != before[i])
        print(f"{part}: {len(after) - len(added) - len(changed)} unchanged, new {added or '-'}, "
              f"changed {changed or '-'}, removed {removed or '-'}")
        stale += [(prefix, i) for i in changed + removed]
    cache = ROOT / 'evaluation' / 'results' / 'llm_eval' / 'calls.jsonl'
    if stale and cache.exists():
        lines = cache.read_text(encoding='utf-8').splitlines()
        def is_stale(line):
            key = json.loads(line)['key']
            return any(key.startswith(prefix) and key.endswith('|' + i) for prefix, i in stale)
        kept = [l for l in lines if l.strip() and not is_stale(l)]
        cache.write_text('\n'.join(kept) + ('\n' if kept else ''), encoding='utf-8')
        print(f'Removed {len(lines) - len(kept)} cached answers made from the old contexts.')


if __name__ == '__main__':
    main()
