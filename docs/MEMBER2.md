# Member 2 — Graph retrieval, podium explainer, QA test set and error analysis

Sections 2 and 4 of Milestone 3, plus the question-answering test set and the error analysis.

```
retrieval/            Section 2 — Cypher template library, template selection, retrieval + empty handling
  templates.py        25 parameterised templates (22 for questions + 3 pre-race facts for Section 4)
  selector.py         intent + Member 1 entities + message -> template + parameters
  retriever.py        retrieve() -> RetrievalResult (rows, Cypher, params, subgraph, scope, status)
  db.py               Neo4j connection (config.txt / env vars); FalkorDB only for offline testing
prediction/           Section 4 — podium prediction explainer
  m1_features.py      Milestone 1 feature code, copied unchanged (same leakage rules)
  export_model.py     run once: saves the M1 model + threshold + SHAP/LIME setup to prediction/artifacts/
  features.py         chat pre-fill, manual form spec, validation, actual finish
  predictor.py        load saved model, predict, live SHAP (+LIME), plot
  explain.py          explanation context (+ graph facts before the race), prompt, fallback, checks
evaluation/
  qa_test_set.json          47 QA items (all 10 intents; follow-ups, ambiguity, out-of-scope, empty)
  run_qa_eval.py            runs Member 1 + retrieval (+ Member 3 answers) and groups failures by stage
  explanation_cases.json    7 driver-and-race cases (predicted podium, non-podium, borderline, …)
  run_explanation_cases.py  runs them, saves plots, fidelity and causal-wording checks
  make_intent_table.py      the report's question-type table, generated from the live graph
  baselines.py              answer functions for the eval before the LLM layer exists
  report_outputs/           committed outputs of the real run (tables, error analyses, plots, logs)
tests/                test_templates.py (templates vs an independent pandas calculation, selector
                      routing incl. 48 paraphrases, retriever statuses), test_prediction.py, test_db.py,
                      sweep_templates.py (exhaustive: every race/driver/team/season, ~10k checks)
tools/lint_cypher.js  lints all templates with Neo4j's official Cypher parser/semantic analyser
member2_integration_example.py   one chat turn and one prediction, wired the way the app should do it
```

## 1. Setup and run

The team setup (Python 3.11 environment, the **pinned scikit-learn 1.7.2**, Neo4j + the Milestone 2 import, the data folder including `driver_standings.csv`, `config.txt`, `F1_DATA_PATH`) is in the repository [README](../README.md). Member 2 commands:

```bat
python -m prediction.export_model        # only if prediction/artifacts/ is missing; must print "OK: identical to the Milestone 1 model"
python -m unittest tests.test_db tests.test_templates tests.test_prediction -v
python -m tests.sweep_templates          # ~10k checks against pandas
python -m evaluation.make_intent_table
python -m evaluation.run_qa_eval         # and --intent rule; --answer module:function for Member 3's answers
python -m evaluation.run_explanation_cases
```

`export_model.py` is not "training inside the app": M1.ipynb never saved its model, so this script re-runs M1's exact training once (same table, split, three settings, validation-chosen setting and threshold, seed 42) and saves it. With scikit-learn 1.7.2 the result is **identical to M1** (validation PR-AUC 0.676 / 0.707 / **0.716** for the three settings, threshold **0.79**, test PR-AUC 0.717, Verstappen / 2023 Saudi GP = 0.786). Scikit-learn 1.5.2, 1.6.1, 1.7.2 and 1.8.0 all reproduce it; 1.9 does not (0.718 / 0.80). The app only loads `prediction/artifacts/` and warns if the installed scikit-learn differs from the one that saved the file.

## 2. Interfaces

**From Member 1:** `understand(message, cache)` → `intent` + `entities` (`drivers[{driverId}]`, `constructors[{constructorId}]`, `circuits[{circuitId}]`, `races["German Grand Prix"]`, `year_from`, `year_to`).

**Retrieval:** `retrieve(graph, intent, entities, message, previous=last_plan)` → `RetrievalResult`:

