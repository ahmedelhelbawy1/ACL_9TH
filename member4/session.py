"""Session orchestration independent of Streamlit; teammate services are injected."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import re
import unicodedata
from uuid import uuid4

from retrieval.selector import Clarification, select
from retrieval.templates import TEMPLATES
from .logging import append_turn, serializable

SLOTS = ('drivers', 'constructors', 'circuits', 'races', 'year_from', 'year_to')
RELEVANT = {
    'driver_performance': set(SLOTS), 'constructor_performance': set(SLOTS) - {'drivers'},
    'head_to_head': set(SLOTS) - {'races', 'circuits'},
    'race_circuit_facts': {'races', 'circuits', 'year_from', 'year_to'},
    'qualifying_grid': set(SLOTS) - {'constructors'},
    'pit_stops': set(SLOTS) - {'constructors'},
    'season_history': {'year_from', 'year_to'}, 'driver_profile': {'drivers'},
    'podium_prediction': set(SLOTS),
}


# Whole-message cancellation only, so a real question containing "stop" is unaffected.
CANCEL = re.compile(r"^/?(cancel( that| it| this)?|never ?mind|forget (it|that)|skip( it)?)[.!]*$")
# Confirms a single suggested candidate (e.g. a corrected misspelling).
YES = re.compile(r"^(yes|yeah|yep|y|correct|right|that one|exactly)[.!]*$")
# Intents whose results are about one driver; a team-only follow-up switches to the team.
DRIVER_CENTRIC = {'driver_performance', 'driver_profile'}


def empty_entities():
    return {key: ([] if key in SLOTS[:4] else None) for key in SLOTS}


def new_session(models):
    return {'conversation_id': str(uuid4()), 'history': [], 'cache': empty_entities(),
            'intent': None, 'last_plan': None, 'last_question': None, 'pending': None,
            'models': list(models), 'view': 'Chat', 'prediction_prefill': None,
            'prediction_inputs': None, 'prediction_sources': {}, 'prediction_result': None,
            'prediction_fingerprint': None}


def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text.lower())
                   if not unicodedata.combining(c))


def explicit_slots(entities):
    return {k: deepcopy(entities[k]) for k in SLOTS if entities.get(k) not in (None, [])}


def merge_entities(base, updates):
    merged = deepcopy(base)
    # A new date expression replaces the whole date interval, including its open end.
    if updates.get('year_from') is not None or updates.get('year_to') is not None:
        merged.update(year_from=updates.get('year_from'), year_to=updates.get('year_to'))
    for slot in SLOTS[:4]:
        if updates.get(slot):
            merged[slot] = deepcopy(updates[slot])
    # An explicitly changed race/circuit supersedes a stale location constraint.
    if updates.get('races') and not updates.get('circuits'):
        merged['circuits'] = []
    if updates.get('circuits') and not updates.get('races'):
        merged['races'] = []
    return merged


def save_turn(turn, logger=None):
    try:
        (logger or append_turn)(turn)
        turn['logging_status'] = 'saved'
    except Exception:
        turn['logging_status'] = 'failed'
    return turn


def model_record(record):
    clean = serializable(record)
    failed = not clean.get('ok', True)
    clean.pop('error_detail', None)
    clean['provider_status'] = 'error' if failed else ('ok' if clean.get('used_llm') else 'not_applicable')
    clean['fallback_used'] = failed
    if failed or not clean.get('used_llm'):
        clean['input_tokens'] = clean['output_tokens'] = None
    clean['token_count_source'] = 'provider' if clean.get('input_tokens') is not None or clean.get('output_tokens') is not None else 'unavailable'
    return clean


def process_message(state, message, services, submission_id=None, logger=None):
    """One submission -> one immutable turn. Reruns with the same ID do no work."""
    turn_id = submission_id or str(uuid4())
    old = next((t for t in state['history'] if t['turn_id'] == turn_id), None)
    if old is not None:
        return old
    turn = {'conversation_id': state['conversation_id'], 'turn_id': turn_id,
            'timestamp': datetime.now(timezone.utc).isoformat(), 'turn_type': 'chat',
            'status': None, 'user_message': message, 'original_request': message,
            'resolved_question': None, 'intent': None, 'explicit_entities': {},
            'effective_entities': None, 'cache_used': deepcopy(state['cache']),
            'retrieval': None, 'answers': [], 'selected_models': list(state['models']),
            'prediction': None, 'message': '', 'logging_status': 'pending'}

    def finish(status, text):
        turn.update(status=status, message=text)
        state['history'].append(turn)
        return save_turn(turn, logger)

    if CANCEL.match(message.strip().lower()):
        state['pending'] = None
        return finish('cancelled', 'Clarification cancelled. You can ask a new question.')
    try:
        candidate_updates = {}
        pending_before = state.get('pending') or {}
        tokens = set(re.findall(r'\w+', normalize(message)))
        for slot, options in pending_before.get('candidates', {}).items():
            matches = [c for c in options if tokens and tokens <= set(re.findall(r'\w+', normalize(c['name'])))]
            if len(options) == 1 and YES.match(normalize(message).strip()):
                matches = list(options)  # "Did you mean Lewis Hamilton?" -> "yes"
            if len(matches) == 1:
                candidate_updates[slot] = matches
        analysis = ({'intent': 'unsure', 'entities': dict(empty_entities(), **candidate_updates),
                     'fragment': True, 'explicit_intent': False} if candidate_updates else services.analyze(message))
    except Exception:
        return finish('unavailable', 'Understanding is unavailable. Check the CSV folder, sentence-transformers and the MiniLM model cache.')
    updates = analysis['entities']
    turn['explicit_entities'] = explicit_slots(updates)
    pending = deepcopy(state['pending'])
    new_question = analysis.get('explicit_intent', False) and not analysis.get('fragment', False)
    if pending and new_question:
        pending = None
        state['pending'] = None
    if analysis['intent'] == 'out_of_scope' and not analysis.get('fragment') and (not pending or analysis.get('out_of_scope_explicit') or new_question):
        return finish('refusal', "Sorry, I don't have the knowledge to answer that question.")

    if pending:
        intent = pending['intent']
        question = pending['original_request']
        replies = pending.get('replies', []) + [message]
        effective = merge_entities(pending['entities'], updates)
        if intent == 'head_to_head' and not pending.get('candidates') and len(pending['entities']['drivers']) == 1 and len(updates.get('drivers') or []) == 1:
            effective['drivers'] = deepcopy(pending['entities']['drivers'])
            if updates['drivers'][0] not in effective['drivers']:
                effective['drivers'].append(deepcopy(updates['drivers'][0]))
        candidates = pending.get('candidates', {})
        for slot, options in list(candidates.items()):
            tokens = set(re.findall(r'\w+', normalize(message)))
            matches = [c for c in options if tokens and tokens <= set(re.findall(r'\w+', normalize(c['name'])))]
            supplied = updates.get(slot) or []
            if len(supplied) == 1:
                matches = [c for c in options if c == supplied[0] or c.get('name') == supplied[0].get('name')]
                if not matches:
                    # An explicitly named, fully resolved entity replaces the suggestions.
                    matches = [supplied[0]]
            if len(matches) == 1:
                effective[slot] = [deepcopy(matches[0])]
                if slot == 'drivers' and intent == 'head_to_head':
                    effective[slot] = deepcopy(pending['entities']['drivers'])
                    if matches[0] not in effective[slot]:
                        effective[slot].append(deepcopy(matches[0]))
                turn['explicit_entities'][slot] = deepcopy(effective[slot])
                del candidates[slot]
        # New ambiguity in another slot needs its own subsequent clarification.
        candidates.update(updates.get('candidates', {}))
        if intent is None and analysis['intent'] not in {'unsure', 'out_of_scope'}:
            intent = analysis['intent']
        previous = pending.get('previous')
    else:
        replies = []
        candidates = deepcopy(updates.get('candidates', {}))
        pronoun = bool(re.search(r'\b(he|him|his|she|her|they|them|their)\b', message.lower()))
        continuation = analysis.get('fragment', False) or (message.lower().startswith(('and ', 'what about', 'how about', 'also ')) and not new_question)
        intent = state['intent'] if continuation else analysis['intent']
        if intent == 'unsure':
            intent = None
        team_switch = bool(continuation and intent in DRIVER_CENTRIC and updates.get('constructors')
                           and not updates.get('drivers'))
        if team_switch:
            # "What about Ferrari?" after a driver question asks about the team,
            # not about the cached driver driving for that team.
            intent = 'constructor_performance'
        base = empty_entities()
        if continuation:
            base = deepcopy(state['cache'])
        elif pronoun:
            # Explicit intent changes reuse referenced people, not stale race/date filters.
            base['drivers'] = deepcopy(state['cache']['drivers'])
        if intent:
            base = {k: v if k in RELEVANT.get(intent, set()) else empty_entities()[k] for k, v in base.items()}
        effective = merge_entities(base, updates)
        previous = state['last_plan'] if continuation and not team_switch else None
        question = state['last_question'] if continuation and state['last_question'] else message
        if pronoun and not effective['drivers']:
            intent = intent or None
            candidates = candidates or {}
        pending = None
    turn.update(intent=intent, original_request=question, effective_entities=deepcopy(effective), clarification_replies=replies)

    ask = None
    if candidates:
        only = [values for values in candidates.values()]
        if len(only) == 1 and len(only[0]) == 1:
            ask = 'Did you mean ' + only[0][0]['name'] + '? Reply "yes", or type the name you meant.'
        else:
            ask = 'Please choose: ' + '; '.join(slot + ': ' + ' or '.join(c['name'] for c in values) for slot, values in candidates.items())
    elif not intent:
        named = [x['name'] for slot in ('drivers', 'constructors') for x in effective[slot]] + list(effective['races'])
        if named:
            # Entities were found but the intent classifier was not confident: ask for a rephrase.
            ask = ('I found ' + ', '.join(named) + " but I'm not sure what you want to know. Please rephrase, "
                   'e.g. "How many wins did … get in 2021?" or "Who won the … Grand Prix?"')
        else:
            ask = 'Please state the question and the driver, team, race or season you mean.'
    elif re.search(r'\b(he|him|his|she|her)\b', message.lower()) and len(effective['drivers']) != 1:
        ask = 'Which driver do you mean?'
    elif intent == 'head_to_head' and len(effective['drivers']) > 2:
        ask = 'Please name exactly two drivers to compare.'
    elif intent == 'podium_prediction' and not effective['drivers']:
        ask = 'Which driver do you want to predict?'
    plan = None
    if not ask and intent != 'podium_prediction':
        plan = select(intent, effective, question, previous)
        if isinstance(plan, Clarification):
            ask = plan.message
        elif plan is None:
            ask = 'Please rephrase your question using a supported Formula 1 topic.'
        else:
            required = TEMPLATES[plan.template_id].required
            missing = sorted({key for params in plan.param_sets for key in required if params.get(key) is None})
            if missing:
                ask = 'Please supply: ' + ', '.join(missing) + '.'
    if ask:
        state['pending'] = {'original_request': question, 'intent': intent,
                            'entities': effective, 'candidates': candidates, 'previous': previous,
                            'unresolved': ask, 'replies': replies}
        return finish('clarification', ask)

    state['pending'] = None
    committed = deepcopy({k: state[k] for k in ('cache', 'intent', 'last_question', 'last_plan')})
    state['cache'], state['intent'] = deepcopy(effective), intent
    state['last_question'] = question
    turn['resolved_question'] = question + '\nResolved entities (replace earlier dates/names): ' + json.dumps(serializable(effective), ensure_ascii=False)
    if intent == 'podium_prediction':
        state['prediction_prefill'] = {'turn_id': turn_id, 'entities': deepcopy(effective), 'message': ' '.join([question, *replies])}
        state['prediction_result'] = None
        state['view'] = 'Prediction'
        return finish('prediction', 'Review the prefilled features in Prediction, then press Predict.')
    try:
        result = services.retrieve(intent, effective, question, previous)
    except Exception:
        return finish('unavailable', 'The knowledge graph is unavailable. Check the Neo4j connection.')
    turn['retrieval'] = serializable(result.trace())
    turn['retrieval']['entities'] = deepcopy(effective)
    if result.status == 'clarify':
        # The retriever found a missing/invalid parameter: nothing was resolved, so
        # restore the previous context and keep this request pending.
        state.update(committed)
        state['pending'] = {'original_request': question, 'intent': intent, 'entities': effective,
                            'candidates': {}, 'previous': previous, 'unresolved': result.message,
                            'replies': replies}
        return finish('clarification', result.message)
    if result.plan:
        state['last_plan'] = result.plan
    if result.status != 'ok':
        return finish(result.status, result.message)
    try:
        records = services.compare(turn['resolved_question'], intent, effective, result, state['models'])
        turn['answers'] = [model_record(r) for r in records]
    except Exception:
        # A provider adapter failure still leaves the single retrieval snapshot available.
        turn['answers'] = [model_record({'model': model, 'ok': False, 'used_llm': False,
                                        'error': 'API connection error', 'answer': result.direct_reading(),
                                        'prompt': None, 'latency_s': None}) for model in state['models']]
    return finish('ok', '')
