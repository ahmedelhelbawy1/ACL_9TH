"""Parameterised Cypher template library (Milestone 3, Section 2 — Member 2).

Rules every template follows
----------------------------
* User text is NEVER concatenated into Cypher. Every value arrives as a query
  parameter ($driver_id, $year_from, ...). The only Python-side string building
  happens at import time, from the fixed schema below (labels, keys, aliases).
* The Milestone 2 schema is used exactly as built: labels, relationship types and
  directions are unchanged, e.g. (Result)-[:FOR_RACE]->(Race)-[:AT_CIRCUIT]->(Circuit).
* Columns have readable names (Driver, Wins, Reliability, ...). Columns whose
  names start with "_" are hidden helpers: `_edges` carries the subgraph for the
  retrieval trace and is never shown to the language model.
* Each template ends with an aggregation or a LIMIT, so the context stays small.
* Optional filters use the "$p IS NULL OR ..." pattern, so one template answers
  many questions (any driver, any circuit, any year range).
* The Cypher sticks to the subset shared by Neo4j 5 and openCypher engines
  (no CALL subqueries, no elementId), so it was executed end-to-end during
  development and checked against independent pandas calculations.

Definitions shared with Milestone 1 / 2 (kept consistent on purpose)
---------------------------------------------------------------------
* Win: Result.position = 1. Podium: Result.position <= 3 (classified finishes).
* Start: a Result whose status is not "Did not qualify", "Did not prequalify",
  "Withdrew" (as in MS2 query 4), plus "107% Rule" non-qualifiers, matching Milestone 1's
  rule that a 107% failure did not qualify.
* Averages are computed as round(100.0 * exact integer sum / count) / 100.0, never with avg():
  Neo4j's avg() accumulates incrementally and can land just below an exact .xx5 value
  (e.g. 11.975 = 479/40), rounding differently from the exact result.
* Classified finish: status "Finished" or starting with "+" (MS2 query 2).
* Points: Grand Prix results only. Sprint points are not in the graph.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Shared Cypher fragments (fixed text, never user input)
# --------------------------------------------------------------------------
NON_STARTS = "['Did not qualify', 'Did not prequalify', 'Withdrew', '107% Rule']"
STARTED = f"NOT st.status IN {NON_STARTS}"
CLASSIFIED = "(st.status = 'Finished' OR st.status STARTS WITH '+')"
YEARS = "($year_from IS NULL OR r.year >= $year_from) AND ($year_to IS NULL OR r.year <= $year_to)"
DRIVER_NAME = "{a}.forename + ' ' + {a}.surname"

# How each label is identified and displayed in the subgraph trace.
NODE_SPEC = {
    'Driver': ('driverId', "{a}.forename + ' ' + {a}.surname"),
    'Constructor': ('constructorId', '{a}.constructor_name'),
    'Circuit': ('circuitId', '{a}.circuit_name'),
    'Race': ('raceId', "toString({a}.year) + ' ' + {a}.name"),
    'Season': ('year', 'toString({a}.year)'),
    'Status': ('statusId', '{a}.status'),
    'Result': ('resultId', "'Result #' + toString({a}.resultId) + ' (P' + {a}.positionText + ')'"),
    'Qualifying': ('qualifyId', "'Qualifying #' + toString({a}.qualifyId) + ' (P' + toString({a}.position) + ')'"),
    'PitStop': ('eventId', "'Pit stop ' + toString({a}.stop) + ' (lap ' + toString({a}.lap) + ')'"),
}


def edges_expr(*edges: tuple[str, str, str, str, str]) -> str:
    """Build the hidden `_edges` column from (src_alias, src_label, REL, dst_alias, dst_label).

    Only schema constants go in here, so the generated Cypher is still fixed text.
    """
    parts = []
    for sa, sl, rel, ta, tl in edges:
        sk, sn = NODE_SPEC[sl]
        tk, tn = NODE_SPEC[tl]
        parts.append(
            f"{{s_label: '{sl}', s_id: {sa}.{sk}, s_name: {sn.format(a=sa)}, rel: '{rel}', "
            f"t_label: '{tl}', t_id: {ta}.{tk}, t_name: {tn.format(a=ta)}}}")
    return '[' + ', '.join(parts) + '] AS _edges'


@dataclass(frozen=True)
class Template:
    id: str
    intent: str
    description: str
    cypher: str
    required: tuple[str, ...]          # parameters that must be non-null
    optional: tuple[str, ...] = ()     # parameters that may be null
    result_type: str = 'table'         # 'value' (one row of aggregates) | 'table' | 'graph'
    coverage_column: str | None = None  # a 0/None here means "no data" even if a row came back
    scope: str = ''                    # what the figures cover and exclude (goes to the LLM prompt)
    hops: str = ''                     # path used, for the report
    fallback: str | None = None        # template tried when this one returns no data
    example: str = ''
    extra: dict = field(default_factory=dict)

    @property
    def params(self) -> tuple[str, ...]:
        return self.required + self.optional


# --------------------------------------------------------------------------
# 1. Driver performance
# --------------------------------------------------------------------------
DRIVER_STATS = Template(
    id='driver_stats', intent='driver_performance',
    description="A driver's entries, starts, wins, podiums, points and average finish, "
                "optionally filtered by year range, circuit and constructor.",
    cypher=f"""
MATCH (res:Result)-[:BY_DRIVER]->(d:Driver {{driverId: $driver_id}}),
      (res)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit),
      (res)-[:FOR_CONSTRUCTOR]->(k:Constructor),
      (res)-[:HAS_STATUS]->(st:Status)
WHERE {YEARS}
  AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
  AND ($constructor_id IS NULL OR k.constructorId = $constructor_id)
WITH d,
     count(res) AS entries,
     count(DISTINCT CASE WHEN {STARTED} THEN r END) AS starts,
     sum(CASE WHEN res.position = 1 THEN 1 ELSE 0 END) AS wins,
     sum(CASE WHEN res.position <= 3 THEN 1 ELSE 0 END) AS podiums,
     sum(res.points) AS points,
     sum(CASE WHEN {STARTED} THEN res.positionOrder ELSE 0 END) AS finish_sum,
     count(CASE WHEN {STARTED} THEN res END) AS started_entries,
     min(CASE WHEN {STARTED} THEN res.positionOrder END) AS best_finish,
     sum(CASE WHEN {CLASSIFIED} THEN 1 ELSE 0 END) AS classified,
     min(r.year) AS first_year, max(r.year) AS last_year
