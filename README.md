# ACL_9TH — Milestone 3: Formula 1 Graph-RAG assistant

An assistant that answers Formula 1 questions **only from the Milestone 2 Neo4j knowledge graph**, and runs the **saved Milestone 1 podium model** with a plain-language explanation of each prediction. The knowledge graph and the podium model supply the facts; the language model only turns them into sentences.

```mermaid
flowchart LR
    U[User message] --> P["1 · Preprocessing (Member 1)<br/>intent + entities + session cache"]
    P -->|question intent| R["2 · Graph retrieval (Member 2)<br/>parameterised Cypher templates"]
    P -->|out_of_scope| X[Refusal, no retrieval]
    P -->|podium_prediction| PR["4 · Prediction (Member 2)<br/>pre-fill → saved M1 model → live SHAP/LIME"]
    KG[(Neo4j graph<br/>Milestone 2 schema)] --> R
    KG -->|facts before the race| PR
    CSV[(Milestone 1 CSVs)] --> PR
    R --> L["3 · LLM layer (Member 3)<br/>grounded answer · fallback reading"]
    PR --> L
    L --> UI["5 · Streamlit app (Member 4)<br/>chat · trace · prediction view · log"]
```

| Part | Owner | Code |
|---|---|---|
| Intent classification, entity extraction | Member 1 | `intent_entities.py`, `ms3-f1-graphrag-project.ipynb` |
| Graph retrieval, podium explainer, QA test set, error analysis | Member 2 | `retrieval/`, `prediction/`, `evaluation/`, `tests/` — details in [docs/MEMBER2.md](docs/MEMBER2.md) |
| LLM layer: grounded answers, model comparison, evaluation | Member 3 | `llm_layer/`, `evaluation/run_llm_eval.py`, `evaluation/capture_llm_contexts.py` — details in [docs/MEMBER3.md](docs/MEMBER3.md) |
| Session state, integration, Streamlit app | Member 4 | `app.py`, `member4/` — [integration guide](docs/member4_integration.md), [verification](docs/member4_verification.md) |

---

## 1. Setup (every team member, once)

### 1.1 Python environment
Use **Python 3.11** (Milestone 2 needs ≥ 3.11). With Anaconda (Windows: open **Anaconda Prompt**):
```bat
conda create -n f1 python=3.11 -y
conda activate f1
python -m pip install -r requirements.txt
```

> **scikit-learn is pinned to 1.7.2 — keep it.** It reproduces the Milestone 1 model exactly (validation PR-AUC 0.716, threshold **0.79**, Verstappen / 2023 Saudi GP = 0.786). scikit-learn 1.9 trains a slightly different model (0.718, threshold 0.80), and a saved model file only loads reliably with the version that saved it. The app warns if the installed version differs.

### 1.2 Neo4j with the Milestone 2 graph
1. Start a Neo4j server: **Neo4j Desktop** (create a local instance, set a password, Start) or Docker with `MS2/compose.yaml` (that file is in the Milestone 2 repository, not this one). Neo4j 5.26 and 2026.x both work (tested on 2026.10.2 with Cypher 25). If a container with the imported graph already exists, just start it (e.g. `docker start acl-ms2-neo4j`) instead of re-importing, and point `F1_NEO4J_CONFIG` at a config whose URI matches its published Bolt port.
2. Import the graph with Milestone 2's importer, from the Milestone 2 repository's `MS2` folder:
   ```bat
   python -m pip install -r requirements.txt
   python download_data.py
   copy config.example.txt config.txt          &REM  edit: URI, USERNAME, PASSWORD of your instance
   python Create_kg.py
   python Create_kg.py --verify-only
   ```
   In Neo4j Browser, `MATCH (n) RETURN count(n)` must give **51,113** (relationships: **163,510**).

### 1.3 Data folder
The podium model also needs `driver_standings.csv` (not part of the graph). From the `MS2` folder, take it from the same pinned Kaggle **version 24** archive:
```bat
python -c "import json,io,zipfile,urllib.request as u; m=json.load(open('data_manifest.json')); z=zipfile.ZipFile(io.BytesIO(u.urlopen(u.Request(m['download_url'],headers={'User-Agent':'ACL-MS2/1.0'}),timeout=120).read())); open('driver_standings.csv','wb').write(z.read('driver_standings.csv')); print('saved driver_standings.csv')"
```

