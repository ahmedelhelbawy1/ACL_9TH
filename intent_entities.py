import os  # lets us read settings from the computer
import re  # finds text patterns
import unicodedata  # removes accents from letters
import pandas as pd  # tables
import numpy as np  # math on numbers
from sentence_transformers import SentenceTransformer  # turns sentences into numbers

path = os.environ.get("F1_DATA_PATH", "data/")  # folder that holds the CSV files (teammates set F1_DATA_PATH)
if not path.endswith("/"):  # make sure the folder path ends with a slash
    path = path + "/"  # add it

drivers = pd.read_csv(path + "drivers.csv")  # table of all drivers
constructors = pd.read_csv(path + "constructors.csv")  # table of all teams
circuits = pd.read_csv(path + "circuits.csv")  # table of all circuits
races = pd.read_csv(path + "races.csv")  # table of all races
results = pd.read_csv(path + "results.csv")  # results (only used to count races per driver)

INTENTS = [  # the 10 question types the assistant knows
    "driver_performance",  # points, wins, podiums of a driver
    "constructor_performance",  # points, reliability of a team
    "head_to_head",  # compare two drivers
    "race_circuit_facts",  # winner, podium, circuit info
    "qualifying_grid",  # poles, grid vs finish
    "pit_stops",  # pit stop facts
    "season_history",  # leaders, team changes
    "driver_profile",  # nationality, birth date, number
    "podium_prediction",  # predict a driver's podium chance
    "out_of_scope",  # anything we can't answer
]

EXAMPLES = {  # for each intent, sentences the classifier learns from
    "driver_performance": [  # points, wins, podiums of a driver
        "How many wins did Verstappen get in 2023?",
        "What is Leclerc's total points in the 2022 season?",
        "How many podiums does Alonso have in his career?",
        "What is Hamilton's average finishing position at Silverstone?",
    ],
    "constructor_performance": [  # points, reliability of a team
        "How many points did Ferrari score in 2019?",
        "How reliable was Williams between 2014 and 2021?",
        "Which team had the most retirements in 2022?",
        "How many races did McLaren win in 2012?",
    ],
    "head_to_head": [  # compare two drivers
        "Who finished ahead more often, Norris or Ricciardo?",
        "Compare Hamilton and Rosberg as teammates at Mercedes.",
        "Between Vettel and Webber, who beat the other more?",
        "Head to head record of Leclerc versus Sainz.",
    ],
    "race_circuit_facts": [  # winner, podium, circuit info
        "Who won the 2019 German Grand Prix?",
        "Who was on the podium at the 2021 Italian Grand Prix?",
        "Which races were held at Monza?",
        "In which country is the Suzuka circuit?",
    ],
    "qualifying_grid": [  # poles, grid vs finish, Q3
        "Which driver gained the most places from the grid at Monza in 2021?",
        "Who took pole position at the 2022 Monaco Grand Prix?",
        "How many times did Hamilton reach Q3 in 2020?",
        "Who started from pole most often in 2019?",
    ],
    "pit_stops": [  # pit stop facts
        "What was the fastest pit stop at the 2023 Qatar Grand Prix?",
        "How many pit stops did Verstappen make at the 2022 Dutch Grand Prix?",
        "What is the average number of stops per driver in the 2021 Bahrain Grand Prix?",
        "Which driver had the quickest stop in Monaco 2019?",
    ],
    "season_history": [  # leaders, team changes, drivers per season
        "Which drivers changed teams between 2020 and 2021?",
        "Who led the championship in 2018?",
        "How many drivers raced in the 2010 season?",
        "Who won the drivers' title in 2016?",
    ],
    "driver_profile": [  # nationality, birth date, number, code
        "What nationality is Alonso?",
        "When was Hamilton born?",
        "What is Verstappen's driver number?",
        "What is the three-letter code for Raikkonen?",
    ],
    "podium_prediction": [  # predict a driver's podium chance
        "Predict Norris at the 2024 Miami Grand Prix.",
        "Will Verstappen finish on the podium at Spa?",
        "What are Leclerc's podium chances from P3 on the grid?",
        "Can you forecast Russell's result in Abu Dhabi if he starts 5th?",
    ],
    "out_of_scope": [  # anything the graph cannot answer
        "What is the weather in Cairo today?",
        "Who won the football World Cup in 2018?",
        "Write me a poem about Monaco.",
        "Who will win the 2030 championship?",
    ],
}

