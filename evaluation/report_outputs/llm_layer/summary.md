# LLM layer evaluation (Member 3)

Contexts: `evaluation/llm_contexts.json` (captured 2026-12-05T19:44:32+00:00): 41 QA items, 7 explanation cases. Every model and prompt reads exactly the same retrieved rows. Temperature 0.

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
| `groq/openai/gpt-oss-120b` | v1 few_shot | 97% | 100% | 100% | 0.63 | 1601 | 61 | 0/41 |
| `groq/openai/gpt-oss-120b` | v2 few_shot | 100% | 100% | 100% | 0.57 | 2568 | 59 | 0/41 |
| `groq/openai/gpt-oss-120b` | v1 zero_shot | 97% | 100% | 100% | 0.65 | 517 | 79 | 0/41 |
| `groq/openai/gpt-oss-120b` | v2 zero_shot | 100% | 100% | 100% | 0.65 | 791 | 82 | 0/41 |
| `groq/openai/gpt-oss-20b` | v1 few_shot | 97% | 100% | 100% | 0.60 | 1601 | 59 | 0/41 |
| `groq/openai/gpt-oss-20b` | v2 few_shot | 100% | 100% | 100% | 0.55 | 2568 | 57 | 0/41 |
| `groq/openai/gpt-oss-20b` | v1 zero_shot | 97% | 100% | 100% | 0.52 | 517 | 85 | 0/41 |
| `groq/openai/gpt-oss-20b` | v2 zero_shot | 97% | 100% | 100% | 0.51 | 791 | 70 | 0/41 |
| `groq/qwen/qwen3.8-27b` | v1 few_shot | 91% | 100% | 100% | 0.68 | 1674 | 38 | 0/41 |
| `groq/qwen/qwen3.8-27b` | v2 few_shot | 94% | 100% | 100% | 0.67 | 2686 | 40 | 0/41 |
| `groq/qwen/qwen3.8-27b` | v1 zero_shot | 94% | 100% | 100% | 0.56 | 495 | 50 | 0/41 |
| `groq/qwen/qwen3.8-27b` | v2 zero_shot | 100% | 100% | 100% | 0.55 | 781 | 51 | 0/41 |
| `ollama/llama3.2:3b` | v1 few_shot | 79% | 100% | 100% | 2.15 | 1553 | 36 | 0/41 |
| `ollama/llama3.2:3b` | v2 few_shot | 82% | 97% | 100% | 2.97 | 2517 | 38 | 0/41 |
| `ollama/llama3.2:3b` | v1 zero_shot | 82% | 97% | 86% | 2.86 | 471 | 50 | 0/41 |
| `ollama/llama3.2:3b` | v2 zero_shot | 94% | 79% | 71% | 2.95 | 745 | 52 | 0/41 |

Correctness over 34 answerable items with a required gold value, faithfulness over 34 answerable items, refusal over 7 out-of-scope / empty items (stress test). Failed API calls are left out of the percentages and counted in the last column.

## Zero-shot vs few-shot (same model, same rows)

| Model | Held fixed | Correctness zero_shot → few_shot | Faithfulness zero_shot → few_shot | Refusal zero_shot → few_shot | In tokens zero_shot → few_shot |
|---|---|---|---|---|---|
| `groq/openai/gpt-oss-120b` | v1 | 97% → 97% | 100% → 100% | 100% → 100% | 517 → 1601 |
| `groq/openai/gpt-oss-120b` | v2 | 100% → 100% | 100% → 100% | 100% → 100% | 791 → 2568 |
| `groq/openai/gpt-oss-20b` | v1 | 97% → 97% | 100% → 100% | 100% → 100% | 517 → 1601 |
| `groq/openai/gpt-oss-20b` | v2 | 97% → 100% | 100% → 100% | 100% → 100% | 791 → 2568 |
| `groq/qwen/qwen3.8-27b` | v1 | 94% → 91% | 100% → 100% | 100% → 100% | 495 → 1674 |
| `groq/qwen/qwen3.8-27b` | v2 | 100% → 94% | 100% → 100% | 100% → 100% | 781 → 2686 |
| `ollama/llama3.2:3b` | v1 | 82% → 79% | 97% → 100% | 86% → 100% | 471 → 1553 |
| `ollama/llama3.2:3b` | v2 | 94% → 82% | 79% → 97% | 71% → 100% | 745 → 2517 |

## Before and after the improvement: prompt v1 vs v2 (same model, same rows)

| Model | Held fixed | Correctness v1 → v2 | Faithfulness v1 → v2 | Refusal v1 → v2 | In tokens v1 → v2 |
|---|---|---|---|---|---|
| `groq/openai/gpt-oss-120b` | few_shot | 97% → 100% | 100% → 100% | 100% → 100% | 1601 → 2568 |
| `groq/openai/gpt-oss-120b` | zero_shot | 97% → 100% | 100% → 100% | 100% → 100% | 517 → 791 |
| `groq/openai/gpt-oss-20b` | few_shot | 97% → 100% | 100% → 100% | 100% → 100% | 1601 → 2568 |
| `groq/openai/gpt-oss-20b` | zero_shot | 97% → 97% | 100% → 100% | 100% → 100% | 517 → 791 |
| `groq/qwen/qwen3.8-27b` | few_shot | 91% → 94% | 100% → 100% | 100% → 100% | 1674 → 2686 |
| `groq/qwen/qwen3.8-27b` | zero_shot | 94% → 100% | 100% → 100% | 100% → 100% | 495 → 781 |
| `ollama/llama3.2:3b` | few_shot | 79% → 82% | 100% → 97% | 100% → 100% | 1553 → 2517 |
| `ollama/llama3.2:3b` | zero_shot | 82% → 94% | 97% → 79% | 86% → 71% | 471 → 745 |

## Prediction explanations (Member 2's explanation prompt, 7 cases)

| Model | Explanation fidelity | Causal wording | Mean latency (s) | Mean in tokens | Mean out tokens | API errors |
|---|---|---|---|---|---|---|
| `groq/openai/gpt-oss-120b` | 100% | 0% | 1.13 | 1326 | 358 | 0/7 |
| `groq/openai/gpt-oss-20b` | 100% | 57% | 0.73 | 1326 | 269 | 0/7 |
| `groq/qwen/qwen3.8-27b` | 95% | 29% | 1.04 | 1406 | 203 | 0/7 |
| `ollama/llama3.2:3b` | 95% | 0% | 8.54 | 1282 | 210 | 0/7 |
