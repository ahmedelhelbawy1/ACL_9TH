"""Step 2 of the LLM evaluation (Member 3): compare models and prompting styles on the SAME contexts.

    python -m evaluation.run_llm_eval --styles zero_shot few_shot --versions v1      # first run
    python -m evaluation.run_llm_eval --styles few_shot --versions v1 v2             # before / after
    python -m evaluation.run_llm_eval --sheet                                        # qualitative sheet

Reads evaluation/llm_contexts.json (made once by capture_llm_contexts.py), so Neo4j is NOT needed.
Every answer is cached in evaluation/results/llm_eval/calls.jsonl, so re-running only calls what is
missing (useful with free-tier rate limits). Use --fresh to ignore the cache.

Metrics (Section 6 of the brief), per model and per prompt (style + version):
  correctness    answerable items whose answer states the gold value(s) (Member 2's answer_checks,
                 "misread" = a required gold value missing from the answer)
  faithfulness   answered items with no number or driver/team name that is not in the context
  refusal        out-of-scope and empty-result items where the model says it has no data.
                 (In the app these never reach a model; here we send them anyway as a stress test of
                 the "say when the context is insufficient" rule.)
  latency        mean seconds per call; tokens: mean input and output tokens per call
  explanation fidelity   share of the top-3 local SHAP contributions the explanation mentions
                 (Member 2's explanation_fidelity), plus the causal-wording flag (causal_flag)

Writes evaluation/results/llm_eval/: summary.md, summary.json, failures.md, answers.csv and, with
--sheet, qualitative_sheet.csv (2 raters x 1-5 fluency + causal flag, filled in by hand).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import statistics
import sys
import time
import unicodedata
import warnings
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
warnings.filterwarnings('ignore')

from llm_layer.client import LLMError, chat  # noqa: E402
from llm_layer.config import EVAL_MODELS, MODELS  # noqa: E402
from llm_layer.prompts import DEFAULT_STYLE, DEFAULT_VERSION, STYLES, VERSIONS, build_grounded_prompt  # noqa: E402

CONTEXTS = ROOT / 'evaluation' / 'llm_contexts.json'
OUT = ROOT / 'evaluation' / 'results' / 'llm_eval'
CACHE = OUT / 'calls.jsonl'

REFUSAL = re.compile(r"no data|don't have|do not have|does not (?:have|contain|include)|doesn't (?:have|contain|include)|"
                     r"not (?:in|available|able|contain)|cannot (?:answer|provide)|can't (?:answer|provide)|"
                     r"unable to|no information|outside (?:of )?(?:my|the)|don't know|do not know|not have the knowledge",
                     re.I)


# --------------------------------------------------------------------------- checks
def _checks():
    """Member 2's checkers, so the LLM answers are judged exactly like the rest of the pipeline."""
    from evaluation.run_qa_eval import answer_checks
    from prediction import causal_flag, explanation_fidelity
    return answer_checks, causal_flag, explanation_fidelity


def refused(text: str) -> bool:
    return bool(REFUSAL.search(text))


# Two measurement fixes found while reading the first run's failures (Member 2's checker is unchanged;
# we only prepare its inputs):
# 1. Some models write look-alike characters: a narrow no-break space (U+202F) inside "Lewis Hamilton",
#    non-breaking hyphens (U+2011) inside "1997-10-16". They render the same but fail a text match, so
#    correct answers were counted as misreads. normalise() maps them to plain characters first.
# 2. The task REQUIRES stating the scope of the figures, which comes from scope_of_figures (part of the
#    context). Years quoted from it ("pit-stop data covers 2011-2024") were flagged as hallucinations
#    because the checker only looks at the rows and the question. The scope and the template
#    description are therefore passed as allowed context too. Numbers and names still have to come
#    from the context: nothing outside it is allowed.
_LOOKALIKE = str.maketrans({'\u2010': '-', '\u2011': '-', '\u2012': '-', '\u00a0': ' ', '\u202f': ' ',
                            '\u2007': ' ', '\u2009': ' ', '\u200a': ' '})


def normalise(text: str) -> str:
    return unicodedata.normalize('NFKC', text).translate(_LOOKALIKE)