EXTRA_EXAMPLES = {  # 4 more examples per intent (kept separate so re-running never makes duplicates)
    "driver_performance": [
        "How many Grand Prix victories does Schumacher have?",
        "What were Rosberg's total points in 2016?",
        "Give the number of podium finishes Button had in 2011.",
        "What is Raikkonen's average result at Spa?",
    ],
    "constructor_performance": [
        "How many points did Brabham get in 1981?",
        "What was the retirement rate of Toro Rosso in 2015?",
        "How many wins did Williams collect in 1996?",
        "How many races did Sauber finish in 2012?",
    ],
    "head_to_head": [
        "Who finished in front more often, Rosberg or Hamilton?",
        "Compare Button and Hamilton when they were teammates at McLaren.",
        "Who had the upper hand, Senna or Prost, as teammates?",
        "Who beat their teammate more often, Bottas or Hamilton?",
    ],
    "race_circuit_facts": [
        "Who won the 2010 Hungarian Grand Prix?",
        "Which drivers finished in the top three at the 2017 Mexican Grand Prix?",
        "How many Grands Prix were held at Imola?",
        "In which city is the Albert Park circuit?",
    ],
    "qualifying_grid": [
        "Who started on pole at the 2012 Spanish Grand Prix?",
        "Which driver moved up the most places from the starting grid at Hockenheim in 2012?",
        "How many Q3 appearances did Alonso make in 2018?",
        "How many pole positions did Senna take in total?",
    ],
    "pit_stops": [
        "What was the slowest pit stop at the 2020 Eifel Grand Prix?",
        "How many stops did Hamilton make in the 2019 Chinese Grand Prix?",
        "What is the mean number of pit stops per driver at the 2018 Spanish Grand Prix?",
        "Who made the fastest pit lane visit at the 2017 Singapore Grand Prix?",
    ],
    "season_history": [
        "Which drivers left their team after 2018 and joined another in 2019?",
        "Who was leading the standings after the 2014 season?",
        "How many drivers entered the 2005 season?",
        "Which driver won the championship in 2009?",
    ],
    "driver_profile": [
        "What is Vettel's nationality?",
        "On what date was Senna born?",
        "Which number does Ricciardo race with?",
        "What is Alonso's driver code?",
    ],
    "podium_prediction": [
        "Will Alonso make the podium in Bahrain if he starts from 6th?",
        "Estimate Bottas's podium probability for the 2021 Turkish Grand Prix.",
        "Predict how Albon will finish at Suzuka starting 10th.",
        "Give me a prediction for Hamilton in Brazil from the front row.",
    ],
    "out_of_scope": [
        "What is the capital of France?",
        "How do I bake a chocolate cake?",
        "Who is going to win next year's title?",
        "How many fans attended the race?",
    ],
}

RULES = {  # the keywords of each intent (all lowercase)
    "out_of_scope": ["weather", "football", "poem", "joke", "money", "earn", "next season", "will win", "lap time"],  # clearly not about our graph
    "podium_prediction": ["predict", "forecast", "likely", "chance", "will "],  # words about the future
    "head_to_head": ["versus", " vs ", "compare", "ahead", "head to head", "beat the other", "better record", "teammate", "shared races"],  # comparing two drivers
    "pit_stops": ["pit", "stop"],  # pit stop words
    "qualifying_grid": ["pole", "grid", "q3", "q2", "qualif", "from the start", "places", "climbed", "improved the most", "gained"],  # qualifying words
    "driver_profile": ["nationality", "what country is", "born", "birth", "driver number", "car number", "abbreviation", "code", "how old"],  # personal info
    "season_history": ["changed teams", "different team", "switched", "champion", "standings", "title", "led the", "top of", "took part", "how many drivers", "how many different drivers"],  # whole-season facts
    "constructor_performance": ["constructor", "team", "reliab", "retire", "ferrari", "mercedes", "red bull", "mclaren", "williams", "haas", "alpine", "renault"],  # team words and team names
    "driver_performance": ["wins", "victories", "points", "podiums", "career", "average finish", "mean finishing", "finishing position", "finishing place", "won in"],  # driver results words
    "race_circuit_facts": ["who won the", "winner", "who came first", "trophy", "on the podium at", "races", "held", "circuit", "track", "located", "where is"],  # race and circuit facts
}