| Field | Used by | Meaning |
|---|---|---|
| `status` | 3, 4 | `ok`, `empty` (no data), `clarify`, `out_of_scope`, `prediction`, `error` |
| `message` | 4 | text for empty / clarify / refusal ("The knowledge graph has no data for that question." + coverage hint) |
| `rows`, `columns` | 3, 4 | named result columns (hidden helper columns removed) |
| `to_context()` | 3 | template, description, **scope of the figures**, rows — goes in the prompt's Context part |
| `direct_reading()` | 3, 4 | LLM-free reading of the rows, for the "API connection error" fallback |
| `template_id`, `cypher`, `params` | 4 | retrieval trace and log |
| `result_type`, `graph` | 4 | `graph` results carry `nodes`, `edges` and statements like `(2019 German Grand Prix:Race)-[:AT_CIRCUIT]->(Hockenheimring:Circuit)`; `value`/`table` results are shown as values |
| `plan` | 4 | store as `last_plan`, so "And in 2020?" keeps the same sub-question (e.g. *average* pit stops) |
| `fallback_from`, `elapsed_ms` | 4 | for the log |

**Prediction:** `prefill(driver_id, meta, race_name, year, circuit_id, message)` → `Prefill` (`values`, `source[f]` ∈ data / message / default / unavailable). The UI shows `default` and `unavailable` in gray. `form_spec(meta)` gives the label, unit, kind, step, min, max, default, help and range reason for every input. `model.predict(values, allow_missing=set(pre.unavailable))` returns a `Prediction` (or `ok=False` + `errors`, with no probability). `build_context(...)` and `build_prompt(context)` produce the explanation input for Member 3, `fallback_explanation(context)` is the LLM-free text, and `model.plot(pred)` is the local SHAP figure.

## 3. Question types (Section 2.a)

8 retrieval intents + `out_of_scope` + `podium_prediction` = 10. Each intent covers several sub-questions through one or more templates:

