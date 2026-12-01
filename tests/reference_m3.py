"""Independent pandas implementations of the Cypher templates, computed straight from
the raw CSVs. Used by tests/test_templates.py to check every template against the
graph. The two implementations share no code, so agreement is meaningful.
"""
from __future__ import annotations

import os
from functools import lru_cache

import numpy as np
import pandas as pd

def rnd(x, nd):
    """Half-up rounding, like Cypher's round() (pandas/numpy round half to even)."""
    from decimal import ROUND_HALF_UP, Decimal
    return float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP))


NON_STARTS = {'Did not qualify', 'Did not prequalify', 'Withdrew', '107% Rule'}


@lru_cache(maxsize=1)
def tables(path: str | None = None) -> dict[str, pd.DataFrame]:
    path = path or os.environ.get('F1_DATA_PATH', 'data/')
    def read(name):
        # Same missing-value rule as MS2's importer: after stripping, '' and '\\N' are missing.
        df = pd.read_csv(os.path.join(path, name + '.csv'), dtype=str, keep_default_na=False)
        df = df.apply(lambda col: col.str.strip()).replace({'': pd.NA, '\\N': pd.NA})
        for col in df.columns:
            converted = pd.to_numeric(df[col], errors='coerce')
            if converted.notna().sum() == df[col].notna().sum():   # every present value is numeric
                df[col] = converted
        return df

    t = {n: read(n) for n in ['drivers', 'constructors', 'circuits', 'races', 'results',
                              'qualifying', 'pit_stops', 'status']}
    t['races']['date'] = pd.to_datetime(t['races']['date'])
    d = t['drivers']
    d['Driver'] = d['forename'] + ' ' + d['surname']
    res = (t['results']
           .merge(t['races'][['raceId', 'year', 'date', 'name', 'circuitId', 'round']], on='raceId')
           .merge(t['status'], on='statusId')
           .merge(d[['driverId', 'Driver']], on='driverId')
           .merge(t['constructors'][['constructorId', 'name']].rename(columns={'name': 'Constructor'}),
                  on='constructorId'))
    res['started'] = ~res['status'].isin(NON_STARTS)
    res['classified'] = (res['status'] == 'Finished') | res['status'].str.startswith('+')
    res['win'] = res['position'] == 1
    res['podium'] = res['position'] <= 3
    t['res'] = res
    q = (t['qualifying'].merge(t['races'][['raceId', 'year', 'date', 'name', 'circuitId']], on='raceId')
         .merge(d[['driverId', 'Driver']], on='driverId'))
    t['q'] = q
    p = (t['pit_stops'].merge(t['races'][['raceId', 'year', 'date', 'name', 'circuitId']], on='raceId')
         .merge(d[['driverId', 'Driver']], on='driverId'))
    t['p'] = p
    return t


def _years(df, year_from=None, year_to=None):
    if year_from is not None:
        df = df[df['year'] >= year_from]
    if year_to is not None:
        df = df[df['year'] <= year_to]
    return df


def driver_stats(driver_id, year_from=None, year_to=None, circuit_id=None, constructor_id=None):
    r = _years(tables()['res'], year_from, year_to)
    r = r[r['driverId'] == driver_id]
    if circuit_id is not None:
        r = r[r['circuitId'] == circuit_id]
    if constructor_id is not None:
        r = r[r['constructorId'] == constructor_id]
    if r.empty:
        return None
    s = r[r['started']]
    return {'Race_Entries': len(r), 'Starts': s['raceId'].nunique(), 'Wins': int(r['win'].sum()),
            'Podiums': int(r['podium'].sum()), 'Points': float(r['points'].sum()),
            'Avg_Finish': rnd(s['positionOrder'].sum() / len(s), 2) if len(s) else None,
            'Classified_Finishes': int(r['classified'].sum())}


def season_driver_table(sort, year_from=None, year_to=None, circuit_id=None, constructor_id=None):
    r = _years(tables()['res'], year_from, year_to)
    if circuit_id is not None:
        r = r[r['circuitId'] == circuit_id]
    if constructor_id is not None:
        r = r[r['constructorId'] == constructor_id]
    g = r.groupby(['driverId', 'Driver']).agg(Points=('points', 'sum'), Wins=('win', 'sum'),
                                              Podiums=('podium', 'sum')).reset_index()
    key = {'wins': 'Wins', 'podiums': 'Podiums'}.get(sort, 'Points')
    g = g.sort_values([key, 'Points', 'Wins', 'Driver'], ascending=[False, False, False, True])
    return g.head(10)[['Driver', 'Points', 'Wins', 'Podiums']].to_dict('records')


def constructor_stats(constructor_id, year_from=None, year_to=None, circuit_id=None):
    r = _years(tables()['res'], year_from, year_to)
    r = r[r['constructorId'] == constructor_id]
    if circuit_id is not None:
        r = r[r['circuitId'] == circuit_id]
    if r.empty:
        return None
    c = int(r['classified'].sum())
    return {'Entries': len(r), 'Races': r['raceId'].nunique(), 'Wins': int(r['win'].sum()),
            'Podiums': int(r['podium'].sum()), 'Points': float(r['points'].sum()), 'Classified': c,
            'Reliability': rnd(c / len(r), 3)}