PRIORITY = [  # the order used to break ties (first = strongest)
    "out_of_scope", "podium_prediction", "head_to_head", "pit_stops", "qualifying_grid",
    "driver_profile", "season_history", "constructor_performance", "driver_performance", "race_circuit_facts",
]

def rule_based_intent(question):  # takes a question, returns an intent name
    text = question.lower()  # make it lowercase so "Pit" and "pit" match
    best_intent = "out_of_scope"  # if nothing matches, we say out of scope
    best_score = 0  # the highest score found so far
    for intent in PRIORITY:  # check intents in priority order
        score = 0  # keywords found for this intent
        for keyword in RULES[intent]:  # check each keyword of this intent
            if keyword in text:  # is the keyword inside the question?
                score += 1  # yes, add one point
        if score > best_score:  # strictly bigger, so on a tie the earlier intent stays
            best_intent = intent  # this intent is now the best
            best_score = score  # remember its score
    return best_intent  # give back the winner

import re  # tool for finding text patterns
import unicodedata  # tool for removing accents

results = pd.read_csv(path + "results.csv")  # all race results (we only count rows)
race_counts = results["driverId"].value_counts().to_dict()  # driverId -> how many races

def clean(text):  # makes text lowercase and removes accents (Räikkönen -> raikkonen)
    text = unicodedata.normalize("NFKD", text)  # split letters from their accents
    text = "".join(c for c in text if not unicodedata.combining(c))  # drop the accents
    return text.lower()  # make it lowercase

driver_by_surname = {}  # surname -> list of drivers with that surname
for _, row in drivers.iterrows():  # go through every driver
    full = row["forename"] + " " + row["surname"]  # full name, like "Lewis Hamilton"
    info = {  # the facts we keep about this driver
        "driverId": int(row["driverId"]),  # the id used in the graph
        "name": full,  # full name for showing the user
        "fullname_clean": clean(full),  # full name for matching
        "dob": str(row["dob"])[:4],  # birth year, to help the user choose
        "races": race_counts.get(row["driverId"], 0),  # number of races
    }
    driver_by_surname.setdefault(clean(row["surname"]), []).append(info)  # save under the surname


IGNORE_WORDS = {"will", "may", "won", "most", "best", "lap", "stop", "pit", "top", "new", "first", "main", "start", "driver", "williams", "mclaren"}  # normal words, plus the 2 famous team names

import re  # tool for finding text patterns

names = list(drivers["surname"].dropna())  # all driver surnames from the CSV
team_names = list(constructors["name"].dropna()) + ["Alpine", "Haas", "Red Bull", "Redbull", "Mercedes AMG"]  # all team names plus short forms
driver_pattern = re.compile(r"\b(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")\b")  # one pattern that matches any surname
team_pattern = re.compile(r"\b(" + "|".join(re.escape(n) for n in sorted(team_names, key=len, reverse=True)) + r")\b")  # one pattern that matches any team

def hide_names(text):  # replaces names with generic words
    text = team_pattern.sub("the team", text)  # team names become "the team"
    text = driver_pattern.sub("the driver", text)  # driver surnames become "the driver"
    return text  # give back the cleaned text


model = SentenceTransformer("all-MiniLM-L6-v2")  # small, free embedding model (needs Internet ON)
example_sentences = []  # all example sentences, old and new
example_labels = []  # the intent of each sentence
for intent in INTENTS:  # go through each intent
    for s in EXAMPLES[intent] + EXTRA_EXAMPLES[intent]:  # old examples plus the new ones
        example_sentences.append(hide_names(s))  # hide the names, then save the sentence
        example_labels.append(intent)  # save its intent

example_vectors = model.encode(example_sentences, normalize_embeddings=True)  # embed them ONCE

MIN_SCORE = 0.40  # best score below this means unsure
MARGIN = 0.02  # best minus second-best below this means unsure (smaller than before)

