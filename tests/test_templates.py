"""Every Cypher template checked against an independent pandas calculation.

Run against your Neo4j graph (config.txt or F1_NEO4J_* variables) and the raw CSVs:

    F1_DATA_PATH=path/to/csvs python -m unittest tests.test_templates -v

Also checks: every template is parameterised (no user text in Cypher), ends with LIMIT
or an aggregation, returns named columns, and the selector routes Member 1's entities
to the right template.
"""
from __future__ import annotations

import re
import unittest

from retrieval import TEMPLATES, connect, retrieve, run_template
from retrieval.selector import select
from tests import reference_m3 as ref


def P(tid, **kw):
    params = {k: None for k in TEMPLATES[tid].params}
    params.update(kw)
    return params


def one(graph, tid, **kw):
    rows, _ = run_template(graph, tid, [P(tid, **kw)])
    return rows


class StaticChecks(unittest.TestCase):
    def test_static_rules(self):
        for t in TEMPLATES.values():
            body = t.cypher
            with self.subTest(template=t.id):
                for part in body.strip().split('UNION ALL'):          # every part of a UNION too
                    self.assertRegex(part.strip(), r'\bLIMIT \d+$', 'must end with LIMIT')
                self.assertIn('RETURN', body)
                for p in t.params:
                    self.assertIn('$' + p, body, f'declared parameter {p} unused')
                for p in set(re.findall(r'\$(\w+)', body)):
                    self.assertIn(p, t.params, f'undeclared parameter ${p}')
                self.assertNotIn('{0}', body)
                self.assertNotRegex(body, r'\b(CREATE|MERGE|DELETE|SET|REMOVE)\b', 'templates are read-only')