RETURN {DRIVER_NAME.format(a='d')} AS Driver,
       entries AS Race_Entries, starts AS Starts, wins AS Wins, podiums AS Podiums,
       points AS Points,
       CASE WHEN started_entries = 0 THEN null
            ELSE round(100.0 * finish_sum / started_entries) / 100.0 END AS Avg_Finish,
       best_finish AS Best_Finish, classified AS Classified_Finishes,
       first_year AS First_Year, last_year AS Last_Year
LIMIT 1""",
    required=('driver_id',),
    optional=('year_from', 'year_to', 'circuit_id', 'constructor_id'),
    result_type='value', coverage_column='Race_Entries',
    scope='Grand Prix results only (sprint races are not in the graph). A win is position 1 and a '
          'podium is a classified finish in the top 3. Average and best finish use positionOrder '
          'over races the driver started (non-qualifiers excluded).',
    hops='Result→Race→Circuit, Result→Driver, Result→Constructor, Result→Status',
    example="How many wins did Hamilton have at Silverstone before 2020?")

SEASON_DRIVER_TABLE = Template(
    id='season_driver_table', intent='driver_performance',
    description='Top drivers by points, wins or podiums over a year range (optionally at one '
                'circuit or for one constructor).',
    cypher=f"""
MATCH (res:Result)-[:BY_DRIVER]->(d:Driver),
      (res)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit),
      (res)-[:FOR_CONSTRUCTOR]->(k:Constructor)
WHERE {YEARS}
  AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
  AND ($constructor_id IS NULL OR k.constructorId = $constructor_id)
WITH d, count(res) AS entries, sum(res.points) AS points,
     sum(CASE WHEN res.position = 1 THEN 1 ELSE 0 END) AS wins,
     sum(CASE WHEN res.position <= 3 THEN 1 ELSE 0 END) AS podiums
RETURN {DRIVER_NAME.format(a='d')} AS Driver, points AS Points, wins AS Wins,
       podiums AS Podiums, entries AS Race_Entries
ORDER BY CASE $sort WHEN 'wins' THEN Wins WHEN 'podiums' THEN Podiums ELSE Points END DESC,
         Points DESC, Wins DESC, Driver ASC
LIMIT 10""",
    required=('sort',),
    optional=('year_from', 'year_to', 'circuit_id', 'constructor_id'),
    result_type='table',
    scope='Summed Grand Prix points from race results (sprints excluded). This is NOT the official '
          'championship table: historical dropped-score rules and sprint points are not applied. '
          'Top 10 rows only.',
    hops='Result→Race→Circuit, Result→Driver, Result→Constructor',
    example='Who scored the most points in 2021?')

# --------------------------------------------------------------------------
# 2. Constructor performance
# --------------------------------------------------------------------------
CONSTRUCTOR_STATS = Template(
    id='constructor_stats', intent='constructor_performance',
    description="A constructor's entries, wins, podiums, points and reliability over a year range.",
    cypher=f"""
MATCH (res:Result)-[:FOR_CONSTRUCTOR]->(k:Constructor {{constructorId: $constructor_id}}),
      (res)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit),
      (res)-[:HAS_STATUS]->(st:Status)
WHERE {YEARS}
  AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
WITH k, count(res) AS entries, count(DISTINCT r) AS races,
     sum(CASE WHEN res.position = 1 THEN 1 ELSE 0 END) AS wins,
     sum(CASE WHEN res.position <= 3 THEN 1 ELSE 0 END) AS podiums,
     sum(res.points) AS points,
     sum(CASE WHEN {CLASSIFIED} THEN 1 ELSE 0 END) AS classified,
     min(r.year) AS first_year, max(r.year) AS last_year
RETURN k.constructor_name AS Constructor, races AS Races, entries AS Entries,
       wins AS Wins, podiums AS Podiums, points AS Points,
       classified AS Classified, entries - classified AS Not_Classified,
       round(1000.0 * classified / entries) / 1000.0 AS Reliability,
       first_year AS First_Year, last_year AS Last_Year
LIMIT 1""",
    required=('constructor_id',), optional=('year_from', 'year_to', 'circuit_id'),
    result_type='value', coverage_column='Entries',
    scope='Entries are car entries (usually 2 per race). Reliability = classified finishes / entries '
          '(status "Finished" or "+n Laps", same definition as Milestone 2), from 0 to 1. '
          'Not_Classified counts every other status (retirements, accidents, DSQ, DNQ). '
          'Points are Grand Prix points only (no sprints). Constructor ids are compared exactly, '
          'so renamed teams (e.g. Renault → Alpine) are separate constructors.',
    hops='Result→Constructor, Result→Race→Circuit, Result→Status',
    example='How reliable was Williams between 2014 and 2021?')

CONSTRUCTOR_TABLE = Template(
    id='constructor_table', intent='constructor_performance',
    description='Constructors ranked by points, wins, reliability or number of non-classified '
                'entries over a year range.',
    cypher=f"""
MATCH (res:Result)-[:FOR_CONSTRUCTOR]->(k:Constructor),
      (res)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit),
      (res)-[:HAS_STATUS]->(st:Status)
WHERE {YEARS}
  AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
WITH k, count(res) AS entries, sum(res.points) AS points,
     sum(CASE WHEN res.position = 1 THEN 1 ELSE 0 END) AS wins,
     sum(CASE WHEN {CLASSIFIED} THEN 1 ELSE 0 END) AS classified
WHERE entries >= $min_entries
RETURN k.constructor_name AS Constructor, entries AS Entries, points AS Points, wins AS Wins,
       classified AS Classified, entries - classified AS Not_Classified,
       round(1000.0 * classified / entries) / 1000.0 AS Reliability
ORDER BY CASE $sort WHEN 'wins' THEN Wins
                    WHEN 'retirements' THEN Not_Classified
                    WHEN 'reliability' THEN Reliability
                    WHEN 'least_reliable' THEN -Reliability
                    ELSE Points END DESC,
         Points DESC, Constructor ASC
