# Member 4 implementation verification

Date: 2026-12-05 (Africa/Cairo). Branch: `Milestone3`, tracking
`origin/Milestone3`. Baseline revision: `e4e362a45590b76cd8356072e0539babf18714bf`.
Implementation is uncommitted working-tree changes on that revision. Nothing was
committed or pushed. The original audit remains unchanged in
`member4_initial_audit.md`; file-by-file rationale is in `member4_integration.md`.

## Result and scope

The Member 4 application is now implemented: Streamlit chat and prediction views,
session isolation, history, cache/follow-up handling, clarification continuation,
comparison over one retrieval snapshot, directed graph trace rendering,
validation, prediction handoff, reset and durable sanitized turn logging.

The original implementation was partial: teammate building blocks existed, but
the Member 4 application did not. The new implementation has behavioral coverage
using both isolated services and real local NLP/model artifacts. **The complete
live path (real NLP → live Neo4j → hosted Groq answers / prediction explanation)
was exercised in the browser — see "Live hosted-LLM verification".** UI interaction tests are not a
substitute for browser visual inspection or team-wide answer-quality evaluation.

## Verification environment

- Python 3.11 isolated environment: `/private/tmp/acl-member4-venv`.
- Installed scikit-learn 1.7.2 (saved-model version), SHAP 0.51.0, Streamlit 1.68.0,
  pandas 3.1.2 and remaining dependencies from the project/application requirements.
- All nine existing CSV hashes matched the prior Milestone 2 version-24 manifest.
  Downloaded only the missing `MS2/driver_standings.csv` from that exact Kaggle
  dataset version. It is ignored by Git. No existing CSV was overwritten.
- Real MiniLM weights downloaded to `/private/tmp/acl-member4-huggingface`.
  Real NLP regression then ran with `HF_HUB_OFFLINE=1`.
- Saved pipeline, metadata, SHAP background and LIME training artifacts were used
  unchanged. No model was trained, fitted or re-exported.
- Local Streamlit server successfully started at `http://127.0.0.1:8501`.
  Sandbox binding restrictions required an approved run outside the sandbox.

## Commands and observed results

Use the environment above or a Python 3.11 environment installed from
`requirements.txt`. From the repository root:

```bash
export F1_DATA_PATH=MS2/
export HF_HOME=/private/tmp/acl-member4-huggingface
export HF_HUB_OFFLINE=1  # only after the model has been downloaded
export MPLCONFIGDIR=/private/tmp/acl-member4-mpl
export LOKY_MAX_CPU_COUNT=4
export F1_RUN_NLP_TESTS=1
export F1_NEO4J_CONFIG=MS2/config.txt   # needs the running graph (see "Live verification")
/private/tmp/acl-member4-venv/bin/python -m unittest tests.test_member4 tests.test_member4_ui tests.test_db tests.test_templates tests.test_prediction tests.test_llm_layer -v
```

**Final combined run: 85 tests, all passed** (9.7 s; 74 before the bug-fix pass
and 80 before the teammate-module fixes below), with the real MiniLM/CSV
NLP test opted in and the full `tests.test_templates` class running against the
live Neo4j graph (templates vs. the pandas CSV reference). Without the graph, run
`tests.test_templates.StaticChecks tests.test_templates.SelectorRouting` instead
(58 tests passed in that configuration before the live graph was started).

Observed behavioral evidence:

- 93 invalid feature cases rejected before inference: missing/blank, NaN,
  infinities, invalid text, below/above empirical ranges, and fractional
  integer/binary inputs. Mock model call counts remain zero; old probability is
  cleared. Valid minima/maxima were checked with consistent grid/qualifying rows.
- Real saved model scored the metadata-default manual row: probability `0.0585`,
  class `No podium`, threshold `0.79`. SHAP additivity error was approximately
  `0.00002934` (rounded baseline/probability); a genuine local plot was generated
  and visually inspected. These are a default-row check, not an F1 race claim.
