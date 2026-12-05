"""Streamlit rendering only; state changes and service calls live in other modules."""
from __future__ import annotations

import json


def graph_dot(graph):
    quote = lambda value: json.dumps(str(value), ensure_ascii=False)
    lines = ['digraph retrieved {', 'rankdir=LR;']
    for node in graph['nodes']:
        lines.append(f'{quote(node["id"])} [label={quote(node["name"] + " (" + node["label"] + ")")}];')
    for edge in graph['edges']:
        lines.append(f'{quote(edge["source"])} -> {quote(edge["target"])} [label={quote(edge["type"])}];')
    return '\n'.join(lines + ['}'])


def render_trace(st, trace):
    with st.expander('Retrieved context'):
        st.write('Intent:', trace['intent'])
        st.write('Resolved entities:', trace.get('entities', {}))
        st.write('Template:', trace['template_id'])
        st.code(trace['cypher'], language='cypher')
        st.json(trace['params'])
        if trace.get('status') == 'error':
            # A failed query retrieved nothing; do not present it as zero rows.
            st.error('The query did not run successfully, so no results were retrieved.')
            return
        if trace['result_type'] == 'graph' and trace['graph']['nodes']:
            graph = trace['graph']
            st.graphviz_chart(graph_dot(graph))
            st.caption('Nodes')
            st.dataframe(graph['nodes'], hide_index=True)
            st.caption('Directed edges')
            st.dataframe(graph['edges'], hide_index=True)
            st.code('\n'.join(graph['statements']), language=None)
        elif trace['rows']:
            st.dataframe(trace['rows'], hide_index=True)
        st.caption('Raw named results')
        st.json(trace['rows'])
        if trace.get('scope'):
            st.caption(trace['scope'])


def render_turn(st, turn):
    with st.chat_message('user'):
        st.write(turn['user_message'])
    with st.chat_message('assistant'):
        if turn['message']:
            st.write(turn['message'])
        if turn['answers']:
            for column, record in zip(st.columns(len(turn['answers'])), turn['answers']):
                with column:
                    st.caption(record['model'])
                    if record.get('error'):
                        st.error('API connection error')
                        st.caption('Retrieved-facts fallback' if turn['turn_type'] == 'chat' else 'Computed-explanation fallback')
                    st.write(record['answer'])
        if turn.get('retrieval') and turn['status'] not in {'clarification', 'refusal'}:
            render_trace(st, turn['retrieval'])
        if turn['logging_status'] == 'failed':
            st.warning('This turn could not be saved to the log. Your conversation remains available in this session.')
