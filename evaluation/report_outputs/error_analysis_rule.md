# QA evaluation — error analysis

Intent classifier: **rule** · items: 47 · passed end-to-end: 36 (77%) · language-model answers not checked in this run

## Failures by stage (first failing stage)

| Stage | Failures |
|---|---|
| intent | 9 |
| entity | 2 |
| query | 0 |
| misread | 0 |
| hallucination | 0 |

## Pass rate by item kind

| Kind | Passed |
|---|---|
| alias | 0/1 |
| ambiguous | 2/2 |
| empty | 1/1 |
| fallback | 1/2 |
| followup | 4/4 |
| followup_empty | 1/1 |
| missing_entity | 1/1 |
| multi_entity | 3/6 |
| out_of_scope | 3/4 |
| prediction | 2/4 |
| scope_trap | 1/1 |
| standard | 17/20 |

## Stage: intent (9)

- **Q01** “How many races did Lewis Hamilton win at Silverstone before 2020?” — intent: expected driver_performance, got race_circuit_facts
- **Q08** “Points scored by redbull in 2021?” — intent: expected constructor_performance, got driver_performance
- **Q09** “Between Lando Norris and Daniel Ricciardo at McLaren, who finished in front more often?” — intent: expected head_to_head, got constructor_performance
- **Q11** “Who beat whom more often in the races they both entered, Hamilton or Max Verstappen?” — intent: expected head_to_head, got race_circuit_facts
- **Q14** “Who finished on the podium of the 2008 Brazilian Grand Prix?” — intent: expected race_circuit_facts, got out_of_scope
- **Q26** “Who topped the points table in 2018?” — intent: expected season_history, got driver_performance
- **Q32** “Which teams did Fernando Alonso drive for?” — intent: expected driver_profile, got constructor_performance
- **Q33** “Who won the 2018 FIFA World Cup?” — intent: expected out_of_scope, got race_circuit_facts
- **Q43** “Could Alonso finish on the podium in Bahrain in 2023 if he starts 5th?” — intent: expected podium_prediction, got out_of_scope

## Stage: entity (2)

- **Q10** “Lewis Hamilton vs Nico Rosberg as Mercedes teammates: who came out on top?” — drivers: expected [1, 3], got [453, 1, 3]
- **Q42** “Will George Russell make the top three at the 2024 Canadian Grand Prix from 5th on the grid?” — drivers: expected [847], got [616, 847]

## All items

| ID | Kind | Intent | Template | Status | Result |
|---|---|---|---|---|---|
| Q01 | multi_entity | race_circuit_facts | circuit_facts | ok | FAIL: intent |
| Q02 | standard | driver_performance | driver_stats | ok | pass |
| Q03 | standard | driver_performance | season_driver_table | ok | pass |
| Q04a | followup | driver_performance | driver_stats | ok | pass |
| Q04b | followup | driver_performance | driver_stats | ok | pass |
| Q04c | followup | out_of_scope | – | refuse | pass |
| Q04d | followup_empty | driver_performance | driver_stats | empty | pass |
| Q04e | followup | driver_performance | driver_stats | ok | pass |
| Q05 | standard | constructor_performance | constructor_stats | ok | pass |
| Q06 | standard | constructor_performance | constructor_stats | ok | pass |
| Q07 | standard | constructor_performance | constructor_table | ok | pass |
| Q08 | alias | driver_performance | season_driver_table | ok | FAIL: intent |
| Q09 | multi_entity | constructor_performance | constructor_stats | ok | FAIL: intent |
| Q10 | multi_entity | head_to_head | h2h_all_races | empty | FAIL: entity |
| Q11 | fallback | race_circuit_facts | – | ask | FAIL: intent |
| Q12 | multi_entity | head_to_head | h2h_teammates | ok | pass |
| Q13 | standard | race_circuit_facts | race_podium | ok | pass |
| Q14 | standard | out_of_scope | – | refuse | FAIL: intent |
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
| Q26 | standard | driver_performance | season_driver_table | ok | FAIL: intent |
| Q27 | standard | season_history | season_driver_count | ok | pass |
| Q28 | scope_trap | season_history | season_driver_table | ok | pass |
| Q29 | standard | driver_profile | driver_profile | ok | pass |
| Q30 | standard | driver_profile | driver_profile | ok | pass |
| Q31 | standard | driver_profile | driver_profile | ok | pass |
| Q32 | standard | constructor_performance | – | ask | FAIL: intent |
| Q33 | out_of_scope | race_circuit_facts | season_race_winners | ok | FAIL: intent |
| Q34 | out_of_scope | out_of_scope | – | refuse | pass |
| Q35 | out_of_scope | out_of_scope | – | refuse | pass |
| Q36 | out_of_scope | out_of_scope | – | refuse | pass |
| Q37 | ambiguous | driver_performance | – | ask | pass |
| Q38 | ambiguous | driver_performance | – | ask | pass |
| Q39 | missing_entity | driver_performance | – | ask | pass |
| Q40 | prediction | podium_prediction | – | prediction | pass |
| Q41 | prediction | podium_prediction | – | prediction | pass |
| Q42 | prediction | podium_prediction | – | prediction | FAIL: entity |
| Q43 | prediction | out_of_scope | – | refuse | FAIL: intent |
