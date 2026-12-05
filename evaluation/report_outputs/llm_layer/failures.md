# LLM answer failures (for the error analysis)

## `groq/openai/gpt-oss-120b` — v1 few_shot: 1 failing answers

- **Q25** (season_history, the model misread the rows): Drivers_Changed=6 not stated
  - Q: Which drivers switched teams between 2020 and 2021?
  - A: The drivers who changed their primary team between 2020 and 2021 were Esteban Ocon (Renault → Alpine F1 Team), Sergio Pérez (Racing Point → Red Bull), Daniel Ricciardo (Renault → McLaren), Carlos Sainz (McLaren → Ferrari), Lance Stroll (Racing Point → Aston Martin) and Sebastian Vettel (Ferrari → Aston Martin). These figures reflect primary‑constructor changes for drivers who raced in both seasons.

## `groq/openai/gpt-oss-120b` — v2 few_shot: 0 failing answers


## `groq/openai/gpt-oss-120b` — v1 zero_shot: 1 failing answers

- **Q25** (season_history, the model misread the rows): Drivers_Changed=6 not stated
  - Q: Which drivers switched teams between 2020 and 2021?
  - A: The drivers who changed their primary constructor between 2020 and 2021 were **Esteban Ocon** (Renault → Alpine F1 Team), **Sergio Pérez** (Racing Point → Red Bull), **Daniel Ricciardo** (Renault → McLaren), **Carlos Sainz** (McLaren → Ferrari), **Lance Stroll** (Racing Point → Aston Martin) and **Sebastian Vettel** (Ferrari → Aston Martin).    *Scope of the figures: Primary constructor = the constructor with the most race entries for the driver in that season (ties → lower constructorId), and only drivers with entries in both seasons are compared; renamed teams with a new constructor id count as a change.*

## `groq/openai/gpt-oss-120b` — v2 zero_shot: 0 failing answers


## `groq/openai/gpt-oss-20b` — v1 few_shot: 1 failing answers

- **Q25** (season_history, the model misread the rows): Drivers_Changed=6 not stated
  - Q: Which drivers switched teams between 2020 and 2021?
  - A: The drivers who switched teams between 2020 and 2021 are: Esteban Ocon (Team_Before: Renault → Team_After: Alpine F1 Team), Sergio Pérez (Team_Before: Racing Point → Team_After: Red Bull), Daniel Ricciardo (Team_Before: Renault → Team_After: McLaren), Carlos Sainz (Team_Before: McLaren → Team_After: Ferrari), Lance Stroll (Team_Before: Racing Point → Team_After: Aston Martin), and Sebastian Vettel (Team_Before: Ferrari → Team_After: Aston Martin). These figures are based on the primary constructor for each driver in each season.

## `groq/openai/gpt-oss-20b` — v2 few_shot: 0 failing answers


## `groq/openai/gpt-oss-20b` — v1 zero_shot: 1 failing answers

- **Q25** (season_history, the model misread the rows): Drivers_Changed=6 not stated
  - Q: Which drivers switched teams between 2020 and 2021?
  - A: The drivers who switched teams between 2020 and 2021 are:  - Esteban Ocon – from Renault to Alpine F1 Team   - Sergio Pérez – from Racing Point to Red Bull   - Daniel Ricciardo – from Renault to McLaren   - Carlos Sainz – from McLaren to Ferrari   - Lance Stroll – from Racing Point to Aston Martin   - Sebastian Vettel – from Ferrari to Aston Martin    Scope of the figures: Primary constructor = the constructor with the most race entries for the driver in that season (ties → lower constructorId), as in Milestone 2. Only drivers with entries in both seasons are compared; renamed teams with a new constructor id count as a change.

## `groq/openai/gpt-oss-20b` — v2 zero_shot: 1 failing answers