LIMIT 12""",
    required=('sort', 'min_entries'), optional=('year_from', 'year_to', 'circuit_id'),
    result_type='table',
    scope='Same definitions as constructor_stats. Only constructors with at least the minimum '
          'number of entries are listed; top 12 rows only.',
    hops='Result→Constructor, Result→Race→Circuit, Result→Status',
    example='Which team had the most retirements in 2022?')

# --------------------------------------------------------------------------
# 3. Head-to-head
# --------------------------------------------------------------------------
_H2H_MATCH = f"""
MATCH (da:Driver {{driverId: $driver_id}})<-[:BY_DRIVER]-(a:Result)-[:FOR_RACE]->(r:Race)
      <-[:FOR_RACE]-(b:Result)-[:BY_DRIVER]->(db:Driver {{driverId: $driver_b_id}}),
      (a)-[:FOR_CONSTRUCTOR]->(k:Constructor)<-[:FOR_CONSTRUCTOR]-(b)
WHERE {YEARS}
  AND ($constructor_id IS NULL OR k.constructorId = $constructor_id)
WITH da, db, k, r, min(a.positionOrder) AS pa, min(b.positionOrder) AS pb"""

H2H_TEAMMATES = Template(
    id='h2h_teammates', intent='head_to_head',
    description='Two drivers compared in races where they drove for the same constructor: '
                'shared races and who finished ahead (by positionOrder), per team plus a total row.',
    cypher=f"""{_H2H_MATCH}
WITH da, db, k, count(r) AS shared,
     sum(CASE WHEN pa < pb THEN 1 ELSE 0 END) AS a_ahead,
     sum(CASE WHEN pb < pa THEN 1 ELSE 0 END) AS b_ahead,
     min(r.year) AS fy, max(r.year) AS ly
RETURN {DRIVER_NAME.format(a='da')} AS Driver_A, {DRIVER_NAME.format(a='db')} AS Driver_B,
       k.constructor_name AS Constructor, shared AS Shared_Races,
       a_ahead AS Driver_A_Ahead, b_ahead AS Driver_B_Ahead, fy AS First_Year, ly AS Last_Year
ORDER BY Shared_Races DESC, Constructor ASC
LIMIT 10
UNION ALL{_H2H_MATCH}
WITH da, db, count(r) AS shared,
     sum(CASE WHEN pa < pb THEN 1 ELSE 0 END) AS a_ahead,
     sum(CASE WHEN pb < pa THEN 1 ELSE 0 END) AS b_ahead,
     min(r.year) AS fy, max(r.year) AS ly
RETURN {DRIVER_NAME.format(a='da')} AS Driver_A, {DRIVER_NAME.format(a='db')} AS Driver_B,
       'ALL SHARED TEAMS (total)' AS Constructor, shared AS Shared_Races,
       a_ahead AS Driver_A_Ahead, b_ahead AS Driver_B_Ahead, fy AS First_Year, ly AS Last_Year
LIMIT 1""",
    required=('driver_id', 'driver_b_id'), optional=('constructor_id', 'year_from', 'year_to'),
    result_type='table', fallback='h2h_all_races',
    scope='Only races where both drivers drove for the same constructor. "Ahead" compares '
          'positionOrder, so it also counts races where one or both retired. If a driver had two '
          'results in one race (old shared drives), their best positionOrder is used. The last row '
          'is the total over all shared teams.',
    hops='Result→Race←Result, both Results→Constructor, Results→Driver',
    example='Who finished ahead more often, Norris or Ricciardo at McLaren?')

H2H_ALL_RACES = Template(
    id='h2h_all_races', intent='head_to_head',
    description='Two drivers compared in every race both entered, whatever their teams.',
    cypher=f"""
MATCH (da:Driver {{driverId: $driver_id}})<-[:BY_DRIVER]-(a:Result)-[:FOR_RACE]->(r:Race)
      <-[:FOR_RACE]-(b:Result)-[:BY_DRIVER]->(db:Driver {{driverId: $driver_b_id}})
WHERE {YEARS}
WITH da, db, r, min(a.positionOrder) AS pa, min(b.positionOrder) AS pb
WITH da, db, count(r) AS shared,
     sum(CASE WHEN pa < pb THEN 1 ELSE 0 END) AS a_ahead,
     sum(CASE WHEN pb < pa THEN 1 ELSE 0 END) AS b_ahead,
     min(r.year) AS fy, max(r.year) AS ly
RETURN {DRIVER_NAME.format(a='da')} AS Driver_A, {DRIVER_NAME.format(a='db')} AS Driver_B,
       shared AS Shared_Races, a_ahead AS Driver_A_Ahead, b_ahead AS Driver_B_Ahead,
       fy AS First_Year, ly AS Last_Year
LIMIT 1""",
    required=('driver_id', 'driver_b_id'), optional=('year_from', 'year_to'),
    result_type='value', coverage_column='Shared_Races',
    scope='The two drivers were never teammates in the requested period, so this compares every '
          'race both of them entered, in any team. "Ahead" compares positionOrder.',
    hops='Result→Race←Result, Results→Driver',
    example='Who finished ahead more often, Hamilton or Verstappen?')

# --------------------------------------------------------------------------
# 4. Race and circuit facts
# --------------------------------------------------------------------------
RACE_PODIUM = Template(
    id='race_podium', intent='race_circuit_facts',
    description='Winner and podium of a race, identified by Grand Prix name or circuit, and year.',
    cypher=f"""
MATCH (res:Result)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit),
      (res)-[:BY_DRIVER]->(d:Driver), (res)-[:FOR_CONSTRUCTOR]->(k:Constructor),
      (res)-[:HAS_STATUS]->(st:Status)
WHERE r.year = $year
  AND ($race_name IS NULL OR r.name = $race_name)
  AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
  AND res.position <= 3
RETURN r.name AS Race, r.year AS Year, toString(r.date) AS Date, c.circuit_name AS Circuit,
       res.position AS Position, {DRIVER_NAME.format(a='d')} AS Driver,
       k.constructor_name AS Constructor, res.grid AS Grid, res.points AS Points,
       st.status AS Status,
       {edges_expr(('res', 'Result', 'FOR_RACE', 'r', 'Race'), ('r', 'Race', 'AT_CIRCUIT', 'c', 'Circuit'),
                   ('res', 'Result', 'BY_DRIVER', 'd', 'Driver'),
                   ('res', 'Result', 'FOR_CONSTRUCTOR', 'k', 'Constructor'))}