def h2h(driver_id, driver_b_id, constructor_id=None, year_from=None, year_to=None, teammates=True):
    r = _years(tables()['res'], year_from, year_to)
    a = r[r['driverId'] == driver_id].groupby(['raceId', 'constructorId'] if teammates else ['raceId'])[
        'positionOrder'].min().rename('pa')
    b = r[r['driverId'] == driver_b_id].groupby(['raceId', 'constructorId'] if teammates else ['raceId'])[
        'positionOrder'].min().rename('pb')
    m = pd.concat([a, b], axis=1, join='inner').reset_index()
    if teammates and constructor_id is not None:
        m = m[m['constructorId'] == constructor_id]
    if m.empty:
        return None
    return {'Shared_Races': len(m), 'Driver_A_Ahead': int((m['pa'] < m['pb']).sum()),
            'Driver_B_Ahead': int((m['pb'] < m['pa']).sum())}


def race_podium(year, race_name=None, circuit_id=None):
    r = tables()['res']
    r = r[(r['year'] == year) & (r['position'] <= 3)]
    if race_name is not None:
        r = r[r['name'] == race_name]
    if circuit_id is not None:
        r = r[r['circuitId'] == circuit_id]
    return sorted(zip(r['position'].astype(int), r['Driver']))


def circuit_races(circuit_id, year_from=None, year_to=None):
    ra = _years(tables()['races'], year_from, year_to)
    return int((ra['circuitId'] == circuit_id).sum())


def race_pole(year, race_name):
    q = tables()['q']
    q = q[(q['year'] == year) & (q['name'] == race_name) & (q['position'] == 1)]
    return sorted(q['Driver'])


def driver_qualifying(driver_id, year_from=None, year_to=None):
    q = _years(tables()['q'], year_from, year_to)
    q = q[q['driverId'] == driver_id]
    r = _years(tables()['res'], year_from, year_to)
    r = r[r['driverId'] == driver_id]
    return {'Qualifying_Sessions': len(q), 'Poles': int((q['position'] == 1).sum()),
            'Q3_Appearances': int(q['q3'].notna().sum()),
            'Starts_From_Grid_1': int((r['grid'] == 1).sum())}


def season_poles(year_from=None, year_to=None):
    q = _years(tables()['q'], year_from, year_to)
    g = q[q['position'] == 1].groupby('Driver').size().reset_index(name='Poles')
    g = g.sort_values(['Poles', 'Driver'], ascending=[False, True])
    return g.head(10).to_dict('records')


def grid_gains_top(year, race_name=None, circuit_id=None):
    r = tables()['res']
    r = r[(r['year'] == year) & (r['grid'] > 0) & r['position'].notna()]
    if race_name is not None:
        r = r[r['name'] == race_name]
    if circuit_id is not None:
        r = r[r['circuitId'] == circuit_id]
    if r.empty:
        return None
    return int((r['grid'] - r['position']).max())


def pit_extreme(sort, year, race_name):
    p = tables()['p']
    p = p[(p['year'] == year) & (p['name'] == race_name) & p['milliseconds'].notna()]
    if p.empty:
        return None
    v = p['milliseconds'].max() if sort == 'slowest' else p['milliseconds'].min()
    return round(v / 1000.0, 3)


def pit_average(year, race_name=None, driver_id=None):
    p = tables()['p']
    p = p[p['year'] == year]
    if race_name is not None:
        p = p[p['name'] == race_name]
    if driver_id is not None:
        p = p[p['driverId'] == driver_id]
    if p.empty:
        return None
    per = p.groupby(['raceId', 'driverId']).size()
    return {'Total_Stops': int(per.sum()), 'Avg_Stops_Per_Driver': rnd(per.sum() / len(per), 2),
            'Driver_Race_Entries_With_Stops': len(per)}


def season_driver_count(year):
    r = tables()['res']
    r = r[r['year'] == year]
    return {'Drivers_Entered': r['driverId'].nunique(),
            'Drivers_Who_Started': r[r['started']]['driverId'].nunique(), 'Races': r['raceId'].nunique()}


def team_changes(year_before, year_after):
    r = tables()['res']
    out = {}
    for y in (year_before, year_after):
        g = r[r['year'] == y].groupby(['driverId', 'constructorId']).size().reset_index(name='n')
        g = g.sort_values(['driverId', 'n', 'constructorId'], ascending=[True, False, True])
        out[y] = g.drop_duplicates('driverId').set_index('driverId')['constructorId']
    both = out[year_before].index.intersection(out[year_after].index)
    changed = [d for d in both if out[year_before][d] != out[year_after][d]]
    names = tables()['drivers'].set_index('driverId')['Driver']
    return len(both), sorted(names[d] for d in changed)


def pre_driver_at_circuit(driver_id, circuit_id, before_date):
    r = tables()['res']
    r = r[(r['driverId'] == driver_id) & (r['circuitId'] == circuit_id) &
          (r['date'] < pd.Timestamp(before_date)) & r['started']]
    if r.empty:
        return None
    return {'Starts_Here_Before': r['raceId'].nunique(), 'Wins_Here_Before': int(r['win'].sum()),
            'Podiums_Here_Before': int(r['podium'].sum())}


def random_cases(n: int = 25, seed: int = 7):
    """Random (driver, year) / (constructor, year) pairs that exist, for broad coverage."""
    rng = np.random.default_rng(seed)
    r = tables()['res']
    rows = r.sample(n, random_state=int(rng.integers(1_000_000)))
    return rows[['driverId', 'constructorId', 'year', 'circuitId', 'name']].to_dict('records')
