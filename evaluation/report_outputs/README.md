# Report outputs — real run

Produced on Rabab's PC, 1 Dec 2026:
- Neo4j 2026.10.2 (Cypher 25), with the Milestone 2 graph imported by `MS2/Create_kg.py` (51,113 nodes, 163,510 relationships);
- the Kaggle version-24 CSVs;
- scikit-learn 1.7.2 (the export is identical to the Milestone 1 model);
- Member 1's `intent_entities.py` with its MiniLM embedding classifier.

| File | Content |
|---|---|
| `question_types.md` | Every template with entities, example question, Cypher path and its live result (report: "Question types and examples") |
| `error_analysis_embedding.md` | QA test set with the deployed embedding classifier + direct-reading answers, failures grouped by stage |
| `error_analysis_rule.md` | Same with the rule-based classifier |
| `explanation_cases.md`, `plots/E*.png` | The 7 driver-and-race explanation cases with live SHAP plots and the fallback explanation |
| `run_logs/` | Export (identical to M1), 32/32 unit tests, exhaustive sweep (9,940 checks, 0 mismatches), QA summaries, end-to-end example |

Regenerate with the commands in the repository README (results are written to `evaluation/results/`, which is not committed).