ORDER BY Date ASC, Position ASC, Driver ASC
LIMIT 12""",
    required=('year',), optional=('race_name', 'circuit_id'),
    result_type='graph',
    scope='Podium = classified positions 1–3 of the Grand Prix (sprints excluded). In the 1950s a '
          'shared drive can put two drivers on the same position.',
    hops='Result→Race→Circuit, Result→Driver, Result→Constructor',
    example='Who won the 2019 German Grand Prix?')

RACE_HISTORY = Template(
    id='race_history', intent='race_circuit_facts',
    description='Winners of a Grand Prix across the years (most recent first).',
    cypher=f"""
MATCH (res:Result)-[:FOR_RACE]->(r:Race {{name: $race_name}})-[:AT_CIRCUIT]->(c:Circuit),
      (res)-[:BY_DRIVER]->(d:Driver), (res)-[:FOR_CONSTRUCTOR]->(k:Constructor)
WHERE res.position = 1 AND {YEARS}
WITH r, c, res, d, k ORDER BY r.date DESC
WITH count(DISTINCT r) AS editions,
     collect({{Year: r.year, Winner: {DRIVER_NAME.format(a='d')}, Constructor: k.constructor_name,
              Circuit: c.circuit_name,
              _edges: [{{s_label: 'Result', s_id: res.resultId, s_name: 'Result #' + toString(res.resultId) + ' (P1)',
                        rel: 'FOR_RACE', t_label: 'Race', t_id: r.raceId, t_name: toString(r.year) + ' ' + r.name}},
                       {{s_label: 'Result', s_id: res.resultId, s_name: 'Result #' + toString(res.resultId) + ' (P1)',
                        rel: 'BY_DRIVER', t_label: 'Driver', t_id: d.driverId, t_name: {DRIVER_NAME.format(a='d')}}}]}}) AS rows
UNWIND rows[0..15] AS row
RETURN $race_name AS Race, editions AS Editions_In_Graph, row.Year AS Year,
       row.Winner AS Winner, row.Constructor AS Constructor, row.Circuit AS Circuit,
       row._edges AS _edges
LIMIT 15""",
    required=('race_name',), optional=('year_from', 'year_to'),
    result_type='graph',
    scope='Editions of this Grand Prix name in the graph (1950–2024), most recent 15 listed. '
          'Races renamed over time (e.g. Brazilian → São Paulo Grand Prix) are separate names.',
    hops='Result→Race→Circuit, Result→Driver, Result→Constructor',
    example='Who has won the Monaco Grand Prix recently?')

SEASON_RACE_WINNERS = Template(
    id='season_race_winners', intent='race_circuit_facts',
    description='Every race of a season with its winner.',
    cypher=f"""
MATCH (res:Result)-[:FOR_RACE]->(r:Race)-[:IN_SEASON]->(s:Season),
      (r)-[:AT_CIRCUIT]->(c:Circuit),
      (res)-[:BY_DRIVER]->(d:Driver), (res)-[:FOR_CONSTRUCTOR]->(k:Constructor)
WHERE s.year = $year AND res.position = 1
RETURN r.round AS Round, r.name AS Race, toString(r.date) AS Date, c.circuit_name AS Circuit,
       {DRIVER_NAME.format(a='d')} AS Winner, k.constructor_name AS Constructor,
       {edges_expr(('res', 'Result', 'FOR_RACE', 'r', 'Race'), ('r', 'Race', 'IN_SEASON', 's', 'Season'),
                   ('res', 'Result', 'BY_DRIVER', 'd', 'Driver'))}
ORDER BY Round ASC, Winner ASC
LIMIT 30""",
    required=('year',), result_type='graph',
    scope='Grand Prix winners of the season (sprint races excluded).',
    hops='Result→Race→Season, Race→Circuit, Result→Driver, Result→Constructor',
    example='Who won each race in 2021?')

CIRCUIT_FACTS = Template(
    id='circuit_facts', intent='race_circuit_facts',
    description='Location of a circuit and the Grands Prix held there.',
    cypher="""
MATCH (c:Circuit {circuitId: $circuit_id})
OPTIONAL MATCH (r:Race)-[:AT_CIRCUIT]->(c)
WHERE ($year_from IS NULL OR r.year >= $year_from) AND ($year_to IS NULL OR r.year <= $year_to)
WITH c, r ORDER BY r.date ASC
WITH c, count(r) AS held, min(r.year) AS first_year, max(r.year) AS last_year,
     collect(DISTINCT r.name) AS names,
     collect({s_label: 'Race', s_id: r.raceId, s_name: toString(r.year) + ' ' + r.name, rel: 'AT_CIRCUIT',
              t_label: 'Circuit', t_id: c.circuitId, t_name: c.circuit_name}) AS edges
RETURN c.circuit_name AS Circuit, c.circuit_loc AS Location, c.circuit_country AS Country,
       c.lat AS Latitude, c.lng AS Longitude, held AS Races_Held,
       first_year AS First_Year, last_year AS Last_Year, names AS Grand_Prix_Names,
       CASE WHEN held = 0 THEN [] ELSE edges[-10..] END AS _edges
LIMIT 1""",
    required=('circuit_id',), optional=('year_from', 'year_to'),
    result_type='graph',
    scope='Races_Held counts Grand Prix (Race nodes) at this circuit in the graph (1950–2024) and the '
          'requested years. Location and country are as stored on the Circuit node. The trace draws '
          'the 10 most recent races.',
    hops='Race→Circuit',
    example='In which country is the Suzuka circuit? / Which races were held at Monza?')

# --------------------------------------------------------------------------
# 5. Qualifying and grid
# --------------------------------------------------------------------------
RACE_QUALIFYING = Template(
    id='race_qualifying', intent='qualifying_grid',
    description='Qualifying order of a race (pole and front positions), or one driver in it.',
    cypher=f"""
