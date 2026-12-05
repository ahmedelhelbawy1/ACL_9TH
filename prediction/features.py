"""Pre-race feature rows for the prediction view (Section 4.a).

Two input modes:
  1. From chat: `prefill(driver_id, race=..., message=...)` computes every feature it can
     from the Milestone 1 CSVs with the M1 leakage rules (only races strictly before the
     scored race), overlays values the user typed ("from P3 on the grid"), and fills the
     rest with defaults that the UI shows in gray.
  2. Manual: `FORM_SPEC` describes each input (type, unit, range, help) and `validate()`
     refuses missing or out-of-range values with a clear message.

The standings features need driver_standings.csv, which is not in the graph; as the
assignment requires, they are computed from the M1 CSVs, not added to the graph.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from .m1_features import FEATURES, build_feature_table, load_tables

# --------------------------------------------------------------------------
# Form design (labels/units/help); numeric limits come from the training data
# --------------------------------------------------------------------------
FEATURE_INFO = {
    'quali_position': dict(label='Qualifying position', unit='position', kind='int', step=1,
                           help='Where the driver qualified (1 = pole).'),
    'quali_gap_pct': dict(label='Gap to the fastest Q1 lap', unit='%', kind='float', step=0.01,
                          help="Driver's Q1 time vs the fastest Q1 time of the race, in percent. "
                               'Capped at 7% (F1 107% rule), as in Milestone 1.'),
    'grid_pos': dict(label='Starting grid position', unit='position', kind='int', step=1,
                     help='Actual starting slot after penalties. A pit-lane start counts as the last slot.'),
    'pit_lane_start': dict(label='Starts from the pit lane', unit='yes/no', kind='bool', step=1,
                           help='Tick if the driver starts from the pit lane.'),
    'grid_penalty': dict(label='Grid places lost after qualifying', unit='places', kind='int', step=1,
                         help='Computed automatically: grid position − qualifying position '
                              '(positive = moved back, e.g. by a penalty).'),
    'driver_avg_finish_3': dict(label="Driver's average finish, last 3 races", unit='position',
                                kind='float', step=0.1,
                                help='Average finishing position over the driver’s previous 3 races.'),
    'driver_podium_rate_5': dict(label="Driver's podium rate, last 5 races", unit='share 0–1',
                                 kind='float', step=0.05,
                                 help='Share of the previous 5 races that ended on the podium (0.4 = 2 of 5).'),
    'team_avg_finish_3': dict(label="Team's average finish, last 3 races", unit='position', kind='float',
                              step=0.1, help='Average finish of the team’s cars over its previous 3 races.'),
    'team_podium_rate_5': dict(label="Team's podium rate per car, last 5 races", unit='share 0–1',
                               kind='float', step=0.05,
                               help='Podiums per car over the team’s previous 5 races (0.5 = one car per race).'),
    'rank_before': dict(label='Championship position before the race', unit='position', kind='int',
                        step=1, help='Drivers’ standings after the previous round of the same season.'),
    'points_share_before': dict(label="Points as a share of the leader's", unit='share 0–1', kind='float',
                                step=0.01, help='Driver’s points ÷ leader’s points before the race (1 = leading).'),
}


def form_spec(meta: dict) -> list[dict[str, Any]]:
    """One entry per feature: what the UI needs to render and validate the input.

    Range justification: the limits are the minimum and maximum seen in the 2003–2019
    training rows (positions 1..field size, rates 0..1, the gap capped at 7%), because the
    model has never seen values outside them and its output there is not trustworthy.
    """
    stats = meta['feature_stats']
    spec = []
    for f in FEATURES:
        s, info = stats[f], FEATURE_INFO[f]
        lo, hi = s['min'], s['max']
        if info['kind'] == 'bool':
            lo, hi = 0.0, 1.0
        spec.append({'feature': f, **info, 'min': lo, 'max': hi, 'default': s['median'],
                     'derived': f == 'grid_penalty',
                     'range_reason': f'Range seen in the 2003–2019 training data ({lo:g} to {hi:g}).'})
    return spec


def _missing(v) -> bool:
    return v is None or v == '' or (isinstance(v, float) and np.isnan(v))


def validate(record: dict[str, Any], meta: dict, allow_missing: frozenset | set = frozenset()) -> dict[str, str]:
    """Return {feature: error message}. An empty dict means the row may be scored.

    Manual input: every value is required (missing -> refused). Chat pre-fill may pass
    `allow_missing` for values that do not exist before the race (e.g. standings before
    round 1); the saved pipeline imputes them exactly as in Milestone 1 training.
    """
    errors = {}
    for s in form_spec(meta):
        f, v = s['feature'], record.get(s['feature'])
        if _missing(v):
            if f not in allow_missing:
                errors[f] = f"{s['label']} is missing."
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            errors[f] = f"{s['label']} must be a number."
            continue
        if not np.isfinite(v):  # 'inf' / '-inf' parse as floats but are not valid inputs
            errors[f] = f"{s['label']} must be a finite number."
            continue
        if s['kind'] in ('int', 'bool') and not float(v).is_integer():
            errors[f] = f"{s['label']} must be a whole number."
        elif not (s['min'] <= v <= s['max']):
            unit = '' if s['unit'] in ('position', 'yes/no') else f" ({s['unit']})"
            errors[f] = f"{s['label']} must be between {s['min']:g} and {s['max']:g}{unit}; you entered {v:g}."
    if not errors and not any(_missing(record.get(f)) for f in ('grid_penalty', 'grid_pos', 'quali_position')):
        if abs(float(record['grid_penalty']) - (float(record['grid_pos']) - float(record['quali_position']))) > 1e-9:
            errors['grid_penalty'] = 'Grid places lost must equal grid position − qualifying position.'
    return errors


# --------------------------------------------------------------------------
# Chat pre-fill
# --------------------------------------------------------------------------
@dataclass
class Prefill:
    values: dict[str, float]
    source: dict[str, str]                 # feature -> 'data' | 'message' | 'default' | 'unavailable'
    driver_id: int
    driver_name: str
    race_id: int | None
    race_label: str
    race_date: str | None
    circuit_id: int | None
    constructor_id: int | None
    year: int | None
    notes: list[str] = field(default_factory=list)

    @property
    def defaults(self) -> list[str]:
        """Not supplied by the user -> training median, shown in gray."""
        return [f for f, s in self.source.items() if s == 'default']

    @property
    def unavailable(self) -> list[str]:
        """Does not exist before this race (as in M1) -> sent as missing, imputed by the pipeline."""
        return [f for f, s in self.source.items() if s == 'unavailable']


_ORD = r'(-?\d+)(?:st|nd|rd|th)?'


def parse_message_features(message: str) -> dict[str, Any]:
    """Pre-race values the user typed, e.g. 'from P3 on the grid', 'starts 5th', 'from pole'."""
    text = (message or '').lower()
    out: dict[str, float] = {}
    grid = None
    for pat in (rf'\bp{_ORD}\b', rf'start(?:s|ing|ed)?\s+(?:from\s+)?(?:p\s?)?{_ORD}\b',
                rf'from\s+(?:p\s?)?{_ORD}\s*(?:on the grid|place|position)?',
                rf'{_ORD}\s+on the grid', rf'grid\s+(?:position\s+)?{_ORD}'):
        m = re.search(pat, text)
        if m:
            grid = int(m.group(1))
            break
    if grid is None and re.search(r'\bpole\b', text):
        grid = 1
    if grid is None and re.search(r'front row', text):
        grid = 2
    if grid is not None:
        out['grid_pos'] = grid
    m = re.search(rf'qualif(?:ied|ies|ying)?\s+(?:in\s+)?(?:p\s?)?{_ORD}', text)
    if m:
        out['quali_position'] = int(m.group(1))
    elif 'grid_pos' in out:
        out['quali_position'] = out['grid_pos']
    if re.search(r'pit[- ]?lane start|from the pit ?lane', text):
        out['pit_lane_start'] = 1
    # Exact saved feature names allow every schema field to be supplied explicitly.
    # Keep invalid text for field-specific validation; never replace it with a default.
    for feature in FEATURES:
        match = re.search(r'\b' + re.escape(feature) + r'\s*[:=]\s*([^\s,;]+)', text)
        if match:
            raw = match.group(1)
            try:
                out[feature] = float(raw)
            except ValueError:
                out[feature] = raw
    return out


def _race_lookup(race_name: str | None, year: int | None, circuit_id: int | None):
    races = load_tables()['races']
    r = races
    if year is not None:
        r = r[r['year'] == year]
    if race_name:
        r = r[r['name'] == race_name]
    if circuit_id is not None:
        r = r[r['circuitId'] == circuit_id]
    return r.iloc[0] if len(r) == 1 else None


def _history_features(driver_id: int, constructor_id: int | None, date: pd.Timestamp, year: int,
                      race_id: int | None = None) -> tuple[dict[str, float], int | None]:
    """Form and standings from races strictly before `date` — same windows as M1."""
    feat = build_feature_table()
    team = feat.attrs['team_table']
    out: dict[str, float] = {}
    past = feat[(feat['driverId'] == driver_id) & (feat['date'] < date)].sort_values(['date', 'raceId'])
    if len(past):
        out['driver_avg_finish_3'] = float(past['positionOrder'].tail(3).mean())
        out['driver_podium_rate_5'] = float(past['podium'].tail(5).mean())
        if constructor_id is None:
            constructor_id = int(past['constructorId'].iloc[-1])
    if constructor_id is not None:
        tp = team[(team['constructorId'] == constructor_id) & (team['date'] < date)].sort_values(['date', 'raceId'])
        if len(tp):
            out['team_avg_finish_3'] = float(tp['team_finish'].tail(3).mean())
            out['team_podium_rate_5'] = float(tp['team_podium'].tail(5).mean())
    t = load_tables()
    st = t['driver_standings'].merge(t['races'][['raceId', 'year', 'date']], on='raceId')
    st = st[(st['year'] == year) & (st['date'] < date)]
    mine = st[st['driverId'] == driver_id].sort_values(['date', 'raceId'])
    if len(mine):
        # M1: the driver's standings row from their previous race of the season, shifted forward
        last = mine.iloc[-1]
        leader = float(pd.to_numeric(st[st['raceId'] == last['raceId']]['points']).max())
        out['rank_before'] = float(last['position'])
        out['points_share_before'] = float(last['points']) / leader if leader > 0 else 0.0
    else:
        # M1: first race of the season for this driver -> points before = 0, rank unknown.
        # (M1 leaves both missing when the race has no standings row for the driver.)
        has_row = race_id is None or bool(((t['driver_standings']['raceId'] == race_id) &
                                           (t['driver_standings']['driverId'] == driver_id)).any())
        if has_row:
            out['points_share_before'] = 0.0
    return out, constructor_id


def prefill(driver_id: int, meta: dict, race_name: str | None = None, year: int | None = None,
            circuit_id: int | None = None, constructor_id: int | None = None, message: str = '') -> Prefill:
    """Build the pre-filled feature row for the prediction view."""
    t = load_tables()
    drivers = t['drivers'].set_index('driverId')
    name = f"{drivers.loc[driver_id, 'forename']} {drivers.loc[driver_id, 'surname']}"
    race = _race_lookup(race_name, year, circuit_id)
    values: dict[str, float] = {}
    source: dict[str, str] = {}
    notes: list[str] = []
    race_id = date = None

    if race is not None:
        race_id, date = int(race['raceId']), race['date']
        year, circuit_id = int(race['year']), int(race['circuitId'])
        label = f"{race['year']} {race['name']}"
        feat = build_feature_table()
        row = feat[(feat['raceId'] == race_id) & (feat['driverId'] == driver_id)]
        if len(row):                                   # the driver entered: exact M1 row
            constructor_id = int(row['constructorId'].iloc[0])
            for f in FEATURES:
                v = row[f].iloc[0]
                values[f], source[f] = (float(v), 'data') if pd.notna(v) else (float('nan'), 'unavailable')
            notes.append('Features computed from the Milestone 1 CSVs for this exact entry '
                         '(qualifying, grid, and form/standings from earlier races only).')
        else:
            hist, constructor_id = _history_features(driver_id, constructor_id, date, year)
            values.update(hist)
            source.update({f: 'data' for f in hist})
            notes.append('The driver has no entry for this race in the data: form and standings are '
                         'computed from races before it; qualifying and grid must be supplied.')
    else:
        circuits = t['circuits'].set_index('circuitId')
        where = race_name or (f"race at {circuits.loc[circuit_id, 'name']}" if circuit_id in circuits.index else 'race')
        label = f"{year or ''} {where}".strip()
        if circuit_id is None and race_name:            # same Grand Prix in earlier years -> its circuit
            same = t['races'][t['races']['name'] == race_name].sort_values('date')
            circuit_id = int(same['circuitId'].iloc[-1]) if len(same) else None
        last_date = t['races']['date'].max()
        date = last_date + pd.Timedelta(days=1)
        hist_year = year if year is not None and year <= int(t['races']['year'].max()) else int(t['races']['year'].max())
        hist, constructor_id = _history_features(driver_id, constructor_id, date, hist_year)
        if year is not None and year > hist_year:        # a season not in the data: no standings yet
            hist.pop('rank_before', None)
            hist.pop('points_share_before', None)
        values.update(hist)
        source.update({f: 'data' for f in hist})
        notes.append(f'This race is not in the data (it ends {last_date.date()}); form is taken from '
                     'the most recent races available.')

    typed = parse_message_features(message)
    for f, v in typed.items():
        values[f], source[f] = v, 'message'
    if source.get('pit_lane_start') == 'message' and values.get('pit_lane_start') == 1:
        # M1 rule: a pit-lane start takes the last grid slot (the race's field size)
        feat = build_feature_table()
        size = int((feat['raceId'] == race_id).sum()) if race_id is not None else 0
        values['grid_pos'], source['grid_pos'] = float(size or 20), 'message'

    history = ('driver_avg_finish_3', 'driver_podium_rate_5', 'team_avg_finish_3', 'team_podium_rate_5',
               'rank_before', 'points_share_before')
    for f in FEATURES:
        if f not in values:
            if f in history and race_id is not None:     # race in the data: value does not exist -> missing, as in M1
                values[f], source[f] = float('nan'), 'unavailable'
            else:                                        # unknown / not supplied by the user -> gray default
                values[f], source[f] = float(meta['feature_stats'][f]['median']), 'default'
    if source['pit_lane_start'] == 'default':
        values['pit_lane_start'] = 0.0                   # default: a normal grid start
    if source['grid_penalty'] != 'message' and (source['grid_penalty'] not in ('data',) or any(source[f] == 'message' for f in ('grid_pos', 'quali_position'))):
        try:
            values['grid_penalty'] = values['grid_pos'] - values['quali_position']
        except (TypeError, ValueError):
            values['grid_penalty'] = None
        source['grid_penalty'] = 'data' if all(source[f] != 'default' for f in ('grid_pos', 'quali_position')) \
            else 'default'
    return Prefill(values=values, source=source, driver_id=int(driver_id), driver_name=name,
                   race_id=race_id, race_label=label, race_date=None if date is None else str(pd.Timestamp(date).date()),
                   circuit_id=circuit_id, constructor_id=constructor_id, year=year, notes=notes)


def actual_finish(driver_id: int, race_id: int | None) -> dict[str, Any] | None:
    """The real result, shown only when the race is in the data."""
    if race_id is None:
        return None
    t = load_tables()
    r = t['results_clean']
    r = r[(r['raceId'] == race_id) & (r['driverId'] == driver_id)]
    if r.empty:
        return None
    status = t['status'].set_index('statusId')['status']
    row = r.iloc[0]
    return {'finish_position': int(row['positionOrder']), 'classified_position': row['position'],
            'status': status.get(int(row['statusId']), ''), 'podium': bool(int(row['positionOrder']) <= 3)}
