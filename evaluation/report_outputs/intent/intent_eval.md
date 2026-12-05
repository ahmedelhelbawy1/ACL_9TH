# Intent comparison

Member 1's labelled set: 50 test questions + 20 hard questions, 10 intents. "unsure" counts as wrong.

| Classifier | Test | Hard | All | Unsure |
|---|---|---|---|---|
| rule | 50/50 (100%) | 8/20 (40%) | 58/70 (82.9%) | 0 |
| embedding | 38/50 (76%) | 11/20 (55%) | 49/70 (70.0%) | 9 |
| deployed | 44/50 (88%) | 11/20 (55%) | 55/70 (78.6%) | 5 |

## Mistakes: rule (12)

| Question | True | Predicted |
|---|---|---|
| How did Button score across the 2009 season? | driver_performance | out_of_scope |
| How many championship points did Lotus pick up in 2013? | constructor_performance | season_history |
| Who out-finished the other more, Webber or Vettel? | head_to_head | out_of_scope |
| Pit Rosberg against Hamilton in the races they shared. | head_to_head | pit_stops |
| Which country hosts the Hungaroring? | race_circuit_facts | out_of_scope |
| Who stood on the top step at the 2013 Korean Grand Prix? | race_circuit_facts | out_of_scope |
| Who started first at the 2014 Hungarian Grand Prix? | qualifying_grid | out_of_scope |
| How long was the quickest tyre change at the 2022 Miami Grand Prix? | pit_stops | out_of_scope |
| Which drivers got a new team for 2022 compared with 2021? | season_history | head_to_head |
| Could Norris end up in the top three at Silverstone starting from fourth? | podium_prediction | out_of_scope |
| What are the odds that Russell stands on the podium at the 2024 Canadian Grand Prix? | podium_prediction | race_circuit_facts |
| Who designs the Ferrari engine? | out_of_scope | constructor_performance |

## Mistakes: embedding (21)

| Question | True | Predicted |
|---|---|---|
| What's Vettel's mean finishing place in Singapore? | driver_performance | unsure |
| Tell me how many races Alonso won in 2005. | driver_performance | season_history |
| Name the winner of the 2015 Monaco Grand Prix. | race_circuit_facts | qualifying_grid |
| Where is the Interlagos track located? | race_circuit_facts | pit_stops |
| Who came first in the 2008 Brazilian GP? | race_circuit_facts | podium_prediction |
| At Suzuka in 2019, who climbed the most places from grid to flag? | qualifying_grid | race_circuit_facts |
| Who became world champion in 2007? | season_history | unsure |
| How likely is Sainz to finish top three at Monza from pole? | podium_prediction | qualifying_grid |
| What tyres will Ferrari use next season? | out_of_scope | season_history |
| How much money does Verstappen earn? | out_of_scope | unsure |
| Tell me a joke. | out_of_scope | unsure |
| What was the lap time of Hamilton at lap 30 in Monza 2018? | out_of_scope | qualifying_grid |
| How did Button score across the 2009 season? | driver_performance | season_history |
| Which country hosts the Hungaroring? | race_circuit_facts | unsure |
| Who stood on the top step at the 2013 Korean Grand Prix? | race_circuit_facts | unsure |
| Who started first at the 2014 Hungarian Grand Prix? | qualifying_grid | race_circuit_facts |
| Who spent the least time in the pits at Monza in 2020? | pit_stops | unsure |
| Who finished the 2011 season as champion? | season_history | unsure |
| Could Norris end up in the top three at Silverstone starting from fourth? | podium_prediction | driver_performance |
| Who designs the Ferrari engine? | out_of_scope | head_to_head |
| What is the best pizza in Rome? | out_of_scope | unsure |

## Mistakes: deployed (15)

| Question | True | Predicted |
|---|---|---|
| Tell me how many races Alonso won in 2005. | driver_performance | season_history |
| Name the winner of the 2015 Monaco Grand Prix. | race_circuit_facts | qualifying_grid |
| Where is the Interlagos track located? | race_circuit_facts | pit_stops |
| Who came first in the 2008 Brazilian GP? | race_circuit_facts | podium_prediction |
| At Suzuka in 2019, who climbed the most places from grid to flag? | qualifying_grid | race_circuit_facts |
| How likely is Sainz to finish top three at Monza from pole? | podium_prediction | qualifying_grid |
| How did Button score across the 2009 season? | driver_performance | season_history |
| Which country hosts the Hungaroring? | race_circuit_facts | unsure |
| Who stood on the top step at the 2013 Korean Grand Prix? | race_circuit_facts | unsure |
| Who started first at the 2014 Hungarian Grand Prix? | qualifying_grid | race_circuit_facts |
| Who spent the least time in the pits at Monza in 2020? | pit_stops | unsure |
| Who finished the 2011 season as champion? | season_history | unsure |
| Could Norris end up in the top three at Silverstone starting from fourth? | podium_prediction | driver_performance |
| Who designs the Ferrari engine? | out_of_scope | head_to_head |
| What is the best pizza in Rome? | out_of_scope | unsure |
