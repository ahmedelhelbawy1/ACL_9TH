# Member 4 initial audit — before application changes

Audit date: 2026-12-05 (Africa/Cairo). Branch: `Milestone3`, tracking
`origin/Milestone3`. Revision: `e4e362a45590b76cd8356072e0539babf18714bf`.
The branch was fetched and checked out during step 1. At the start of this audit,
tracked files were clean; `MS2/` contained preserved, untracked local CSVs and a
virtual environment from the previous branch. No application fixes, dependency
installations, model training, commits, or pushes were performed in this audit.

Sources: all eight pages of `Milestone 3.pdf`, the supplied Member 4 prompt,
repository README, `docs/MEMBER2.md`, `docs/MEMBER3.md`, code and existing tests.
The user's staged authorization takes precedence over instructions in the supplied
prompt to continue automatically. This document records step 2, before fixes.

## Verdict

**Partial foundations; the Member 4 application is missing, and complete live
integration is not verifiable in this environment.** The README explicitly marks
the Member 4 application as “to be added.” A search of project Python sources
(excluding the preserved MS2 environment) found no Streamlit import/application,
session state implementation, conversation/turn IDs, or pending clarification
manager. Existing teammates' modules provide useful reusable interfaces, but
their previous reported results are not treated as live passes in this audit.

## Request paths inspected and attempted

Chat example: `member2_integration_example.py` imports Member 1, connects to the
graph, creates a plain cache and `last_plan`, calls `understand`, skips retrieval
for non-OK understanding, calls `retrieve`, retains its plan, and prints a direct
reading and graph statements. It does not call Member 3's answer comparison or
write turn logs. It has no UI, history, pending clarification, or reset flow.

Prediction example: understanding → retrieval status `prediction` → saved-model
load → `prefill` → **immediate** `model.predict` → explanation context/fallback →
saved SHAP plot. This is a command-line example, not the required user-controlled
Predict flow. Its immediate scoring must not be copied into the chat handoff.

Attempting `python3 member2_integration_example.py` stopped at the import of
`sentence_transformers`. No actual request completed through the whole pipeline.
There is no Streamlit entry point to launch; `python3 -m streamlit --version`
also failed because Streamlit is absent. Browser/UI inspection was therefore
blocked, not passed.

## Observed checks

| Check / command | Observed result | Evidence boundary |
|---|---|---|
| `python3 -m unittest tests.test_llm_layer -v` | 10 tests passed | Fake HTTP model server on localhost:8765; not real provider integration. Initial sandbox bind failed; approved retry outside sandbox passed. |
| `python3 -m unittest tests.test_db tests.test_templates tests.test_prediction -v` | 16 tests ran: 7 passed, 9 test errors, plus 2 class-setup errors (11 errors reported) | Missing Neo4j package in this interpreter and missing default data directory. Passing checks cover config/parameter helpers, selector routing and static template rules. |
| `python3 member2_integration_example.py` | Import blocked by missing `sentence_transformers` | No full chat or prediction request completed. |
| `python3 -m streamlit --version` | No module named `streamlit` | No UI entry point exists either. |
| `F1_DATA_PATH=MS2/ python3 -c 'from prediction.m1_features import load_tables; load_tables()'` | Missing `MS2/driver_standings.csv` | Explicitly using existing local CSVs does not remove the prediction-data blocker. |
| Read-only Neo4j count query using `MS2/.venv/bin/python`, `read_config('MS2/config.txt')`, a 5-second connection timeout and no transaction retries | `ServiceUnavailable`, including approved retry outside sandbox | Existing credentials were read without printing them. No graph mutations or server startup performed. |
| Existing `validate` with saved metadata | Valid median-based row accepted after setting grid penalty = grid − qualifying; 93 invalid field cases rejected | All 11 fields checked for None, empty string, NaN, ±infinity, bad numeric text, below/above range; five integer/boolean fields also checked for 1.5. No inference or UI coverage. |
| Original state functions with controlled extractor/classifier outputs | Year follow-up and refusal cache preservation worked; clarification continuation and stale constraints failed | Functions compiled unchanged from their AST to avoid import-time embedding initialization. Controlled outputs are test doubles, not a live classifier evaluation. |
| Actual `retrieve` with a fake graph returning no rows or raising | `empty` and `error` respectively; one graph call each; refusal made zero graph calls | Isolated service behavior, not live Cypher verification. |
| Actual answer/log helper with a patched provider raising a synthetic `LLMError` | Exact API error and fallback; token counts 0/0; raw synthetic error copied to log; supplied scope omitted from fallback | Isolated failure-path probe. The first probe's mock target was incorrect; corrected `patch.object(importlib.import_module('llm_layer.answer'), 'chat', ...)` completed successfully. |