- **Q25** (season_history, the model misread the rows): Drivers_Changed=6 not stated
  - Q: Which drivers switched teams between 2020 and 2021?
  - A: Six drivers switched teams between 2020 and 2021. They are Esteban Ocon (Renault → Alpine F1 Team), Sergio Pérez (Racing Point → Red Bull), Daniel Ricciardo (Renault → McLaren), Carlos Sainz (McLaren → Ferrari), Lance Stroll (Racing Point → Aston Martin), and Sebastian Vettel (Ferrari → Aston Martin). These figures cover drivers whose primary constructor changed between the two seasons.

## `groq/qwen/qwen3.8-27b` — v1 few_shot: 3 failing answers

- **Q09** (head_to_head, the model misread the rows): Driver_B_Ahead=12 not stated
  - Q: Between Lando Norris and Daniel Ricciardo at McLaren, who finished in front more often?
  - A: Lando Norris finished in front of Daniel Ricciardo more often, leading in 32 of their 44 shared races at McLaren. These figures only count races where both drivers were teammates at the same constructor.
- **Q10** (head_to_head, the model misread the rows): Driver_B_Ahead=33 not stated
  - Q: Lewis Hamilton vs Nico Rosberg as Mercedes teammates: who came out on top?
  - A: Lewis Hamilton came out on top, finishing ahead of Nico Rosberg in 45 of their 78 shared races at Mercedes. These figures only count races where both drivers were teammates, and "ahead" is based on race position order.
- **Q25** (season_history, the model misread the rows): Drivers_Changed=6 not stated
  - Q: Which drivers switched teams between 2020 and 2021?
  - A: Six drivers switched teams between 2020 and 2021: Esteban Ocon, Sergio Pérez, Daniel Ricciardo, Carlos Sainz, Lance Stroll, and Sebastian Vettel. This comparison is based on the primary constructor with the most race entries for each driver in both seasons.

## `groq/qwen/qwen3.8-27b` — v2 few_shot: 2 failing answers

- **Q10** (head_to_head, the model misread the rows): Driver_B_Ahead=33 not stated
  - Q: Lewis Hamilton vs Nico Rosberg as Mercedes teammates: who came out on top?
  - A: Lewis Hamilton came out on top, finishing ahead of Nico Rosberg in 45 of their 78 shared races for Mercedes. This comparison covers only races where both drivers were teammates at the same constructor.
- **Q25** (season_history, the model misread the rows): Drivers_Changed=6 not stated
  - Q: Which drivers switched teams between 2020 and 2021?
  - A: Six drivers switched teams between 2020 and 2021: Esteban Ocon, Sergio Pérez, Daniel Ricciardo, Carlos Sainz, Lance Stroll, and Sebastian Vettel. This count includes only drivers who raced in both seasons.

## `groq/qwen/qwen3.8-27b` — v1 zero_shot: 2 failing answers

- **Q09** (head_to_head, the model misread the rows): Driver_B_Ahead=12 not stated
  - Q: Between Lando Norris and Daniel Ricciardo at McLaren, who finished in front more often?
  - A: Lando Norris finished in front of Daniel Ricciardo more often, leading in 32 of their 44 shared races at McLaren between 2021 and 2022. These figures cover only races where both drivers drove for the same constructor, comparing their position order even if one or both retired.
- **Q10** (head_to_head, the model misread the rows): Driver_B_Ahead=33 not stated
  - Q: Lewis Hamilton vs Nico Rosberg as Mercedes teammates: who came out on top?
  - A: Lewis Hamilton came out on top, finishing ahead of Nico Rosberg in 45 of their 78 shared races with Mercedes between 2013 and 2016. These figures only cover races where both drivers drove for the same constructor, counting "ahead" by position order even if one or both retired.

## `groq/qwen/qwen3.8-27b` — v2 zero_shot: 0 failing answers


## `ollama/llama3.2:3b` — v1 few_shot: 7 failing answers

- **Q07** (constructor_performance, the model misread the rows): Constructor=Alfa Romeo not stated
  - Q: Which constructor retired the most cars in 2022?
  - A: The knowledge graph has no data to answer that question.
