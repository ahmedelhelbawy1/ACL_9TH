"""The grounded-answer prompt (Member 3, Section 3.a).

The prompt has the three required parts:
  1. PERSONA  - who the model is (system message)
  2. CONTEXT  - the user's question, the detected intent, the extracted entities and the retrieved
                results, plus the template's description and the scope of the figures
  3. TASK     - answer only from the context, quote numbers exactly, say when the context is not
                enough, state the scope, never add a count or a name

Two prompting styles are supported for the comparison required by the brief:
  zero_shot - persona + context + task only
  few_shot  - the same, preceded by three worked examples (question + context -> ideal answer)

Two prompt versions exist for the before-and-after note:
  v1 - the first version, used for the first evaluation run
  v2 - the improved version, written after reading the v1 failures (see docs/MEMBER3.md)
"""
from __future__ import annotations

import json
from typing import Any

DEFAULT_STYLE = 'few_shot'
DEFAULT_VERSION = 'v2'
STYLES = ('zero_shot', 'few_shot')
VERSIONS = ('v1', 'v2')

# --------------------------------------------------------------------------- 1. persona
PERSONA = {
    'v1': ('You are PitWall, a Formula 1 statistics assistant. You answer fans\' questions using only the '
           'facts retrieved from a Formula 1 knowledge graph that covers the 1950-2024 seasons.'),
    'v2': ('You are PitWall, a Formula 1 statistics assistant working on a team\'s pit wall. Your job is to '
           'read the rows retrieved from a Formula 1 knowledge graph (1950-2024 seasons) and turn them into '
           'a short, friendly and exact answer for a fan. You never use your own memory of Formula 1: '
           'if a fact is not in the retrieved rows, you do not know it.'),
}

# --------------------------------------------------------------------------- 3. task
TASK = {
    'v1': """Answer the QUESTION using only the CONTEXT above.
- Quote numbers and names exactly as they appear in the results.
- If the results are empty or do not answer the question, say that the knowledge graph has no data for it.
- In one short sentence, state the scope of the figures (use scope_of_figures).
- Do not add any count, name or fact that is not in the context.
- Be conversational and brief (1-4 sentences).""",

    # v2 was written after reading the failures of the first evaluation run (v1). Each rule fixes one
    # problem observed in those answers; the list is in docs/MEMBER3.md.
    'v2': """Answer the QUESTION using only the CONTEXT above. Follow these rules:
1. Start with a direct answer to the question in the first sentence.
2. Copy every number, date and name exactly as written in "results": digits, not words ("31", not
   "thirty-one"), dates in the same form ("1997-10-16"), the same decimals. Do NOT compute new numbers.
3. State every count the question needs. If the results give a total (for example how many drivers
   changed teams), say it. In a comparison, give both sides (for example "32 times, against 12").
4. The results are already sorted: the first row is the top result. Never pick another row as the answer.
5. Never mention a driver, team, race, year or number that is not in the context. Do not use your own
   Formula 1 knowledge, even if you think the data is incomplete or different from what you remember.
6. If "results" is empty, or does not contain what the question asks for, reply exactly:
   "The knowledge graph has no data to answer that question." and nothing else.
7. End with ONE short, plain sentence (at most 20 words) on what the figures cover, based on
   "scope_of_figures". Do not copy its technical definitions.
8. Write plain text for a fan: no markdown, bold, bullet points or emoji, and no column names such as
   Grid_Position, Team_Before or Driver_A_Ahead. 1-4 sentences.""",
}


# --------------------------------------------------------------------------- 2. context
def entity_view(entities: dict | None) -> dict[str, Any]:
    """Member 1's entities, shown by name (ids are for Cypher, not for the reader)."""
    e = entities or {}
    view = {
        'drivers': [d.get('name', d.get('driverId')) for d in e.get('drivers') or []],
        'constructors': [c.get('name', c.get('constructorId')) for c in e.get('constructors') or []],
        'circuits': [c.get('name', c.get('circuitId')) for c in e.get('circuits') or []],
        'races': list(e.get('races') or []),
        'year_from': e.get('year_from'),
        'year_to': e.get('year_to'),
    }
    return {k: v for k, v in view.items() if v not in (None, [], '')}


def retrieval_context(result: Any) -> dict[str, Any]:
    """Accepts Member 2's RetrievalResult, or the same fields already saved as a dict."""
    if hasattr(result, 'to_context'):
        return result.to_context()
    return {k: result.get(k) for k in ('template', 'template_description', 'scope_of_figures', 'status', 'results')}


def context_block(question: str, intent: str | None, entities: dict | None, result: Any) -> str:
    ctx = {'question': question, 'detected_intent': intent, 'extracted_entities': entity_view(entities),
           **retrieval_context(result)}
    # compact JSON keeps the prompt small (free tiers limit tokens per minute and per day)
    return 'CONTEXT (JSON):\n' + json.dumps(ctx, ensure_ascii=False, separators=(', ', ': '), default=str)