MATCH (q:Qualifying)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit),
      (q)-[:BY_DRIVER]->(d:Driver), (q)-[:FOR_CONSTRUCTOR]->(k:Constructor)
WHERE r.year = $year
  AND ($race_name IS NULL OR r.name = $race_name)
  AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
  AND (($driver_id IS NULL AND q.position <= 3) OR d.driverId = $driver_id)
RETURN r.name AS Race, r.year AS Year, q.position AS Qualifying_Position,
       {DRIVER_NAME.format(a='d')} AS Driver, k.constructor_name AS Constructor,
       q.q1 AS Q1, q.q2 AS Q2, q.q3 AS Q3,
       {edges_expr(('q', 'Qualifying', 'FOR_RACE', 'r', 'Race'), ('q', 'Qualifying', 'BY_DRIVER', 'd', 'Driver'),
                   ('q', 'Qualifying', 'FOR_CONSTRUCTOR', 'k', 'Constructor'))}
ORDER BY Race ASC, Qualifying_Position ASC
LIMIT 10""",
    required=('year',), optional=('race_name', 'circuit_id', 'driver_id'),
    result_type='graph', fallback='race_starting_grid',
    scope='Qualifying sessions are in the graph from 1994 (complete from 2003). Pole = qualifying '
          'position 1; the starting grid can differ because of penalties. Q2/Q3 exist only from 2006.',
    hops='Qualifying→Race→Circuit, Qualifying→Driver, Qualifying→Constructor',
    example='Who took pole position at the 2022 Monaco Grand Prix?')

RACE_STARTING_GRID = Template(
    id='race_starting_grid', intent='qualifying_grid',
    description='Front of the starting grid of a race (from race results), used when the race '
                'has no qualifying data.',
    cypher=f"""
MATCH (res:Result)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit),
      (res)-[:BY_DRIVER]->(d:Driver), (res)-[:FOR_CONSTRUCTOR]->(k:Constructor)
WHERE r.year = $year
  AND ($race_name IS NULL OR r.name = $race_name)
  AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
  AND (($driver_id IS NULL AND res.grid >= 1 AND res.grid <= 3) OR d.driverId = $driver_id)
RETURN r.name AS Race, r.year AS Year, res.grid AS Grid_Position,
       {DRIVER_NAME.format(a='d')} AS Driver, k.constructor_name AS Constructor,
       res.positionOrder AS Finish,
       {edges_expr(('res', 'Result', 'FOR_RACE', 'r', 'Race'), ('res', 'Result', 'BY_DRIVER', 'd', 'Driver'),
                   ('res', 'Result', 'FOR_CONSTRUCTOR', 'k', 'Constructor'))}
ORDER BY Race ASC, Grid_Position ASC
LIMIT 10""",
    required=('year',), optional=('race_name', 'circuit_id', 'driver_id'),
    result_type='graph',
    scope='No qualifying session is stored for this race, so this is the starting grid from the '
          'race results (grid 1 = started first). Grid 0 means a pit-lane start.',
    hops='Result→Race→Circuit, Result→Driver, Result→Constructor',
    example='Who started first at the 1988 Monaco Grand Prix?')

DRIVER_QUALIFYING = Template(
    id='driver_qualifying', intent='qualifying_grid',
    description="A driver's qualifying record: sessions, poles, front rows, Q3 appearances and "
                "average qualifying position, plus starts from grid 1 in race results.",
    cypher=f"""
MATCH (d:Driver {{driverId: $driver_id}})
OPTIONAL MATCH (q:Qualifying)-[:BY_DRIVER]->(d), (q)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit)
WHERE {YEARS} AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
WITH d, count(q) AS sessions,
     sum(CASE WHEN q.position = 1 THEN 1 ELSE 0 END) AS poles,
     sum(CASE WHEN q.position <= 2 THEN 1 ELSE 0 END) AS front_rows,
     sum(CASE WHEN q.q3 IS NOT NULL THEN 1 ELSE 0 END) AS q3,
     sum(coalesce(q.position, 0)) AS q_sum
OPTIONAL MATCH (res:Result)-[:BY_DRIVER]->(d), (res)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit)
WHERE {YEARS} AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
WITH d, sessions, poles, front_rows, q3, q_sum, count(res) AS entries,
     sum(CASE WHEN res.grid = 1 THEN 1 ELSE 0 END) AS grid_one
RETURN {DRIVER_NAME.format(a='d')} AS Driver, sessions AS Qualifying_Sessions, poles AS Poles,
       front_rows AS Front_Row_Qualifying, q3 AS Q3_Appearances,
       CASE WHEN sessions = 0 THEN null ELSE round(100.0 * q_sum / sessions) / 100.0 END AS Avg_Qualifying_Position,
       entries AS Race_Entries, grid_one AS Starts_From_Grid_1
LIMIT 1""",
    required=('driver_id',), optional=('year_from', 'year_to', 'circuit_id'),
    result_type='value', coverage_column='Race_Entries',
    scope='Poles, front rows, Q3 appearances and the average come from Qualifying nodes, which '
          'exist from 1994 (complete from 2003); Q3 exists only from 2006. Starts_From_Grid_1 comes '
          'from race results for all eras and can differ from poles because of grid penalties.',
    hops='Qualifying→Race→Circuit, Result→Race→Circuit, both →Driver',
    example='How many times did Hamilton reach Q3 in 2020?')

SEASON_POLES = Template(
    id='season_poles', intent='qualifying_grid',
    description='Drivers with the most pole positions (qualifying P1) in a year range.',
    cypher=f"""
MATCH (q:Qualifying)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit),
      (q)-[:BY_DRIVER]->(d:Driver)
WHERE {YEARS} AND ($circuit_id IS NULL OR c.circuitId = $circuit_id) AND q.position = 1
WITH d, count(q) AS poles
RETURN {DRIVER_NAME.format(a='d')} AS Driver, poles AS Poles
ORDER BY Poles DESC, Driver ASC
LIMIT 10""",
    required=(), optional=('year_from', 'year_to', 'circuit_id'),
    result_type='table', fallback='season_grid_poles',
    scope='Pole = qualifying position 1, from Qualifying nodes (1994 onward). Top 10 rows only.',
    hops='Qualifying→Race→Circuit, Qualifying→Driver',
    example='Who started from pole most often in 2019?')

SEASON_GRID_POLES = Template(
    id='season_grid_poles', intent='qualifying_grid',
    description='Drivers who started from grid position 1 most often (race results), for eras '
                'without qualifying data.',
    cypher=f"""