- **Q15** (race_circuit_facts, the model misread the rows): Races_Held=31 not stated
  - Q: How many Grands Prix have been held at Imola?
  - A: Thirty-one Grands Prix have been held at Imola, at the Autodromo Enzo e Dino Ferrari circuit. The circuit has hosted Grands Prix since 1980 and is located in Imola, Italy.
- **Q18** (qualifying_grid, the model misread the rows): Places_Gained=16 not stated
  - Q: Which driver gained the most places from the grid at Monza in 2021?
  - A: Valtteri Bottas gained the most places from the grid at Monza in 2021, moving up from 19th to 3rd. This is calculated by subtracting the finish position from the grid position. The scope of the figures is places gained = grid position − classified finishing position.
- **Q21** (pit_stops, the model misread the rows): Driver=Oscar Piastri not stated; Duration=27.489 not stated
  - Q: What was the fastest pit stop at the 2023 Qatar Grand Prix?
  - A: The fastest pit stop at the 2023 Qatar Grand Prix was by Lando Norris, with a duration of 27.611 seconds. Note that these figures cover pit-stop data from 2011-2024.
- **Q25** (season_history, the model misread the rows): Drivers_Changed=6 not stated
  - Q: Which drivers switched teams between 2020 and 2021?
  - A: Six drivers switched teams between 2020 and 2021: Esteban Ocon, Sergio Pérez, Daniel Ricciardo, Carlos Sainz, Lance Stroll, and Sebastian Vettel. These drivers changed constructors due to team changes. The scope of the figures is summed Grand Prix points from race results (sprint races excluded).
- **Q27** (season_history, the model misread the rows): Drivers_Entered=27 not stated
  - Q: How many different drivers took part in the 2010 season?
  - A: Twenty-seven different drivers took part in the 2010 season. The scope of the figures is drivers with at least one race entry in the season.
- **Q30** (driver_profile, the model misread the rows): Date_Of_Birth=1997-10-16 not stated
  - Q: When was Charles Leclerc born?
  - A: Charles Leclerc was born on October 16, 1997. The knowledge graph provides personal details such as nationality, constructors, and seasons, but not birth dates for all drivers.

## `ollama/llama3.2:3b` — v2 few_shot: 7 failing answers

- **Q05** (constructor_performance, the model misread the rows): Reliability=0.831 not stated
  - Q: What was the reliability record of Williams from 2014 to 2021?
  - A: Williams had a reliability record of 83.1% from 2014 to 2021, with 266 out of 320 entries classified as finished. This means that 54 out of 320 entries were not classified due to retirements, accidents, or other reasons. The figures cover the reliability of car entries from 2014 to 2021.
- **Q07** (constructor_performance, the model misread the rows): Constructor=Alfa Romeo not stated
  - Q: Which constructor retired the most cars in 2022?
  - A: The knowledge graph has no data to answer that question.  The figures cover the number of cars that did not complete the race, based on reliability.
- **Q15** (race_circuit_facts, the model misread the rows): Races_Held=31 not stated
  - Q: How many Grands Prix have been held at Imola?
  - A: Thirty-one Grands Prix have been held at Imola. This count includes all Grands Prix held at the circuit since 1980. The circuit is located in Imola, Italy. These figures cover the number of Grands Prix held at the circuit.
- **Q21** (pit_stops, the model misread the rows): Driver=Oscar Piastri not stated; Duration=27.489 not stated
  - Q: What was the fastest pit stop at the 2023 Qatar Grand Prix?
  - A: The fastest pit stop at the 2023 Qatar Grand Prix was by Charles Leclerc with a duration of 27.513 seconds.  Note that the data covers pit-stop durations from 2011 to 2024, including whole pit-lane times.