### 1.4 Connect this repository
In this repository's root:
```bat
copy <path to MS2>\config.txt .
set "F1_DATA_PATH=<path to MS2>\"
```
macOS/Linux: `cp <MS2>/config.txt .` and `export F1_DATA_PATH="<MS2>/"`. Keep the trailing slash. `set`/`export` lasts for the current terminal only, so repeat it in every new terminal (after `conda activate f1`).

`config.txt` is git-ignored. **Never commit credentials or API keys.** Instead of `config.txt` you can set `F1_NEO4J_URI`, `F1_NEO4J_USERNAME`, `F1_NEO4J_PASSWORD` (and optionally `F1_NEO4J_DATABASE`).

Check:
```bat
python -c "from retrieval import connect; print(connect().run('MATCH (n) RETURN count(n) AS n', {}))"
```
→ `[{'n': 51113}]`

### 1.5 The saved podium model
`prediction/artifacts/` holds the saved Milestone 1 model, its threshold, and its SHAP/LIME setup. If it's missing, create it once (takes ~1–2 min; **the app never trains**):
```bat
python -m prediction.export_model
```
It must end with `OK: identical to the Milestone 1 model (validation PR-AUC 0.716, threshold 0.79).`

## 2. Run

| What | Command |
|---|---|
| All unit tests (needs Neo4j) | `python -m unittest tests.test_db tests.test_templates tests.test_prediction -v` |
| Exhaustive template check (~10k queries vs pandas) | `python -m tests.sweep_templates` |
| Question-type table for the report | `python -m evaluation.make_intent_table` |
| Intent comparison: rule vs embedding vs deployed, accuracy + confusion matrices (Member 1's 70 labelled questions) | `python -m evaluation.run_intent_eval` |
| QA evaluation + error analysis | `python -m evaluation.run_qa_eval` (embedding classifier) and `--intent rule` |
| … with an answer function (Member 3) | `python -m evaluation.run_qa_eval --answer module:function` |
| Explanation cases (+ SHAP plots) | `python -m evaluation.run_explanation_cases` |
| Check the language models answer (Member 3) | `python -m llm_layer.check` |
| LLM comparison: models, zero vs few-shot, v1 vs v2 (Member 3) | `python -m evaluation.run_llm_eval --styles zero_shot few_shot --versions v1 v2` |
| Qualitative fluency sheet (Member 3) | `python -m evaluation.run_llm_eval --sheet` |
| One chat turn + one prediction, end to end | `python member2_integration_example.py` |
| Streamlit application | `python -m streamlit run app.py` |
| Member 4 isolated and UI checks | `python -m unittest tests.test_member4 tests.test_member4_ui -v` |

Results are written to `evaluation/results/` (git-ignored; regenerate them anytime). The outputs of the real run used for the report (Neo4j 2026.10.2, Kaggle v24, embedding classifier) are committed in [`evaluation/report_outputs/`](evaluation/report_outputs/): 32/32 tests, 9,940 template checks with 0 mismatches, and the QA error analysis. The intent comparison is in [`evaluation/report_outputs/intent/`](evaluation/report_outputs/intent/).

**Which intent classifier is deployed, and why.** On Member 1's 70 labelled questions (50 test + 20 hard, phrased differently from the classifier examples):

| Classifier | Test (50) | Hard (20) | All (70) | Unsure |
|---|---|---|---|---|
| Rule-based (`rule_based_intent`) | 100% | 40% | 82.9% | 0 |
| Embedding, MiniLM (`embedding_intent`) | 76% | 55% | 70.0% | 9 |
| **Deployed** (`analyze_message`) | 88% | 55% | 78.6% | 5 |

The keyword rules score 100% on the test questions but only 40% on the fresh hard questions, and they always guess. The deployed classifier is the embedding classifier, with its minimum score and margin (unsure → "please rephrase"), plus three additions:
- The keyword rules break a tie only between the embedding's two best intents.
- A comparison word with two named drivers is a head-to-head.
- An embedding "out of scope" becomes a refusal only when a second signal agrees: the keyword rules also say out of scope, or the message names no F1 driver, team, circuit or race. A message is therefore never refused by similarity alone, as the brief requires.

The same out-of-scope check is applied in `understand()`, which the QA evaluation uses.

## 3. Statements required by the assignment

**The graph schema is unchanged.** The Milestone 2 labels (Driver, Constructor, Circuit, Season, Status, Race, Result, Qualifying, PitStop), relationship types and directions are used exactly as built. Every Cypher template is read-only (`tests.test_templates` checks that none contains CREATE / MERGE / SET / DELETE / REMOVE), parameterised (no user text is ever concatenated into Cypher), and ends with `LIMIT`.

**How the pre-race features are computed.** The podium model uses the 11 Milestone 1 features (qualifying position and gap, grid position, pit-lane start, grid penalty, driver and team form, championship rank and points share before the race).
- `prediction/m1_features.py` is the Milestone 1 feature code copied unchanged, run on the Milestone 1 CSVs.
- **Leakage rules:** form uses only earlier races (shift by one race), and standings come from the previous round of the same season.
- **Standings stay outside the graph:** they come from `driver_standings.csv`, which is not in the graph, as the assignment requires.
- **From chat:** the row for an existing entry is exactly Milestone 1's row. For any other driver or race, the form and standings use races strictly before the race date, with the same windows. Values typed in the message ("from P3") are applied. Values not supplied are shown in gray, as training-median defaults or as "not available before this race".
- **Graph facts:** the explanation also receives pre-race facts from the graph, restricted to races strictly before the scored race's date.

**Which questions are refused.** The assistant answers only the 8 question types below from the graph, plus podium predictions. It refuses, with "Sorry, I don't have the knowledge to answer that question." and no retrieval trace:
- questions outside Formula 1 (weather, other sports, general chat);
- Formula 1 questions the graph cannot answer, such as attendance, salaries, weather, tyres, lap-by-lap data, sprint races, or anything after the 2024 season.

When a supported question finds no rows (e.g. pit stops before 2011), it answers "The knowledge graph has no data for that question." and never asks the language model to fill the gap.

## 4. Question types (intents)

| Intent | Examples |
|---|---|
| driver_performance | "How many wins did Hamilton have at Silverstone before 2020?" · "Who scored the most podiums in 2016?" |
| constructor_performance | "How reliable was Williams between 2014 and 2021?" · "Which team had the most retirements in 2022?" |
| head_to_head | "Who finished ahead more often, Norris or Ricciardo at McLaren?" |
| race_circuit_facts | "Who won the 2019 German Grand Prix?" · "How many Grands Prix were held at Imola?" · "Where is Suzuka?" |
| qualifying_grid | "Who took pole at the 2022 Monaco GP?" · "Which driver gained the most places at Monza in 2021?" · "Q3 appearances for Alonso in 2018?" |
| pit_stops | "Fastest pit stop at the 2023 Qatar GP?" · "Average stops per driver at the 2021 Bahrain GP?" |
| season_history | "Which drivers changed teams between 2020 and 2021?" · "How many drivers raced in 2010?" |
| driver_profile (extra intent) | "What nationality is Räikkönen?" · "Which teams did Alonso drive for?" |
| out_of_scope | refused (see above) |
| podium_prediction | "Predict Norris at the 2024 Miami Grand Prix" → prediction view |

The full table, with entities, Cypher path, and the live result of each template, is generated by `python -m evaluation.make_intent_table`. Template details, interfaces for Members 3 and 4, verification, and known limitations are in [docs/MEMBER2.md](docs/MEMBER2.md).

## 5. Troubleshooting

| Symptom | Fix |
|---|---|
| `'pip' is not recognized` / `conda` not found | Use **Anaconda Prompt** (not the plain Command Prompt), then `conda activate f1`; use `python -m pip` |
| `ModuleNotFoundError: retrieval` | Run from the repository root and use `python -m …` |
| `FileNotFoundError` for a CSV | `F1_DATA_PATH` is not set in this terminal, lacks the trailing slash, or `driver_standings.csv` is missing |
| Neo4j authentication / connection error | Instance not started, or `config.txt` doesn't match it (URI port, password) |
| `MATCH (n) RETURN count(n)` returns 0 | The graph isn't imported into this database: run `Create_kg.py` with a `config.txt` pointing to it |
| Export prints a WARNING (not 0.716 / 0.79) | Wrong scikit-learn: `python -m pip install scikit-learn==1.7.2`, then re-export |

## 6. Member 4 application

From the repository root, using Python 3.11:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export F1_DATA_PATH="MS2/"                 # or your complete Milestone 1 CSV folder
export F1_NEO4J_CONFIG="MS2/config.txt"    # or your existing Neo4j configuration file
python -m streamlit run app.py
```

On Windows activate with `.venv\Scripts\activate`, and use `set F1_DATA_PATH=...`
and `set F1_NEO4J_CONFIG=...`. The graph must already contain the unchanged
Milestone 2 schema. The data folder needs `races.csv`, `drivers.csv`,
`constructors.csv`, `status.csv`, `driver_standings.csv`, `results.csv`,
`circuits.csv`, and `qualifying.csv`. Use the same version-24 dataset as Milestone 2.
The saved model, metadata and explainer data are in `prediction/artifacts/`;
the app never trains or exports a model. The first classifier load downloads
`sentence-transformers/all-MiniLM-L6-v2` unless it is already cached.

Use `.env.example` for optional local settings/provider keys; never commit `.env`
or `config.txt`. A provider failure displays exactly **API connection error**,
then a labeled direct reading of the retrieved facts, including their scope.
Missing Neo4j, NLP, CSV or model dependencies get distinct unavailable messages.
A functioning Neo4j connection is needed for real chat answers; manual prediction
can run without Neo4j and reports that historical graph facts are unavailable.

Chat keeps per-session history, model labels, entity cache, clarification state
and retrieval snapshots. Choose two distinct compared models in the sidebar.
Changing models does not regenerate or relabel old answers. Type `cancel` to leave
clarification, or ask an explicit new question. **New conversation** resets the
conversation, form and prediction; it leaves disk logs intact.

Prediction handoff only fills the form; it never scores until **Predict** is
pressed. Defaults are labeled in gray and editable. Input types and limits follow
saved training metadata; numeric text fields intentionally permit blanks and
invalid text so validation can explain each error without silently clipping it.
Binary pit-lane input is 0 (no) or 1 (yes). Chat also accepts exact feature
assignments, for example `driver_podium_rate_5=0.4`. Grid penalty is derived from
grid minus qualifying unless explicitly supplied, in which case it remains
editable and must match that difference. All manual inputs are required; original historical values marked
unavailable retain the saved pipeline's missing-value semantics. Editing any
input invalidates the old prediction. Unknown race dates use training defaults
and omit historical graph facts rather than invent a pre-race cutoff.

Each processed chat/clarification/refusal/prediction turn is saved to
`logs/turns.jsonl`. Conversation and turn IDs prevent duplicate writes; a file lock
protects concurrent sessions. Missing token counts are null, raw provider errors
are excluded, and log write failures are visible with a retry button. Logs contain
user messages and model prompts; they are local and git-ignored.

Verified checks (see the verification document for evidence and limits):

```bash
python -m unittest tests.test_member4 tests.test_member4_ui tests.test_db tests.test_templates.StaticChecks tests.test_templates.SelectorRouting tests.test_prediction tests.test_llm_layer -v
# Optional real MiniLM/extraction regression (requires CSVs and model weights):
F1_RUN_NLP_TESTS=1 python -m unittest tests.test_member4.RealNLPTests -v
# Live graph checks, after starting/configuring Neo4j:
python -m unittest tests.test_templates -v
```

The initial audit is preserved in [docs/member4_initial_audit.md](docs/member4_initial_audit.md).
The implementation's interfaces, slot rules and file-by-file rationale are in
[docs/member4_integration.md](docs/member4_integration.md).
