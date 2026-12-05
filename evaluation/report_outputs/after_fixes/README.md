# QA evaluation after the integration fixes (before/after for the report)

Run on 5 Dec 2026 on a second machine: Neo4j 5.26 (Docker) with the same Milestone 2 graph,
the Kaggle version-24 CSVs, scikit-learn 1.7.2, MiniLM `all-MiniLM-L6-v2`. The original run
from 1 Dec is in `../error_analysis_embedding.md` and `../error_analysis_rule.md` and is unchanged.

| QA evaluation (47 items) | Original run | After fixes |
|---|---|---|
| Embedding classifier (deployed) | 37/47 (78.7%) | 41/47 (87.2%) |
| Rule-based classifier | 37/47 (78.7%) | 38/47 (80.9%) |
| Entity-stage failures (embedding) | 3 | 0 |

What changed between the two runs:

- **Entity extraction** (`intent_entities.find_drivers`): full names are matched first, so
  “Lewis Hamilton” no longer also adds a second driver whose first name is Lewis (Q01, Q10, Q42).
  An explicit season keeps only namesakes with results in that season.
- **Out of scope** (`understand`, `analyze_message`): the embedding's “out of scope” becomes a
  refusal only when a second, non-similarity signal agrees (the keyword rules, or no F1
  driver/team/circuit/race named), as the brief requires. An explicit out-of-scope keyword
  (“earn”, “poem”, …) refuses when the embedding is unsure (Q36).
- **Test set** (`evaluation/qa_test_set.json`, Q38): “How many podiums did Verstappen score in
  2016?” expected a clarifying question. Only Max Verstappen has results in 2016, so the season
  resolves the name from the data; the expectation was changed to the `driver_stats` answer.
  Without a year, “Verstappen” still asks (tested).

Regenerate with `python -m evaluation.run_qa_eval` and `python -m evaluation.run_qa_eval --intent rule`.