def embedding_intent(question):  # takes a question, returns (intent, score)
    q_vec = model.encode([hide_names(question)], normalize_embeddings=True)[0]  # hide names, then embed
    sims = example_vectors @ q_vec  # cosine similarity with each example
    best_per_intent = {}  # the closest example score for each intent
    for label, sim in zip(example_labels, sims):  # go through each example and its score
        if label not in best_per_intent or sim > best_per_intent[label]:  # keep the highest per intent
            best_per_intent[label] = float(sim)  # save it
    ranked = sorted(best_per_intent.items(), key=lambda x: x[1], reverse=True)  # best intent first
    top_intent, top_score = ranked[0]  # the best intent and its score
    second_score = ranked[1][1]  # the second-best score
    if top_score < MIN_SCORE or (top_score - second_score) < MARGIN:  # too weak or too close?
        return "unsure", top_score  # ask the user to rephrase
    return top_intent, top_score  # confident answer

DOMINANCE = 5  # a driver with 5x more races than the others is picked automatically
def find_years(question):  # returns the list of years in the question
    return [int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-2]\d)\b", question)]  # numbers from 1950 to 2029

def find_drivers(question):  # returns (list of drivers, question to ask the user or None)
    text = clean(question)  # lowercase and no accents
    found = []  # (position in the question, driver)
    for surname, candidates in driver_by_surname.items():  # check every surname
        if surname in IGNORE_WORDS:  # skip normal words
            continue  # go to the next surname
        match = re.search(r"\b" + re.escape(surname) + r"\b", text)  # is the surname a whole word in the question?
        if not match:  # no
            continue  # go to the next surname
        typed_full = [c for c in candidates if c["fullname_clean"] in text]  # did the user type the full name?
        if typed_full:  # yes, that settles it
            found.append((match.start(), typed_full[0]))  # save this driver
        elif len(candidates) == 1:  # only one driver has this surname
            found.append((match.start(), candidates[0]))  # save this driver
        else:  # several drivers share the surname
            ranked = sorted(candidates, key=lambda c: c["races"], reverse=True)  # most races first
            if ranked[0]["races"] >= DOMINANCE * ranked[1]["races"]:  # one is far more famous
                found.append((match.start(), ranked[0]))  # pick him
            else:  # truly ambiguous
                options = " or ".join(c["name"] + " (born " + c["dob"] + ")" for c in ranked[:4])  # list the options
                return [], "Which " + surname.title() + " do you mean: " + options + "?"  # ask the user
    found.sort(key=lambda x: x[0])  # keep the order they appear in the question
    return [d for _, d in found], None  # drivers only, no question to ask

MANUAL_TEAM_ALIASES = {  # extra spellings, keyed by the team's short id (constructorRef)
    "red_bull": ["redbull", "red bull racing"],  # Red Bull
    "mercedes": ["mercedes amg", "mercedes-amg", "mercedesamg", "mercedes amg petronas"],  # Mercedes
    "ferrari": ["scuderia ferrari"],  # Ferrari
    "haas": ["haas f1", "haas f1 team"],  # Haas
    "alpine": ["alpine f1", "alpine f1 team"],  # Alpine
    "aston_martin": ["astonmartin", "aston martin"],  # Aston Martin
    "alfa": ["alfa romeo", "alfaromeo"],  # Alfa Romeo
    "alphatauri": ["alpha tauri"],  # AlphaTauri
    "toro_rosso": ["tororosso", "toro rosso"],  # Toro Rosso
    "force_india": ["forceindia", "force india"],  # Force India
    "racing_point": ["racingpoint", "racing point"],  # Racing Point
}

TEAM_ALIASES = []  # list of (alias, team info)
for _, row in constructors.iterrows():  # go through every team
    info = {"constructorId": int(row["constructorId"]), "name": row["name"]}  # what we keep about the team
    ref = row["constructorRef"]  # short id like "red_bull"
    aliases = {clean(row["name"]), clean(row["name"]).replace(" ", ""), ref.replace("_", " "), ref.replace("_", "")}  # name, name without spaces, short id
    aliases |= set(MANUAL_TEAM_ALIASES.get(ref, []))  # add the manual spellings
    for alias in aliases:  # go through the spellings
        if len(alias) >= 4:  # skip very short ones (too risky)
            TEAM_ALIASES.append((alias, info))  # save the spelling with its team


TEAM_ALIAS_MAP = {}  # spelling -> list of teams that use it
for alias, info in TEAM_ALIASES:  # go through the spellings we built before
    TEAM_ALIAS_MAP.setdefault(alias, [])  # make the list if it is new
    if info not in TEAM_ALIAS_MAP[alias]:  # no repeats
        TEAM_ALIAS_MAP[alias].append(info)  # save the team

