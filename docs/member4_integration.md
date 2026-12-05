# Member 4 integration and file guide

## Ownership and flow

`app.py` renders two Streamlit views. It stores one `member4.session.new_session`
object per browser session. Cached resources are the Member 1 module, graph
connection and saved model; no conversation state is stored in a global resource.

Chat: submission ID → `process_message` → Member 1 `analyze_message` → pending
clarification/slot merge → Member 2 `select` validation → one `retrieve` result →
Member 3 `compare_answers` for two model IDs → immutable history snapshot and
JSONL record. A retrieval may execute the parameter sets/fallbacks already defined
by Member 2; there is no independent retrieval per answer model.

Prediction: chat route or manual view → `prepare_prefill` → editable inputs →
explicit Predict → `score` validates → Member 2 saved pipeline and live SHAP →
Member 2 explanation context → Member 3 explanation/fallback → plot and outcome.
No runtime training, new classifier, generated Cypher or demonstration answers
were added. Tests inject labeled fake services; production uses the teammate APIs.

## Actual contracts

- `intent_entities.analyze_message(message)` is a new, stateless adapter in Member
  1's module. Returns `intent` (`unsure` included), `score`, `explicit_intent`,
  `fragment`, `out_of_scope_explicit`, and `entities`. It reuses Member 1's embedding
  and rule classifiers; the rule classifier supplies an explicit-intent cue, not
  a second UI classifier. Entity-only fragments use context rather than a
  similarity-only refusal. `extract_entities` additionally supplies
  `candidates: {slot: [normalized candidate dictionaries]}`.
- Existing `understand` remains available to teammate scripts. The app intentionally
  does not call its mutable-cache implementation: Member 4 now owns committing
  validated session state. No teammate public API was removed.
- `Services` lazily adapts `analyze`, `retrieve(intent, entities, message, previous)`
  and `compare(question, intent, entities, result, model_ids)`.
- Retrieval uses the existing `Plan`, `Clarification` and `RetrievalResult`
  dataclasses unchanged. `trace()` is serialized into each historical turn and
  enriched with its effective entities. Original node IDs/type/direction are used.
- Answer records retain Member 3's model, actual prompt, answer, timing and usage.
  `model_record` removes technical exception details and adds `provider_status`,
  `fallback_used`, and `token_count_source`. Failed/non-applicable counts are null.
- A session stores `conversation_id`, ordered `history`, `cache`, `intent`,
  `last_plan`, `last_question`, `pending`, `models`, `view`, `prediction_prefill`,
  current prediction inputs/provenance/fingerprint and prediction result.
- Each turn has ID/time/type/status, original user message/request, resolved
  question, intent, explicit/effective entities, prior cache, selected model IDs,
  retrieval snapshot, answers, prediction record and `logging_status`.
  Clarification/refusal have no retrieval or answers. Prediction records hold
  inputs, provenance, validation errors, result, context and actual finish.
- Pending clarification holds original request, intended intent, resolved entity
  slots, candidate lists, previous plan and an unresolved-question description.
  Only an allowed unique candidate resolves an ambiguous slot. First-name replies
  are matched against that pending candidate list before any NLP call.

## Cache and clarification rules

1. Never commit an unresolved/ambiguous request to the valid entity cache. Refusals
   leave that cache intact. Missing slots block retrieval, LLM calls and prediction.
2. True fragments/follow-ups inherit the last valid intent and relevant slots;
   explicit question intent takes precedence over words such as “and.” Full new
   questions start with empty context, even when their intent matches the last one.
3. Pronouns in explicit new questions reuse driver identity only, not old race or
   date restrictions. A singular pronoun with zero/multiple drivers asks which one.
4. Omitted slots do not erase existing context on a true follow-up. A new date
   expression replaces the entire interval, including an open end. A new race
   clears an omitted circuit, and a new circuit clears an omitted race.
5. `RELEVANT` documents allowed cached slots by intent: driver profile uses only
   drivers; season history uses years; constructor queries exclude driver roles;
   race facts exclude driver/team roles; head-to-head retains ordered driver roles,
   constructor and years. Head-to-head missing-driver replies accumulate two roles.
6. `cancel`/`/cancel` drops pending clarification. An explicit new question replaces
   it. Invalid/ambiguous replies retain the pending request. Clarification success
   returns to that original request with resolved entities attached to the prompt;
   raw earlier names/dates are not used as current query parameters.
7. Full driver names suppress overlapping surname matches (Lewis/George bug).
   Ambiguous surnames no longer select the most famous driver. An explicit season
   may select the sole candidate with recorded entries in that period; otherwise
   a candidate choice is required. Thus Hamilton/2019 resolves from data while
   an unconstrained “Schumacher” asks for a choice.

## Prediction policy

The 11 features and all limits/defaults come from `model_meta.json` and
`form_spec`. Binary pit-lane values are 0/1; remaining fields are numeric. Integer
and binary fields reject fractions; all fields reject invalid numeric text,
non-finite values, missing manual values and values outside the saved empirical
training range. These empirical limits are distinct from universal F1 rules.
Grid penalty is derived and must equal grid minus qualifying. Values are not
clipped or replaced with defaults after submission.

