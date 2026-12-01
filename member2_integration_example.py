"""How Members 3 and 4 plug into Member 2's code (run it to see one full turn of each path).

    F1_DATA_PATH=data/ python member2_integration_example.py

Chat turn:   Member 1 understand() -> retrieve() -> Member 3 prompt/answer -> Member 4 trace/log
Prediction:  prefill() -> PodiumModel.predict() -> build_context()/build_prompt() -> plot + explanation
"""
import json

import intent_entities as ie                       # Member 1
from prediction import actual_finish, build_context, build_prompt, fallback_explanation, form_spec, load_model, prefill
from retrieval import connect, retrieve

graph = connect()                                  # Neo4j from config.txt / F1_NEO4J_* variables
cache = ie.new_cache()                             # Member 4 keeps this in st.session_state
session = {'last_plan': None}

for message in ['How many podiums did Lando Norris get in 2023?', 'And in 2021?',
                'Who won the 2019 German Grand Prix?', 'Predict Norris at the 2024 Miami Grand Prix from P5']:
    u = ie.understand(message, cache)
    if u['status'] != 'ok':                        # refuse / ask / rephrase: show u['message'], no trace
        print(message, '->', u['message'])
        continue
    result = retrieve(graph, u['intent'], u['entities'], message, previous=session['last_plan'])
    session['last_plan'] = result.plan or session['last_plan']

    if result.status == 'prediction':              # ---- switch to the prediction view
        model = load_model()
        e = u['entities']
        pre = prefill(e['drivers'][0]['driverId'], model.meta, race_name=(e['races'] or [None])[0],
                      year=e['year_to'], circuit_id=(e['circuits'] or [{}])[0].get('circuitId'), message=message)
        # Member 4: render form_spec(model.meta); show pre.values, gray where pre.source[f] in ('default', 'unavailable')
        pred = model.predict(pre.values, allow_missing=set(pre.unavailable))
        ctx = build_context(model, pred, pre, graph, actual_finish(pre.driver_id, pre.race_id))
        messages = build_prompt(ctx)                # Member 3 sends these to the chosen model(s)
        print(message, '->', pred.probability, pred.predicted_class, '|', fallback_explanation(ctx)[:160], '...')
        import os; os.makedirs('evaluation/results', exist_ok=True)
        model.plot(pred).savefig('evaluation/results/example_local_shap.png')   # git-ignored folder
        continue

    if result.status in ('ok', 'empty'):
        # Member 3: grounded prompt = persona + {question, intent, entities, **result.to_context()} + task.
        context = {'question': message, 'intent': u['intent'], 'entities': u['entities'], **result.to_context()}
        # If the API call fails: show "API connection error" and result.direct_reading()
        print(message, '->', result.template_id, result.status, '|', result.direct_reading()[:160])
        # Member 4: retrieval trace = result.trace() (intent, params, cypher, rows, graph nodes/edges/statements)
        trace = result.trace()
        print('   graph statements:', trace['graph']['statements'][:2])
    else:                                           # clarify / out_of_scope / error
        print(message, '->', result.message)