def allowed_context_text(question: str, ctx: dict) -> str:
    return ' '.join([question, ctx.get('scope_of_figures') or '', ctx.get('template_description') or ''])


# --------------------------------------------------------------------------- cache
def load_cache(fresh: bool) -> dict[str, dict]:
    if fresh or not CACHE.exists():
        return {}
    out = {}
    for line in CACHE.read_text(encoding='utf-8').splitlines():
        if line.strip():
            rec = json.loads(line)
            out[rec['key']] = rec
    return out


def save_call(rec: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with CACHE.open('a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')


def prompt_sha(messages: list[dict]) -> str:
    return hashlib.sha1(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()[:12]


def call(cache: dict, key: str, model_id: str, messages: list[dict], sleep: float) -> dict:
    """One model call, cached. Failed calls are NOT cached, so a rerun retries them. A cached answer is
    reused only if it was made from exactly the same prompt (its fingerprint matches); answers saved
    before fingerprints existed are kept, and capture_llm_contexts removes them if their context changed."""
    sha = prompt_sha(messages)
    if key in cache and cache[key].get('prompt_sha') in (None, sha):
        return cache[key]
    try:
        reply = chat(model_id, messages)
        rec = {'key': key, 'model': model_id, 'ok': True, 'answer': reply['text'], 'latency_s': reply['latency_s'],
               'input_tokens': reply['input_tokens'], 'output_tokens': reply['output_tokens'], 'prompt_sha': sha}
        cache[key] = rec
        save_call(rec)
    except LLMError as exc:
        rec = {'key': key, 'model': model_id, 'ok': False, 'answer': '', 'error': str(exc)[:300]}
        print(f'    API connection error ({model_id}): {str(exc)[:120]}')
    if sleep and model_id.startswith(('groq/', 'openrouter/')):
        time.sleep(sleep)
    return rec


# --------------------------------------------------------------------------- one run = model x style x version
def run_qa(data, cache, model_id, style, version, sleep, answer_checks) -> list[dict]:
    names = set(data['known_names'])
    rows_out = []
    for it in data['qa']:
        ctx = dict(it['context'])
        messages = build_grounded_prompt(it['question'], it['intent'], it['entities'], ctx, style=style, version=version)
        key = f"qa|{model_id}|{style}|{version}|{it['id']}"
        rec = call(cache, key, model_id, messages, sleep)
        row = {'item': it['id'], 'group': it['group'], 'kind': it['kind'], 'question': it['question'],
               'status': it['status'], 'model': model_id, 'style': style, 'version': version,
               'ok': rec['ok'], 'answer': rec.get('answer', ''), 'error': rec.get('error'),
               'latency_s': rec.get('latency_s'), 'input_tokens': rec.get('input_tokens'),
               'output_tokens': rec.get('output_tokens'), 'misread': [], 'hallucination': [], 'refused': None}
        if rec['ok']:
            if it['status'] == 'ok':
                row['misread'], row['hallucination'] = answer_checks(
                    normalise(rec['answer']), allowed_context_text(it['question'], ctx), ctx['results'],
                    it['answer_must_contain'], names)
            else:                                        # empty / out_of_scope: must refuse
                row['refused'] = refused(rec['answer'])
        rows_out.append(row)
    return rows_out


def run_explanations(data, cache, model_id, sleep, causal_flag, explanation_fidelity) -> list[dict]:
    out = []
    for case in data['explanations']:
        key = f"expl|{model_id}|{case['id']}"
        rec = call(cache, key, model_id, case['prompt'], sleep)
        row = {'case': case['id'], 'model': model_id, 'ok': rec['ok'], 'answer': rec.get('answer', ''),
               'error': rec.get('error'), 'latency_s': rec.get('latency_s'),
               'input_tokens': rec.get('input_tokens'), 'output_tokens': rec.get('output_tokens'),
               'predicted_class': case['predicted_class'], 'probability': case['probability']}
        if rec['ok']:
            pred = SimpleNamespace(contributions=[SimpleNamespace(**c) for c in case['contributions']])
            fid = explanation_fidelity(normalise(rec['answer']), pred)
            row.update(fidelity=fid['fidelity'], top_features=fid['top_features'], mentioned=fid['mentioned'],
                       causal=causal_flag(normalise(rec['answer'])))
        out.append(row)
    return out


# --------------------------------------------------------------------------- metrics
def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.mean(xs), 3) if xs else None


def qa_metrics(rows: list[dict]) -> dict:
    done = [r for r in rows if r['ok']]
    answerable = [r for r in done if r['status'] == 'ok']
    must = [r for r in answerable if r['item'] in MUST_ITEMS]
    stress = [r for r in done if r['status'] != 'ok']
    return {
        'calls': len(rows), 'api_errors': len(rows) - len(done),
        'correctness': _mean([0 if r['misread'] else 1 for r in must]),
        'faithfulness': _mean([0 if r['hallucination'] else 1 for r in answerable]),
        'refusal': _mean([1 if r['refused'] else 0 for r in stress]),
        'mean_latency_s': _mean([r['latency_s'] for r in done]),
        'mean_input_tokens': _mean([r['input_tokens'] for r in done]),
        'mean_output_tokens': _mean([r['output_tokens'] for r in done]),
        'n_correctness': len(must), 'n_faithfulness': len(answerable), 'n_refusal': len(stress),
    }


def expl_metrics(rows: list[dict]) -> dict:
    done = [r for r in rows if r['ok']]
    return {'calls': len(rows), 'api_errors': len(rows) - len(done),
            'explanation_fidelity': _mean([r['fidelity'] for r in done]),
            'causal_language_rate': _mean([1 if r['causal'] else 0 for r in done]),
            'mean_latency_s': _mean([r['latency_s'] for r in done]),
            'mean_input_tokens': _mean([r['input_tokens'] for r in done]),
            'mean_output_tokens': _mean([r['output_tokens'] for r in done])}


MUST_ITEMS: set[str] = set()      # items with at least one required gold column (filled in main)


def pct(x):
    return '–' if x is None else f'{x * 100:.0f}%'


def num(x, nd=0):
    return '–' if x is None else f'{x:.{nd}f}'


# --------------------------------------------------------------------------- report
def write_report(data, qa_runs: dict, expl_runs: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    md = ['# LLM layer evaluation (Member 3)', '',
          f"Contexts: `evaluation/llm_contexts.json` (captured {data['created']}): "
          f"{len(data['qa'])} QA items, {len(data['explanations'])} explanation cases. "
          'Every model and prompt reads exactly the same retrieved rows. Temperature 0.', '',
          '## Models compared', '', '| Model id | Family | Size | Where |', '|---|---|---|---|']
    for m in sorted({k[0] for k in qa_runs} | set(expl_runs)):
        info = MODELS.get(m, {})
        md.append(f"| `{m}` | {info.get('family', '?')} | {info.get('size', '?')} | {info.get('where', '?')} |")

    md += ['', '## Grounded answers', '',
           '| Model | Prompt | Correctness | Faithfulness | Refusal | Mean latency (s) | Mean in tokens | '
           'Mean out tokens | API errors |', '|---|---|---|---|---|---|---|---|---|']
    summary = {'qa': {}, 'explanations': {}}
    for (m, style, version), rows in sorted(qa_runs.items()):
        s = qa_metrics(rows)
        summary['qa'][f'{m}|{style}|{version}'] = s
        md.append(f"| `{m}` | {version} {style} | {pct(s['correctness'])} | {pct(s['faithfulness'])} | "
                  f"{pct(s['refusal'])} | {num(s['mean_latency_s'], 2)} | {num(s['mean_input_tokens'])} | "
                  f"{num(s['mean_output_tokens'])} | {s['api_errors']}/{s['calls']} |")
    if qa_runs:
        any_s = next(iter(summary['qa'].values()))
        md += ['', f"Correctness over {any_s['n_correctness']} answerable items with a required gold value, "
                   f"faithfulness over {any_s['n_faithfulness']} answerable items, refusal over "
                   f"{any_s['n_refusal']} out-of-scope / empty items (stress test). Failed API calls are "
                   'left out of the percentages and counted in the last column.']

    # zero-shot vs few-shot (version held fixed), and v1 vs v2 (style held fixed), as before -> after
    comparisons = [
        ('Zero-shot vs few-shot (same model, same rows)', 'zero_shot', 'few_shot',
         sorted({(m, v) for (m, _s, v) in qa_runs}), lambda m, fixed, x: (m, x, fixed)),
        ('Before and after the improvement: prompt v1 vs v2 (same model, same rows)', 'v1', 'v2',
         sorted({(m, s_) for (m, s_, _v) in qa_runs}), lambda m, fixed, x: (m, fixed, x)),
    ]
    for title, a, b, groups, key in comparisons:
        lines = []
        for m, fixed in groups:
            ka, kb = key(m, fixed, a), key(m, fixed, b)
            if ka in qa_runs and kb in qa_runs:
                sa, sb = qa_metrics(qa_runs[ka]), qa_metrics(qa_runs[kb])
                lines.append(f"| `{m}` | {fixed} | {pct(sa['correctness'])} → {pct(sb['correctness'])} | "
                             f"{pct(sa['faithfulness'])} → {pct(sb['faithfulness'])} | {pct(sa['refusal'])} → "
                             f"{pct(sb['refusal'])} | {num(sa['mean_input_tokens'])} → {num(sb['mean_input_tokens'])} |")
        if lines:
            md += ['', f'## {title}', '', f'| Model | Held fixed | Correctness {a} → {b} | Faithfulness {a} → {b} | '
                   f'Refusal {a} → {b} | In tokens {a} → {b} |', '|---|---|---|---|---|---|'] + lines

    if expl_runs:
        md += ['', '## Prediction explanations (Member 2\'s explanation prompt, 7 cases)', '',
               '| Model | Explanation fidelity | Causal wording | Mean latency (s) | Mean in tokens | Mean out tokens | API errors |',
               '|---|---|---|---|---|---|---|']
        for m, rows in sorted(expl_runs.items()):
            s = expl_metrics(rows)
            summary['explanations'][m] = s
            md.append(f"| `{m}` | {pct(s['explanation_fidelity'])} | {pct(s['causal_language_rate'])} | "
                      f"{num(s['mean_latency_s'], 2)} | {num(s['mean_input_tokens'])} | {num(s['mean_output_tokens'])} | "
                      f"{s['api_errors']}/{s['calls']} |")

    (OUT / 'summary.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    (OUT / 'summary.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')

    # failures, for the error analysis
    fl = ['# LLM answer failures (for the error analysis)', '']
    for (m, style, version), rows in sorted(qa_runs.items()):
        bad = [r for r in rows if r['ok'] and (r['misread'] or r['hallucination'] or r['refused'] is False)]
        fl += [f'## `{m}` — {version} {style}: {len(bad)} failing answers', '']
        for r in bad:
            why = '; '.join(r['misread'] + r['hallucination'] + ([] if r['refused'] is not False else ['did not refuse']))
            stage = ('the model misread the rows' if r['misread'] else
                     'hallucination' if r['hallucination'] else 'no refusal')
            fl += [f"- **{r['item']}** ({r['group']}, {stage}): {why}", f"  - Q: {r['question']}",
                   f"  - A: {r['answer'].replace(chr(10), ' ')}"]
        fl.append('')
    (OUT / 'failures.md').write_text('\n'.join(fl) + '\n', encoding='utf-8')

    with (OUT / 'answers.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['item', 'group', 'model', 'style', 'version', 'question', 'answer', 'misread', 'hallucination',
                    'refused', 'latency_s', 'input_tokens', 'output_tokens', 'api_error'])
        for rows in qa_runs.values():
            for r in rows:
                w.writerow([r['item'], r['group'], r['model'], r['style'], r['version'], r['question'], r['answer'],
                            '; '.join(r['misread']), '; '.join(r['hallucination']), r['refused'], r['latency_s'],
                            r['input_tokens'], r['output_tokens'], r['error'] or ''])
    print('\n' + '\n'.join(md))
    print(f'\nWritten to {OUT}')


# --------------------------------------------------------------------------- qualitative sheet
def qualitative_sheet(data, cache, models, style, version, causal_flag) -> None:
    """4 questions per intent x 10 intents = 40 questions, with every model's answer. The script
    prints the items; two raters fill in fluency (1-5) by hand. The causal flag is pre-filled by
    causal_flag() and can be corrected by the raters."""
    picked: list[tuple[str, str, str, dict | None]] = []      # (intent, id, question, qa item or None)
    by_group: dict[str, list] = {}
    for it in data['qa']:
        by_group.setdefault(it['group'], []).append(it)
    for group, items in by_group.items():
        if group == 'out_of_scope':                    # the 4 standalone out-of-scope questions
            chosen = [i for i in items if i['kind'] == 'out_of_scope'][:4]
        else:                                          # answered questions first, then empty-result ones
            chosen = ([i for i in items if i['status'] == 'ok'] + [i for i in items if i['status'] != 'ok'])[:4]
        for it in chosen:
            picked.append((group, it['id'], it['question'], it))
    for case in data['explanations'][:4]:
        picked.append(('podium_prediction', case['id'], case['message'], None))

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / 'qualitative_sheet.csv'
    missing = 0
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['intent', 'item', 'question', 'model', 'answer', 'fluency_rater1 (1-5)', 'fluency_rater2 (1-5)',
                    'causal_language (auto)', 'causal_language (rater check)'])
        print('\nQUALITATIVE SHEET — fluency rubric: 5 natural and clear · 4 clear, minor awkwardness · '
              '3 understandable but stiff · 2 hard to follow · 1 broken / unreadable\n')
        for intent, item_id, question, it in picked:
            print(f'[{intent}] {item_id}: {question}')
            for m in models:
                key = (f'qa|{m}|{style}|{version}|{item_id}' if it is not None else f'expl|{m}|{item_id}')
                rec = cache.get(key)
                text = rec['answer'] if rec else '(not run yet)'
                missing += rec is None
                print(f'   {m}: {text}')
                w.writerow([intent, item_id, question, m, text, '', '', causal_flag(text) if rec else '', ''])
            print()
    print(f'{len(picked)} questions x {len(models)} models written to {path}'
          + (f' ({missing} answers not run yet: run the evaluation first)' if missing else ''))


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--models', nargs='+', default=EVAL_MODELS)
    ap.add_argument('--styles', nargs='+', default=list(STYLES), choices=STYLES)
    ap.add_argument('--versions', nargs='+', default=['v1'], choices=VERSIONS)
    ap.add_argument('--no-explanations', action='store_true', help='skip the 7 prediction explanations')
    ap.add_argument('--sheet', action='store_true', help='write the qualitative sheet (deployed prompt)')
    ap.add_argument('--sleep', type=float, default=2.0, help='seconds between hosted calls (rate limits)')
    ap.add_argument('--fresh', action='store_true', help='ignore cached answers')
    args = ap.parse_args()

    if not CONTEXTS.exists():
        sys.exit('evaluation/llm_contexts.json is missing: run  python -m evaluation.capture_llm_contexts  first (needs Neo4j).')
    data = json.loads(CONTEXTS.read_text(encoding='utf-8'))
    MUST_ITEMS.update(i['id'] for i in data['qa'] if i['status'] == 'ok' and i['answer_must_contain'])
    answer_checks, causal_flag, explanation_fidelity = _checks()
    cache = load_cache(args.fresh)

    if args.sheet:
        qualitative_sheet(data, cache, args.models, DEFAULT_STYLE, DEFAULT_VERSION, causal_flag)
        return

    qa_runs, expl_runs = {}, {}
    for m in args.models:
        for version in args.versions:
            for style in args.styles:
                print(f'== {m} · {version} {style}')
                qa_runs[(m, style, version)] = run_qa(data, cache, m, style, version, args.sleep, answer_checks)
        if not args.no_explanations:
            print(f'== {m} · explanations')
            expl_runs[m] = run_explanations(data, cache, m, args.sleep, causal_flag, explanation_fidelity)
    write_report(data, qa_runs, expl_runs)


if __name__ == '__main__':
    main()