class TemplatesVsPandas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = connect()

    @classmethod
    def tearDownClass(cls):
        cls.g.close()

    def close(self, a, b, places=2):
        self.assertAlmostEqual(float(a), float(b), places=places)

    def test_driver_stats_random(self):
        for c in ref.random_cases(25):
            for kw in ({'year_from': c['year'], 'year_to': c['year']},
                       {'circuit_id': c['circuitId']},
                       {'constructor_id': c['constructorId'], 'year_to': c['year']}):
                with self.subTest(driver=c['driverId'], **kw):
                    expected = ref.driver_stats(c['driverId'], **kw)
                    rows = one(self.g, 'driver_stats', driver_id=c['driverId'], **kw)
                    self.assertEqual(len(rows), 1)
                    for k, v in expected.items():
                        if v is not None:
                            self.close(rows[0][k], v)

    def test_driver_stats_empty(self):
        # Hamilton (1) never raced at circuit 3? -> use a circuit he never visited: Zandvoort pre-2021 + year
        self.assertEqual(one(self.g, 'driver_stats', driver_id=1, year_to=2006), [])

    def test_season_driver_table(self):
        for year, sort in ((2021, 'points'), (2008, 'wins'), (1988, 'podiums'), (2016, 'points')):
            exp = ref.season_driver_table(sort, year, year)
            rows = one(self.g, 'season_driver_table', sort=sort, year_from=year, year_to=year)
            self.assertEqual([r['Driver'] for r in rows[:5]], [r['Driver'] for r in exp[:5]], (year, sort))
            self.close(rows[0]['Points'], exp[0]['Points'])

    def test_constructor_stats(self):
        for cid, yf, yt in ((3, 2014, 2021), (6, 2019, 2019), (131, None, None), (1, 1988, 1988)):
            exp = ref.constructor_stats(cid, yf, yt)
            row = one(self.g, 'constructor_stats', constructor_id=cid, year_from=yf, year_to=yt)[0]
            for k, v in exp.items():
                self.close(row[k], v, 3)

    def test_constructor_table_matches_ms2_query2(self):
        rows = one(self.g, 'constructor_table', sort='reliability', min_entries=100,
                   year_from=2014, year_to=2021)
        self.assertEqual(rows[0]['Constructor'], 'Mercedes')
        self.close(rows[0]['Reliability'], 0.931, 3)

    def test_h2h(self):
        for a, b, team in ((1, 822, None), (1, 3, 131), (846, 817, None), (4, 13, None), (20, 17, None)):
            exp = ref.h2h(a, b, team)
            rows = one(self.g, 'h2h_teammates', driver_id=a, driver_b_id=b, constructor_id=team)
            total = [r for r in rows if r['Constructor'].startswith('ALL')]
            if exp is None:
                self.assertEqual(rows, [])
                continue
            for k, v in exp.items():
                self.close(total[0][k], v)
        exp = ref.h2h(1, 830, teammates=False)
        row = one(self.g, 'h2h_all_races', driver_id=1, driver_b_id=830)[0]
        for k, v in exp.items():
            self.close(row[k], v)

    def test_race_podium_and_circuit(self):
        for year, name in ((2019, 'German Grand Prix'), (2021, 'Italian Grand Prix'), (1956, 'Argentine Grand Prix')):
            rows = one(self.g, 'race_podium', year=year, race_name=name)
            self.assertEqual(sorted((int(r['Position']), r['Driver']) for r in rows), ref.race_podium(year, name))
        for cid in (14, 6, 22, 80):
            row = one(self.g, 'circuit_facts', circuit_id=cid)[0]
            self.assertEqual(int(row['Races_Held']), ref.circuit_races(cid))

    def test_qualifying(self):
        for year, name in ((2022, 'Monaco Grand Prix'), (2010, 'Bahrain Grand Prix')):
            rows = one(self.g, 'race_qualifying', year=year, race_name=name)
            self.assertEqual([r['Driver'] for r in rows if r['Qualifying_Position'] == 1],
                             ref.race_pole(year, name))
        for d, yf, yt in ((1, 2020, 2020), (4, None, None), (102, None, None)):
            exp = ref.driver_qualifying(d, yf, yt)
            row = one(self.g, 'driver_qualifying', driver_id=d, year_from=yf, year_to=yt)[0]
            for k, v in exp.items():
                self.close(row[k], v)
        for y in (2019, 2005):
            rows = one(self.g, 'season_poles', year_from=y, year_to=y)
            self.assertEqual([(r['Driver'], int(r['Poles'])) for r in rows],
                             [(r['Driver'], r['Poles']) for r in ref.season_poles(y, y)])

    def test_grid_gains(self):
        for year, cid in ((2021, 14), (2019, 6), (2012, 10)):
            rows = one(self.g, 'grid_gains', year_from=year, year_to=year, circuit_id=cid)
            self.assertEqual(int(rows[0]['Places_Gained']), ref.grid_gains_top(year, circuit_id=cid))

    def test_pit_stops(self):
        for sort in ('fastest', 'slowest'):
            for year, name in ((2023, 'Qatar Grand Prix'), (2019, 'Monaco Grand Prix')):
                rows = one(self.g, 'pit_extremes', sort=sort, year_from=year, year_to=year, race_name=name)
                self.close(rows[0]['Duration_Seconds'], ref.pit_extreme(sort, year, name), 3)
        for year, name, d in ((2021, 'Bahrain Grand Prix', None), (2022, None, 830), (2018, 'Spanish Grand Prix', None)):
            exp = ref.pit_average(year, name, d)
            row = one(self.g, 'pit_average', year_from=year, year_to=year, race_name=name, driver_id=d)[0]
            for k, v in exp.items():
                self.close(row[k], v)
        self.assertEqual(one(self.g, 'pit_average', year_from=2005, year_to=2005), [])

    def test_season_history(self):
        for y in (2010, 1950, 2024):
            row = one(self.g, 'season_driver_count', year_from=y, year_to=y)[0]
            for k, v in ref.season_driver_count(y).items():
                self.assertEqual(int(row[k]), v)
        for a, b in ((2020, 2021), (2018, 2019), (2023, 2024)):
            rows = one(self.g, 'team_changes', year_before=a, year_after=b)
            both, names = ref.team_changes(a, b)
            self.assertEqual(int(rows[0]['Drivers_In_Both_Seasons']), both)
            self.assertEqual(sorted(r['Driver'] for r in rows if r['Driver']), names)

    def test_pre_race_facts_respect_cutoff(self):
        for d, c, date in ((1, 9, '2020-01-01'), (830, 6, '2023-05-28'), (844, 14, '2019-09-08')):
            exp = ref.pre_driver_at_circuit(d, c, date)
            row = one(self.g, 'pre_driver_at_circuit', driver_id=d, circuit_id=c, before_date=date)[0]
            for k, v in exp.items():
                self.close(row[k], v)