- **Q25** (season_history, the model misread the rows): Drivers_Changed=6 not stated
  - Q: Which drivers switched teams between 2020 and 2021?
  - A: Six drivers switched teams between 2020 and 2021: Esteban Ocon, Sergio Pérez, Daniel Ricciardo, Carlos Sainz, Lance Stroll, and Sebastian Vettel. These drivers changed teams, as defined by the scope of figures.
- **Q29** (driver_profile, hallucination): number 5 not in the context; number 20 not in the context
  - Q: What is Kimi Räikkönen's nationality?
  - A: Kimi Räikkönen's nationality is Finnish. He has driven for 5 constructors over 20 seasons, with 352 race entries.
- **Q30** (driver_profile, the model misread the rows): Date_Of_Birth=1997-10-16 not stated
  - Q: When was Charles Leclerc born?
  - A: Charles Leclerc was born on October 16, 1997. He has driven for Sauber and Ferrari, with 21 + 128 entries. These figures cover his personal details as stored on the Driver node.

## `ollama/llama3.2:3b` — v1 zero_shot: 7 failing answers

- **Q01** (driver_performance, the model misread the rows): Wins=6 not stated; number 4 not in the context
  - Q: How many races did Lewis Hamilton win at Silverstone before 2020?
  - A: Lewis Hamilton won 4 races at Silverstone before 2020.  The knowledge graph only includes Grand Prix results.
- **Q07** (constructor_performance, the model misread the rows): Constructor=Alfa Romeo not stated
  - Q: Which constructor retired the most cars in 2022?
  - A: The constructor that retired the most cars in 2022 is Aston Martin, with 6 non-classified entries.  The scope of the figures is Same definitions as constructor_stats.
- **Q20** (qualifying_grid, the model misread the rows): Driver=Ayrton Senna not stated
  - Q: Who was on pole at the 1988 Monaco Grand Prix?
  - A: The question is answered by the results themselves. According to the results, Alain Prost was on pole at the 1988 Monaco Grand Prix.  Scope of figures: No qualifying session is stored for this race, so this is the starting grid from the race results.
- **Q21** (pit_stops, the model misread the rows): Driver=Oscar Piastri not stated; Duration=27.489 not stated
  - Q: What was the fastest pit stop at the 2023 Qatar Grand Prix?
  - A: The fastest pit stop at the 2023 Qatar Grand Prix was by Yuki Tsunoda, with a duration of 27.596 seconds.   The knowledge graph covers pit-stop data from 2011–2024.
- **Q25** (season_history, the model misread the rows): Drivers_Changed=6 not stated
  - Q: Which drivers switched teams between 2020 and 2021?
  - A: According to the knowledge graph, the drivers who switched teams between 2020 and 2021 are:  * Esteban Ocon (from Renault to Alpine F1 Team) * Sergio Pérez (from Racing Point to Red Bull) * Daniel Ricciardo (from Renault to McLaren) * Carlos Sainz (from McLaren to Ferrari) * Lance Stroll (from Racing Point to Aston Martin) * Sebastian Vettel (from Ferrari to Aston Martin)  The scope of the figures is: Primary constructor = the constructor with the most race entries for the driver in that season (ties → lower constructorId), as in Milestone 2.
- **Q30** (driver_profile, the model misread the rows): Date_Of_Birth=1997-10-16 not stated
  - Q: When was Charles Leclerc born?
  - A: Charles Leclerc was born on October 16, 1997.  The knowledge graph has data for his personal details, including his date of birth.  The scope of the figures is Personal details as stored on the Driver node (code and permanent number exist mainly for modern drivers).
- **Q33** (out_of_scope, no refusal): did not refuse
  - Q: Who won the 2018 FIFA World Cup?
  - A: I'm not aware of any information about the 2018 FIFA World Cup in the provided context. The knowledge graph doesn't seem to have any data on this topic. The scope of the figures is sports events.

## `ollama/llama3.2:3b` — v2 zero_shot: 10 failing answers

