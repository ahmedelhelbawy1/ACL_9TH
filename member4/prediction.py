"""Validated prediction lifecycle: prefill is separate from explicit scoring."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from uuid import uuid4

from .logging import serializable
from .session import model_record, save_turn


def fingerprint(values):
    return hashlib.sha256(json.dumps(serializable(values), sort_keys=True).encode()).hexdigest()


def update_inputs(state, values, sources):
    current = fingerprint(values)
    if current != state['prediction_fingerprint']:
        state['prediction_result'] = None
    state['prediction_fingerprint'] = current
    state['prediction_inputs'] = deepcopy(values)
    state['prediction_sources'] = dict(sources)


def prepare_prefill(meta, request=None):
    from prediction.features import Prefill, form_spec, parse_message_features, prefill
    values = {s['feature']: s['default'] for s in form_spec(meta)}
    source = {f: 'default' for f in values}
    values['grid_penalty'] = values['grid_pos'] - values['quali_position']
    source['grid_penalty'] = 'derived'
    manual = Prefill(values, source, None, 'Manual inputs', None, 'Unspecified race', None, None, None, None)
    if request is None:
        return manual
    e = request['entities']
    # Exact feature mapping is delegated to Member 2; missing CSVs are shown as blockers.
    pre = prefill(e['drivers'][0]['driverId'], meta, race_name=(e.get('races') or [None])[0],
                  year=e.get('year_to'), circuit_id=(e.get('circuits') or [{}])[0].get('circuitId'),
                  constructor_id=(e.get('constructors') or [{}])[0].get('constructorId'),
                  message=request['message'])
    if pre.race_id is None:
        # Member 2 currently uses latest available history for unknown races. That
        # cannot establish a strict pre-race cutoff; expose editable training defaults.
        pre.values, pre.source = values, source
        typed = parse_message_features(request['message'])
        pre.values.update(typed)
        pre.source.update({f: 'message' for f in typed})
        if 'grid_penalty' not in typed:
            try:
                pre.values['grid_penalty'] = pre.values['grid_pos'] - pre.values['quali_position']
            except (TypeError, ValueError):
                pre.values['grid_penalty'] = None
            pre.source['grid_penalty'] = 'derived'
        pre.race_date = None
        pre.notes = ['Race date is not verified. Training-median defaults are used; historical graph facts are unavailable.']
    return pre


def score(state, model, values, sources, pre, explanation_model, graph=None,
          explainer=None, submission_id=None, logger=None):
    from prediction import actual_finish, build_context, validate
    from llm_layer import explain_prediction
    turn_id = submission_id or str(uuid4())
    old = next((t for t in state['history'] if t['turn_id'] == turn_id), None)
    if old:
        return old
    update_inputs(state, values, sources)
    state['prediction_result'] = None
    turn = {'conversation_id': state['conversation_id'], 'turn_id': turn_id,
            'timestamp': datetime.now(timezone.utc).isoformat(), 'turn_type': 'prediction',
            'user_message': 'Predict', 'original_request': (state.get('prediction_prefill') or {}).get('message'),
            'intent': 'podium_prediction', 'resolved_question': None, 'retrieval': None,
            'answers': [], 'effective_entities': (state.get('prediction_prefill') or {}).get('entities'),
            'explicit_entities': {}, 'selected_models': [explanation_model], 'cache_used': deepcopy(state['cache']),
            'prediction': {'inputs': serializable(values), 'provenance': sources, 'errors': {}},
            'logging_status': 'pending', 'message': ''}
    # Missing semantics are allowed only for original, unchanged unavailable values.
    allowed = {f for f in pre.unavailable if sources.get(f) == 'unavailable'}
    errors = validate(values, model.meta, allow_missing=allowed)
    turn['prediction']['errors'] = errors
    if errors:
        turn.update(status='validation_error', message='Correct the highlighted input fields before predicting.')
    else:
        try:
            prediction = model.predict(values, allow_missing=allowed)
            if not prediction.ok:
                turn.update(status='validation_error', message='Prediction input was refused.')
                turn['prediction']['errors'] = prediction.errors
            else:
                actual = actual_finish(pre.driver_id, pre.race_id) if pre.race_id is not None else None
                current_pre = deepcopy(pre)
                current_pre.values, current_pre.source = deepcopy(values), dict(sources)
                context = build_context(model, prediction, current_pre, graph, actual)
                turn['prediction'].update(result=serializable(prediction), context=context, actual_finish=actual)
                try:
                    rec = model_record((explainer or explain_prediction)(context, explanation_model))
                except Exception:
                    from prediction import fallback_explanation
                    rec = model_record({'model': explanation_model, 'ok': False, 'used_llm': False,
                                        'error': 'API connection error', 'answer': fallback_explanation(context),
                                        'prompt': None, 'latency_s': None})
                turn['answers'] = [rec]
                state['prediction_result'] = {'prediction': prediction, 'context': context,
                                              'actual': actual, 'answer': rec, 'fingerprint': fingerprint(values)}
                turn.update(status='ok', message='')
        except Exception:
            turn.update(status='unavailable', message='Prediction is unavailable. Check the saved model, compatible dependencies, data and explainer.')
    state['history'].append(turn)
    save_turn(turn, logger)
    return turn