MATCH (res:Result)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit),
      (res)-[:BY_DRIVER]->(d:Driver)
WHERE {YEARS} AND ($circuit_id IS NULL OR c.circuitId = $circuit_id) AND res.grid = 1
WITH d, count(res) AS starts
RETURN {DRIVER_NAME.format(a='d')} AS Driver, starts AS Starts_From_Grid_1
ORDER BY Starts_From_Grid_1 DESC, Driver ASC
LIMIT 10""",
    required=(), optional=('year_from', 'year_to', 'circuit_id'),
    result_type='table',
    scope='No qualifying sessions are stored for these years, so this counts starts from grid '
          'position 1 in the race results.',
    hops='Result→Race→Circuit, Result→Driver',
    example='Who started first most often in 1988?')

GRID_GAINS = Template(
    id='grid_gains', intent='qualifying_grid',
    description='Biggest gains from starting grid to finishing position, for a race, circuit, '
                'season or driver.',
    cypher=f"""
MATCH (res:Result)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit),
      (res)-[:BY_DRIVER]->(d:Driver), (res)-[:FOR_CONSTRUCTOR]->(k:Constructor)
WHERE {YEARS}
  AND ($race_name IS NULL OR r.name = $race_name)
  AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
  AND ($driver_id IS NULL OR d.driverId = $driver_id)
  AND res.grid > 0 AND res.position IS NOT NULL
RETURN {DRIVER_NAME.format(a='d')} AS Driver, k.constructor_name AS Constructor,
       r.name AS Race, r.year AS Year, res.grid AS Grid, res.position AS Finish,
       res.grid - res.position AS Places_Gained,
       {edges_expr(('res', 'Result', 'FOR_RACE', 'r', 'Race'), ('res', 'Result', 'BY_DRIVER', 'd', 'Driver'),
                   ('r', 'Race', 'AT_CIRCUIT', 'c', 'Circuit'))}
ORDER BY Places_Gained DESC, Finish ASC, Year DESC
LIMIT 5""",
    required=(), optional=('year_from', 'year_to', 'race_name', 'circuit_id', 'driver_id'),
    result_type='graph',
    scope='Places gained = grid position − classified finishing position. Pit-lane starts (grid 0) '
          'and non-classified finishers are excluded. Top 5 rows only.',
    hops='Result→Race→Circuit, Result→Driver, Result→Constructor',
    example='Which driver gained the most places from the grid at Monza in 2021?')

# --------------------------------------------------------------------------
# 6. Pit stops
# --------------------------------------------------------------------------
PIT_EXTREMES = Template(
    id='pit_extremes', intent='pit_stops',
    description='Fastest (or slowest) pit stops of a race, circuit or season.',
    cypher=f"""
MATCH (p:PitStop)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit),
      (p)-[:BY_DRIVER]->(d:Driver)
WHERE {YEARS}
  AND ($race_name IS NULL OR r.name = $race_name)
  AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
  AND ($driver_id IS NULL OR d.driverId = $driver_id)
  AND p.milliseconds IS NOT NULL
RETURN {DRIVER_NAME.format(a='d')} AS Driver, r.name AS Race, r.year AS Year,
       p.stop AS Stop_Number, p.lap AS Lap, p.duration AS Duration,
       toFloat(p.milliseconds) / 1000.0 AS Duration_Seconds,
       {edges_expr(('p', 'PitStop', 'FOR_RACE', 'r', 'Race'), ('p', 'PitStop', 'BY_DRIVER', 'd', 'Driver'))}
ORDER BY CASE $sort WHEN 'slowest' THEN -Duration_Seconds ELSE Duration_Seconds END ASC, Driver ASC
LIMIT 5""",
    required=('sort',), optional=('year_from', 'year_to', 'race_name', 'circuit_id', 'driver_id'),
    result_type='graph',
    scope='Pit-stop data covers 2011–2024. Duration is the time from pit entry to pit exit (whole '
          'pit-lane time), not the stationary tyre change. Very long "stops" can be red-flag '
          'periods. Top 5 rows only.',
    hops='PitStop→Race→Circuit, PitStop→Driver',
    example='What was the fastest pit stop at the 2023 Qatar Grand Prix?')

PIT_DRIVER_RACE = Template(
    id='pit_driver_race', intent='pit_stops',
    description="Every pit stop a driver made in one race.",
    cypher=f"""
MATCH (p:PitStop)-[:BY_DRIVER]->(d:Driver {{driverId: $driver_id}}),
      (p)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit)
WHERE r.year = $year
  AND ($race_name IS NULL OR r.name = $race_name)
  AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
WITH d, r, p ORDER BY r.date ASC, p.stop ASC
WITH d, r, collect(p) AS stops
UNWIND stops AS p
RETURN {DRIVER_NAME.format(a='d')} AS Driver, r.name AS Race, r.year AS Year,
       size(stops) AS Total_Stops_In_Race, p.stop AS Stop_Number, p.lap AS Lap,
       p.duration AS Duration,
       {edges_expr(('p', 'PitStop', 'FOR_RACE', 'r', 'Race'), ('p', 'PitStop', 'BY_DRIVER', 'd', 'Driver'))}
LIMIT 20""",
    required=('driver_id', 'year'), optional=('race_name', 'circuit_id'),
    result_type='graph',
    scope='Pit-stop data covers 2011–2024. Duration is pit-lane time (entry to exit).',
    hops='PitStop→Race→Circuit, PitStop→Driver',
    example='How many pit stops did Verstappen make at the 2022 Dutch Grand Prix?')

PIT_AVERAGE = Template(
    id='pit_average', intent='pit_stops',
    description='Average number of pit stops per driver for a race, circuit or season '
                '(optionally for one driver).',
    cypher=f"""
MATCH (p:PitStop)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit),
      (p)-[:BY_DRIVER]->(d:Driver)
