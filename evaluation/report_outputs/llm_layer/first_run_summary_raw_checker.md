# LLM layer evaluation (Member 3)

Contexts: `evaluation/llm_contexts.json` (captured 2026-12-03T20:38:28+00:00): 40 QA items, 7 explanation cases. Every model and prompt reads exactly the same retrieved rows. Temperature 0.

## Models compared

| Model id | Family | Size | Where |
|---|---|---|---|
| `groq/openai/gpt-oss-120b` | GPT-OSS (OpenAI, open weights) | 120B (MoE) | Groq free tier |
| `groq/openai/gpt-oss-20b` | GPT-OSS (OpenAI, open weights) | 20B (MoE) | Groq free tier |
| `groq/qwen/qwen3.8-27b` | Qwen 3.8 (Alibaba) | 27B | Groq free tier (preview) |
| `ollama/llama3.2:3b` | Llama 3.2 (Meta) | 3B | local (Ollama) |

## Grounded answers

| Model | Prompt | Correctness | Faithfulness | Refusal | Mean latency (s) | Mean in tokens | Mean out tokens | API errors |
|---|---|---|---|---|---|---|---|---|
| `groq/openai/gpt-oss-120b` | v1 few_shot | 82% | 82% | 100% | 0.62 | 1602 | 61 | 0/40 |
| `groq/openai/gpt-oss-120b` | v1 zero_shot | 67% | 64% | 100% | 0.64 | 518 | 80 | 0/40 |
| `groq/openai/gpt-oss-20b` | v1 few_shot | 88% | 85% | 100% | 0.60 | 1602 | 59 | 0/40 |
| `groq/openai/gpt-oss-20b` | v1 zero_shot | 88% | 61% | 100% | 0.51 | 518 | 85 | 0/40 |
| `groq/qwen/qwen3.8-27b` | v1 few_shot | 91% | 85% | 100% | 0.68 | 1675 | 38 | 0/40 |
| `groq/qwen/qwen3.8-27b` | v1 zero_shot | 94% | 73% | 100% | 0.54 | 496 | 50 | 0/40 |
| `ollama/llama3.2:3b` | v1 few_shot | 79% | 85% | 100% | 2.09 | 1554 | 36 | 0/40 |
| `ollama/llama3.2:3b` | v1 zero_shot | 82% | 67% | 86% | 2.80 | 472 | 50 | 0/40 |

Correctness over 33 answerable items with a required gold value, faithfulness over 33 answerable items, refusal over 7 out-of-scope / empty items (stress test). Failed API calls are left out of the percentages and counted in the last column.

## Zero-shot vs few-shot (same model, same rows)

| Model | Held fixed | Correctness zero_shot → few_shot | Faithfulness zero_shot → few_shot | Refusal zero_shot → few_shot | In tokens zero_shot → few_shot |
|---|---|---|---|---|---|
| `groq/openai/gpt-oss-120b` | v1 | 67% → 82% | 64% → 82% | 100% → 100% | 518 → 1602 |
| `groq/openai/gpt-oss-20b` | v1 | 88% → 88% | 61% → 85% | 100% → 100% | 518 → 1602 |
| `groq/qwen/qwen3.8-27b` | v1 | 94% → 91% | 73% → 85% | 100% → 100% | 496 → 1675 |
| `ollama/llama3.2:3b` | v1 | 82% → 79% | 67% → 85% | 86% → 100% | 472 → 1554 |

## Prediction explanations (Member 2's explanation prompt, 7 cases)

| Model | Explanation fidelity | Causal wording | Mean latency (s) | Mean in tokens | Mean out tokens | API errors |
|---|---|---|---|---|---|---|
| `groq/openai/gpt-oss-120b` | 100% | 0% | 1.13 | 1326 | 358 | 0/7 |
| `groq/openai/gpt-oss-20b` | 100% | 57% | 0.73 | 1326 | 269 | 0/7 |
| `groq/qwen/qwen3.8-27b` | 95% | 29% | 1.04 | 1406 | 203 | 0/7 |
| `ollama/llama3.2:3b` | 95% | 0% | 8.54 | 1282 | 210 | 0/7 |