- All seven existing prediction tests passed with real CSVs/model/SHAP, including
  M1 demonstration-row equality, earlier-race feature equivalence, round-one
  missing semantics, validation, threshold and SHAP additivity.
- Real MiniLM and CSV-backed extraction passed Hamilton/2019 → 2020 → Norris →
  2021 → pronoun/points/2019 → refusal → 2020 → Schumacher ambiguity → invalid
  reply → Michael. Retrieval and answer services in that sequence were test
  doubles, so this is NLP/state evidence, not live graph-answer verification.
- Full names Lewis Hamilton and George Russell resolve only their intended
  driver. Explicit season filtering uses actual entries to distinguish historical
  namesakes; ambiguous surnames do not pick a driver by popularity.
- Streamlit AppTest passed navigation, editable defaults, persistence across
  navigation, reset, model-label preservation, no extra calls on rerun, chat
  handoff without scoring, graph drawing/tables/statements, input errors, real
  prediction display, API-error fallback and clearing stale results after edits.
- Existing LLM tests used a fake HTTP server. They cover exact API error text,
  missing key, one failed column, fixed-message bypass, prompts and usage. An
  additional isolated test covers both providers failing and identical prompts.
- Log tests exercise duplicate IDs, separate conversations, null nonfinite/token
  values, removal of raw provider details and visible write failures. File locking
  is implemented, but a multi-process stress test was not performed.

## Final requirement matrix

PASS below is scoped to the named evidence; it does not mean the complete live
integration passed. PARTIAL identifies a remaining verification limit, and BLOCKED
identifies an external dependency.

| Requirement | Status | Evidence | Remaining limit |
|---|---|---|---|
| 1. Session initialization and isolation | PASS | Separate sessions have different IDs and independent caches/history | Production multi-user load not stress-tested |
| 2. History/cache persistence on rerun | PASS | Session dedup test; AppTest rerun and navigation tests | Browser reload starts a new Streamlit session by design |
| 3. Year/driver follow-ups | PASS | Isolated sequence plus real MiniLM/CSV sequence | Graph answers blocked |
| 4. Explicit intent/pronoun updates | PASS | Intent-change test and real points/pronoun sequence | Full classifier accuracy remains Member 1's evaluation |
| 5. Refusal preserves cache/no trace | PASS | Isolated no-call test and real weather refusal | Other out-of-domain paraphrases not exhaustively evaluated |
| 6. Missing/ambiguous/invalid clarification continuation | PASS | Schumacher → invalid reply → Michael; cache unchanged until resolved | Complex arbitrary dialogue not claimed |
| 7. Successive clarification/cancel/new question | PASS | Two-driver completion and cancellation/new-question tests | Explicit-cue quality depends on Member 1 adapter |
| 8. No retrieval/model before resolution | PASS | Service call counts; prediction handoff with no inference | Live model providers not configured |
| 9. Shared grounding snapshot | PASS | One retrieval per turn and identical prompt snapshots for two providers | Live graph facts unverified here |
| 10. Model labels/history | PASS | AppTest selector change preserves historical labels | Real providers unavailable |
| 11. Missing key/one failure/both failures | PASS | Existing fake-server tests and new failure-path tests; real manual prediction fallback | Provider availability/quality not tested |
| 12. Empty result vs graph failure | PASS | Fake graph outcomes differ; empty skips answer calls | Live database unavailable |
| 13. Aggregate and graphical traces | PASS | Backend result types; AppTest graph drawing plus two tables/statements | Browser layout inspection blocked |
| 14. Prediction navigation/prefill/defaults/no auto-score | PARTIAL | AppTest handoff/editability/no-call; backend known/unknown prefill checks | Gray style present in code; visual browser confirmation unavailable |
| 15. Valid feature limits/categories | PASS | Consistent minimum/maximum rows; binary 0/1 | Only saved schema supported; no categorical strings exist in this model |
| 16. Invalid feature values | PASS | 93 invalid cases; exact schema-assignment error checks | Arbitrary prose synonyms for every feature not claimed |
| 17. Zero inference for invalid input/no stale probability | PASS | Mock call counts and real AppTest scored → edited invalid flow | None for tested flow |
| 18. Saved pipeline/order/threshold/no training | PASS | Real model/SHAP tests and schema invocation assertions | No new team-wide model evaluation |
| 19. Actual finish and historical cutoff | PARTIAL | M1 history tests, passed cutoff assertion, actual finish outside feature inputs | Live pre-race Cypher execution blocked |
| 20. Probability/class/plot beside explanation | PASS | Real saved-model AppTest, genuine SHAP plot inspected; deterministic missing-key explanation | Hosted LLM explanation not tested |
| 21. Complete serializable logs, usage, dedup/secrets | PASS | Structured records, sanitizer, ID/dedup tests, write-error state | Cross-platform/process stress testing not performed |
| 22. Reset clears correct state, retains logs | PASS | AppTest new conversation; reset touches only session/widget keys | No disk deletion occurs |
| Real Neo4j retrieval and graphical facts | PASS | Existing `acl-ms2-neo4j` container started (no rebuild); 25 live template/DB tests pass; live UI chat and graph trace (see below) | — |
| Real hosted LLM answers/explanations | PASS | Groq key in `.env`; three Groq models answer `llm_layer.check`; live chat and prediction explanation (see below) | Local Ollama model not installed; answer quality across the team test set is Member 3's evaluation |
| Browser visual verification | PASS | Live Streamlit session inspected in the desktop app's browser pane (see below) | — |

