"""Paraphrased questions (worded unlike the classifier examples) -> expected template and sub-question."""
# (intent, message, entity kwargs, expected template, expected sub_type or None)
D = lambda *ids: [{'driverId': i} for i in ids]
C = lambda *ids: [{'constructorId': i} for i in ids]
K = lambda *ids: [{'circuitId': i} for i in ids]
Y = lambda a, b=None: {'year_from': a, 'year_to': a if b is None else b}
CASES = [
 # driver performance
 ('driver_performance', 'Hamilton wins at Silverstone pre-2020', dict(drivers=D(1), circuits=K(9), year_to=2019), 'driver_stats', None),
 ('driver_performance', "Verstappen's 2023 haul of victories", dict(drivers=D(830), **Y(2023)), 'driver_stats', None),
 ('driver_performance', 'Who collected the most victories in 2008?', dict(**Y(2008)), 'season_driver_table', 'wins'),
 ('driver_performance', 'Top podium finishers of 2016', dict(**Y(2016)), 'season_driver_table', 'podiums'),
 ('driver_performance', 'Most successful drivers at Monaco', dict(circuits=K(6)), 'season_driver_table', 'points'),
 ('driver_performance', 'Which Ferrari driver scored most points in 2022?', dict(constructors=C(6), **Y(2022)), 'season_driver_table', 'points'),
 ('driver_performance', 'Who won the most races at Monza?', dict(circuits=K(14)), 'season_driver_table', 'wins'),
 # constructor
 ('constructor_performance', 'Ferrari points total 2019', dict(constructors=C(6), **Y(2019)), 'constructor_stats', None),
 ('constructor_performance', 'Which team suffered the most DNFs in 2022?', dict(**Y(2022)), 'constructor_table', 'retirements'),
 ('constructor_performance', 'Which team broke down the most in 2019?', dict(**Y(2019)), 'constructor_table', 'retirements'),
 ('constructor_performance', 'Which constructor was least reliable from 2014 to 2021?', dict(**Y(2014, 2021)), 'constructor_table', 'least_reliable'),
 ('constructor_performance', 'Most reliable team between 2014 and 2021', dict(**Y(2014, 2021)), 'constructor_table', 'reliability'),
 ('constructor_performance', 'Which team finished the most races in 2012?', dict(**Y(2012)), 'constructor_table', 'reliability'),
 ('constructor_performance', 'Which constructor won the most races in 1988?', dict(**Y(1988)), 'constructor_table', 'wins'),
 ('constructor_performance', 'Which team had the fewest retirements in 2023?', dict(**Y(2023)), 'constructor_table', 'reliability'),
 ('constructor_performance', 'Constructors standings 2021', dict(**Y(2021)), 'constructor_table', 'points'),
 # head to head
 ('head_to_head', 'Leclerc versus Sainz', dict(drivers=D(844, 832)), 'h2h_teammates', None),
 # race circuit
 ('race_circuit_facts', 'Who won at Monza in 2021?', dict(circuits=K(14), **Y(2021)), 'race_podium', None),
 ('race_circuit_facts', 'Which races were held at Monza in the 2010s?', dict(circuits=K(14), **Y(2010, 2019)), 'circuit_facts', None),
 ('race_circuit_facts', 'Who has won the Monaco Grand Prix?', dict(races=['Monaco Grand Prix']), 'race_history', None),
 ('race_circuit_facts', 'Who won the Monaco Grand Prix between 2010 and 2015?', dict(races=['Monaco Grand Prix'], **Y(2010, 2015)), 'race_history', None),
 ('race_circuit_facts', 'Race winners of the 2021 season', dict(**Y(2021)), 'season_race_winners', None),
 ('race_circuit_facts', 'What city is Albert Park in?', dict(circuits=K(1)), 'circuit_facts', None),
 ('race_circuit_facts', 'Tell me about Spa', dict(circuits=K(13)), 'circuit_facts', None),
 ('race_circuit_facts', 'Where was the 2019 German Grand Prix held?', dict(races=['German Grand Prix'], **Y(2019)), 'race_podium', None),
 # qualifying
 ('qualifying_grid', 'Pole sitter at the 2022 Monaco GP', dict(races=['Monaco Grand Prix'], **Y(2022)), 'race_qualifying', None),
 ('qualifying_grid', 'Where did Hamilton qualify for the 2021 British Grand Prix?', dict(drivers=D(1), races=['British Grand Prix'], **Y(2021)), 'race_qualifying', None),
 ('qualifying_grid', 'Biggest climbers from their starting slot in the 2021 Italian GP', dict(races=['Italian Grand Prix'], **Y(2021)), 'grid_gains', 'gains'),
 ('qualifying_grid', 'Who made up the most positions at Monza in 2021?', dict(circuits=K(14), **Y(2021)), 'grid_gains', 'gains'),
 ('qualifying_grid', 'How many poles does Senna have?', dict(drivers=D(102)), 'driver_qualifying', None),
 ('qualifying_grid', 'Most pole positions in 2019', dict(**Y(2019)), 'season_poles', None),
 ('qualifying_grid', 'Most pole positions in 1988', dict(**Y(1988)), 'season_poles', None),
 # pit stops
 ('pit_stops', 'Quickest stop of the 2023 Qatar GP', dict(races=['Qatar Grand Prix'], **Y(2023)), 'pit_extremes', 'fastest'),
 ('pit_stops', 'Longest pit stop in the 2020 Eifel Grand Prix', dict(races=['Eifel Grand Prix'], **Y(2020)), 'pit_extremes', 'slowest'),
 ('pit_stops', "Verstappen's stops in the 2022 Dutch Grand Prix", dict(drivers=D(830), races=['Dutch Grand Prix'], **Y(2022)), 'pit_driver_race', None),
 ('pit_stops', 'How many pit stops were made at the 2021 Bahrain GP?', dict(races=['Bahrain Grand Prix'], **Y(2021)), 'pit_average', 'average'),
 ('pit_stops', 'Typical number of stops at Monaco 2019', dict(circuits=K(6), **Y(2019)), 'pit_average', 'average'),
 ('pit_stops', 'How many pit stops did Hamilton make in 2021?', dict(drivers=D(1), **Y(2021)), 'pit_average', 'average'),
 ('pit_stops', 'Fastest pit stop of 2023', dict(**Y(2023)), 'pit_extremes', 'fastest'),
 ('pit_stops', 'Who had the fastest stop in Monaco 2019?', dict(circuits=K(6), **Y(2019)), 'pit_extremes', 'fastest'),
 # season history
 ('season_history', 'Who won the 2016 drivers title?', dict(**Y(2016)), 'season_driver_table', 'leader'),
 ('season_history', 'Who was champion in 2009?', dict(**Y(2009)), 'season_driver_table', 'leader'),
 ('season_history', 'Which drivers moved to another team for 2022?', dict(**Y(2022)), 'team_changes', 'team_changes'),
 ('season_history', 'Driver transfers from 2018 to 2019', dict(**Y(2018, 2019)), 'team_changes', 'team_changes'),
 ('season_history', 'Size of the 2010 grid: how many drivers?', dict(**Y(2010)), 'season_driver_count', 'driver_count'),
 ('season_history', 'How many drivers competed in 2005?', dict(**Y(2005)), 'season_driver_count', 'driver_count'),
 ('season_history', 'Number of drivers in the 1950 season', dict(**Y(1950)), 'season_driver_count', 'driver_count'),
 # profile
 ('driver_profile', 'Alonso nationality', dict(drivers=D(4)), 'driver_profile', None),
]
