"""Graph retrieval layer: intent + entities -> executed template -> RetrievalResult.

    from retrieval import retrieve, connect
    graph = connect()
    result = retrieve(graph, intent, entities, message, previous=cache.get('last_plan'))
    cache['last_plan'] = result.plan            # lets "And in 2020?" keep the sub-question

`RetrievalResult` carries everything the other members need:
  * Member 3 (LLM): result.to_context() and result.direct_reading()
  * Member 4 (UI/log): template_id, cypher, params, rows, graph (nodes/edges/statements),
    result_type, scope, status, message, elapsed_ms
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any

from .selector import Clarification, Plan, select
from .templates import COVERAGE, TEMPLATES, Template

NO_DATA = 'The knowledge graph has no data for that question.'
OUT_OF_SCOPE = "Sorry, I don't have the knowledge to answer that question."


@dataclass
class RetrievalResult:
    status: str                      # ok | empty | clarify | out_of_scope | prediction | error
    intent: str | None
    message: str = ''                # user-facing text for empty / clarify / out_of_scope / error
    template_id: str | None = None
    description: str = ''
    cypher: str = ''
    params: list[dict[str, Any]] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)   # what the LLM sees (no "_" columns)
    columns: list[str] = field(default_factory=list)
    result_type: str = 'table'       # value | table | graph
    graph: dict[str, list] = field(default_factory=lambda: {'nodes': [], 'edges': [], 'statements': []})
    scope: str = ''
    fallback_from: str | None = None
    elapsed_ms: float = 0.0
    plan: Plan | None = None

    # ---- for Member 3 -------------------------------------------------------
    def to_context(self) -> dict[str, Any]:
        """The retrieval part of the grounded-answer prompt (question/intent/entities are added by the caller)."""
        return {
            'template': self.template_id,
            'template_description': self.description,
            'scope_of_figures': self.scope,
            'status': self.status,
            'results': self.rows,
        }

    def direct_reading(self) -> str:
        """LLM-free answer used when the API call fails: the facts, read straight from the rows."""
        if self.status != 'ok':
            return self.message
        rows = self.rows
        same = [k for k in rows[0] if len(rows) > 1 and all(r.get(k) == rows[0][k] for r in rows)]
        out = [self.description]
        if same:                                           # shared values once, not on every line
            out.append('; '.join(f'{k.replace("_", " ")}: {_fmt(rows[0][k])}' for k in same))
        for row in rows:
            out.append('- ' + '; '.join(f'{k.replace("_", " ")}: {_fmt(v)}' for k, v in row.items() if k not in same))
        if self.scope:
            out.append('Scope: ' + self.scope)
        return '\n'.join(out)

    # ---- for Member 4 -------------------------------------------------------
    def trace(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop('plan', None)
        data['plan_sub_type'] = self.plan.sub_type if self.plan else None
        return data


def _fmt(value: Any) -> str:
    if isinstance(value, list):
        return ', '.join(_fmt(v) for v in value) if value else '(none)'
    if value is None:
        return 'n/a'
    return str(value)


def _check_params(template: Template, params: dict[str, Any]) -> str | None:
    missing = [p for p in template.required if params.get(p) is None]
    unknown = [p for p in params if p not in template.params]
    if unknown:
        raise ValueError(f'{template.id}: unexpected parameters {unknown}')
    if missing:
        return f'I need more detail to answer that ({", ".join(missing)}).'
    return None


def _is_empty(template: Template, rows: list[dict[str, Any]]) -> bool:
    if not rows:
        return True
    if template.coverage_column:
        return all(not r.get(template.coverage_column) for r in rows)
    return False


def _coverage_hint(template: Template, param_sets: list[dict[str, Any]]) -> str:
    years = [v for p in param_sets for k, v in p.items()
             if k in ('year', 'year_from', 'year_to', 'year_before', 'year_after') and v is not None]
    if not years:
        return ''
    lo, hi = min(years), max(years)
    if hi > COVERAGE['results'][1] or lo < COVERAGE['results'][0]:
        return f' The graph covers the {COVERAGE["results"][0]}–{COVERAGE["results"][1]} seasons.'
    if template.intent == 'pit_stops' and hi < COVERAGE['pit_stops'][0]:
        return f' Pit-stop data in the graph starts in {COVERAGE["pit_stops"][0]}.'
    if template.id.startswith(('race_qualifying', 'driver_qualifying', 'season_poles')) \
            and hi < COVERAGE['qualifying'][0]:
        return f' Qualifying data in the graph starts in {COVERAGE["qualifying"][0]}.'
    return ''


def _build_graph(raw_rows: list[dict[str, Any]]) -> dict[str, list]:
    nodes: dict[tuple, dict] = {}
    edges: dict[tuple, dict] = {}
    for row in raw_rows:
        for e in row.get('_edges') or []:
            if not e or e.get('s_id') is None or e.get('t_id') is None:
                continue
            s = (e['s_label'], e['s_id'])
            t = (e['t_label'], e['t_id'])
            nodes.setdefault(s, {'id': f'{s[0]}:{s[1]}', 'label': s[0], 'key': s[1], 'name': e['s_name']})
            nodes.setdefault(t, {'id': f'{t[0]}:{t[1]}', 'label': t[0], 'key': t[1], 'name': e['t_name']})
            edges.setdefault((s, e['rel'], t), {'source': f'{s[0]}:{s[1]}', 'type': e['rel'],
                                                'target': f'{t[0]}:{t[1]}',
                                                'source_name': e['s_name'], 'target_name': e['t_name']})
    statements = [f'({e["source_name"]}:{e["source"].split(":")[0]})-[:{e["type"]}]->'
                  f'({e["target_name"]}:{e["target"].split(":")[0]})' for e in edges.values()]
    return {'nodes': list(nodes.values()), 'edges': list(edges.values()), 'statements': statements}


def run_template(graph, template_id: str, param_sets: list[dict[str, Any]]
                 ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Execute one template once per parameter set. Returns (visible rows, raw rows)."""
    template = TEMPLATES[template_id]
    raw: list[dict[str, Any]] = []
    for params in param_sets:
        raw.extend(graph.run(template.cypher, params))
    visible = [{k: v for k, v in r.items() if not k.startswith('_')} for r in raw]
    # Multi-run aggregates (e.g. two drivers): drop runs that matched nothing.
    if template.coverage_column and len(param_sets) > 1:
        keep = [i for i, r in enumerate(visible) if r.get(template.coverage_column)]
        visible = [visible[i] for i in keep]
        raw = [raw[i] for i in keep]
    return visible, raw