Chat entity IDs are lookup keys, never model columns. The existing Member 2 parser
maps explicit starting/qualifying/pit-lane phrases to real feature fields. Its
existing policy also treats a supplied grid position as qualifying when no
separate qualifying position is supplied; the form displays both for correction.
Explicit out-of-range positions are retained so validation can reject them rather
than silently reverting to a default. All 11 saved feature names also accept explicit `name=value` or `name: value`
assignments, such as `driver_podium_rate_5=0.4`. Invalid supplied text remains
visible for validation. Arbitrary natural-language synonyms for every numeric
feature are not claimed; use exact names or the form. Explicit grid penalty
remains editable and is checked against grid minus qualifying.

Source markers are `data` (computed from CSVs), `message` (explicitly parsed),
`default` (training median), `unavailable` (original missing historical feature),
`derived`, or `edited`. Gray defaults remain editable. Widget values are hydrated
before construction; edits survive navigation/reruns. Any input change invalidates
old output. Only unchanged original `unavailable` fields may use the saved
pipeline's missing semantics; manually cleared fields are refused.

Exact known races use Member 2's original feature construction and date cutoff.
For an unknown race, Member 4 discards the existing latest-history approximation,
uses labeled training defaults plus explicit feature values, and sets the race
cutoff to unavailable. It never pretends a fabricated date is a valid historical
cutoff. Graph failures/unknown dates are included in explanation availability
notes. Actual finish appears only as an outcome, never a feature.

The saved model's feature order, imputer, scaler and threshold (0.79) are retained.
The app refuses a scikit-learn version mismatch. SHAP is computed on probability
as supplied by Member 2, so its plotted units are percentage points. No causal
interpretation is added.

## Logging and reset

`append_turn` uses `FileLock`, checks conversation/turn IDs before appending,
serializes non-finite values as null, flushes and fsyncs. Raw provider exception
fields are excluded. Invalid/corrupted logs and write failures produce a visible
failed state; retrying logs does not rerun NLP/retrieval/prediction. Runtime logs
and lock files remain under the ignored `logs/` directory. Reset clears session
and widget state but does not remove any log file.

## Why every file was added or changed

| File | Action | Purpose |
|---|---|---|
| `app.py` | Added | Streamlit entry point, chat/prediction views, resource caching, controls and reset. |
| `member4/__init__.py` | Added | Makes Member 4 integration a Python package. |
| `member4/session.py` | Added | Session state, follow-ups, clarification, safe cache commits, turn snapshots and deduplication. |
| `member4/services.py` | Added | Lazy wiring to teammates' APIs without embedding service setup in UI logic. |
| `member4/prediction.py` | Added | Safe prefill, input-change invalidation, validation before inference, prediction/explanation logging. |
| `member4/logging.py` | Added | Durable, concurrent-safe, sanitized JSONL logging. |
| `member4/views.py` | Added | Reusable turn/trace rendering, directed graph drawing and tables. |
| `requirements.txt` | Added | Installs teammate dependencies plus Streamlit, Graphviz and FileLock. |
| `tests/test_member4.py` | Added | Isolated integration/validation/logging tests and optional real NLP sequence regression. |
| `tests/test_member4_ui.py` | Added | Streamlit interaction tests, graph rendering, real saved-model scoring and stale-output checks. |
| `docs/member4_initial_audit.md` | Added in prior step | Immutable before-change evidence and blockers. |
| `docs/member4_integration.md` | Added | Interfaces, ownership, context/default rules and this file rationale. |
| `docs/member4_verification.md` | Added | Final observed results, limitations and reproducible checks. |
| `intent_entities.py` | Modified | Stateless integration adapter, candidate metadata and precise name disambiguation; preserves existing APIs. |
| `llm_layer/answer.py` | Modified | Null missing token counts, total measured provider-call latency, and sanitized legacy log records. |
| `retrieval/retriever.py` | Modified | Includes supplied data scope in deterministic fallback answers. |
| `prediction/features.py` | Modified | Accepts exact schema assignments and preserves invalid supplied values for validation instead of silently defaulting them. |
| `prediction/explain.py` | Modified | Makes unavailable graph facts/date cutoffs visible in explanation metadata. |
| `README.md` | Modified | Actual app/test commands, setup, input rules, session/reset/logging behavior. |
| `.env.example` | Modified | Safe optional data/model/Neo4j settings without real credentials. |
| `.gitignore` | Modified | Excludes environments, preserved CSV data and local secrets/test caches. |
| `MS2/driver_standings.csv` | Downloaded locally; ignored | Missing prediction input data, from the same pinned Kaggle version 24. |

An isolated environment and downloaded MiniLM weights were also created under
`/private/tmp/acl-member4-*` for verification. They are outside the repository,
contain no application code changes, and are not committed. No saved model was
retrained, no graph schema was changed, and nothing was pushed.