WHERE {YEARS}
  AND ($race_name IS NULL OR r.name = $race_name)
  AND ($circuit_id IS NULL OR c.circuitId = $circuit_id)
  AND ($driver_id IS NULL OR d.driverId = $driver_id)
WITH r, d, count(p) AS stops
WITH count(DISTINCT r) AS races, count(*) AS driver_races, sum(stops) AS total,
     max(stops) AS max_stops
WHERE driver_races > 0
RETURN races AS Races, driver_races AS Driver_Race_Entries_With_Stops, total AS Total_Stops,
       round(100.0 * total / driver_races) / 100.0 AS Avg_Stops_Per_Driver, max_stops AS Max_Stops_By_One_Driver
LIMIT 1""",
    required=(), optional=('year_from', 'year_to', 'race_name', 'circuit_id', 'driver_id'),
    result_type='value', coverage_column='Total_Stops',
    scope='Pit-stop data covers 2011–2024. The average is over drivers who made at least one stop '
          'in a race (drivers with zero stops have no PitStop nodes). Red-flag tyre changes can '
          'be recorded as stops.',
    hops='PitStop→Race→Circuit, PitStop→Driver',
    example='What is the average number of stops per driver in the 2021 Bahrain Grand Prix?')

# --------------------------------------------------------------------------
# 7. Season and history
# --------------------------------------------------------------------------
SEASON_DRIVER_COUNT = Template(
    id='season_driver_count', intent='season_history',
    description='How many drivers took part in a season (or year range), and how many races.',
    cypher=f"""
MATCH (res:Result)-[:FOR_RACE]->(r:Race)-[:IN_SEASON]->(s:Season),
      (res)-[:BY_DRIVER]->(d:Driver), (res)-[:HAS_STATUS]->(st:Status)
WHERE ($year_from IS NULL OR s.year >= $year_from) AND ($year_to IS NULL OR s.year <= $year_to)
WITH count(DISTINCT d) AS entered, count(DISTINCT CASE WHEN {STARTED} THEN d END) AS started,
     count(DISTINCT r) AS races, collect(DISTINCT {DRIVER_NAME.format(a='d')}) AS names
WHERE races > 0
RETURN entered AS Drivers_Entered, started AS Drivers_Who_Started, races AS Races,
       size(names) > 40 AS Name_List_Truncated, names[0..40] AS Driver_Names
LIMIT 1""",
    required=(), optional=('year_from', 'year_to'),
    result_type='value', coverage_column='Races',
    scope='Drivers_Entered counts drivers with at least one race entry (Result) in the season, '
          'including non-qualifiers; Drivers_Who_Started excludes entries that never started. '
          'At most 40 names are listed.',
    hops='Result→Race→Season, Result→Driver, Result→Status',
    example='How many drivers raced in the 2010 season?')

TEAM_CHANGES = Template(
    id='team_changes', intent='season_history',
    description='Drivers whose main team (primary constructor) changed between two seasons.',
    cypher="""
MATCH (res:Result)-[:BY_DRIVER]->(d:Driver),
      (res)-[:FOR_RACE]->(r:Race), (res)-[:FOR_CONSTRUCTOR]->(k:Constructor)
WHERE r.year = $year_before OR r.year = $year_after
WITH d, r.year AS year, k, count(res) AS entries
ORDER BY entries DESC, k.constructorId ASC
WITH d, year, head(collect(k)) AS primary_team
WITH d, collect({year: year, team: primary_team}) AS seasons
WHERE size(seasons) = 2
WITH d, head([s IN seasons WHERE s.year = $year_before | s.team]) AS before_team,
        head([s IN seasons WHERE s.year = $year_after | s.team]) AS after_team
ORDER BY d.surname ASC, d.forename ASC
WITH count(d) AS both_seasons,
     collect(CASE WHEN before_team.constructorId <> after_team.constructorId
                  THEN {driver: d.forename + ' ' + d.surname,
                        before: before_team.constructor_name, after: after_team.constructor_name}
             END) AS changes
WHERE both_seasons > 0
UNWIND (CASE WHEN size(changes) = 0 THEN [null] ELSE changes END) AS ch
RETURN $year_before AS Year_Before, $year_after AS Year_After,
       both_seasons AS Drivers_In_Both_Seasons, size(changes) AS Drivers_Changed,
       ch.driver AS Driver, ch.before AS Team_Before, ch.after AS Team_After
LIMIT 40""",
    required=('year_before', 'year_after'),
    result_type='table', coverage_column='Drivers_In_Both_Seasons',
    scope='Primary constructor = the constructor with the most race entries for the driver in that '
          'season (ties → lower constructorId), as in Milestone 2. Only drivers with entries in both '
          'seasons are compared; renamed teams with a new constructor id count as a change.',
    hops='Result→Race, Result→Driver, Result→Constructor',
    example='Which drivers changed teams between 2020 and 2021?')

# --------------------------------------------------------------------------
# 8. Driver profile (the extra, 10th intent)
# --------------------------------------------------------------------------
DRIVER_PROFILE = Template(
    id='driver_profile', intent='driver_profile',
    description="A driver's personal details (code, number, nationality, date of birth) and the "
                "constructors they drove for.",
    cypher=f"""
MATCH (d:Driver {{driverId: $driver_id}})
OPTIONAL MATCH (res:Result)-[:BY_DRIVER]->(d), (res)-[:FOR_RACE]->(r:Race),
               (res)-[:FOR_CONSTRUCTOR]->(k:Constructor)
WITH d, k, min(r.year) AS fy, max(r.year) AS ly, count(res) AS n
ORDER BY fy ASC
WITH d, sum(n) AS entries, min(fy) AS first_year, max(ly) AS last_year,
     collect(CASE WHEN k IS NULL THEN null
                  ELSE k.constructor_name + ' (' + toString(fy) + '–' + toString(ly) + ', '
                       + toString(n) + ' entries)' END) AS teams
RETURN {DRIVER_NAME.format(a='d')} AS Driver, d.code AS Code, d.number AS Permanent_Number,
       d.nationality AS Nationality, toString(d.dob) AS Date_Of_Birth,
       entries AS Race_Entries, first_year AS First_Season, last_year AS Last_Season,
       teams AS Constructors