def _user_turn(question, intent, entities, result, version) -> str:
    return f'{context_block(question, intent, entities, result)}\n\nQUESTION: {question}\n\nTASK:\n{TASK[version]}'


# --------------------------------------------------------------------------- few-shot examples
# Worked examples use real rows from the graph, on questions that are NOT in the evaluation test set,
# so the model learns the style without seeing any test answer.
FEW_SHOT_EXAMPLES: list[dict[str, Any]] = [
    {   # one-row aggregate: quote the asked number, state the scope
        'question': 'How many poles did Lewis Hamilton take in 2020?',
        'intent': 'qualifying_grid',
        'entities': {'drivers': [{'name': 'Lewis Hamilton'}], 'year_from': 2020, 'year_to': 2020},
        'result': {'template': 'driver_qualifying',
                   'template_description': "A driver's qualifying record: sessions, poles, front rows, Q3 appearances and average qualifying position.",
                   'scope_of_figures': 'Poles, front rows, Q3 appearances and the average come from Qualifying nodes, which exist from 1994 (complete from 2003); Q3 exists only from 2006. Starts_From_Grid_1 comes from race results for all eras and can differ from poles because of grid penalties.',
                   'status': 'ok',
                   'results': [{'Driver': 'Lewis Hamilton', 'Qualifying_Sessions': 16, 'Poles': 10,
                                'Front_Row_Qualifying': 14, 'Q3_Appearances': 16, 'Avg_Qualifying_Position': 1.69,
                                'Race_Entries': 16, 'Starts_From_Grid_1': 10}]},
        'answer': ('Lewis Hamilton took 10 pole positions in 2020, from 16 qualifying sessions, and he reached Q3 '
                   'in all 16. These figures come from qualifying records, where pole means qualifying in first place.'),
    },
    {   # sorted table: name the top row, maybe one more, keep the scope caveat
        'question': 'Who scored the most points in 2021?',
        'intent': 'driver_performance',
        'entities': {'year_from': 2021, 'year_to': 2021},
        'result': {'template': 'season_driver_table',
                   'template_description': 'Top drivers by points, wins or podiums over a year range (optionally at one circuit or for one constructor).',
                   'scope_of_figures': 'Summed Grand Prix points from race results (sprints excluded). This is NOT the official championship table: historical dropped-score rules and sprint points are not applied. Top 10 rows only.',
                   'status': 'ok',
                   'results': [{'Driver': 'Max Verstappen', 'Points': 388.5, 'Wins': 10, 'Podiums': 18, 'Race_Entries': 22},
                               {'Driver': 'Lewis Hamilton', 'Points': 385.5, 'Wins': 8, 'Podiums': 17, 'Race_Entries': 22}]},
        'answer': ('Max Verstappen scored the most points in 2021 with 388.5, just ahead of Lewis Hamilton on 385.5. '
                   'Note that these are summed Grand Prix points without sprint races, so they are not the official '
                   'championship totals.'),
    },
    {   # nothing retrieved: refuse to fill the gap
        'question': 'What was the fastest pit stop at the 2009 Spanish Grand Prix?',
        'intent': 'pit_stops',
        'entities': {'races': ['Spanish Grand Prix'], 'year_from': 2009, 'year_to': 2009},
        'result': {'template': 'pit_extremes',
                   'template_description': 'Fastest (or slowest) pit stops of a race, circuit or season.',
                   'scope_of_figures': 'Pit-stop data covers 2011-2024. Duration is the time from pit entry to pit exit (whole pit-lane time), not the stationary tyre change. Top 5 rows only.',
                   'status': 'empty', 'results': []},
        'answer': 'The knowledge graph has no data to answer that question.',
    },
]


def build_grounded_prompt(question: str, intent: str | None, entities: dict | None, result: Any,
                          style: str = DEFAULT_STYLE, version: str = DEFAULT_VERSION) -> list[dict[str, str]]:
    """Chat messages for one grounded answer: persona, [worked examples], context + task."""
    if style not in STYLES or version not in VERSIONS:
        raise ValueError(f'style must be one of {STYLES}, version one of {VERSIONS}')
    messages = [{'role': 'system', 'content': PERSONA[version]}]
    if style == 'few_shot':
        for ex in FEW_SHOT_EXAMPLES:
            messages.append({'role': 'user', 'content': _user_turn(ex['question'], ex['intent'], ex['entities'],
                                                                   ex['result'], version)})
            messages.append({'role': 'assistant', 'content': ex['answer']})
    messages.append({'role': 'user', 'content': _user_turn(question, intent, entities, result, version)})
    return messages