The 93 validation checks used `form_spec(meta)` and a row of its defaults. Each
invalid value was substituted into one field and checked for that field's error.
This does not prove valid boundary combinations, prediction safety under all data
types, or widget behavior.

Controlled state reproductions:

1. Seed Hamilton/2019 driver performance; supply an uncertain classification and
   explicit 2020 for “And in 2020?”: driver preserved, year updated.
2. Supply `out_of_scope` for an unrelated weather question: refusal preserves cache.
3. Supply a Schumacher ambiguity, then no extracted entities and `unsure` for
   “Michael”: result is `rephrase`; no candidate-resolution state exists.
4. Supply `podium_prediction` with no driver: result is `ask`, but the cache already
   contains `podium_prediction`, despite no successful resolution.
5. Seed German GP/2019 race facts; supply a complete same-intent question about
   2020 races with only an explicit year: `German Grand Prix` remains in the cache.

## Requirement matrix

PASS means the stated, narrowly scoped requirement has inspection and behavioral
evidence. PARTIAL means only part exists/works. FAIL means inspection or a check
demonstrates missing or incorrect behavior. BLOCKED means required external
dependencies prevent verification. A component pass never implies a live app pass.

| Requirement | Status | File/function evidence | Test or observed behavior | Missing work |
|---|---|---|---|---|
| Shared branch and initial revision established | PASS | Git branch/status/revision | Tracking Milestone3 at revision above; no tracked edits initially | None for branch identification |
| Connect Member 1 → retrieval → two answer providers in an application | FAIL | `member2_integration_example.py`; README ownership/run tables | CLI example prints direct readings; no application exists | Session orchestrator and Streamlit entry point |
| Explicit success/clarification/empty/refusal/error outcomes | PARTIAL | `understand`; `RetrievalResult`; `retrieve` | Isolated empty/error/refusal checks work | Normalize across modules and display distinct states |
| Per-user initialization and two-session isolation | FAIL | `new_cache`; example's module-level cache | Plain cache only; no session initialization | Streamlit session state with independent mutable state |
| Rerun persistence of history/cache/answers | FAIL | No history/session implementation | Source inventory shows no persisted turn records | Store immutable historical snapshots |
| Stable conversation/turn IDs and rerun deduplication | FAIL | `log_entry`, `append_log` | No IDs or deduplication keys | Process and log each submitted turn once |
| Last successfully resolved intent | FAIL | `understand` | Controlled unresolved prediction request changes cache intent | Commit valid context only after successful resolution |
| Year-only, driver-only and pronoun follow-ups | PARTIAL | `understand`, selector's `previous` plan | Controlled year follow-up and existing sub-question routing tests pass | Full sequence tests with actual extraction and UI |
| Explicit new intent takes precedence over follow-up wording | PARTIAL | `understand` follow-up branch | Follow-up cues overwrite classified intent unconditionally | Distinguish explicit new intent from true continuation |
| Refusal preserves valid cache | PARTIAL | `understand`; `retrieve` | Controlled refusal preserved cache; retrieval refusal made no graph call | Verify deployed NLP and UI trace hiding |
| Ambiguous entities do not arbitrarily replace resolved entities | PARTIAL | `find_drivers`; `understand` | Ambiguity question exists; surname dominance can auto-select; cache commits before validation | Candidate contract and safe staged updates |
| Unrelated requests discard incompatible slots | FAIL | `understand`: reuse on equal intent | Controlled new season race question retained German GP constraint | Template/role-specific relevance and conflict rules |
| Bare year/pronoun without context asks rather than guesses | BLOCKED | `embedding_intent`; `understand` | Deployed classifier unavailable; no application guard | Load classifier and exercise no-context cases |
| Preserve original request and pending candidates | FAIL | `understand`; absence of pending manager | “Michael” controlled reply becomes rephrase | Store pending request, slots and allowed candidates |
| Successive clarification, invalid reply, cancellation/new question | FAIL | No pending conversation flow | No state to resume/cancel | Implement and test complete clarification lifecycle |
| No retrieval/model/prediction before required slots resolve | PARTIAL | CLI `if u['status'] != 'ok'`; LLM non-OK guard | Existing LLM tests prove non-OK retrieval skips provider | Orchestrator gating and call-count tests for all paths |
| Chat history, inline clarifications and visible entity cache | FAIL | No Streamlit code | No UI to inspect | Build chat view |
| Two distinct selectors and historical model labels | PARTIAL | `MODELS`; `compare_answers` | Existing test preserves returned model order | Selectors, distinctness validation and stored historical labels |
| Both answers share one retrieval snapshot | PARTIAL | `compare_answers` accepts one result | Fake-server comparison passes | Persist immutable snapshot and verify full orchestration |
| Empty data skips LLM and shows no-data message | PASS | `generate_answer`; `retrieve` | Existing no-call test plus isolated empty-result check | UI wiring remains unimplemented |
| Graph failure distinct from zero rows | PASS | `retrieve` exception branch | Fake graph failure produces error rather than empty | Live/UI verification remains blocked |
| Trace includes query/params/rows and resolved entities | PARTIAL | `RetrievalResult.trace` | Trace data exists, but resolved entities need orchestration enrichment | Render and retain per-turn trace |
| Graph drawing, node/edge tables and directed statements | PARTIAL | `retrieval/retriever.py` graph builder | Structured graph support exists; no renderer | Render all required views using stable node IDs |
| Aggregate display without manufactured graph | PARTIAL | `result_type`; retriever graph condition | Backend distinguishes result kinds | UI rendering tests |
| No stale trace for clarification/refusal | FAIL | No per-turn UI history | No implementation of trace ownership | Bind trace only to its own turn |
| Exact API error and facts fallback; other model survives | PASS | `generate_answer`, `compare_answers` | Fake-server tests cover error text, missing key, one failed column | This is a backend pass only |
| Fallback preserves data scope | FAIL | `RetrievalResult.direct_reading` | Controlled scope string absent from fallback answer | Include supplied scope without inventing facts |
| Chat handoff prefills and waits for Predict | FAIL | CLI prediction branch | Example immediately invokes predict; no form | Pending prefill plus explicit Predict action |
| Actual feature schema/default policy available | PARTIAL | `form_spec`; `model_meta.json` | 11 numeric/binary features; training statistics and threshold 0.79 present | Verify provenance against M1 data; render all fields |
| Gray defaults, editable values and provenance | PARTIAL | `Prefill.source` | Backend data/message/default/unavailable markers exist | Accessible default cues, edited markers and rerun-safe widgets |
| Field validation before scoring | PARTIAL | `validate`; `PodiumModel.predict` | 93 invalid field cases rejected; predictor guards inference in source | Orchestrator call-count tests, boundary tests and UI errors |
| Cross-field constraint | PASS | `validate` | Valid baseline reconciles grid penalty; code enforces grid − qualifying | Integrate derived field into form |
| Clear stale prediction when inputs change | FAIL | No prediction session/form state | No invalidation mechanism exists | Fingerprint validated inputs and invalidate old result |
| Saved pipeline/order/threshold; no runtime training | PARTIAL | `PodiumModel`; committed artifacts | Saved model loads with version mismatch warning; threshold 0.79 in metadata | Verify with pinned environment and actual inference |
| Live SHAP/LIME plot beside explanation | BLOCKED | `predictor.predict/plot`; `explain_prediction` | SHAP/LIME absent; no UI | Install compatible dependencies; run actual explanation and display |
| Actual finish as output only | PARTIAL | `actual_finish`; `build_context`; feature list | Actual finish absent from 11 feature inputs; not live-verified | Complete data and outcome display |
| Strict pre-race graph history cutoff | PARTIAL | `graph_facts`; `pre_*` templates | Passes race date; templates use strict date comparison | Live date-boundary test and visible unavailable graph status |
| Prediction facts distinguish missing graph from no facts | FAIL | `graph_facts` exception handler | Query exceptions silently skipped in source | Preserve an unavailable status in integration metadata |
| Contribution units/noncausal explanation | PARTIAL | `podium_proba`, `Contribution.points`, explanation prompt | Probability-space SHAP design present | Live additivity and rendered explanation verification |
| Structured durable per-turn logging | PARTIAL | `log_entry`, `append_log`; `.gitignore` | JSONL append helper and ignored logs exist; field test passes | Wire all turn types, IDs, provenance, statuses and write failures |
| Honest unavailable token usage and fallback status | FAIL | `generate_answer` record defaults | Failed provider returns zero token counts; used_llm remains true | Null unavailable counts, explicit provider/fallback status |
| Logs exclude sensitive provider details | FAIL | client errors → `error_detail` → `log_entry` | Synthetic raw provider detail persisted | Sanitize/omit raw exception details in application logs |
| Reset clears conversation/prediction but retains logs | FAIL | No reset action | No application implementation | Session reset action and behavioral test |
| Member 4 behavioral test suite | FAIL | Existing tests target Members 2/3 | No stateful UI/orchestrator tests found | Add focused coverage for supplied 22 behavioral scenarios |
| Verified setup/run/integration documentation | PARTIAL | README, MEMBER2/MEMBER3 docs | Teammate setup exists; Streamlit command is a placeholder | Add actual entry point, configuration, logging/reset docs |