## Live verification (continuation session, same day)

Neo4j: Docker Desktop was started and the pre-existing `acl-ms2-neo4j`
container (`neo4j:5.26-community`, port 17687, matching `MS2/config.txt`) was
started with `docker start`. Nothing was rebuilt, imported or written; only
read-only template queries ran. The app was launched with the command at the end
of this document and driven through the browser pane. All facts below are the
graph's returned rows (logged in `logs/turns.jsonl`), not assertions from memory.

| Live flow | Observed |
|---|---|
| “How many podiums did Hamilton get in 2019?” | `driver_performance` → `driver_stats`, Hamilton 2019: 17 podiums, 11 wins, 413 pts. Both columns: exact `API connection error` + retrieved-facts fallback; tokens `null`, `provider_status=error`, `fallback_used=true` |
| “And in 2020?” → “What about Norris?” → “2021?” | Hamilton 2020 (16 entries, 14 podiums) → Norris 2020 (1 podium) → Norris 2021 (4 podiums); intent and other slots kept |
| “How many points did he score in 2019?” | Pronoun → cached Norris, 2019: 49 points |
| Weather question → “And in 2020?” | Refusal with no retrieval/answers; next follow-up still used cached Norris |
| “How many wins did Schumacher get in 2004?” → “the fast one” → “Michael” | Clarification, re-asked on invalid reply, then Michael 2004: 13 wins. **Bug found:** first run offered Mick Schumacher (no 2004 entries) — fixed, see below |
| Pending Schumacher clarification → “Who won the 2019 German Grand Prix?” | Explicit new question left the pending flow; `race_podium` graph result: 11 nodes, 10 directed edges. Drawing, node table (`Label:id` keys), edge table, statements such as `(Result #24406 (P1):Result)-[:BY_DRIVER]->(Max Verstappen:Driver)`, raw rows all rendered |
| “Predict whether Verstappen will finish on the podium at the 2023 Monaco Grand Prix” | Navigated to Prediction with CSV-computed features (pole, grid 1, `grid_penalty` derived); no scoring until Predict |
| Predict | 96.8 %, Podium at threshold 79 %; `race_date=2023-05-28` passed to Member 2; graph facts strictly earlier (5 earlier 2023 races, last Monaco start 2022); actual finish P1 shown/logged only as outcome; SHAP plot beside computed-explanation fallback |
| Manual prediction | Gray “Default: … training median; editable” cues; 5.9 %, No podium |
| Edit qualifying to `inf` | Old probability disappeared immediately; Predict showed field errors for `quali_position` (and derived `grid_penalty`), no probability |
| Narrow (phone-width) pane | Single-column layout, no horizontal scroll |