| Intent | Templates (sub-questions) | Entities |
|---|---|---|
| driver_performance | `driver_stats` (wins, podiums, points, avg finish of a driver; by season/range, circuit, team) · `season_driver_table` (who had most points/wins/podiums) | driver, season/range, circuit, team |
| constructor_performance | `constructor_stats` (points, wins, reliability of a team) · `constructor_table` (ranking by points/wins/reliability/retirements) | constructor, range |
| head_to_head | `h2h_teammates` (as teammates, per team + total) → falls back to `h2h_all_races` (never teammates) | 2 drivers, team, range |
| race_circuit_facts | `race_podium` (winner/podium) · `race_history` (winners of a GP over the years) · `season_race_winners` · `circuit_facts` (location, races held) | race (GP+year), circuit, year |
| qualifying_grid | `race_qualifying` (pole, a driver's quali) → falls back to `race_starting_grid` before 1994 · `driver_qualifying` (poles, Q3 appearances) · `season_poles` → `season_grid_poles` · `grid_gains` | race, circuit, year, driver |
| pit_stops | `pit_extremes` (fastest/slowest) · `pit_driver_race` (a driver's stops) · `pit_average` (stops per driver) | race/circuit + year, driver |
| season_history | `season_driver_table` (points leader) · `season_driver_count` · `team_changes` (any two seasons) | season(s) |
| driver_profile (the extra intent) | `driver_profile` (code, number, nationality, birth date, teams) | driver |

Requirement check:
- **Multi-hop (≥3):** driver_stats, race_podium, grid_gains, pit_* (Result/Qualifying/PitStop→Race→Circuit), season_race_winners (→Race→Season) and h2h (Result→Race←Result).
- **More than one entity (≥2):** driver_stats (driver+circuit+years), h2h (2 drivers+team), grid_gains, pit_driver_race.
- **New vs the 5 MS2 queries (≥6):** 15 of the 22 question templates are new; the other 7 generalise MS2 queries to any parameters.
- **Templates:** parameters only, read-only, named columns, and every template (each part of a UNION too) ends with an explicit `LIMIT`; checked by `tests/test_templates.py::StaticChecks`.

`evaluation/results/question_types.md` gives every template with an example question and its actual result.

## 4. Empty results (Section 2.b)

- No rows, or a coverage column of 0 (e.g. `Race_Entries` for an aggregate that returns one row of zeros), means `status='empty'` with "The knowledge graph has no data for that question." The language model is never asked to fill the gap.
- A coverage hint is added when the cause is known: pit stops start in 2011, qualifying in 1994, and the graph covers 1950–2024.
- Two fallbacks answer the same question from another fact node, and the trace shows `fallback_from`: no qualifying data before 1994 falls back to the starting grid from Results, and two drivers who were never teammates fall back to all shared races.
- Every template has a `scope` string (e.g. "summed Grand Prix points, not the official championship: sprints and historical dropped scores are not applied"). Member 3 puts it in the prompt so the answer states what the figures cover.

## 5. Prediction explainer (Section 4)

- **Chat mode:** Member 1 routes the message to `podium_prediction`. `prefill` then computes every feature with M1's code from the CSVs. Standings come from `driver_standings.csv`, which is not added to the graph, as the spec requires. If the driver entered that race, the row is exactly M1's row (checked against M1's printed Verstappen/Saudi row). Otherwise the form and standings come from races strictly before the race date, with the same windows as M1. This was checked equal to M1's shifted features on 2,400 values. Values typed in the message ("from P3", "starts 5th", "from pole", "pit-lane start") are applied. Not-supplied values get the training median as a gray default. Values that cannot exist before the race (e.g. standings before round 1) are marked `unavailable` and sent as missing, so the saved pipeline imputes them and sets its missing indicator exactly as in M1 training.
- **Manual mode:** every input is required. The limits are the 2003–2019 training range (the model has never seen values outside it), and the help text explains each feature. `grid_penalty` is derived (grid − qualifying) and checked for consistency. Missing or out-of-range values are refused with a message, and no probability is returned.
- **Prediction:** the saved pipeline and M1's validation threshold give the probability and the class, and the actual finish is shown when the race is in the data.
- **Live explanation:** SHAP uses M1's setup (model-agnostic explainer on the probability, 100 training rows as background, seed 42), so each value is in probability points. LIME also uses M1's setup.
- **Explanation context:** feature values, gray/unavailable lists, the top-3 contributions up and down in points, M1's global SHAP ranking, and pre-race graph facts from 3 templates (driver at this circuit, season so far, team reliability), all filtered with `r.date < date($before_date)`. The prompt forbids causal wording and invented facts. `causal_flag()` and `explanation_fidelity()` implement the report's checks.

## 6. Test sets and error analysis

- **QA test set:** 47 items, at least 4 per intent: 20 standard, 6 multi-entity, a 5-turn follow-up conversation (including an out-of-scope turn that must not clear the cache, a follow-up with an empty result, and a pronoun), 4 out-of-scope, 2 ambiguous names, 1 missing entity, 2 fallbacks, 1 empty, a scope trap (the 1988 title), and 4 prediction routings. Gold rows are produced at evaluation time by the correct template.
- **Error analysis:** `run_qa_eval.py` assigns each failure to its first failing stage (intent → entity → query → misread → hallucination) and writes `evaluation/results/error_analysis_*.md`. Pass `--answer module:function` with Member 3's answer function to also check misread rows and hallucinated numbers or names.
- **Explanation cases:** E1 clear podium, E2 clear non-podium, E3 Norris Miami 2024 (predicted no podium, he won), E4 borderline at the threshold, E5 round 1 with no standings, E6 pit-lane start, E7 a 2025 race not in the data.

## 7. How this was verified during development

Two environments were used.

- **The real one (Rabab's PC):** Neo4j 2026.10.2 with Cypher 25, the Kaggle v24 CSVs, and the graph imported with MS2's `Create_kg.py` (51,113 nodes).
- **A development sandbox:** no Neo4j server and no Kaggle access there. The only runnable Neo4j was a third-party server binary on GitHub, which was deliberately **not** executed (untrusted code).

| Check | Result |
|---|---|
| Data | Nine CSVs rebuilt from a public Ergast/Kaggle archive, trimmed to 2024. They pass MS2's own validator with the exact row counts, and the graph loaded with exactly **51,113 nodes / 163,510 relationships**. Four files differ slightly in bytes from Kaggle v24, so **re-run all numbers on the real data**. |
| Templates vs MS2 | The generalised templates reproduce MS2's recorded results (2021 points, Williams reliability 0.831, Hamilton–Bottas 75–25, 6 team changes). |
| Exhaustive sweep | `tests/sweep_templates.py` ran **all 25 templates** for every race (1,125), circuit (77), driver (861), constructor and constructor-season, season (75), Grand Prix name, teammate pair since 2010, and samples of the rest: **9,940 checks, 0 mismatches** against an independent pandas implementation. Results were executed on an embedded openCypher engine (FalkorDB) loaded with MS2's own conversion code. |
| Neo4j compatibility | All 25 templates pass Neo4j's official parser and semantic analyser (`@neo4j-cypher/language-support`) with 0 errors and 0 warnings. The linter was shown to catch deliberately broken queries. The Neo4j client code path is unit-tested with a mocked driver (read transaction, date conversion, numpy parameters, DATABASE). |
| Selector | 13 routing cases + **48 paraphrases** worded unlike the classifier examples: all route to the right template and sub-question. Clarifications and follow-ups are tested too. |
| Real Neo4j (Rabab's PC) | First run: 31/32 unit tests passed under Cypher 25. The one failure (Alonso's Q3 count, graph 228 vs reference 229) was a blank Q3 time in the real CSV that the **test reference** counted; the graph was right. Reproduced in the sandbox with the same 228/229, fixed in the reference. |
| Model export | Row counts 6827/780/1359. The real-data export gave exactly the sandbox numbers (0.718 / 0.80 with scikit-learn 1.9), so the data was not the cause. With the pinned **scikit-learn 1.7.2** the export is **identical to M1**: 0.676 / 0.707 / 0.716, threshold 0.79, test PR-AUC 0.717, Verstappen / 2023 Saudi GP = 0.786. |
| Prediction path | All **1,359 test rows** give exactly the same probability through the chat pre-fill as through M1's feature matrix (max difference 0). The history-based builder equals M1's shifted features on **all 53,796 values** of the 2003+ table. The SHAP values add up to the probability, and explanations are identical when Predict is pressed twice. Predicting with SHAP takes ~0.2 s, or ~0.4 s with LIME. |
| QA evaluation (real run) | On Rabab's PC, with Member 1's deployed **embedding classifier** (MiniLM): **37/47** end to end; with the **rule-based** classifier: **36/47**. **0 failures in the query, misread and hallucination stages** in both. Every failure is upstream: intent (7 / 9) and entity extraction (3 / 2, all the first-name bug below). The LLM-free answers pass every answer check. |
| Answer checker | The LLM-free reading of the rows passes every answer check (0 misreads, 0 hallucinations). A deliberately corrupted answer is caught on all 25 in-domain items that reach the answer stage. |

## 8. Findings for teammates

**Member 1:**
1. First names are matched as surnames: "Lewis Hamilton" also finds Jackie *Lewis* (453), and "George Russell" finds Elmer *George* (616). Fix: when a full name matches, ignore surname matches inside the same span, or skip a surname that is the forename of an already-matched driver.
2. `understand()` reuses cached entities whenever the new intent equals the cached intent. A new, complete question can therefore inherit stale slots, e.g. "Points scored by redbull in 2021?" after a Brazilian GP question kept `races=['Brazilian Grand Prix']`. Suggestion: reuse only on follow-up cues (short message, "and/what about", pronoun).
3. `REQUIRED['driver_performance']` rejects circuit-only questions ("Who has the most wins at Monaco?"); the templates support them, so add "circuit" to that group.
4. With the embedding classifier, two out-of-scope questions are not refused: "How many spectators attended the 2023 British Grand Prix?" is routed to race facts (so the podium is retrieved), and "team principal salary" asks to rephrase. Simple constructor questions ("Ferrari wins in 2019", "most retirements in 2022") also get "rephrase". Adding such phrasings to the intent examples would fix both.
5. `REQUIRED['qualifying_grid']` needs a race, circuit or year, so a driver-only question ("How many poles does Senna have?") is sent back as a clarification although `driver_qualifying` answers it; add "driver" to that group.

**Member 3:** put `result.scope` in the Context. Q28 (1988 title) is a deliberate trap: summed points put Prost first, but Senna was champion under dropped scores. Use `direct_reading()` for the fallback. `explanation_fidelity()` and `causal_flag()` are ready for the metrics.

**Member 4:**
- Store `result.plan` as `last_plan`.
- Show `result.trace()`. For `result_type == 'graph'`, draw `graph['nodes']` and `graph['edges']`, then list the node table, edge table and `graph['statements']`.
- For the prediction view, render `form_spec(meta)`, gray the fields where `source` is default or unavailable, and pass `allow_missing=set(pre.unavailable)` only for chat pre-fills.

## 9. Issues found and fixed (examples for the report's "Improvements" section)

| Problem found | Fix |
|---|---|
| Chat pre-fill disagreed with M1 on 21 of 2,400 standings values (first race of a season) | Reproduced M1's exact rule (share = 0, rank missing), now 0 mismatches |
| Defaults replaced values M1 leaves missing (round-1 standings), changing the score | Kept them missing so the saved imputer and missing indicator behave as in training |
| A 2025 race marked standings "missing", costing −17 points (missing standings only happened for rare backmarkers in training) | Unknown future values became gray, editable defaults instead |
| Pole questions before 1994 returned nothing (no qualifying nodes) | Fallback to the starting grid from Results, with an explanation in the scope note |
| "Who finished ahead, Hamilton or Verstappen?" returned no rows (never teammates) | Fallback to all shared races, with a scope note |
| Head-to-head pattern flagged as a cartesian product by Neo4j's linter | Rewritten as one connected path; same results, linter clean |
| The causal-wording check flagged "…not causes of a podium" | Negated mentions are ignored; real causal phrases are still caught |
| SHAP values drifted up to 0.8 points when the same row was predicted twice (a shared explainer consumes its random state) | A freshly seeded explainer per prediction (same algorithm, background and seed as M1): identical explanations every time |
| Paraphrases like "Who won the most races…", "least reliable", "made up positions", "driver transfers" picked the wrong sub-question | Keyword sets widened; a 48-paraphrase routing test now guards them |
| The 2,000-check sweep showed 9 "mismatches" at exact .5 values (2.125, 0.8125) | Not a template bug: Cypher rounds half-up, pandas half-to-even; the reference now rounds like Cypher → 0 mismatches |
| The LLM-free fallback text showed internal notes ("generalises Milestone 2 query 5") and repeated the same values on every line | User-facing descriptions; shared values are printed once |
| The Neo4j driver rejects numpy integers as parameters | Parameters are converted to plain Python before every query |
| On the real graph the sweep found 2 mismatches out of 9,940 (average finish of Alex Yoong 15.875 and Christian Fittipaldi 11.975, both exactly on a rounding boundary) | Neo4j's `avg()` accumulates incrementally and landed a hair below .xx5, so it rounded down. Averages are now `round(100.0 × exact sum / count) / 100.0`, the same on every engine |
| The non-start list spelled "107% rule", but the status is "107% Rule", so it never matched | Spelled exactly; 107% failures now count as non-starts, like Milestone 1's "did not qualify" rule (MS2 query 4 lists only the other three statuses) |
| The re-exported model differed slightly from M1 (0.718 / threshold 0.80 instead of 0.716 / 0.79) | Tested scikit-learn versions on Python 3.13 (M1's Kaggle Python): 1.5.2–1.8.0 reproduce M1 exactly, 1.9 does not. Pinned 1.7.2, the export now checks it matches M1, and the app warns on a version mismatch |
| On the real v24 data, one qualifying test failed (graph 228 Q3 appearances, reference 229) | A blank Q3 time in the CSV: MS2's importer correctly treats blank as missing, the test reference didn't. The reference now uses MS2's exact rule (strip, then '' or \\N = missing); reproduced and confirmed |

## 10. Known limitations

- Points are Grand Prix points only. The official championship order can differ (sprints, historical dropped scores), and the scope note says so.
- Pit-stop duration is pit-lane time, not stationary time. Red-flag tyre changes appear as long "stops".
- Pole = qualifying P1 (before grid penalties); qualifying data exists from 1994 and Q3 from 2006.
- Sub-question choice (e.g. fastest vs average pit stop) uses keywords in the message; unusual wording falls back to the previous sub-question or the default.
- The model sees no weather, tyre or reliability information, and it under-rates surprise winners (E3).

## 11. Compliance checklist (Milestone 3 description → where it is done)

| Requirement (Member 2 parts) | Where / how |
|---|---|
| ≥ 10 intents, one per table row, + 1 extra | 7 table rows + `driver_profile` + `out_of_scope` + `podium_prediction` (section 3) |
| Each intent handles 4 *different* questions | Sub-questions per intent (e.g. pit: fastest / slowest / a driver's stops / average); 4+ per intent in `qa_test_set.json` |
| ≥ 3 multi-hop, ≥ 2 multi-entity, ≥ 6 new vs MS2 | Section 3; `evaluation/make_intent_table.py` shows the paths |
| Out-of-scope message | Member 1 refuses with "Sorry, I don't have the knowledge to answer that question."; `retrieve()` returns the same text for `out_of_scope` |
| Prediction intent routes to Section 4 | `retrieve()` returns `status='prediction'`; `member2_integration_example.py` |
| Parameterised, deterministic templates; no user text in Cypher; LLM writes no Cypher | `retrieval/templates.py`; static test checks parameters, read-only, LIMIT |
| MS2 directions and conventions; named columns | Checked by Neo4j's linter against the MS2 schema; exhaustive sweep vs pandas |
| Every template ends with LIMIT or an aggregation | All 25 end with `LIMIT` |
| No rows → "the knowledge graph has no data", no LLM gap-filling | `retriever.py` (`status='empty'`, coverage hint); `direct_reading()` for the fallback |
| Pre-race features not in the schema computed from M1 CSVs with M1 leakage rules; graph not extended | `prediction/m1_features.py` (M1 code), `features.py`; standings from `driver_standings.csv` |
| Chat pre-fill, defaults in gray, editable | `prefill()` → `values` + `source` (data / message / default / unavailable) |
| Manual input: type, justified range, labels/units/help/limits; refuse missing/out-of-range, no probability | `form_spec()`, `validate()`, `PodiumModel.predict()` returns `ok=False` + `errors` |
| Load the saved model + preprocessing; no fitting in the app | `prediction/artifacts/podium_model.joblib` (Pipeline incl. imputer + scaler); identical to M1 |
| Probability + class with the M1 threshold (0.79) | `Prediction.probability`, `predicted_class`, `threshold` |
| Live local SHAP/LIME with the M1 explainer setup | `PodiumModel.predict()` (permutation SHAP, 100-row background, seed 42; LIME 5000 samples, seed 42) |
| Explanation context: values, strongest ± contributions, M1 global SHAP, graph facts strictly before the race | `build_context()`; templates `pre_*` use `r.date < date($before_date)` |
| Explanation: up/down and by how much, non-technical, not causal, nothing invented | `build_prompt()` task rules; `causal_flag()`, `explanation_fidelity()`; fallback text |
| Actual finish when the race is known | `actual_finish()` |
| ≥ 30 QA items incl. ambiguous, follow-ups, OOS, empty; gold = correct template at eval time | `evaluation/qa_test_set.json` (47 items); `run_qa_eval.py` runs gold templates live |
| ≥ 5 explanation cases incl. a predicted podium and a non-podium | `evaluation/explanation_cases.json` (7) |
| Error analysis grouped by stage with examples | `run_qa_eval.py` → `error_analysis_*.md` |
| README: how features are computed, schema unchanged, refused questions | Repository README, section 3 |