## Environment and external blockers

- `python3` is Apple's Python 3.9, with NumPy/pandas/joblib/scikit-learn 1.6.1.
  The project asks for Python 3.11 and scikit-learn 1.7.2. Model load emitted
  mismatch warnings; no prediction claim is made from this environment.
- `/opt/homebrew/bin/python3.11` exists but lacks the checked project packages.
  `MS2/.venv/bin/python` has Neo4j but lacks NumPy/pandas and the ML/UI packages.
- Streamlit, sentence-transformers, SHAP and LIME are absent from checked runtimes.
  Member 1 constructs MiniLM and loads CSVs at import time, preventing even a
  normal import until dependencies, model cache/network and data are ready.
- `prediction/artifacts/` contains the saved pipeline, metadata, SHAP background
  and LIME training CSV. **These artifacts are present, not missing.** Do not
  re-export/retrain them as a substitute for fixing the environment.
- Nine existing MS2 CSVs are preserved, but `driver_standings.csv` is absent.
  Default `data/` and `F1_DATA_PATH` are not configured for this shell.
- Root Neo4j configuration/env variables are absent. Existing MS2 configuration
  is present but its endpoint was unreachable in the read-only probe.
- `.env`, Groq/OpenRouter keys and corresponding shell variables are absent.
  Real hosted providers were not called. Local Ollama availability was not checked.

