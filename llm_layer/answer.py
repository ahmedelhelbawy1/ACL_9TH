"""Grounded answers, the two-model comparison, and the prediction explanation (Member 3).

Rules this module enforces:
- Only a retrieval with status "ok" is sent to a language model. "empty", "out_of_scope" and
  "clarify" are answered with Member 2's fixed message, so the model can never fill a gap from its
  own knowledge.
- If the call fails (no key, no network, rate limit, empty reply), the record says only
  "API connection error" and the answer falls back to result.direct_reading(), so the user still
  sees the facts. The technical reason is kept in error_detail for the log only.
- Every record carries what Member 4 logs: model, prompt, answer, latency and token counts.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .client import LLMError, chat
from .config import DEFAULT_MODEL, ROOT
from .prompts import DEFAULT_STYLE, DEFAULT_VERSION, build_grounded_prompt

API_ERROR = 'API connection error'


def _status(result: Any) -> str:
    return result.status if hasattr(result, 'status') else result.get('status')


def _fixed_message(result: Any) -> str:
    return result.message if hasattr(result, 'message') else result.get('message', '')


def _direct_reading(result: Any) -> str:
    return result.direct_reading() if hasattr(result, 'direct_reading') else result.get('direct_reading', '')


def generate_answer(question: str, intent: str | None, entities: dict | None, result: Any,
                    model_id: str | None = None, style: str = DEFAULT_STYLE,
                    version: str = DEFAULT_VERSION) -> dict[str, Any]:
    """One grounded answer from one model. Returns a record (answer + everything to log)."""
    model_id = model_id or DEFAULT_MODEL
    record: dict[str, Any] = {'model': model_id, 'prompt_style': style, 'prompt_version': version,
                              'used_llm': False, 'ok': True, 'error': None, 'error_detail': None,
                              'prompt': None, 'answer': '', 'latency_s': 0.0,
                              'input_tokens': None, 'output_tokens': None}

    if _status(result) != 'ok':                  # empty / out_of_scope / clarify: no model call
        record['answer'] = _fixed_message(result)
        return record

    messages = build_grounded_prompt(question, intent, entities, result, style=style, version=version)
    record.update(prompt=messages, used_llm=True)
    started = time.perf_counter()
    try:
        reply = chat(model_id, messages)
        record.update(answer=reply['text'], latency_s=round(time.perf_counter() - started, 3),
                      input_tokens=reply['input_tokens'], output_tokens=reply['output_tokens'])
    except (LLMError, ValueError) as exc:
        record.update(ok=False, error=API_ERROR, error_detail=str(exc),
                      answer=_direct_reading(result), latency_s=round(time.perf_counter() - started, 3))
    return record


def answer(question: str, intent: str | None, entities: dict | None, result: Any) -> str:
    """Hook for Member 2's evaluation: python -m evaluation.run_qa_eval --answer llm_layer:answer
    A failed call raises, so the evaluation records "API connection error" for that item instead of
    silently grading the fallback text as if the model had written it."""
    rec = generate_answer(question, intent, entities, result)
    if not rec['ok']:
        raise LLMError(rec['error_detail'] or API_ERROR)
    return rec['answer']


def compare_answers(question: str, intent: str | None, entities: dict | None, result: Any,
                    model_ids: list[str], style: str = DEFAULT_STYLE,
                    version: str = DEFAULT_VERSION) -> list[dict[str, Any]]:
    """The chat's side-by-side view: the same question and the same rows, sent to each chosen model
    in parallel. Returns one record per model, in the same order."""
    with ThreadPoolExecutor(max_workers=max(1, len(model_ids))) as pool:
        futures = [pool.submit(generate_answer, question, intent, entities, result, m, style, version)
                   for m in model_ids]
        return [f.result() for f in futures]


# --------------------------------------------------------------------------- prediction explanation
def explain_prediction(context: dict[str, Any], model_id: str | None = None) -> dict[str, Any]:
    """Explain a podium prediction with Member 2's explanation prompt (persona / context / task).
    The context holds the feature values, the strongest up/down SHAP contributions, the M1 global
    SHAP findings and pre-race graph facts. Falls back to the deterministic text on failure."""
    from prediction import build_prompt, fallback_explanation   # imported here: needs shap etc.
    model_id = model_id or DEFAULT_MODEL
    messages = build_prompt(context)
    record = {'model': model_id, 'used_llm': True, 'ok': True, 'error': None, 'error_detail': None,
              'prompt': messages, 'answer': '', 'latency_s': 0.0, 'input_tokens': None, 'output_tokens': None}
    started = time.perf_counter()
    try:
        reply = chat(model_id, messages)
        record.update(answer=reply['text'], latency_s=round(time.perf_counter() - started, 3),
                      input_tokens=reply['input_tokens'], output_tokens=reply['output_tokens'])
    except (LLMError, ValueError) as exc:
        record.update(ok=False, error=API_ERROR, error_detail=str(exc), answer=fallback_explanation(context),
                      latency_s=round(time.perf_counter() - started, 3))
    return record


def explain(messages: list[dict[str, str]], context: dict[str, Any]) -> str:
    """Hook for Member 2's script: python -m evaluation.run_explanation_cases --explain llm_layer:explain
    A failed call is marked, so the fallback text is never mistaken for a model explanation."""
    rec = explain_prediction(context)
    return rec['answer'] if rec['ok'] else f"{API_ERROR}. {rec['answer']}"


# --------------------------------------------------------------------------- logging helpers (for Member 4)
def log_entry(message: str, intent: str | None, entities: dict | None, result: Any,
              record: dict[str, Any]) -> dict[str, Any]:
    """Everything the brief asks to log for one turn and one model."""
    return {
        'time': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'user_message': message,
        'intent': intent,
        'entities': entities,
        'template': getattr(result, 'template_id', None) if result is not None else None,
        'cypher': getattr(result, 'cypher', None) if result is not None else None,
        'params': getattr(result, 'params', None) if result is not None else None,
        'retrieved_results': getattr(result, 'rows', None) if result is not None else None,
        'retrieval_status': _status(result) if result is not None else None,
        'prompt': record.get('prompt'),
        'answer': record.get('answer'),
        'model': record.get('model'),
        'error': record.get('error'),
        'provider_status': 'error' if record.get('error') else ('ok' if record.get('used_llm') else 'not_applicable'),
        'fallback_used': bool(record.get('error')),
        'latency_s': record.get('latency_s'),
        'input_tokens': record.get('input_tokens'),
        'output_tokens': record.get('output_tokens'),
    }


def append_log(entry: dict[str, Any], path: Path = ROOT / 'logs' / 'turns.jsonl') -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(entry, ensure_ascii=False, default=str) + '\n')
