"""Run: python -m streamlit run app.py"""
from __future__ import annotations

import math
from uuid import uuid4

import streamlit as st

from llm_layer import MODELS
from member4.logging import serializable
from member4.prediction import prepare_prefill, score, update_inputs
from member4.services import Services
from member4.session import new_session, process_message, save_turn
from member4.views import render_turn

st.set_page_config(page_title='F1 PitWall', page_icon='🏁', layout='wide')


@st.cache_resource
def analyzer():
    import intent_entities
    return intent_entities


@st.cache_resource
def graph():
    from retrieval import connect
    return connect()


@st.cache_resource
def model():
    from prediction import load_model
    import sklearn
    saved = load_model()
    if sklearn.__version__ != saved.meta['versions']['sklearn']:
        raise RuntimeError('Use the pinned scikit-learn version.')
    return saved


def reset():
    for key in list(st.session_state):
        if key.startswith('m4_'):
            del st.session_state[key]


if 'm4_session' not in st.session_state:
    st.session_state.m4_session = new_session(list(MODELS)[:2])
state = st.session_state.m4_session
with st.sidebar:
    st.title('🏁 F1 PitWall')
    st.button('New conversation', on_click=reset)
    # Navigation changes from a chat handoff happen before this widget is rebuilt.
    if st.session_state.pop('m4_navigate_prediction', False):
        st.session_state['m4_view'] = 'Prediction'
    view = st.radio('View', ['Chat', 'Prediction'], key='m4_view')
    state['view'] = view
    first = st.selectbox('Answer model 1', list(MODELS), key='m4_model_a')
    second = st.selectbox('Answer model 2', [m for m in MODELS if m != first], key='m4_model_b')
    state['models'] = [first, second]
    st.caption('Current entity cache')
    st.json(serializable(state['cache']))
    if any(t['logging_status'] == 'failed' for t in state['history']):
        if st.button('Retry saving unsaved turns'):
            for turn in state['history']:
                if turn['logging_status'] == 'failed':
                    save_turn(turn)
            st.rerun()

if view == 'Chat':
    st.title('Ask the Formula 1 graph')
    st.caption('Compare two answers grounded in the same retrieved facts. Type “cancel” to leave a clarification.')
    for turn in state['history']:
        render_turn(st, turn)
    if message := st.chat_input('Ask about drivers, teams, races, or predict a podium'):
        with st.spinner('Resolving your question…'):
            turn = process_message(state, message, Services(analyzer, graph), submission_id=str(uuid4()))
        if turn['status'] == 'prediction':
            st.session_state.m4_navigate_prediction = True
        st.rerun()
