# QA evaluation — error analysis

Intent classifier: **embedding** · items: 47 · passed end-to-end: 41 (87%) · language-model answers not checked in this run

## Failures by stage (first failing stage)

| Stage | Failures |
|---|---|
| intent | 6 |
| entity | 0 |
| query | 0 |
| misread | 0 |
| hallucination | 0 |

## Pass rate by item kind

| Kind | Passed |
|---|---|
| alias | 1/1 |
| ambiguous | 2/2 |
| empty | 1/1 |
| fallback | 2/2 |
| followup | 4/4 |
| followup_empty | 1/1 |
| missing_entity | 0/1 |
| multi_entity | 6/6 |
| out_of_scope | 3/4 |
| prediction | 4/4 |
| scope_trap | 1/1 |
| standard | 16/20 |

## Stage: intent (6)

- **Q06** “How many Grand Prix wins did Ferrari take in 2019?” — intent: expected constructor_performance, got rephrase
- **Q07** “Which constructor retired the most cars in 2022?” — intent: expected constructor_performance, got rephrase
- **Q26** “Who topped the points table in 2018?” — intent: expected season_history, got constructor_performance
- **Q32** “Which teams did Fernando Alonso drive for?” — intent: expected driver_profile, got season_history
- **Q34** “How many spectators attended the 2023 British Grand Prix?” — intent: expected out_of_scope, got race_circuit_facts
- **Q39** “How many points did he score?” — intent: expected driver_performance, got constructor_performance

## All items

| ID | Kind | Intent | Template | Status | Result |
|---|---|---|---|---|---|
| Q01 | multi_entity | driver_performance | driver_stats | ok | pass |
| Q02 | standard | driver_performance | driver_stats | ok | pass |
| Q03 | standard | driver_performance | season_driver_table | ok | pass |
| Q04a | followup | driver_performance | driver_stats | ok | pass |
| Q04b | followup | driver_performance | driver_stats | ok | pass |
| Q04c | followup | out_of_scope | – | refuse | pass |
| Q04d | followup_empty | driver_performance | driver_stats | empty | pass |
| Q04e | followup | driver_performance | driver_stats | ok | pass |
| Q05 | standard | constructor_performance | constructor_stats | ok | pass |
| Q06 | standard | None | – | rephrase | FAIL: intent |
| Q07 | standard | None | – | rephrase | FAIL: intent |
| Q08 | alias | constructor_performance | constructor_stats | ok | pass |
| Q09 | multi_entity | head_to_head | h2h_teammates | ok | pass |
| Q10 | multi_entity | head_to_head | h2h_teammates | ok | pass |
| Q11 | fallback | head_to_head | h2h_all_races | ok | pass |
| Q12 | multi_entity | head_to_head | h2h_teammates | ok | pass |
| Q13 | standard | race_circuit_facts | race_podium | ok | pass |
| Q14 | standard | race_circuit_facts | race_podium | ok | pass |
| Q15 | standard | race_circuit_facts | circuit_facts | ok | pass |
| Q16 | standard | race_circuit_facts | circuit_facts | ok | pass |
| Q17 | standard | qualifying_grid | race_qualifying | ok | pass |
| Q18 | multi_entity | qualifying_grid | grid_gains | ok | pass |
| Q19 | standard | qualifying_grid | driver_qualifying | ok | pass |
| Q20 | fallback | qualifying_grid | race_starting_grid | ok | pass |
| Q21 | standard | pit_stops | pit_extremes | ok | pass |
| Q22 | multi_entity | pit_stops | pit_driver_race | ok | pass |
| Q23 | standard | pit_stops | pit_average | ok | pass |
| Q24 | empty | pit_stops | pit_extremes | empty | pass |
| Q25 | standard | season_history | team_changes | ok | pass |
| Q26 | standard | constructor_performance | constructor_table | ok | FAIL: intent |
| Q27 | standard | season_history | season_driver_count | ok | pass |
| Q28 | scope_trap | season_history | season_driver_table | ok | pass |
| Q29 | standard | driver_profile | driver_profile | ok | pass |
| Q30 | standard | driver_profile | driver_profile | ok | pass |
| Q31 | standard | driver_profile | driver_profile | ok | pass |
| Q32 | standard | season_history | – | ask | FAIL: intent |
| Q33 | out_of_scope | out_of_scope | – | refuse | pass |
| Q34 | out_of_scope | race_circuit_facts | race_podium | ok | FAIL: intent |
| Q35 | out_of_scope | out_of_scope | – | refuse | pass |
| Q36 | out_of_scope | out_of_scope | – | refuse | pass |
| Q37 | ambiguous | driver_performance | – | ask | pass |
| Q38 | ambiguous | driver_performance | driver_stats | ok | pass |
| Q39 | missing_entity | constructor_performance | – | ask | FAIL: intent |
| Q40 | prediction | podium_prediction | – | prediction | pass |
| Q41 | prediction | podium_prediction | – | prediction | pass |
| Q42 | prediction | podium_prediction | – | prediction | pass |
| Q43 | prediction | podium_prediction | – | prediction | pass |
