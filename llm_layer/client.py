"""One small client for every model (Groq, OpenRouter and Ollama all use the OpenAI chat format).

chat(model_id, messages) -> {'text', 'latency_s', 'input_tokens', 'output_tokens'}
Any failure (no key, no network, HTTP error, empty reply) raises LLMError. The caller then shows
"API connection error" and falls back to the LLM-free reading of the retrieved rows.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

from .config import MAX_TOKENS, MODELS, PROVIDERS, TEMPERATURE, TIMEOUT_S, api_key, split_model_id


# In the app a long rate-limit wait fails at once (the user never waits). For batch evaluations, set
# F1_LLM_MAX_RETRY_WAIT=65 so the script waits out Groq's per-minute token limit instead.
MAX_RETRY_WAIT_S = float(os.environ.get('F1_LLM_MAX_RETRY_WAIT', 20))


class LLMError(Exception):
    """The language-model call failed (the message is for the log, never shown to the user)."""


_THINK = re.compile(r'<think>.*?</think>', re.S | re.I)    # some local models print their reasoning


def chat(model_id: str, messages: list[dict[str, str]], temperature: float = TEMPERATURE,
         max_tokens: int = MAX_TOKENS, timeout: float = TIMEOUT_S, retries: int = 4) -> dict:
    provider, name = split_model_id(model_id)
    base_url = PROVIDERS[provider][0]
    key = api_key(provider)
    if PROVIDERS[provider][1] and not key:
        raise LLMError(f'missing API key ({PROVIDERS[provider][1]} is not set)')

    body = {'model': name, 'messages': messages, 'temperature': temperature, 'max_tokens': max_tokens,
            **MODELS.get(model_id, {}).get('extra', {})}
    headers = {'Content-Type': 'application/json', 'User-Agent': 'ACL9-F1-GraphRAG/1.0'}
    if key:
        headers['Authorization'] = f'Bearer {key}'

    for attempt in range(retries + 1):
        request = urllib.request.Request(base_url + '/chat/completions', data=json.dumps(body).encode('utf-8'),
                                         headers=headers, method='POST')
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode('utf-8'))
            break
        except urllib.error.HTTPError as exc:
            # 429 = free-tier rate limit. A short wait (per-minute limit) is retried a few times; a long
            # one (daily limit used up) fails at once, so the user never waits: the app then shows
            # "API connection error" and the facts from the rows.
            if exc.code == 429 and attempt < retries:
                try:
                    wait = float(exc.headers.get('retry-after') or 0) or 5 * (attempt + 1)
                except ValueError:
                    wait = 5 * (attempt + 1)
                if wait <= MAX_RETRY_WAIT_S:
                    time.sleep(wait)
                    continue
            detail = exc.read().decode('utf-8', 'replace')[:300]
            raise LLMError(f'HTTP {exc.code}: {detail}') from exc
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise LLMError(f'{type(exc).__name__}: {exc}') from exc
    latency = time.perf_counter() - started

    try:
        text = data['choices'][0]['message'].get('content') or ''
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError(f'unexpected response: {str(data)[:300]}') from exc
    text = _THINK.sub('', text).strip()
    if not text:
        raise LLMError('empty answer')
    usage = data.get('usage') or {}
    return {'text': text, 'latency_s': round(latency, 3),
            'input_tokens': usage.get('prompt_tokens'), 'output_tokens': usage.get('completion_tokens')}