LIMIT 1""",
    required=('driver_id',),
    result_type='value',
    scope='Personal details as stored on the Driver node (code and permanent number exist mainly '
          'for modern drivers). Constructors and seasons come from race results 1950–2024.',
    hops='Driver, Result→Driver, Result→Race, Result→Constructor',
    example='What nationality is Alonso?')

# --------------------------------------------------------------------------
# Pre-race graph facts for the podium explainer (Section 4.c).
# Every one is restricted to races strictly before the scored race's date.
# --------------------------------------------------------------------------
PRE_DRIVER_AT_CIRCUIT = Template(
    id='pre_driver_at_circuit', intent='podium_prediction',
    description="The driver's record at this circuit in races before the scored race.",
    cypher=f"""
MATCH (res:Result)-[:BY_DRIVER]->(d:Driver {{driverId: $driver_id}}),
      (res)-[:FOR_RACE]->(r:Race)-[:AT_CIRCUIT]->(c:Circuit {{circuitId: $circuit_id}}),
      (res)-[:HAS_STATUS]->(st:Status)
WHERE r.date < date($before_date) AND {STARTED}
WITH d, c, count(DISTINCT r) AS starts,
     sum(CASE WHEN res.position = 1 THEN 1 ELSE 0 END) AS wins,
     sum(CASE WHEN res.position <= 3 THEN 1 ELSE 0 END) AS podiums,
     sum(res.positionOrder) AS finish_sum, count(res) AS n,
     min(res.positionOrder) AS best, max(r.year) AS last_year
RETURN {DRIVER_NAME.format(a='d')} AS Driver, c.circuit_name AS Circuit, starts AS Starts_Here_Before,
       wins AS Wins_Here_Before, podiums AS Podiums_Here_Before,
       round(100.0 * finish_sum / n) / 100.0 AS Avg_Finish_Here_Before, best AS Best_Finish_Here_Before,
       last_year AS Last_Year_Raced_Here
LIMIT 1""",
    required=('driver_id', 'circuit_id', 'before_date'), result_type='value',
    coverage_column='Starts_Here_Before',
    scope='Only races at this circuit strictly before the scored race date.',
    hops='Result→Race→Circuit, Result→Driver, Result→Status')

PRE_DRIVER_SEASON = Template(
    id='pre_driver_season', intent='podium_prediction',
    description="The driver's results earlier in the same season, before the scored race.",
    cypher="""
MATCH (res:Result)-[:BY_DRIVER]->(d:Driver {driverId: $driver_id}),
      (res)-[:FOR_RACE]->(r:Race)-[:IN_SEASON]->(s:Season {year: $year})
WHERE r.date < date($before_date)
WITH d, count(DISTINCT r) AS races, sum(res.points) AS points,
     sum(CASE WHEN res.position = 1 THEN 1 ELSE 0 END) AS wins,
     sum(CASE WHEN res.position <= 3 THEN 1 ELSE 0 END) AS podiums
RETURN d.forename + ' ' + d.surname AS Driver, races AS Races_Earlier_This_Season,
       points AS Points_Earlier_This_Season, wins AS Wins_Earlier_This_Season,
       podiums AS Podiums_Earlier_This_Season
LIMIT 1""",
    required=('driver_id', 'year', 'before_date'), result_type='value',
    coverage_column='Races_Earlier_This_Season',
    scope='Same season, races strictly before the scored race. Grand Prix points only.',
    hops='Result→Race→Season, Result→Driver')

PRE_CONSTRUCTOR_RELIABILITY = Template(
    id='pre_constructor_reliability', intent='podium_prediction',
    description="The constructor's reliability over the previous and current season, before the "
                "scored race.",
    cypher=f"""
MATCH (res:Result)-[:FOR_CONSTRUCTOR]->(k:Constructor {{constructorId: $constructor_id}}),
      (res)-[:FOR_RACE]->(r:Race), (res)-[:HAS_STATUS]->(st:Status)
WHERE r.date < date($before_date) AND r.year >= $year - 1
WITH k, count(res) AS entries, sum(CASE WHEN {CLASSIFIED} THEN 1 ELSE 0 END) AS classified,
     sum(CASE WHEN res.position <= 3 THEN 1 ELSE 0 END) AS podiums
RETURN k.constructor_name AS Constructor, entries AS Team_Entries_Since_Last_Season,
       classified AS Team_Classified_Finishes,
       round(1000.0 * classified / entries) / 1000.0 AS Team_Reliability,
       podiums AS Team_Podiums_Since_Last_Season
LIMIT 1""",
    required=('constructor_id', 'year', 'before_date'), result_type='value',
    coverage_column='Team_Entries_Since_Last_Season',
    scope='Previous season plus the current season up to (not including) the scored race.',
    hops='Result→Constructor, Result→Race, Result→Status')


ALL_TEMPLATES = [
    DRIVER_STATS, SEASON_DRIVER_TABLE, CONSTRUCTOR_STATS, CONSTRUCTOR_TABLE,
    H2H_TEAMMATES, H2H_ALL_RACES, RACE_PODIUM, RACE_HISTORY, SEASON_RACE_WINNERS, CIRCUIT_FACTS,
    RACE_QUALIFYING, RACE_STARTING_GRID, DRIVER_QUALIFYING, SEASON_POLES, SEASON_GRID_POLES,
    GRID_GAINS, PIT_EXTREMES, PIT_DRIVER_RACE, PIT_AVERAGE, SEASON_DRIVER_COUNT, TEAM_CHANGES,
    DRIVER_PROFILE, PRE_DRIVER_AT_CIRCUIT, PRE_DRIVER_SEASON, PRE_CONSTRUCTOR_RELIABILITY,
]
TEMPLATES = {t.id: t for t in ALL_TEMPLATES}

# The question types (intents) the retrieval layer answers; the other two intents
# of the classifier are out_of_scope (no retrieval) and podium_prediction (Section 4).
RETRIEVAL_INTENTS = [
    'driver_performance', 'constructor_performance', 'head_to_head', 'race_circuit_facts',
    'qualifying_grid', 'pit_stops', 'season_history', 'driver_profile',
]

# Data coverage of the graph, used to explain empty results.
COVERAGE = {
    'results': (1950, 2024),
    'qualifying': (1994, 2024),
    'pit_stops': (2011, 2024),
}