Fix made during this pass (Member 1 adapter area, `intent_entities.find_drivers`):
when an explicit season narrows a shared surname to two or more drivers, the
clarification now offers only those who raced in that season. Regression test
added to `RealNLPTests`.

Observation for Member 2 (not changed): two Predict presses on identical
Verstappen inputs gave the same probability (0.9682) but slightly different
per-feature SHAP values (e.g. grid 0.200 vs 0.199), so the local explainer is
sampling-based. Totals still match the probability; individual values vary
between runs.

## Bug-fix pass after a live probe

A scripted live probe (real MiniLM, CSVs and Neo4j; LLM calls skipped) of 15
conversations found the problems below. Fixed items have tests in
`tests/test_member4.py`.

| Problem found | Owner | Status |
|---|---|---|
| "How many podiums did Hamilton get?" asked Lewis or Duncan; the earlier rewrite of `find_drivers` dropped Member 1's 5× dominance rule | Adapter in `intent_entities.py` | **Fixed** — rule restored after the season filter. Max vs Jos Verstappen still asks without a year (Jos's career is too long for the 5× rule); with a year it resolves |
| "What about Ferrari?" after a Hamilton 2019 question searched Hamilton-at-Ferrari → no data | Member 4 (`session.py`) | **Fixed** — a team-only follow-up to a driver-centric intent switches to `constructor_performance` and drops the driver |
| Only exact `cancel` left a clarification | Member 4 | **Fixed** — also "cancel that/it", "never mind", "forget it", "skip" (whole message only) |
| Unsure intent with names found said "Please state … the driver" although drivers were given | Member 4 | **Fixed** — now names the entities found and asks for a rephrase |
| Retriever `clarify` status was not stored as a pending clarification and left the cache changed | Member 4 | **Fixed** — pending stored, previous context restored |
| Graph-query failure trace showed "Raw named results: []" | Member 4 (`views.py`) | **Fixed** — shows that the query failed; no row list |
| `inf` reported as "must be a whole number"; error also shown on the disabled derived grid-penalty field | Member 2 `validate` (one-line finite check) / Member 4 `app.py` | **Fixed** |
| "Compare Hamilton and Verstappen in 2021", "Hamilton vs Verstappen 2021", "Tell me about Fernando Alonso" → embedding classifier `unsure` (≈0.59–0.66) although the rule classifier says `head_to_head` | Member 1 | **Fixed** (app path) — see "Teammate-module fixes" |
| Typo "Hamiltn" classified as `constructor_performance` and answered with the 2019 constructors table | Member 1 | **Fixed** — "Did you mean Lewis Hamilton?" |
| Prediction fallback text writes probability effects as "pts" (reads like championship points) | Member 2 | **Fixed** — "percentage points of probability" |
| Local SHAP values vary slightly between identical predictions | Member 2 | **Fixed** — cause found and locked (see below) |
| Hosted-LLM answers | — | **Verified live** (next section) |
| Actual finish rendered as raw JSON in the prediction view | Member 4 (`app.py`) | **Fixed** — e.g. "P1 — Finished (podium)", labelled as an outcome not used by the model |

## Teammate-module fixes (requested by Member 4's owner; for teammates to review)

Each change is small, keeps the teammate's method, and was measured against the
teammates' own evaluations before and after. Their committed report outputs were not
overwritten (`evaluation/results/` is git-ignored).