for _, row in constructors.iterrows():  # go through every team
    if "lotus" in clean(row["name"]):  # any team with Lotus in its name
        info = {"constructorId": int(row["constructorId"]), "name": row["name"]}  # its facts
        TEAM_ALIAS_MAP.setdefault("lotus", [])  # make the list if it is new
        if info not in TEAM_ALIAS_MAP["lotus"]:  # no repeats
            TEAM_ALIAS_MAP["lotus"].append(info)  # now "lotus" belongs to all Lotus teams

def find_constructors(question):  # returns (list of teams, question to ask or None)
    text = clean(question)  # lowercase and no accents
    taken = []  # parts of the text already used by a longer match
    found = []  # (position, team)
    for alias in sorted(TEAM_ALIAS_MAP, key=len, reverse=True):  # longest spellings first
        for m in re.finditer(r"\b" + re.escape(alias) + r"\b", text):  # find the spelling as a whole word
            span = (m.start(), m.end())  # where it was found
            if any(span[0] < e and s < span[1] for s, e in taken):  # inside a longer match?
                continue  # skip it
            taken.append(span)  # remember this part is used
            options = TEAM_ALIAS_MAP[alias]  # teams that use this spelling
            if len(options) > 1:  # several teams share it
                return [], "Which team do you mean: " + " or ".join(o["name"] for o in options[:5]) + "?"  # ask the user
            found.append((m.start(), options[0]))  # save the team
    found.sort(key=lambda x: x[0])  # keep the order of the question
    result = []  # teams without repeats
    for _, info in found:  # go through the teams found
        if info not in result:  # not already in the list
            result.append(info)  # add it
    return result, None  # teams only, no question

country_count = circuits["country"].value_counts().to_dict()  # how many circuits each country has

CIRCUIT_ALIASES = {}  # spelling -> list of circuits that use it
for _, row in circuits.iterrows():  # go through every circuit
    info = {"circuitId": int(row["circuitId"]), "name": row["name"], "location": row["location"]}  # what we keep
    aliases = {clean(row["name"]), clean(row["location"]), row["circuitRef"].replace("_", " ")}  # name, city, short id
    aliases |= {a.replace("-", " ") for a in list(aliases)}  # also versions without hyphens ("monte carlo")
    if country_count[row["country"]] == 1:  # the only circuit in its country
        aliases.add(clean(row["country"]))  # the country counts as a spelling too
    for alias in aliases:  # go through the spellings
        if len(alias) >= 3:  # skip tiny ones
            CIRCUIT_ALIASES.setdefault(alias, [])  # make the list if it is new
            if info not in CIRCUIT_ALIASES[alias]:  # no repeats
                CIRCUIT_ALIASES[alias].append(info)  # save the circuit


def find_circuits(question):  # returns (list of circuits, question to ask the user or None)
    text = clean(question)  # lowercase and no accents
    taken = []  # parts of the text already used
    found = []  # (position, circuit)
    for alias in sorted(CIRCUIT_ALIASES, key=len, reverse=True):  # longest spellings first
        for m in re.finditer(r"\b" + re.escape(alias) + r"\b", text):  # find the spelling as a whole word
            span = (m.start(), m.end())  # where it was found
            if any(span[0] < e and s < span[1] for s, e in taken):  # inside a longer match?
                continue  # skip it
            taken.append(span)  # remember this part is used
            options = CIRCUIT_ALIASES[alias]  # circuits that use this spelling
            if len(options) > 1:  # several circuits share it
                return [], "Which circuit do you mean: " + " or ".join(c["name"] for c in options[:4]) + "?"  # ask the user
            found.append((m.start(), options[0]))  # save the circuit
    found.sort(key=lambda x: x[0])  # keep the order of the question
    return [c for _, c in found], None  # circuits only, no question


RACE_ALIASES = {}  # spelling -> official race name
for name in races["name"].dropna().unique():  # each different race name in the CSV
    base = clean(name)  # lowercase, no accents, e.g. "german grand prix"
    RACE_ALIASES[base] = name  # the full name
    short = base.replace(" grand prix", "")  # remove the words "grand prix", e.g. "german"
    RACE_ALIASES[short + " gp"] = name  # the short form, e.g. "german gp"

