"""Choose the Cypher template(s) and parameters for one classified message.

Input is exactly what Member 1's `understand()` returns:
    intent   : one of the 10 intent labels
    entities : {"drivers": [{"driverId", "name", ...}], "constructors": [{"constructorId", "name"}],
                "circuits": [{"circuitId", "name", "location"}], "races": ["German Grand Prix", ...],
                "year_from": int|None, "year_to": int|None}
    message  : the raw user message (used ONLY to pick a sub-question such as "fastest" vs
               "average", never placed in Cypher)
    previous : the plan used for the last turn, so a follow-up such as "And in 2020?" reuses
               the same sub-question (e.g. still "average pit stops").
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .templates import TEMPLATES


@dataclass
class Plan:
    template_id: str
    param_sets: list[dict[str, Any]]           # one entry per execution (e.g. one per driver)
    sub_type: str | None = None                # e.g. 'fastest', 'retirements', 'team_changes'
    notes: list[str] = field(default_factory=list)


@dataclass
class Clarification:
    message: str


WIN = r'\b(win|wins|won|winning|winner|victor(y|ies)?)\b'


def _has(text: str, *patterns: str) -> bool:
    return any(re.search(p, text) for p in patterns)


def _ids(entities: dict, kind: str, key: str) -> list[int]:
    return [int(e[key]) for e in entities.get(kind) or []]


def _single_year(e: dict) -> int | None:
    yf, yt = e.get('year_from'), e.get('year_to')
    if yf is not None and yf == yt:
        return int(yf)
    return None


def _years(e: dict) -> dict[str, Any]:
    yf, yt = e.get('year_from'), e.get('year_to')
    return {'year_from': None if yf is None else int(yf), 'year_to': None if yt is None else int(yt)}


def _base(template_id: str, **values: Any) -> dict[str, Any]:
    """Every parameter the template declares, defaulting to None, then the given values."""
    params = {p: None for p in TEMPLATES[template_id].params}
    params.update(values)
    return params


def select(intent: str, entities: dict, message: str = '', previous: Plan | None = None
           ) -> Plan | Clarification | None:
    """Return a Plan, a Clarification (a required value is missing) or None (no retrieval)."""
    if intent in ('out_of_scope', 'podium_prediction', None):
        return None
    text = (message or '').lower()
    prev = previous.sub_type if previous and TEMPLATES[previous.template_id].intent == intent else None
    drivers = _ids(entities, 'drivers', 'driverId')
    teams = _ids(entities, 'constructors', 'constructorId')
    circuits = _ids(entities, 'circuits', 'circuitId')
    races = list(entities.get('races') or [])
    years = _years(entities)
    year = _single_year(entities)
    circuit = circuits[0] if circuits else None
    team = teams[0] if teams else None
    race = races[0] if races else None

    # ---------------------------------------------------------------- driver performance
    if intent == 'driver_performance':
        if drivers:
            return Plan('driver_stats', [
                _base('driver_stats', driver_id=d, circuit_id=circuit, constructor_id=team, **years)
                for d in drivers], 'driver')
        sort = ('wins' if _has(text, WIN) else
                'podiums' if _has(text, r'podium') else
                'points' if _has(text, r'point') else prev or 'points')
        if years['year_from'] is None and years['year_to'] is None and circuit is None and team is None:
            return Clarification('Which season (or circuit) should I look at?')
        return Plan('season_driver_table', [
            _base('season_driver_table', sort=sort, circuit_id=circuit, constructor_id=team, **years)], sort)

    # ---------------------------------------------------------------- constructor performance
    if intent == 'constructor_performance':
        if team is not None:
            return Plan('constructor_stats', [
                _base('constructor_stats', constructor_id=t, circuit_id=circuit, **years) for t in teams],
                'team')
        sort = ('least_reliable' if _has(text, r'least reliab', r'unreliab', r'worst reliab') else
                'retirements' if _has(text, r'retire', r'\bdnfs?\b', r'broke down', r'break down', r'breakdown',
                                      r'failure') else
                'reliability' if _has(text, r'reliab', r'finish(ed)? (the most|most) races') else
                'wins' if _has(text, WIN) else
                'points' if _has(text, r'point', r'standing', r'championship') else prev or 'points')
        if sort == 'retirements' and _has(text, r'least', r'fewest'):
            sort = 'reliability'
        span = 1 if years['year_from'] is None or years['year_to'] is None else \
            years['year_to'] - years['year_from'] + 1
        min_entries = 10 * span if sort in ('reliability', 'least_reliable', 'retirements') else 1
        return Plan('constructor_table', [
            _base('constructor_table', sort=sort, min_entries=min_entries, circuit_id=circuit, **years)], sort)

    # ---------------------------------------------------------------- head to head
    if intent == 'head_to_head':
        if len(drivers) < 2:
            return Clarification('Which two drivers do you want to compare?')
        return Plan('h2h_teammates', [
            _base('h2h_teammates', driver_id=drivers[0], driver_b_id=drivers[1],
                  constructor_id=team, **years)], 'teammates')

    # ---------------------------------------------------------------- race and circuit facts
    if intent == 'race_circuit_facts':
        asks_location = _has(text, r'\bwhere\b', r'located', r'which country', r'what country',
                             r'which city', r'what city', r'\bcity\b', r'coordinates')
        asks_held = _has(text, r'held', r'hosted', r'how many (grands prix|races|gps?)',
                         r'races? (took place|were run)', r'which races')
        if circuit is not None and (asks_location or asks_held or (year is None and race is None)):
            return Plan('circuit_facts', [_base('circuit_facts', circuit_id=circuit, **years)], 'circuit')
        if (race or circuit is not None) and year is not None:
            return Plan('race_podium', [_base('race_podium', year=year, race_name=race,
                                              circuit_id=None if race else circuit)], 'podium')
        if race:
            return Plan('race_history', [_base('race_history', race_name=race, **years)], 'history')
        if year is not None:
            return Plan('season_race_winners', [_base('season_race_winners', year=year)], 'season')
        return Clarification('Which race (Grand Prix and year) or circuit do you mean?')

    # ---------------------------------------------------------------- qualifying and grid
    if intent == 'qualifying_grid':
        gains = _has(text, r'gain', r'places', r'climb', r'moved up', r'move up', r'improv', r'made up',
                     r'most positions', r'positions? (gained|made)', r'overt', r'from the (starting )?grid',
                     r'from the back') or \
            (prev == 'gains' and not _has(text, r'pole', r'q3', r'qualif'))
        if gains:
            return Plan('grid_gains', [_base('grid_gains', race_name=race,
                                             circuit_id=None if race else circuit,
                                             driver_id=drivers[0] if drivers else None, **years)], 'gains')
        if (race or circuit is not None) and year is not None:
            return Plan('race_qualifying', [_base('race_qualifying', year=year, race_name=race,
                                                  circuit_id=None if race else circuit,
                                                  driver_id=drivers[0] if drivers else None)], 'race')
        if drivers:
            return Plan('driver_qualifying', [
                _base('driver_qualifying', driver_id=d, circuit_id=circuit, **years) for d in drivers],
                'driver')
        if years['year_from'] is not None or years['year_to'] is not None or circuit is not None:
            return Plan('season_poles', [_base('season_poles', circuit_id=circuit, **years)], 'poles')
        return Clarification('Which driver, race or season do you mean?')

    # ---------------------------------------------------------------- pit stops
    if intent == 'pit_stops':
        average = _has(text, r'average', r'\bmean\b', r'per driver', r'typical', r'on average') or \
            (prev == 'average' and not _has(text, r'fast', r'quick', r'slow', r'long'))
        how_many = _has(text, r'how many', r'number of', r'\bcount\b')
        driver = drivers[0] if drivers else None
        race_scope = bool(race or circuit is not None)
        if race_scope and year is None and years['year_from'] is None:
            return Clarification('Which year do you mean?')
        if average or (how_many and not (driver and race_scope and year is not None)):
            return Plan('pit_average', [_base('pit_average', race_name=race,
                                              circuit_id=None if race else circuit,
                                              driver_id=driver, **years)], 'average')
        if driver is not None and race_scope and year is not None and not _has(
                text, r'fast', r'quick', r'slow', r'long'):
            return Plan('pit_driver_race', [_base('pit_driver_race', driver_id=driver, year=year,
                                                  race_name=race, circuit_id=None if race else circuit)],
                        'driver_race')
        sort = 'slowest' if _has(text, r'slow', r'longest') else \
            'fastest' if _has(text, r'fast', r'quick', r'shortest') else \
            (prev if prev in ('fastest', 'slowest') else 'fastest')
        if not race_scope and years['year_from'] is None and years['year_to'] is None:
            return Clarification('Which race or season do you mean?')
        return Plan('pit_extremes', [_base('pit_extremes', sort=sort, race_name=race,
                                           circuit_id=None if race else circuit,
                                           driver_id=driver, **years)], sort)

    # ---------------------------------------------------------------- season and history
    if intent == 'season_history':
        changes = _has(text, r'chang', r'switch', r'moved', r'\bmove', r'left', r'join', r'transfer',
                       r'new team', r'different team') or \
            (prev == 'team_changes' and not _has(text, r'how many drivers', r'champion', r'title', r'led'))
        if changes:
            yf, yt = years['year_from'], years['year_to']
            if yf is None and yt is None:
                return Clarification('Between which two seasons?')
            if yf is None or yf == yt:
                yt = yt if yt is not None else yf
                yf = yt - 1
            return Plan('team_changes', [_base('team_changes', year_before=yf, year_after=yt)],
                        'team_changes')
        if years['year_from'] is None and years['year_to'] is None:
            return Clarification('Which season do you mean?')
        count = _has(text, r'how many (different )?drivers', r'number of drivers', r'took part',
                     r'entered', r'competed', r'drivers (raced|were there)') or \
            (prev == 'driver_count' and not _has(text, r'champion', r'title', r'led', r'leader'))
        if count:
            return Plan('season_driver_count', [_base('season_driver_count', **years)], 'driver_count')
        return Plan('season_driver_table', [_base('season_driver_table', sort='points', **years)],
                    'leader')

    # ---------------------------------------------------------------- driver profile
    if intent == 'driver_profile':
        if not drivers:
            return Clarification('Which driver do you mean?')
        return Plan('driver_profile', [_base('driver_profile', driver_id=d) for d in drivers], 'profile')

    return None