**Member 1 — `intent_entities.py`** (only the app's `analyze_message` path changes;
Member 1's `embedding_intent()` and `understand()` behave as before):

- `combined_intent()`: if the embedding is unsure, Member 1's keyword rule may break
  the tie, but only when the rule intent is in-domain and is one of the embedding's
  top two intents (`embedding_ranking()` exposes the same scores). Otherwise it stays
  `unsure` and the app asks for a rephrase.
- Comparison keyword (`vs`, `versus`, `compare`) + two named drivers → `head_to_head`
  when the embedding is unsure (the embedding never ranked head-to-head in its top two
  for these short phrasings).
- `drop_first_names()`: “Fernando Alonso” → “Alonso” before classification, because
  `hide_names()` hides surnames only and the first name leaked into the embedding.
  An earlier attempt to change `hide_names()` itself was **reverted**: it broke
  Member 3's QA item Q12 through `understand()`.
- `find_driver_typos()`: capitalised, unknown words of 5+ letters close to a driver
  surname (difflib ≥ 0.85) become *candidates*, never resolved drivers; the app asks
  “Did you mean Lewis Hamilton? Reply "yes", or type the name you meant.”
- `find_drivers`: Member 1's original 5× dominance rule restored (it had been dropped by
  the earlier adapter rewrite); season narrowing still applies first.

**Member 2 — `prediction/`**:

- `explain.fallback_explanation`: “(+5.0 pts)” → “(+5.0 percentage points of probability)”.
- `predictor.PodiumModel.predict`: SHAP 0.51's permutation explainer seeds and then
  draws from NumPy's *global* random generator, so a concurrent thread (Streamlit runs
  each session in a thread) changed the values: reproduced with a thread drawing
  `np.random` → three different explanations for one row. Now the seeded explanation
  runs under a process-wide lock and the previous global random state is restored.
  12 concurrent predictions → one identical explanation, equal to the seed-42 values.
  Limit: a foreign library drawing from `np.random` at that moment is not covered.

**Member 4 — `session.py`**: “yes” confirms a single suggested candidate; an explicitly
named, fully resolved driver replaces pending suggestions.