def find_races(question):  # returns a list of official race names found in the question
    text = clean(question)  # lowercase and no accents
    found = []  # (position, race name)
    taken = []  # parts of the text already used by a longer match
    for alias in sorted(RACE_ALIASES, key=len, reverse=True):  # longest spellings first
        for m in re.finditer(r"\b" + re.escape(alias) + r"\b", text):  # find the spelling as a whole word
            span = (m.start(), m.end())  # where it was found
            if any(span[0] < e and s < span[1] for s, e in taken):  # inside a longer match?
                continue  # skip it
            taken.append(span)  # remember this part is used
            found.append((m.start(), RACE_ALIASES[alias]))  # save the race name
    found.sort(key=lambda x: x[0])  # keep the order of the question
    result = []  # race names without repeats
    for _, name in found:  # go through the races found
        if name not in result:  # not already in the list
            result.append(name)  # add it
    return result  # give back the race names

def find_year_range(question):  # returns {"year_from": ..., "year_to": ...}
    text = question.lower()  # lowercase
    years = find_years(question)  # all years in the question
    if not years:  # no year at all
        return {"year_from": None, "year_to": None}  # nothing found
    pair = re.search(r"\b(19[5-9]\d|20[0-2]\d)\s*(?:and|to|until|through|-|–)\s*(19[5-9]\d|20[0-2]\d)\b", text)  # "2014 and 2021", "2014-2021"
    if pair:  # a range was written
        a, b = int(pair.group(1)), int(pair.group(2))  # the two years
        return {"year_from": min(a, b), "year_to": max(a, b)}  # smaller first
    before = re.search(r"\bbefore\s+(19[5-9]\d|20[0-2]\d)", text)  # "before 2020"
    if before:  # found
        return {"year_from": None, "year_to": int(before.group(1)) - 1}  # up to the year before
    after = re.search(r"\bafter\s+(19[5-9]\d|20[0-2]\d)", text)  # "after 2015"
    if after:  # found
        return {"year_from": int(after.group(1)) + 1, "year_to": None}  # starting the year after
    since = re.search(r"\bsince\s+(19[5-9]\d|20[0-2]\d)", text)  # "since 2010"
    if since:  # found
        return {"year_from": int(since.group(1)), "year_to": None}  # starting that year
    return {"year_from": min(years), "year_to": max(years)}  # one year: both the same. Two or more years: earliest and latest


def extract_entities(question):  # runs all the finders and gathers the results
    drivers_found, ask_driver = find_drivers(question)  # drivers (and a question if a surname is ambiguous)
    teams_found, ask_team = find_constructors(question)  # teams (and a question if a name is ambiguous)
    circuits_found, ask_circuit = find_circuits(question)  # circuits (and a question if a name is ambiguous)
    years = find_year_range(question)  # the year range
    return {  # everything in one dictionary
        "drivers": drivers_found,  # list of drivers
        "constructors": teams_found,  # list of teams
        "circuits": circuits_found,  # list of circuits
        "races": find_races(question),  # list of Grand Prix names
        "year_from": years["year_from"],  # first year (or None)
        "year_to": years["year_to"],  # last year (or None)
        "ask": ask_driver or ask_team or ask_circuit,  # the first question to ask the user (or None)
    }


REQUIRED = {  # for each intent: groups of entity types, and each group needs at least ONE of its types
    "driver_performance": [["driver", "year"]],  # a driver or a year
    "constructor_performance": [["constructor", "year"]],  # a team or a year
    "head_to_head": [],  # checked separately below (needs two drivers)
    "race_circuit_facts": [["race", "circuit", "year"]],  # a race, a circuit, or a year
    "qualifying_grid": [["race", "circuit", "year"]],  # a race, a circuit, or a year
    "pit_stops": [["race", "circuit"], ["year"]],  # a race or circuit, AND a year
    "season_history": [["year"]],  # a year
    "driver_profile": [["driver"]],  # a driver
    "podium_prediction": [["driver"]],  # a driver
    "out_of_scope": [],  # needs nothing
}

ASK_TEXT = {  # how we name each entity type when asking the user
    "driver": "which driver", "constructor": "which team", "race": "which Grand Prix",
    "circuit": "which circuit", "year": "which year",
}

