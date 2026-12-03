"""Check which configured models answer:  python -m llm_layer.check"""
from .client import LLMError, chat
from .config import DEFAULT_MODEL, MODELS


def main():
    print(f'Default model for the app: {DEFAULT_MODEL}\n')
    failed = 0
    for model_id, info in MODELS.items():
        try:
            r = chat(model_id, [{'role': 'user', 'content': 'Reply with the single word: ready'}], max_tokens=20)
            print(f'OK    {model_id:35s} {r["latency_s"]:5.2f}s  -> {r["text"][:40]!r}')
        except LLMError as exc:
            print(f'FAIL  {model_id:35s} {exc}')
            failed += 1
    if not failed:
        print('\nAll models answer.')
        return
    print('\nFAIL with "missing API key": put the key in .env.  FAIL for ollama/...: start Ollama and run '
          '"ollama pull <model>".')


if __name__ == '__main__':
    main()
