"""Member 3 — the LLM layer: grounded answers, model comparison, prediction explanations.

    from llm_layer import generate_answer, compare_answers, explain_prediction, MODELS

See docs/MEMBER3.md.
"""
from .answer import (API_ERROR, answer, append_log, compare_answers, explain, explain_prediction,  # noqa: F401
                     generate_answer, log_entry)
from .client import LLMError, chat  # noqa: F401
from .config import DEFAULT_MODEL, EVAL_MODELS, MODELS  # noqa: F401
from .prompts import DEFAULT_STYLE, DEFAULT_VERSION, build_grounded_prompt  # noqa: F401