## Proposed fix order after this audit

1. Build the session/orchestration contract around the existing teammate APIs:
   safe cache commits, explicit entity updates, pending clarification and typed
   turn outcomes. Coordinate narrow Member 1 contract fixes rather than build a
   second classifier in the UI.
2. Add durable turn snapshots and sanitized logging with IDs, null missing usage,
   explicit provider/fallback status, and deduplication.
3. Build the two Streamlit views, comparison, trace rendering, reset, and prediction
   handoff. Adapt `Prefill.source` to form provenance; never score on navigation.
4. Reuse metadata-driven validation and saved prediction modules. Add input-change
   invalidation, preserve strict historical cutoffs, and expose service blockers.
5. Add isolated behavioral tests, then run live verification once the environment,
   standings CSV and graph are available. No live pass may be inferred from mocks.

Reproduction commands for existing tests are in the checks table. A future clean
Python 3.11 environment should install `requirements_member2.txt` (including the
pinned scikit-learn), plus the application's Streamlit dependency once added.
Set `F1_DATA_PATH=MS2/` only after obtaining the matching standings CSV, and
`F1_NEO4J_CONFIG=MS2/config.txt` only when that configured graph is reachable.
There is currently **no verified application run command**, because its entry
point has not been implemented. No dependency installation or data download was
performed as part of this audit.
