# Explanation cases

| Case | Driver / race | Probability | Predicted | Actual | Top push up | Top push down | Defaults | Fidelity | Causal wording |
|---|---|---|---|---|---|---|---|---|---|
| E1 | Charles Leclerc, 2024 Monaco Grand Prix | 95.0% | Podium | 1 | Starting grid position (+22.2) | – | none | 1.00 | False |
| E2 | Alexander Albon, 2023 Canadian Grand Prix | 2.2% | No podium | 7 | – | Driver's average finish, last 3 races (-4.8) | none | 1.00 | False |
| E3 | Lando Norris, 2024 Miami Grand Prix | 73.8% | No podium | 1 | Qualifying position (+15.5) | – | none | 1.00 | False |
| E4 | Max Verstappen, 2023 Saudi Arabian Grand Prix | 78.6% | No podium | 2 | Team's podium rate per car, last 5 races (+16.4) | Qualifying position (-3.6) | none | 1.00 | False |
| E5 | Fernando Alonso, 2023 Bahrain Grand Prix | 50.8% | No podium | 3 | Qualifying position (+19.2) | Driver's podium rate, last 5 races (-3.2) | rank_before (n/a) | 1.00 | False |
| E6 | Pierre Gasly, 2022 Belgian Grand Prix | 1.4% | No podium | 9 | – | Qualifying position (-7.0) | none | 1.00 | False |
| E7 | Charles Leclerc, 2025 Monaco Grand Prix | 90.4% | Podium | not in data | Starting grid position (+26.1) | Points as a share of the leader's (-3.7) | quali_gap_pct, pit_lane_start, rank_before, points_share_before | 1.00 | False |

## Explanations

**E1** — clear predicted podium (from pole, strong form)

> The model gives Charles Leclerc a podium probability of 95.0% for the 2024 Monaco Grand Prix (decision threshold 79.0%), so it predicts: Podium. Pushed the estimate up: Starting grid position = 1 (+22.2 pts); Qualifying position = 1 (+16.4 pts); Team's podium rate per car, last 5 races = 0.5 (+8.7 pts). These are what the model relies on for this estimate, not causes of a podium.

**E2** — clear predicted non-podium (midfield team)

> The model gives Alexander Albon a podium probability of 2.2% for the 2023 Canadian Grand Prix (decision threshold 79.0%), so it predicts: No podium. Pushed it down: Driver's average finish, last 3 races = 14.67 (-4.8 pts); Qualifying position = 10 (-4.4 pts); Team's podium rate per car, last 5 races = 0.0 (-3.2 pts). These are what the model relies on for this estimate, not causes of a podium.

**E3** — assignment example; the model says no podium but Norris won (a miss to discuss honestly)

> The model gives Lando Norris a podium probability of 73.8% for the 2024 Miami Grand Prix (decision threshold 79.0%), so it predicts: No podium. Pushed the estimate up: Qualifying position = 5 (+15.5 pts); Driver's podium rate, last 5 races = 0.4 (+9.9 pts); Team's podium rate per car, last 5 races = 0.2 (+5.9 pts). These are what the model relies on for this estimate, not causes of a podium.

**E4** — borderline: probability right at the threshold; form pushes up, P15 start pushes down (M1's local-explanation row)

> The model gives Max Verstappen a podium probability of 78.6% for the 2023 Saudi Arabian Grand Prix (decision threshold 79.0%), so it predicts: No podium. Pushed the estimate up: Team's podium rate per car, last 5 races = 0.7 (+16.4 pts); Driver's podium rate, last 5 races = 0.8 (+10.8 pts); Points as a share of the leader's = 1.0 (+9.9 pts). Pushed it down: Qualifying position = 15 (-3.6 pts); Starting grid position = 15 (-2.4 pts). These are what the model relies on for this estimate, not causes of a podium.

**E5** — round 1: no standings yet, so championship position uses the default (gray)

> The model gives Fernando Alonso a podium probability of 50.8% for the 2023 Bahrain Grand Prix (decision threshold 79.0%), so it predicts: No podium. Pushed the estimate up: Qualifying position = 5 (+19.2 pts); Gap to the fastest Q1 lap = 0.18 (+6.2 pts); Championship position before the race = not available before this race (+3.3 pts). Pushed it down: Driver's podium rate, last 5 races = 0.0 (-3.2 pts); Team's podium rate per car, last 5 races = 0.0 (-1.2 pts). These are what the model relies on for this estimate, not causes of a podium. Not available before this race (handled as missing, as in training): Championship position before the race.

**E6** — pit-lane start (grid = last slot, as in M1)

> The model gives Pierre Gasly a podium probability of 1.4% for the 2022 Belgian Grand Prix (decision threshold 79.0%), so it predicts: No podium. Pushed it down: Qualifying position = 12 (-7.0 pts); Starting grid position = 20 (-2.6 pts); Team's podium rate per car, last 5 races = 0.0 (-2.6 pts). These are what the model relies on for this estimate, not causes of a podium.

**E7** — race not in the data (2025): form from the latest races, grid from the message, the rest as gray defaults

> The model gives Charles Leclerc a podium probability of 90.4% for the 2025 Monaco Grand Prix (decision threshold 79.0%), so it predicts: Podium. Pushed the estimate up: Starting grid position = 1 (+26.1 pts); Qualifying position = 1 (+21.1 pts); Team's podium rate per car, last 5 races = 0.6 (+8.1 pts). Pushed it down: Points as a share of the leader's = 0.1 (-3.7 pts). These are what the model relies on for this estimate, not causes of a podium. Defaults were used for: Gap to the fastest Q1 lap, Starts from the pit lane, Championship position before the race, Points as a share of the leader's.

