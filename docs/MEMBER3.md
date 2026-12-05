# Member 3 — LLM layer

Section 3 of Milestone 3: the grounded-answer prompt, the model comparison, zero-shot vs few-shot,
the evaluation metrics and the before-and-after improvement.

```
llm_layer/
  config.py     compared models, default model, API keys from .env (never committed)
  client.py     one OpenAI-compatible client for Groq and Ollama: text, latency, token counts
  prompts.py    the grounded-answer prompt (persona / context / task), zero-shot and few-shot, v1 and v2
  answer.py     generate_answer, compare_answers (two models side by side), explain_prediction, logging helpers
  check.py      python -m llm_layer.check  -> which models answer
evaluation/
  capture_llm_contexts.py   saves the gold retrieved context of every test item once (needs Neo4j)
  llm_contexts.json         those contexts: 41 QA items + 7 explanation cases
  report_outputs/llm_layer/ the committed results of the real run (tables, failures, sheet, raw answers)
  run_llm_eval.py           model comparison, zero vs few-shot, v1 vs v2, metrics, failures, qualitative sheet
tests/test_llm_layer.py     offline tests (fake model server, no key, no Neo4j)
.env.example                copy to .env and paste your own key
```

## 1. Setup

1. Make a free key at **console.groq.com** (API Keys → Create). Each person should use their own key:
   the free tier has a daily token limit per account.
2. `cp .env.example .env`, then paste the key after `GROQ_API_KEY=`. `.env` is git-ignored.
3. Optional local model: install Ollama, then `ollama pull llama3.2:3b`.
4. `python -m llm_layer.check` must print `OK` for every model you want to use.

On an Apple-silicon Mac with an Intel (x86) Anaconda, create a native environment first, otherwise
PyTorch 2.2.2 / numpy 1 break Member 1's classifier or the saved podium model:
`CONDA_SUBDIR=osx-arm64 conda create -n f1arm python=3.11 -y`, `conda activate f1arm`,
`conda config --env --set subdir osx-arm64`, then `python -m pip install -r requirements_member2.txt`.

## 2. For Member 4: how the app uses the LLM layer

```python
from llm_layer import MODELS, DEFAULT_MODEL, compare_answers, explain_prediction, log_entry, append_log

# ---- chat view (after Member 1's understand() and Member 2's retrieve())
model_ids = list(MODELS)                       # options for the two model pickers; labels = model ids
records = compare_answers(message, u['intent'], u['entities'], result, [model_a, model_b])
for col, rec in zip(st.columns(2), records):
    with col:
        st.caption(rec['model'])               # each answer is labelled with the model id
        if rec['error']:                       # key missing / call failed / rate limit
            st.error(rec['error'])             # shows only "API connection error"
        st.write(rec['answer'])                # on failure this is result.direct_reading(): the facts
    append_log(log_entry(message, u['intent'], u['entities'], result, rec))   # logs/turns.jsonl

# ---- prediction view (after Member 2's predict() and build_context())
rec = explain_prediction(ctx, model_id)        # ctx = build_context(model, pred, pre, graph, actual)
if rec['error']:
    st.error(rec['error'])
st.write(rec['answer'])                        # on failure: Member 2's fallback_explanation(ctx)
```

What the records guarantee:
- `status` other than `ok` (empty, out of scope, clarify) is **never sent to a model**: `rec['answer']` is
  Member 2's fixed message, `rec['used_llm']` is False. Show the refusal without a retrieval trace.
- A failed call never raises in the app: `rec['error'] == "API connection error"`, `rec['answer']` is the
  LLM-free reading of the rows. The technical reason stays in `rec['error_detail']`; Member 4 chose not to
  write it to the log (the log records `provider_status` and `fallback_used` instead).
- Every record carries `model`, `prompt` (the exact messages sent), `answer`, `latency_s` (measured around
  the whole call, retries included), `input_tokens`, `output_tokens` (None when no model was called),
  `prompt_style`, `prompt_version`. `log_entry()` adds the user message,
  intent, entities, template, Cypher, parameters and retrieved rows: every field the brief asks to log.