else:
    st.title('Podium prediction')
    st.caption('Review pre-race features, then press Predict. Contributions describe model behavior, not causes.')
    try:
        saved = model()
        from prediction import form_spec
        specs = form_spec(saved.meta)
    except Exception:
        st.error('Prediction is unavailable. Check prediction/artifacts and install the pinned dependencies.')
        st.stop()
    request = state['prediction_prefill']
    request_id = request['turn_id'] if request else 'manual'
    if st.button('Start manual prediction'):
        state['prediction_prefill'] = None
        st.session_state.pop('m4_prefill_id', None)
        st.rerun()
    if st.session_state.get('m4_prefill_id') != request_id:
        try:
            pre = prepare_prefill(saved.meta, request)
        except Exception:
            st.error('Chat prefill is unavailable. Check F1_DATA_PATH and the required CSVs, including driver_standings.csv. You can start a manual prediction.')
            st.stop()
        st.session_state.m4_pre = pre
        st.session_state.m4_prefill_id = request_id
        state['prediction_result'] = None
        state['prediction_inputs'] = None
        state['prediction_fingerprint'] = None
        for spec in specs:
            value = pre.values[spec['feature']]
            st.session_state['m4_feature_' + spec['feature']] = '' if value is None or (isinstance(value, float) and math.isnan(value)) else str(value)
    pre = st.session_state.m4_pre
    # Streamlit removes widgets omitted by another view; restore edits from session data.
    for spec in specs:
        key = 'm4_feature_' + spec['feature']
        if key not in st.session_state:
            value = (state['prediction_inputs'] or pre.values).get(spec['feature'])
            st.session_state[key] = '' if value is None or (isinstance(value, float) and math.isnan(value)) else str(value)
    st.subheader(pre.driver_name + ' — ' + pre.race_label)
    for note in pre.notes:
        st.info(note)
    values, sources = {}, {}
    columns = st.columns(2)
    for index, spec in enumerate(specs):
        feature = spec['feature']
        with columns[index % 2]:
            derived_field = spec['derived'] and pre.source[feature] != 'message'
            if feature == 'grid_penalty' and derived_field:
                try:
                    derived = float(st.session_state['m4_feature_grid_pos']) - float(st.session_state['m4_feature_quali_position'])
                    st.session_state['m4_feature_grid_penalty'] = str(derived)
                except (TypeError, ValueError):
                    st.session_state['m4_feature_grid_penalty'] = ''
            raw = st.text_input(spec['label'] + ' (' + spec['unit'] + ')', key='m4_feature_' + feature,
                                help=spec['help'] + ' ' + spec['range_reason'], disabled=derived_field)
            values[feature] = raw
            original = pre.values[feature]
            try:
                unchanged = raw == str(original) or (raw == '' and (original is None or math.isnan(float(original)))) or float(raw) == float(original)
            except (ValueError, TypeError):
                unchanged = False
            sources[feature] = 'derived' if derived_field else pre.source[feature] if unchanged else 'edited'
            if sources[feature] == 'default':
                st.markdown(f'<style>.st-key-m4_feature_{feature} input {{color:#6b7280;}}</style>', unsafe_allow_html=True)
                st.markdown(f'<span style="color:#6b7280">Default: {original:g} — training median; editable</span>', unsafe_allow_html=True)
            elif sources[feature] == 'unavailable':
                st.caption('Unavailable before this race — the saved preprocessing handles this missing value.')
            else:
                st.caption('Source: ' + sources[feature])
    update_inputs(state, values, sources)
    if st.button('Predict', type='primary'):
        try:
            connection = graph()
        except Exception:
            connection = None
        with st.spinner('Computing prediction and local explanation…'):
            turn = score(state, saved, values, sources, pre, first, graph=connection, submission_id=str(uuid4()))
        st.session_state.m4_prediction_turn = turn
    turn = st.session_state.get('m4_prediction_turn')
    if turn and turn['prediction']['inputs'] == serializable(values):
        errors = turn['prediction']['errors']
        for field, error in errors.items():
            # The disabled derived field only fails because its inputs did; point there instead.
            if field == 'grid_penalty' and sources.get('grid_penalty') == 'derived' and \
                    errors.keys() & {'grid_pos', 'quali_position'}:
                continue
            st.error(f'{field}: {error}')
        if turn['status'] == 'unavailable':
            st.error(turn['message'])
        if turn['logging_status'] == 'failed':
            st.warning('Prediction completed but the log could not be saved.')
    result = state['prediction_result']
    if result:
        pred = result['prediction']
        st.metric('Podium probability', f'{pred.probability:.1%}')
        st.write(pred.predicted_class + f' · threshold {pred.threshold:.0%}')
        actual = result['actual']
        if actual:
            # Outcome only; never a model input.
            place = actual.get('classified_position') or actual.get('finish_position')
            text = (f'P{place}' if str(place).isdigit() else str(place)) + f" — {actual.get('status')}"
            text += ' (podium)' if actual.get('podium') else ' (no podium)'
        else:
            text = 'Unavailable for this prediction'
        st.write('Actual finish (outcome, not used by the model):', text)
        left, right = st.columns(2)
        with left:
            fig = saved.plot(pred)
            st.pyplot(fig)
            import matplotlib.pyplot as plt
            plt.close(fig)
        with right:
            record = result['answer']
            st.caption(record['model'])
            if record.get('error'):
                st.error('API connection error')
                st.caption('Computed-explanation fallback')
            st.write(record['answer'])
            for warning in result['context'].get('availability_notes', []):
                st.info(warning)
