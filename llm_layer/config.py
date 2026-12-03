"""Which language models the assistant can use, and where the API keys come from (Member 3).

API keys are NEVER written in the code or committed. They are read from environment variables,
or from a local `.env` file in the repository root (`.env` is listed in .gitignore). See
`.env.example` for the format.

To add or swap a model, add one line to MODELS. A model id has the form "<provider>/<model name>"
and is the label shown next to every answer in the chat.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_env_file(path: Path = ROOT / '.env') -> None:
    """Read KEY=VALUE lines from .env into os.environ (values already set in the shell win)."""
    if not path.exists():
        return
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file()

# provider -> (OpenAI-compatible base URL, name of the environment variable holding its key)
# All three speak the same "chat completions" format, so one small client handles them all.
PROVIDERS: dict[str, tuple[str, str | None]] = {
    'groq': ('https://api.groq.com/openai/v1', 'GROQ_API_KEY'),
    'openrouter': ('https://openrouter.ai/api/v1', 'OPENROUTER_API_KEY'),
    'ollama': (os.environ.get('OLLAMA_URL', 'http://localhost:11434').rstrip('/') + '/v1', None),  # local, no key
}

# The compared models: different families (OpenAI, Alibaba, Meta) and sizes (3B to 120B),
# both hosted (Groq free tier) and local (Ollama). Groq retired its Llama models in August 2026,
# so the Meta model runs locally. "extra" switches off or hides each model's internal reasoning,
# so the reply is only the answer (documented in Groq's reasoning guide).
MODELS: dict[str, dict] = {
    'groq/openai/gpt-oss-120b': {'family': 'GPT-OSS (OpenAI, open weights)', 'size': '120B (MoE)',
                                 'where': 'Groq free tier',
                                 'extra': {'reasoning_effort': 'low', 'include_reasoning': False}},
    'groq/openai/gpt-oss-20b': {'family': 'GPT-OSS (OpenAI, open weights)', 'size': '20B (MoE)',
                                'where': 'Groq free tier',
                                'extra': {'reasoning_effort': 'low', 'include_reasoning': False}},
    'groq/qwen/qwen3.8-27b': {'family': 'Qwen 3.8 (Alibaba)', 'size': '27B', 'where': 'Groq free tier (preview)',
                              'extra': {'reasoning_effort': 'none'}},
    'ollama/llama3.2:3b': {'family': 'Llama 3.2 (Meta)', 'size': '3B', 'where': 'local (Ollama)'},
}

# The model the app uses by default, and the models the evaluation compares.
DEFAULT_MODEL = os.environ.get('F1_LLM_MODEL', 'groq/openai/gpt-oss-120b')
EVAL_MODELS = [m.strip() for m in os.environ.get('F1_EVAL_MODELS', ','.join(MODELS)).split(',') if m.strip()]

# Generation settings shared by every model, so the comparison is fair.
TEMPERATURE = 0.0          # deterministic as far as the provider allows
MAX_TOKENS = 800           # room for the short hidden reasoning of GPT-OSS + the answer
TIMEOUT_S = 60


def split_model_id(model_id: str) -> tuple[str, str]:
    """'groq/openai/gpt-oss-20b' -> ('groq', 'openai/gpt-oss-20b')."""
    provider, _, name = model_id.partition('/')
    if provider not in PROVIDERS or not name:
        raise ValueError(f'Unknown model id {model_id!r}; expected "<provider>/<model>" with provider in {list(PROVIDERS)}')
    return provider, name


def api_key(provider: str) -> str | None:
    env_name = PROVIDERS[provider][1]
    return os.environ.get(env_name) if env_name else None
