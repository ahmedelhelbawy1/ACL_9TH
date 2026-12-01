"""Answer functions for run_qa_eval.py --answer, usable before Member 3's LLM layer exists.

direct_answer   the LLM-free reading of the retrieved rows (what the UI shows on "API connection
                error"). Expected: 0 misreads and 0 hallucinations — a sanity check of the checker.
corrupt_answer  a deliberately wrong answer (drops the first fact, adds a made-up number and
                driver). Expected: every in-domain item flagged — proves the checker catches errors.
"""
from __future__ import annotations

import re


def direct_answer(question, intent, entities, result) -> str:
    return result.direct_reading()


def corrupt_answer(question, intent, entities, result) -> str:
    text = result.direct_reading()
    lines = text.split('\n')
    body = ' '.join(lines[2:]) if len(lines) > 2 else ''
    body = re.sub(r'\d+(\.\d+)?', '', body)          # numbers misread / dropped
    return f'{body} Also, Ayrton Senna added 4321 points.'