class SelectorRouting(unittest.TestCase):
    """Entities in Member 1's format -> template."""

    D = lambda self, i: {'driverId': i, 'name': str(i)}  # noqa: E731

    def plan(self, intent, msg, **e):
        ent = {'drivers': [], 'constructors': [], 'circuits': [], 'races': [], 'year_from': None, 'year_to': None}
        ent.update(e)
        return select(intent, ent, msg)

    def test_routes(self):
        cases = [
            ('driver_performance', 'How many wins did Hamilton have at Silverstone before 2020?',
             dict(drivers=[self.D(1)], circuits=[{'circuitId': 9}], year_to=2019), 'driver_stats'),
            ('driver_performance', 'Who won the most races in 2021?', dict(year_from=2021, year_to=2021),
             'season_driver_table'),
            ('constructor_performance', 'Which team had the most retirements in 2022?',
             dict(year_from=2022, year_to=2022), 'constructor_table'),
            ('head_to_head', 'Norris or Ricciardo at McLaren?', dict(drivers=[self.D(846), self.D(817)],
                                                                    constructors=[{'constructorId': 1}]),
             'h2h_teammates'),
            ('race_circuit_facts', 'Who won the 2019 German Grand Prix?',
             dict(races=['German Grand Prix'], year_from=2019, year_to=2019), 'race_podium'),
            ('race_circuit_facts', 'In which country is the Suzuka circuit?', dict(circuits=[{'circuitId': 22}]),
             'circuit_facts'),
            ('qualifying_grid', 'Which driver gained the most places from the grid at Monza in 2021?',
             dict(circuits=[{'circuitId': 14}], year_from=2021, year_to=2021), 'grid_gains'),
            ('qualifying_grid', 'How many times did Hamilton reach Q3 in 2020?',
             dict(drivers=[self.D(1)], year_from=2020, year_to=2020), 'driver_qualifying'),
            ('pit_stops', 'What was the fastest pit stop at the 2023 Qatar Grand Prix?',
             dict(races=['Qatar Grand Prix'], year_from=2023, year_to=2023), 'pit_extremes'),
            ('pit_stops', 'Average number of stops per driver in the 2021 Bahrain Grand Prix?',
             dict(races=['Bahrain Grand Prix'], year_from=2021, year_to=2021), 'pit_average'),
            ('season_history', 'Which drivers changed teams between 2020 and 2021?',
             dict(year_from=2020, year_to=2021), 'team_changes'),
            ('season_history', 'How many drivers raced in the 2010 season?', dict(year_from=2010, year_to=2010),
             'season_driver_count'),
            ('driver_profile', 'When was Hamilton born?', dict(drivers=[self.D(1)]), 'driver_profile'),
        ]
        for intent, msg, ent, expected in cases:
            with self.subTest(msg=msg):
                self.assertEqual(self.plan(intent, msg, **ent).template_id, expected)

    def test_paraphrases(self):
        from tests.selector_cases import CASES
        for intent, msg, ent, expected, sub in CASES:
            with self.subTest(msg=msg):
                plan = self.plan(intent, msg, **ent)
                self.assertEqual(getattr(plan, 'template_id', None), expected)
                if sub:
                    self.assertEqual(plan.sub_type, sub)

    def test_clarifications(self):
        from retrieval.selector import Clarification
        self.assertIsInstance(self.plan('head_to_head', 'Compare Hamilton', drivers=[self.D(1)]), Clarification)
        self.assertIsInstance(self.plan('season_history', 'Who changed teams?'), Clarification)
        self.assertIsInstance(self.plan('pit_stops', 'Fastest stop at Monaco', circuits=[{'circuitId': 6}]),
                              Clarification)
        self.assertIsNone(self.plan('out_of_scope', 'weather'))

    def test_followup_keeps_sub_question(self):
        first = self.plan('pit_stops', 'Average stops per driver at the 2021 Bahrain GP?',
                          races=['Bahrain Grand Prix'], year_from=2021, year_to=2021)
        ent = {'drivers': [], 'constructors': [], 'circuits': [], 'races': ['Bahrain Grand Prix'],
               'year_from': 2022, 'year_to': 2022}
        self.assertEqual(select('pit_stops', ent, 'And in 2022?', first).template_id, 'pit_average')


class RetrieverBehaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = connect()

    @classmethod
    def tearDownClass(cls):
        cls.g.close()

    def test_empty_and_fallback(self):
        ent = {'drivers': [], 'constructors': [], 'circuits': [], 'races': ['Monaco Grand Prix'],
               'year_from': 2005, 'year_to': 2005}
        r = retrieve(self.g, 'pit_stops', ent, 'fastest pit stop at Monaco 2005')
        self.assertEqual(r.status, 'empty')
        self.assertIn('2011', r.message)
        ent['year_from'] = ent['year_to'] = 1988
        r = retrieve(self.g, 'qualifying_grid', ent, 'Who took pole at Monaco 1988?')
        self.assertEqual((r.status, r.template_id, r.fallback_from), ('ok', 'race_starting_grid', 'race_qualifying'))

    def test_statuses(self):
        ent = {'drivers': [], 'constructors': [], 'circuits': [], 'races': [], 'year_from': None, 'year_to': None}
        self.assertEqual(retrieve(self.g, 'out_of_scope', None, 'weather?').status, 'out_of_scope')
        self.assertEqual(retrieve(self.g, 'podium_prediction', ent, 'Predict Norris').status, 'prediction')
        r = retrieve(self.g, 'head_to_head', ent, 'compare them')
        self.assertEqual((r.status, r.template_id), ('clarify', None))

        class Broken:
            def run(self, *a):
                raise ConnectionError('down')
        ent2 = dict(ent, drivers=[{'driverId': 1}], year_from=2020, year_to=2020)
        r = retrieve(Broken(), 'driver_performance', ent2, 'wins in 2020')
        self.assertEqual(r.status, 'error')
        self.assertTrue(r.cypher and r.params)
        r = retrieve(self.g, 'driver_performance', ent2, 'wins in 2020')
        self.assertEqual(r.status, 'ok')
        self.assertIn('Wins', r.direct_reading())
        self.assertEqual(set(r.to_context()), {'template', 'template_description', 'scope_of_figures', 'status', 'results'})

    def test_two_drivers_one_template(self):
        ent = {'drivers': [{'driverId': 1}, {'driverId': 830}], 'constructors': [], 'circuits': [], 'races': [],
               'year_from': 2021, 'year_to': 2021}
        r = retrieve(self.g, 'driver_performance', ent, 'wins of Hamilton and Verstappen in 2021')
        self.assertEqual([x['Driver'] for x in r.rows], ['Lewis Hamilton', 'Max Verstappen'])
        self.assertEqual(len(r.params), 2)

    def test_graph_trace(self):
        ent = {'drivers': [], 'constructors': [], 'circuits': [], 'races': ['German Grand Prix'],
               'year_from': 2019, 'year_to': 2019}
        r = retrieve(self.g, 'race_circuit_facts', ent, 'Who won the 2019 German Grand Prix?')
        self.assertEqual(r.result_type, 'graph')
        self.assertTrue(any(':BY_DRIVER]->' in s for s in r.graph['statements']))
        self.assertTrue(all(not k.startswith('_') for row in r.rows for k in row))


if __name__ == '__main__':
    unittest.main()
