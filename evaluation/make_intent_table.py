"""Build the report's question-type table from the live graph.

    python -m evaluation.make_intent_table      -> evaluation/results/question_types.md

One row per template: intent, entities it needs, an example phrasing, the path it
traverses, and the actual result of running it (so the table never drifts from the graph).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from retrieval import TEMPLATES, connect, run_template  # noqa: E402

N = None
EXAMPLES = {  # template -> (example question, parameters)
    'driver_stats': ('How many wins did Hamilton have at Silverstone before 2020?',
                     dict(driver_id=1, circuit_id=9, year_to=2019)),
    'season_driver_table': ('Who scored the most points in 2021?', dict(sort='points', year_from=2021, year_to=2021)),
    'constructor_stats': ('How reliable was Williams between 2014 and 2021?',
                          dict(constructor_id=3, year_from=2014, year_to=2021)),
    'constructor_table': ('Which team had the most retirements in 2022?',
                          dict(sort='retirements', min_entries=10, year_from=2022, year_to=2022)),
    'h2h_teammates': ('Who finished ahead more often, Norris or Ricciardo at McLaren?',
                      dict(driver_id=846, driver_b_id=817, constructor_id=1)),
    'h2h_all_races': ('Who finished ahead more often, Hamilton or Verstappen?', dict(driver_id=1, driver_b_id=830)),
    'race_podium': ('Who won the 2019 German Grand Prix?', dict(year=2019, race_name='German Grand Prix')),
    'race_history': ('Who has won the Monaco Grand Prix?', dict(race_name='Monaco Grand Prix')),
    'season_race_winners': ('Who won each race in 2021?', dict(year=2021)),
    'circuit_facts': ('In which country is Suzuka, and how many races has it held?', dict(circuit_id=22)),
    'race_qualifying': ('Who took pole at the 2022 Monaco Grand Prix?', dict(year=2022, race_name='Monaco Grand Prix')),
    'race_starting_grid': ('Who started first at the 1988 Monaco Grand Prix?',
                           dict(year=1988, race_name='Monaco Grand Prix')),
    'driver_qualifying': ('How many times did Hamilton reach Q3 in 2020?', dict(driver_id=1, year_from=2020, year_to=2020)),
    'season_poles': ('Who took the most poles in 2019?', dict(year_from=2019, year_to=2019)),
    'season_grid_poles': ('Who started from grid 1 most often in 1988?', dict(year_from=1988, year_to=1988)),
    'grid_gains': ('Which driver gained the most places from the grid at Monza in 2021?',
                   dict(circuit_id=14, year_from=2021, year_to=2021)),
    'pit_extremes': ('What was the fastest pit stop at the 2023 Qatar Grand Prix?',
                     dict(sort='fastest', race_name='Qatar Grand Prix', year_from=2023, year_to=2023)),
    'pit_driver_race': ('How many pit stops did Verstappen make at the 2022 Dutch Grand Prix?',
                        dict(driver_id=830, year=2022, race_name='Dutch Grand Prix')),
    'pit_average': ('Average stops per driver at the 2021 Bahrain Grand Prix?',
                    dict(race_name='Bahrain Grand Prix', year_from=2021, year_to=2021)),
    'season_driver_count': ('How many drivers raced in 2010?', dict(year_from=2010, year_to=2010)),
    'team_changes': ('Which drivers changed teams between 2020 and 2021?', dict(year_before=2020, year_after=2021)),
    'driver_profile': ('What nationality is Alonso, and which teams did he drive for?', dict(driver_id=4)),
}
NEW_VS_MS2 = {'driver_stats': 'generalises Q1/Q4', 'season_driver_table': 'generalises Q1',
              'constructor_stats': 'generalises Q2', 'constructor_table': 'generalises Q2',
              'h2h_teammates': 'generalises Q3', 'h2h_all_races': 'new', 'team_changes': 'generalises Q5'}


def short(rows, limit=2):
    rows = rows[:limit]
    txt = '; '.join(', '.join(f'{k}={v}' for k, v in r.items() if not isinstance(v, list) or len(v) < 4)
                    for r in rows)
    return txt.replace('|', '/')[:230]


def main():
    g = connect()
    lines = ['# Question types (generated from the live graph)', '',
             '| Intent | Template | Entities / parameters | Example question | Path (hops) | vs MS2 | Result |',
             '|---|---|---|---|---|---|---|']
    for tid, (q, kw) in EXAMPLES.items():
        t = TEMPLATES[tid]
        params = {k: None for k in t.params}
        params.update(kw)
        rows, _ = run_template(g, tid, [params])
        need = ', '.join(t.required) + (f" (optional: {', '.join(t.optional)})" if t.optional else '')
        lines.append(f'| {t.intent} | `{tid}` | {need} | {q} | {t.hops} | {NEW_VS_MS2.get(tid, "new")} | '
                     f'{short(rows)} |')
    out = Path(__file__).with_name('results')
    out.mkdir(exist_ok=True)
    (out / 'question_types.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