| Evaluation (teammates' own data) | Original code (HEAD `424e212`) | After |
|---|---|---|
| Member 1's 70 labelled questions, `embedding_intent` | 49/70 | 49/70 (unchanged) |
| Same questions, app path `analyze_message` | 53/70 (with earlier adapter) | **55/70**, nothing that passed now fails |
| `evaluation.run_qa_eval` (47 items, live graph, `understand()`), embedding | 37/47 (78.7 %) | **41/47 (87.2 %)**, entity-stage failures 3 → 0 |
| Same, `--intent rule` | 37/47 (78.7 %) | 38/47 (80.9 %) |
| Probe phrasings above (8) | 3/8 | **8/8** |

QA items that changed: Q01, Q10, Q42 pass (full-name matching); Q36 passes (explicit
out-of-scope keyword); Q38 passes after its expectation was corrected (below).

### Remaining-requirement pass (checked against the brief)

- **“Never out of scope by similarity alone”** was not met: both `understand()` and the app
  refused whenever the embedding's nearest intent was `out_of_scope`. Now an embedding
  `out_of_scope` is accepted only with a second signal (`out_of_scope_confirmed`: the keyword
  rules agree, or no F1 driver/team/circuit/race is named); otherwise the user is asked to
  rephrase. Test: `test_never_out_of_scope_by_similarity_alone`.
- **Intent comparison for the deployed classifier** was missing (only rule vs embedding in the
  notebook). `python -m evaluation.run_intent_eval` reads Member 1's 70 labelled questions from
  the notebook and writes accuracy + confusion matrices for rule (82.9 %), embedding (70.0 %)
  and the deployed `analyze_message` (78.6 %; 55 % vs the rules' 40 % on the 20 fresh hard
  questions). Committed copy: `evaluation/report_outputs/intent/`; justification in README §2.
- **QA test set Q38** expectation changed from “ask” to the `driver_stats` answer for Max
  Verstappen (only Max has 2016 results); “Verstappen” without a year still asks. The note in
  the item says why. Q37 (Schumacher 2004) still asks between Michael and Ralf.
- **Before/after outputs**: `evaluation/report_outputs/after_fixes/` (the original 1 Dec run is
  unchanged next to it).
- Checked and already complete: ≥10 intents and templates, 47 QA items (≥30), 7 explanation
  cases (≥5), Member 3's model comparison / zero- vs few-shot / before-after (docs/MEMBER3.md),
  and the README statements on pre-race features, unchanged schema and refused questions.
- **Not code, still for the team**: the qualitative fluency sheet must be scored by hand by two
  raters (`python -m evaluation.run_llm_eval --sheet`), and the written report itself.

Live (real Groq, live graph): “How many wins did Hamiltn get in 2019?” → “Did you mean
Lewis Hamilton?” → “yes” → 11 wins; “Compare Hamilton and Verstappen in 2021” →
`h2h_all_races`, 22 shared races, 11–11; “Tell me about Fernando Alonso” →
`driver_profile` (Spanish, #14, 404 entries 2001–2024). Answers matched returned rows.

## Live hosted-LLM verification

A Groq key was placed in the git-ignored `.env` by the user (never printed or
logged). `python -m llm_layer.check`: `groq/openai/gpt-oss-120b` OK (0.58 s),
`groq/openai/gpt-oss-20b` OK (1.03 s), `groq/qwen/qwen3.8-27b` OK (0.38 s);
`ollama/llama3.2:3b` FAIL (connection refused — Ollama not installed here).

| Live flow (real NLP, live Neo4j, real Groq) | Observed |
|---|---|
| “How many podiums did Hamilton get in 2019?” | Both GPT-OSS models: “17 podiums”, matching the returned row; `provider_status=ok`, `fallback_used=false`, input tokens 2696 each, output 38/45, `token_count_source=provider`, latency 0.53/0.70 s. Logged prompts are **identical** for both models (one retrieval snapshot) |
| “Who won the 2019 German Grand Prix?” | Both: Max Verstappen; the 20B answer adds grid 2 / 26 points / Hockenheimring, all present in the returned rows. Prompts identical |
| “How many wins did Norris get in 1990?” | `empty`: “The knowledge graph has no data for that question.”; no model called |
| Model 2 switched to `ollama/llama3.2:3b` (not running) | Groq column answered normally; Ollama column showed exactly `API connection error` + retrieved-facts fallback — live one-provider-failure case |
| Verstappen / 2023 Monaco → Predict | 96.8 %, Podium (threshold 79 %); real GPT-OSS-120B explanation (1317 in / 377 out tokens, 1.52 s) using only the supplied pre-race graph facts (7 earlier Monaco starts, 1 win; 113 points from 5 earlier 2023 races) and the actual result as outcome |
| Secrets | Searched the log lines of these turns for key/`Bearer` patterns: none |

## Remaining checks and how to run

Done: graph tests, browser inspection, known-race prediction, hosted LLMs.
Before each session:

1. Open Docker Desktop, then `docker start acl-ms2-neo4j` (Bolt on
   `localhost:17687`, matching `MS2/config.txt`).
2. Keep your own key in `.env` (git-ignored). Optional: install Ollama and run
   `ollama pull llama3.2:3b` to use the fourth compared model.
3. Optional: an unknown-date manual prediction must report unavailable historical
   facts (the manual default row already showed this message live).

For this machine, the ready temporary environment can launch the app with:

```bash
F1_DATA_PATH=MS2/ F1_NEO4J_CONFIG=MS2/config.txt HF_HOME=/private/tmp/acl-member4-huggingface MPLCONFIGDIR=/private/tmp/acl-member4-mpl /private/tmp/acl-member4-venv/bin/python -m streamlit run app.py
```

The temporary environment/cache may be removed by the operating system later;
`README.md` gives persistent `.venv` setup instructions. Changes remain local and
uncommitted. No push, merge, graph schema change or model retraining was performed.