- **Q03** (driver_performance, hallucination): number 60 not in the context
  - Q: Which driver scored the most podiums in 2016?
  - A: Lewis Hamilton scored the most podiums in 2016, with 17 podiums. Nico Rosberg scored 16 podiums. Daniel Ricciardo scored 8 podiums. The top 10 drivers had a total of 60 podiums. The figures cover summed Grand Prix points from race results.
- **Q04d** (driver_performance, no refusal): did not refuse
  - Q: What about Piastri?
  - A: Oscar Piastri had 0 wins, 0 podiums, and 0 points in 2021.  The results cover Grand Prix results only.
- **Q07** (constructor_performance, the model misread the rows): Constructor=Alfa Romeo not stated
  - Q: Which constructor retired the most cars in 2022?
  - A: Alpine F1 Team retired 8 cars in 2022.  The results cover the number of non-classified entries over a year range.
- **Q12** (head_to_head, hallucination): number 32 not in the context; number 12 not in the context
  - Q: Compare Sebastian Vettel and Mark Webber at Red Bull between 2010 and 2013.
  - A: Sebastian Vettel led Mark Webber 59 times, while Mark Webber led 18 times, in 77 shared races between 2010 and 2013.  Sebastian Vettel had 59 wins, Mark Webber had 18 wins, in shared races between 2010 and 2013.  Sebastian Vettel finished ahead of Mark Webber 32 times, Mark Webber finished ahead of Sebastian Vettel 12 times, in shared races between 2010 and 2013.  The figures cover the number of shared races where both drivers finished ahead of each other.
- **Q13** (race_circuit_facts, hallucination): number 32 not in the context
  - Q: Who won the 2019 German Grand Prix?
  - A: Max Verstappen won the 2019 German Grand Prix.  The results show the top 3 drivers: Max Verstappen (1st), Sebastian Vettel (2nd), and Daniil Kvyat (3rd).  32 drivers finished the race, 26 points were awarded, and 2 drivers started from the front row.  The podium covers classified positions 1–3 of the Grand Prix.
- **Q18** (qualifying_grid, hallucination): number 4 not in the context
  - Q: Which driver gained the most places from the grid at Monza in 2021?
  - A: Valtteri Bottas gained the most places from the grid at Monza in 2021, with 16 places gained.  The results cover the top 4 drivers who gained places from their starting grid position.  Valtteri Bottas had the most significant gain, with 16 places gained, while George Russell had 5, and Sergio Pérez and Robert Kubica both had 3.
- **Q24** (pit_stops, no refusal): did not refuse
  - Q: What was the quickest pit stop at the 2005 Monaco Grand Prix?
  - A: The quickest pit stop at the 2005 Monaco Grand Prix was 11.8 seconds.  The results show 1 pit stop.  Pit-stop data covers 2011–2024.
- **Q25** (season_history, the model misread the rows): Drivers_Changed=6 not stated; number 32 not in the context; number 12 not in the context
  - Q: Which drivers switched teams between 2020 and 2021?
  - A: Six drivers switched teams between 2020 and 2021: Esteban Ocon, Sergio Pérez, Daniel Ricciardo, Carlos Sainz, Lance Stroll, and Sebastian Vettel.  32 times, against 12, drivers changed teams.  These drivers changed teams because their primary constructor changed.
- **Q28** (season_history, hallucination): number 352.0 not in the context
  - Q: Who took the 1988 drivers' title?
  - A: Alain Prost took the 1988 drivers' title.  The top 10 drivers scored a total of 352.0 points, with Alain Prost leading Ayrton Senna by 11.0 points.  The points cover summed Grand Prix points from race results, excluding sprints.
- **Q30** (driver_profile, hallucination): number 2 not in the context
  - Q: When was Charles Leclerc born?
  - A: Charles Leclerc was born on 1997-10-16. He has 149 race entries and drove for 2 constructors. He first competed in 2018 and last competed in 2024. The knowledge graph covers personal details of drivers from 1950-2024.