def retrieve(graph, intent: str | None, entities: dict | None, message: str = '',
             previous: Plan | None = None) -> RetrievalResult:
    """The whole retrieval step for one understood message."""
    if intent in (None, 'out_of_scope'):
        return RetrievalResult('out_of_scope', intent, OUT_OF_SCOPE)
    if intent == 'podium_prediction':
        return RetrievalResult('prediction', intent, 'Opening the prediction view.')

    plan = select(intent, entities or {}, message, previous)
    if plan is None:
        return RetrievalResult('out_of_scope', intent, OUT_OF_SCOPE)
    if isinstance(plan, Clarification):
        return RetrievalResult('clarify', intent, plan.message)

    template_id, fallback_from = plan.template_id, None
    started = time.perf_counter()
    while True:
        template = TEMPLATES[template_id]
        param_sets = [{k: v for k, v in p.items() if k in template.params} for p in plan.param_sets]
        for p in param_sets:                      # fallbacks may declare fewer/more params
            for name in template.params:
                p.setdefault(name, None)
        problem = next((m for m in (_check_params(template, p) for p in param_sets) if m), None)
        if problem:
            return RetrievalResult('clarify', intent, problem, template.id, template.description,
                                   template.cypher.strip(), param_sets, plan=plan)
        try:
            rows, raw = run_template(graph, template_id, param_sets)
        except Exception as exc:  # database down, bad credentials, ...
            return RetrievalResult('error', intent, f'Graph query failed ({type(exc).__name__}).',
                                   template.id, template.description, template.cypher.strip(),
                                   param_sets, plan=plan,
                                   elapsed_ms=(time.perf_counter() - started) * 1000)
        if _is_empty(template, rows) and template.fallback:
            fallback_from = fallback_from or template_id
            template_id = template.fallback
            continue
        break

    elapsed = (time.perf_counter() - started) * 1000
    status = 'empty' if _is_empty(template, rows) else 'ok'
    message_out = NO_DATA + _coverage_hint(template, param_sets) if status == 'empty' else ''
    return RetrievalResult(
        status=status, intent=intent, message=message_out, template_id=template.id,
        description=template.description, cypher=template.cypher.strip(), params=param_sets,
        rows=rows if status == 'ok' else [], columns=list(rows[0].keys()) if rows else [],
        result_type=template.result_type,
        graph=_build_graph(raw) if status == 'ok' and template.result_type == 'graph'
        else {'nodes': [], 'edges': [], 'statements': []},
        scope=template.scope, fallback_from=fallback_from, elapsed_ms=round(elapsed, 1),
        plan=Plan(template.id, plan.param_sets, plan.sub_type, plan.notes))