- The deployed prompt is **v2, few-shot** and the default model is `groq/openai/gpt-oss-120b`
  (see section 5). Both can be changed in `llm_layer/config.py` / `prompts.py` without touching the app.

## 3. The grounded-answer prompt (Section 3.a)

Three parts, built by `build_grounded_prompt()`:
- **Persona** (system message): "PitWall", a Formula 1 statistics assistant on a team's pit wall, who
  only reads the retrieved rows and never uses its own memory of F1.
- **Context**: the question, the detected intent, the extracted entities (by name), and from Member 2's
  `result.to_context()` the template, its description, **the scope of the figures** and the rows.
- **Task**: answer only from the context, copy numbers and names exactly, no computed numbers, say when the
  context is insufficient (one fixed sentence), state the scope in one short sentence, add no count or name
  that is not in the context, plain conversational text.

**Few-shot** adds three worked examples before the question (a one-row aggregate, a sorted table, an empty
result). They use real graph rows for questions that are not in the test set (a unit test checks this).

## 4. Evaluation

```bash
python -m evaluation.capture_llm_contexts                                   # once, needs Neo4j
python -m evaluation.run_llm_eval --styles zero_shot few_shot --versions v1 v2
python -m evaluation.run_llm_eval --sheet                                   # qualitative sheet
python -m evaluation.run_qa_eval --answer llm_layer:answer                  # Member 2's pipeline eval with the LLM
python -m evaluation.run_explanation_cases --explain llm_layer:explain     # Member 2's explanation cases with the LLM
```
For batch runs on the free tier set `F1_LLM_MAX_RETRY_WAIT=65`, so the script waits out the per-minute
token limit (the app itself never waits: it shows "API connection error" and the facts).

- **Same prompts, same context:** the gold retrieved rows (correct template, correct parameters, at
  evaluation time) are saved once in `llm_contexts.json`; every model, style and version reads the same rows.
  Upstream classifier/extractor errors are measured separately by Member 2's `run_qa_eval`.