def has_entity(entities, kind):  # is this entity type present?
    if kind == "year":  # years are stored differently
        return entities["year_from"] is not None or entities["year_to"] is not None  # at least one year
    return len(entities[kind + "s"]) > 0  # "driver" -> "drivers" list is not empty

def missing_question(intent, entities):  # returns a question to ask the user, or None if all is fine
    if entities["ask"]:  # an ambiguous name (like Schumacher)
        return entities["ask"]  # ask about it first
    if intent == "head_to_head" and len(entities["drivers"]) < 2:  # we need two drivers
        return "Which two drivers do you want to compare?"  # ask for them
    for group in REQUIRED[intent]:  # check each group of needs
        if not any(has_entity(entities, kind) for kind in group):  # none of the group is present
            return "I need one more detail: " + " or ".join(ASK_TEXT[k] for k in group) + "?"  # ask for it
    return None  # nothing is missing


def new_cache():  # makes an empty session memory
    return {"intent": None, "drivers": [], "constructors": [], "circuits": [], "races": [], "year_from": None, "year_to": None}  # nothing remembered yet

SLOTS = ["drivers", "constructors", "circuits", "races"]  # the list-type entity slots
FOLLOWUP_STARTS = ("and ", "what about", "how about", "also ")  # phrases that start a follow-up

def has_any_entity(e):  # does this entities dictionary contain anything?
    return any(len(e[s]) > 0 for s in SLOTS) or e["year_from"] is not None or e["year_to"] is not None  # any slot or year filled

def understand(message, cache):  # the whole understanding step for one message
    new = extract_entities(message)  # entities in this message
    text = message.lower().strip()  # lowercase message
    words = text.split()  # list of words
    intent, score = embedding_intent(message)  # the embedding classifier's answer
    followup = bool(cache["intent"]) and (text.startswith(FOLLOWUP_STARTS) or (len(words) <= 3 and has_any_entity(new)))  # is it a follow-up?
    pronoun = re.search(r"\b(he|him|his|she|her|they|their|them)\b", text) is not None  # does it say he/his/they?
    person = re.search(r"\b(he|him|his|she|her)\b", text) is not None  # NEW: he/his means one person, so a driver

    if followup:  # follow-ups keep the cached intent
        intent = cache["intent"]  # reuse it
    elif intent == "unsure":  # the classifier was not sure
        if cache["intent"] and has_any_entity(new):  # but we have a cached intent and the message names something
            intent = cache["intent"]  # reuse the cached intent
            followup = True  # treat it as a follow-up
        else:  # nothing to go on
            return {"status": "rephrase", "intent": None, "entities": None, "message": "I'm not sure what you mean. Could you rephrase your question?"}  # ask to rephrase

    if person and intent == "constructor_performance" and (cache["drivers"] or new["drivers"]):  # NEW: "he scored points" is about a driver, not a team
        intent = "driver_performance"  # NEW: switch to the driver intent

    if intent == "out_of_scope":  # not something the graph can answer
        return {"status": "refuse", "intent": intent, "entities": None, "message": "Sorry, I don't have the knowledge to answer that question."}  # refuse, cache stays as it was

    reuse = followup or pronoun or intent == cache["intent"]  # should we reuse the cached entities?
    base = dict(cache) if reuse else new_cache()  # start from the cache, or from empty
    for s in SLOTS:  # go through the entity slots
        if new[s]:  # the new message names this slot
            base[s] = new[s]  # replace only this slot
    if new["year_from"] is not None or new["year_to"] is not None:  # the new message names a year
        base["year_from"] = new["year_from"]  # replace the first year
        base["year_to"] = new["year_to"]  # replace the last year
    base["intent"] = intent  # remember the intent
    cache.update(base)  # save everything into the cache

    entities = dict(base)  # copy for the missing-entity check
    entities["ask"] = new["ask"]  # carry the ambiguity question, if any
    back = missing_question(intent, entities)  # do we need to ask the user something?
    return {"status": "ask" if back else "ok", "intent": intent, "entities": entities, "message": back}  # the final result


if __name__ == "__main__":  # runs only when you start this file directly
    cache = new_cache()  # empty session memory
    for msg in ["How many podiums did Leclerc get in 2022?", "And in 2020?"]:  # a tiny conversation
        r = understand(msg, cache)  # understand the message
        print(msg, "->", r["status"], r["intent"], r["message"])  # show the result
