"""Exhaustive sweep: run the templates for EVERY race / circuit / driver / constructor / season
and compare each result with the independent pandas reference.

    F1_DATA_PATH=data/ python -m tests.sweep_templates          (uses Neo4j via config.txt)

Slower than the unit tests (thousands of queries); prints a mismatch report per template.
"""
from __future__ import annotations

import sys
import time
from collections import defaultdict
from itertools import combinations

import pandas as pd

from retrieval import TEMPLATES, connect, run_template
from tests import reference_m3 as ref


def P(tid, **kw):
    params = {k: None for k in TEMPLATES[tid].params}
    params.update(kw)
    return params


def num(v):
    return None if v is None else round(float(v), 3)


def main() -> int:
    g = connect()
    t = ref.tables()
    res, q, p, races = t['res'], t['q'], t['p'], t['races']
    stats = defaultdict(lambda: [0, 0])          # template -> [checked, mismatches]
    examples = defaultdict(list)

    def check(tid, ok, info):
        stats[tid][0] += 1
        if not ok:
            stats[tid][1] += 1
            if len(examples[tid]) < 3:
                examples[tid].append(info)

    def run(tid, **kw):
        return run_template(g, tid, [P(tid, **kw)])[0]

    started = time.time()
    # every race: podium, pole (1994+), grid gains, pit fastest/slowest/average (2011+)
    for _, r in races.iterrows():
        year, name = int(r['year']), r['name']
        rows = run('race_podium', year=year, race_name=name)
        check('race_podium', sorted((int(x['Position']), x['Driver']) for x in rows) == ref.race_podium(year, name),
              (year, name))
        gg = run('grid_gains', year_from=year, year_to=year, race_name=name)
        exp = ref.grid_gains_top(year, race_name=name)
        check('grid_gains', (exp is None and not gg) or (gg and int(gg[0]['Places_Gained']) == exp), (year, name))
        if year >= 1994:
            rows = run('race_qualifying', year=year, race_name=name)
            check('race_qualifying', sorted(x['Driver'] for x in rows if x['Qualifying_Position'] == 1)
                  == ref.race_pole(year, name), (year, name))
        if year >= 2011:
            for sort in ('fastest', 'slowest'):
                rows = run('pit_extremes', sort=sort, year_from=year, year_to=year, race_name=name)
                exp = ref.pit_extreme(sort, year, name)
                check('pit_extremes', (exp is None and not rows) or (rows and num(rows[0]['Duration_Seconds']) == exp),
                      (year, name, sort))
            rows = run('pit_average', year_from=year, year_to=year, race_name=name)
            exp = ref.pit_average(year, name)
            check('pit_average', (exp is None and not rows) or (rows and all(
                num(rows[0][k]) == num(v) for k, v in exp.items())), (year, name))
    print(f'races done ({time.time() - started:.0f}s)', flush=True)

    # every circuit
    for cid in t['circuits']['circuitId']:
        row = run('circuit_facts', circuit_id=int(cid))[0]
        check('circuit_facts', int(row['Races_Held']) == ref.circuit_races(int(cid)), cid)

    # every driver: career stats, qualifying record, profile entries
    for did in t['drivers']['driverId']:
        did = int(did)
        exp = ref.driver_stats(did)
        rows = run('driver_stats', driver_id=did)
        check('driver_stats', (exp is None and not rows) or (rows and all(
            v is None or num(rows[0][k]) == num(v) for k, v in exp.items())), did)
        exp = ref.driver_qualifying(did)
        rows = run('driver_qualifying', driver_id=did)
        if exp['Qualifying_Sessions'] or rows:
            check('driver_qualifying', bool(rows) and all(num(rows[0][k]) == num(v) for k, v in exp.items()), did)
        rows = run('driver_profile', driver_id=did)
        n = int((res['driverId'] == did).sum())
        check('driver_profile', rows and num(rows[0]['Race_Entries'] or 0) == n, did)
    print(f'drivers done ({time.time() - started:.0f}s)', flush=True)

    # every constructor (career) + every constructor-season since 2000
    for cid in t['constructors']['constructorId']:
        cid = int(cid)
        exp = ref.constructor_stats(cid)
        rows = run('constructor_stats', constructor_id=cid)
        check('constructor_stats', (exp is None and not rows) or (rows and all(
            num(rows[0][k]) == num(v) for k, v in exp.items())), cid)
    for (cid, y), _ in res[res['year'] >= 2000].groupby(['constructorId', 'year']):
        exp = ref.constructor_stats(int(cid), int(y), int(y))
        rows = run('constructor_stats', constructor_id=int(cid), year_from=int(y), year_to=int(y))
        check('constructor_stats', rows and all(num(rows[0][k]) == num(v) for k, v in exp.items()), (cid, y))

    # every season: tables, counts, winners, poles, team changes with the next season
    for y in sorted(races['year'].unique()):
        y = int(y)
        for sort in ('points', 'wins', 'podiums'):
            rows = run('season_driver_table', sort=sort, year_from=y, year_to=y)
            exp = ref.season_driver_table(sort, y, y)
            key = {'wins': 'Wins', 'podiums': 'Podiums'}.get(sort, 'Points')
            check('season_driver_table', [num(r[key]) for r in rows] == [num(r[key]) for r in exp], (y, sort))
        row = run('season_driver_count', year_from=y, year_to=y)[0]
        check('season_driver_count', all(int(row[k]) == v for k, v in ref.season_driver_count(y).items()), y)
        rows = run('season_race_winners', year=y)
        exp = res[(res['year'] == y) & (res['position'] == 1)]
        check('season_race_winners', sorted(r['Winner'] for r in rows) == sorted(exp['Driver']), y)
        if y >= 1994:
            rows = run('season_poles', year_from=y, year_to=y)
            exp = ref.season_poles(y, y)
            check('season_poles', [(r['Driver'], int(r['Poles'])) for r in rows] ==
                  [(r['Driver'], r['Poles']) for r in exp], y)
        if y < int(races['year'].max()):
            rows = run('team_changes', year_before=y, year_after=y + 1)
            both, names = ref.team_changes(y, y + 1)
            check('team_changes', rows and int(rows[0]['Drivers_In_Both_Seasons']) == both and
                  sorted(r['Driver'] for r in rows if r['Driver']) == names[:40], (y, y + 1))
    print(f'seasons done ({time.time() - started:.0f}s)', flush=True)

    # every Grand Prix name: editions in the graph
    for name, grp in races.groupby('name'):
        rows = run('race_history', race_name=name)
        winners = res[(res['name'] == name) & (res['position'] == 1)]['raceId'].nunique()
        check('race_history', (winners == 0 and not rows) or (rows and int(rows[0]['Editions_In_Graph']) == winners), name)

    # every teammate pair 2010–2024 (head-to-head), plus the all-races variant
    pairs = set()
    for (rid, cid), grp in res[res['year'] >= 2010].groupby(['raceId', 'constructorId']):
        for a, b in combinations(sorted(grp['driverId'].unique()), 2):
            pairs.add((int(a), int(b)))
    for a, b in sorted(pairs):
        exp = ref.h2h(a, b)
        rows = run('h2h_teammates', driver_id=a, driver_b_id=b)
        tot = [r for r in rows if r['Constructor'].startswith('ALL')]
        check('h2h_teammates', tot and all(num(tot[0][k]) == num(v) for k, v in exp.items()), (a, b))
        exp = ref.h2h(a, b, teammates=False)
        rows = run('h2h_all_races', driver_id=a, driver_b_id=b)
        check('h2h_all_races', rows and all(num(rows[0][k]) == num(v) for k, v in exp.items()), (a, b))

    # pre-race facts: 400 random (driver, race) entries since 2003
    sample = res[res['year'] >= 2003].sample(400, random_state=11)
    for _, r in sample.iterrows():
        d = str(pd.Timestamp(r['date']).date())
        exp = ref.pre_driver_at_circuit(int(r['driverId']), int(r['circuitId']), d)
        rows = run('pre_driver_at_circuit', driver_id=int(r['driverId']), circuit_id=int(r['circuitId']), before_date=d)
        check('pre_driver_at_circuit', (exp is None and not rows) or (rows and all(
            num(rows[0][k]) == num(v) for k, v in exp.items())), (r['driverId'], r['raceId']))

    # templates not covered above
    for y in sorted(races['year'].unique()):
        y = int(y)
        rr = res[res['year'] == y]
        for sort, col in (('points', 'points'), ('wins', 'win')):
            g2 = rr.groupby('Constructor')[col].sum().sort_values(ascending=False)
            rows = run('constructor_table', sort=sort, min_entries=1, year_from=y, year_to=y)
            check('constructor_table', rows and num(rows[0]['Points' if sort == 'points' else 'Wins']) == num(g2.iloc[0]),
                  (y, sort))
        if y < 1994:
            g2 = rr[rr['grid'] == 1].groupby('Driver').size()
            rows = run('season_grid_poles', year_from=y, year_to=y)
            check('season_grid_poles', (g2.empty and not rows) or (rows and int(rows[0]['Starts_From_Grid_1']) == g2.max()), y)
    for _, r in races[races['year'] < 1994].iterrows():
        rows = run('race_starting_grid', year=int(r['year']), race_name=r['name'])
        exp = sorted(res[(res['raceId'] == r['raceId']) & (res['grid'] == 1)]['Driver'])
        check('race_starting_grid', sorted(x['Driver'] for x in rows if x['Grid_Position'] == 1) == exp, r['raceId'])
    for (rid, did), grp in list(p.groupby(['raceId', 'driverId']))[::7]:            # every 7th (driver, race)
        race = races.set_index('raceId').loc[rid]
        rows = run('pit_driver_race', driver_id=int(did), year=int(race['year']), race_name=race['name'])
        check('pit_driver_race', rows and int(rows[0]['Total_Stops_In_Race']) == len(grp) and
              [int(x['Lap']) for x in rows] == list(grp.sort_values('stop')['lap'].astype(int)), (rid, did))
    for _, r in sample.head(200).iterrows():
        d = pd.Timestamp(r['date'])
        before = res[(res['date'] < d)]
        mine = before[(before['driverId'] == r['driverId']) & (before['year'] == r['year'])]
        rows = run('pre_driver_season', driver_id=int(r['driverId']), year=int(r['year']), before_date=str(d.date()))
        check('pre_driver_season', (mine.empty and not rows) or (rows and int(rows[0]['Races_Earlier_This_Season'])
              == mine['raceId'].nunique() and num(rows[0]['Points_Earlier_This_Season']) == num(mine['points'].sum())),
              (r['driverId'], r['raceId']))
        team = before[(before['constructorId'] == r['constructorId']) & (before['year'] >= r['year'] - 1)]
        rows = run('pre_constructor_reliability', constructor_id=int(r['constructorId']), year=int(r['year']),
                   before_date=str(d.date()))
        check('pre_constructor_reliability', (team.empty and not rows) or (rows and int(rows[0]['Team_Entries_Since_Last_Season'])
              == len(team) and int(rows[0]['Team_Classified_Finishes']) == int(team['classified'].sum())),
              (r['constructorId'], r['raceId']))

    total = sum(s[0] for s in stats.values())
    bad = sum(s[1] for s in stats.values())
    print(f'\n{"template":24s} {"checked":>8s} {"mismatch":>9s}')
    for tid, (n, m) in sorted(stats.items()):
        print(f'{tid:24s} {n:8d} {m:9d}  {examples[tid] if m else ""}')
    print(f'TOTAL {total} checks, {bad} mismatches, {time.time() - started:.0f}s')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