- **Metrics:** correctness (the required gold values are stated; Member 2's `answer_checks`), faithfulness
  (no number or driver/team name outside the context), refusal (out-of-scope and empty items, sent to the
  model only in the evaluation as a stress test), explanation fidelity (top-3 SHAP features mentioned;
  Member 2's `explanation_fidelity`), causal wording (`causal_flag`), mean latency, mean input/output tokens.
- **Answers are cached** in `evaluation/results/llm_eval/calls.jsonl` with a fingerprint of their prompt; re-running
  only calls what is missing or what was made from a different prompt. Re-capturing reports which contexts changed
  (5 Dec, after Members 1, 2 and 4 updated their code: 40 unchanged, Q38 new) and drops only their stale answers.
- Outputs (git-ignored, regenerated anytime): `summary.md`, `summary.json`, `failures.md`, `answers.csv`,
  `qualitative_sheet.csv`, plus `first_run_summary_raw_checker.md` (see 6).

## 5. Models and results

| Model id | Family | Size | Where |
|---|---|---|---|
| `groq/openai/gpt-oss-120b` | GPT-OSS (OpenAI, open weights) | 120B MoE | Groq free tier |
| `groq/openai/gpt-oss-20b` | GPT-OSS (OpenAI, open weights) | 20B MoE | Groq free tier |
| `groq/qwen/qwen3.8-27b` | Qwen 3.8 (Alibaba) | 27B | Groq free tier (preview) |
| `ollama/llama3.2:3b` | Llama 3.2 (Meta) | 3B | local (Ollama) |

Groq retired `llama-3.3-70b-versatile` and `llama-3.1-8b-instant` for free accounts in August 2026, so the
Meta model runs locally. Temperature 0 and the same token limit for every model.

Correctness (34 answerable items), prompt v1 → v2:

| Model | Few-shot | Zero-shot |
|---|---|---|
| gpt-oss-120b | 97% → 100% | 97% → 100% |
| gpt-oss-20b | 97% → 100% | 97% → 97% |
| qwen3.8-27b | 91% → 94% | 94% → 100% |
| llama3.2:3b | 79% → 82% | 82% → 94% |

Faithfulness and refusal are 100% for the three hosted models in every setting. Few-shot costs about 3x the
input tokens (about 1.6k / 2.6k vs 0.5k / 0.8k for v1 / v2) at the same latency (about 0.6 s on Groq).

**End to end** (Member 2's `run_qa_eval --answer llm_layer:answer`, deployed model and prompt, 47 items): 31 answers
written by the model, 3 fixed messages, 0 API errors. Member 2's checker, unchanged: 36/47 (intent 6, misread 2,
hallucination 3). Four of the five answer-stage flags are the measurement artefacts of section 6 (a narrow no-break
space in "Felipe Massa"; years and "top-3" from the required scope sentence); re-scored like `run_llm_eval` they pass,
giving 40/47. The one real miss is Q25, "Six drivers" instead of 6. The 7 explanation cases: fidelity 100%, no causal
wording. Details: `evaluation/report_outputs/llm_layer/README.md`.

**Qualitative sheet:** `qualitative_sheet.csv`, 40 questions (4 per intent, including the out-of-scope and
podium-prediction intents) x 4 models with the deployed prompt. Two raters fill in fluency 1-5 by hand.

**Deployed: gpt-oss-120b, v2, few-shot.** It is the only setting with 100% correctness, faithfulness and
refusal and 0% causal wording in the prediction explanations, at about 0.6 s per answer. Few-shot is kept for
every model because it keeps weaker models safe when a user picks them in the comparison: Llama 3B zero-shot
invented answers for empty contexts (refusal 71%), few-shot refused 100%.

## 6. Before and after, and issues fixed

- **First run (v1):** with the measurement fixed (below), the weakest metric was **correctness** (79–97%).
  Failures: counts left out (the "6 drivers" of a team-change question, one side of a head-to-head), numbers
  written as words ("thirty-one"), dates reformatted, the wrong row picked by the 3B model, plus long
  technical scope notes, column names (Grid_Position) and markdown in the answers.
- **v2:** one rule per observed problem (digits and dates as written; state every count and both sides of a
  comparison; the first row is the top result; one fixed refusal sentence; one short scope sentence; plain
  text, no column names). Correctness rose for 7 of 8 model/style pairs (table above).
- **Side effect found:** Llama 3B zero-shot copied the example numbers written inside rule 3 ("32 times,
  against 12") and summed its own totals, so its faithfulness fell 97% → 79%. Few-shot avoids it. A v3 would
  remove concrete numbers from the rule text.
- **Measurement issue fixed:** the first summary showed faithfulness 61–85%. Reading the failures showed that
  most flags were not model errors: (1) years quoted from the required scope sentence ("pit-stop data covers
  2011–2024") were counted as hallucinations because the checker only allowed numbers from the rows; (2)
  GPT-OSS writes a narrow no-break space inside names and non-breaking hyphens inside dates, so correct
  answers failed the text match. `run_llm_eval` now normalises those characters and passes the scope and
  template description as allowed context. Member 2's checker is unchanged. The raw first run is kept in
  `first_run_summary_raw_checker.md`.
- **Rate limits:** a rate-limited call first waited up to a minute per retry, so the app could hang. Now a long
  wait fails at once with "API connection error" and the facts; batch scripts opt in to waiting.
- **Hidden fallback in evaluations:** when the daily limit was reached, the hooks returned the fallback text,
  which Member 2's checker graded as if a model had written it. `answer()` now raises and `explain()` marks the
  text, so failed calls are visible in the evaluation.

## 7. Limitations

- The free tier allows only a few few-shot answers per minute for the 120B model; batch evaluation is slow
  and the daily token limit can be reached. A live demo is unaffected.
- `qwen/qwen3.8-27b` is a Groq preview model and may be withdrawn.
- The automatic checks match values as text: an answer that says "six" for 6 counts as a miss.
- The causal-wording flag also fires on harmless phrases ("because the decision threshold is 79%"), so the
  qualitative sheet has a manual rater-check column.
