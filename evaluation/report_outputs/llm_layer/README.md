# Report outputs — LLM layer (Member 3)

Produced on Haya's MacBook Pro, 3–5 Dec 2026: Neo4j 5.26 (Docker, MS2 `compose.yaml`) with the Milestone 2 graph
(51,113 nodes), Kaggle v24 CSVs, scikit-learn 1.7.2, Member 2's 32/32 tests passing, Groq free tier + Ollama.

| File | Content |
|---|---|
| `summary.md` / `summary.json` | Model comparison: 4 models x zero/few-shot x prompt v1/v2 on the same 41 saved contexts (34 answerable, 7 out-of-scope/empty), plus the 7 prediction explanations |
| `failures.md` | Every failing answer (misread, hallucination, no refusal) for the error analysis |
| `answers.csv` | All 656 graded answers with their checks, latency and tokens |
| `first_run_summary_raw_checker.md`, `first_run_failures_raw_checker.md` | The first run scored with Member 2's checker before the two measurement fixes (see docs/MEMBER3.md §6) |
| `qualitative_sheet.csv` | 40 questions (4 per intent) x 4 models, deployed prompt; two fluency columns (1-5) to fill in by hand, causal flag pre-filled |
| `model_answers_cache.jsonl` | The raw model answers, so the tables can be recomputed without calling any API (`run_llm_eval` reads it) |
| `pipeline_with_llm/` | Member 2's end-to-end QA evaluation and the 7 explanation cases with the deployed LLM (gpt-oss-120b, v2 few-shot) answering |

End-to-end with the LLM (`run_qa_eval --answer llm_layer:answer`, embedding classifier): 31 of the 34 answers that reach the
answer stage were written by the model, 3 are fixed messages (empty / refused), 0 API errors.
Member 2's checker, unchanged: 36/47 (intent 6, misread 2, hallucination 3). Four of those five answer-stage flags are the
measurement artefacts described in docs/MEMBER3.md §6 (a narrow no-break space inside "Felipe Massa"; years and "top-3"
quoted from the required scope sentence); re-scored with the same correction as run_llm_eval they pass, giving 40/47.
The one real answer miss is Q25 ("Six drivers" instead of the digit 6). All 7 explanations: fidelity 100%, no causal wording.
