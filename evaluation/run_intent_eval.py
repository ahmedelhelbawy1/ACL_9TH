"""Intent comparison on Member 1's labelled set (report: "Intent comparison").

    F1_DATA_PATH=MS2/ python -m evaluation.run_intent_eval

Reads the 50 test questions (TEST_BY_INTENT) and the 20 hard questions (HARD_BY_INTENT)
directly from Member 1's notebook, so the labels have one source. Scores three classifiers
on the same labels:
  rule       Member 1's rule_based_intent()
  embedding  Member 1's embedding_intent() (MiniLM, minimum score + margin -> "unsure")
  deployed   the classifier the app uses: intent_entities.analyze_message(), i.e. the
             embedding, with Member 1's keyword rules breaking a tie only between the
             embedding's top two intents, an out-of-scope answer accepted only when a
             second non-similarity signal agrees, and comparison wording + two drivers
             read as head-to-head.
"unsure" counts as wrong (the app asks the user to rephrase instead of guessing).
Writes evaluation/results/intent_eval.md and one confusion-matrix PNG per classifier.
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'evaluation' / 'results'


def labelled_set():
    """(question, intent, subset) from Member 1's notebook cells."""
    nb = json.loads((ROOT / 'ms3-f1-graphrag-project.ipynb').read_text())
    found = {}
    for cell in nb['cells']:
        if cell['cell_type'] != 'code':
            continue
        source = '\n'.join(line for line in ''.join(cell['source']).split('\n')
                           if not line.lstrip().startswith(('!', '%')))
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        for node in tree.body:
            if (isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                    and node.targets[0].id in ('TEST_BY_INTENT', 'HARD_BY_INTENT')):
                found[node.targets[0].id] = ast.literal_eval(node.value)
    rows = [(q, i, 'test') for i, qs in found['TEST_BY_INTENT'].items() for q in qs]
    rows += [(q, i, 'hard') for i, qs in found['HARD_BY_INTENT'].items() for q in qs]
    return rows


def main():
    import intent_entities as ie
    from sklearn.metrics import ConfusionMatrixDisplay, confusion_matrix
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    rows = labelled_set()
    truth = [i for _, i, _ in rows]
    classifiers = {
        'rule': lambda q: ie.rule_based_intent(q),
        'embedding': lambda q: ie.embedding_intent(q)[0],
        'deployed': lambda q: ie.analyze_message(q)['intent'],
    }
    labels = ie.INTENTS + ['unsure']
    OUT.mkdir(parents=True, exist_ok=True)
    lines = ['# Intent comparison', '',
             f'Member 1\'s labelled set: {sum(s == "test" for *_, s in rows)} test questions + '
             f'{sum(s == "hard" for *_, s in rows)} hard questions, {len(set(truth))} intents. '
             '"unsure" counts as wrong.', '',
             '| Classifier | Test | Hard | All | Unsure |', '|---|---|---|---|---|']
    mistakes = {}
    for name, classify in classifiers.items():
        pred = [classify(q) for q, _, _ in rows]
        right = [p == t for p, t in zip(pred, truth)]
        test = [r for r, (*_, s) in zip(right, rows) if s == 'test']
        hard = [r for r, (*_, s) in zip(right, rows) if s == 'hard']
        lines.append(f'| {name} | {sum(test)}/{len(test)} ({sum(test) / len(test):.0%}) | '
                     f'{sum(hard)}/{len(hard)} ({sum(hard) / len(hard):.0%}) | '
                     f'{sum(right)}/{len(right)} ({sum(right) / len(right):.1%}) | {pred.count("unsure")} |')
        mistakes[name] = [(q, t, p) for (q, t, _), p in zip(rows, pred) if p != t]
        cm = confusion_matrix(truth, pred, labels=labels)
        fig, ax = plt.subplots(figsize=(9, 9))
        ConfusionMatrixDisplay(cm, display_labels=labels).plot(ax=ax, xticks_rotation=90, colorbar=False)
        ax.set_title(f'Intent confusion matrix: {name}')
        plt.tight_layout()
        fig.savefig(OUT / f'confusion_{name}.png', dpi=150)
        plt.close(fig)
    for name, items in mistakes.items():
        lines += ['', f'## Mistakes: {name} ({len(items)})', '', '| Question | True | Predicted |', '|---|---|---|']
        lines += [f'| {q} | {t} | {p} |' for q, t, p in items]
    (OUT / 'intent_eval.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines[:9]))
    print('written:', OUT)


if __name__ == '__main__':
    main()
