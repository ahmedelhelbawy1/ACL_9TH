"""Graph database access for the retrieval layer.

Neo4j is the real backend. Credentials come from (first match wins):
  1. environment variables F1_NEO4J_URI, F1_NEO4J_USERNAME, F1_NEO4J_PASSWORD
     (+ optional F1_NEO4J_DATABASE)
  2. a config.txt in the same KEY=value format as Milestone 2
     (URI / USERNAME / PASSWORD / optional DATABASE), path from F1_NEO4J_CONFIG
     or ./config.txt. config.txt is git-ignored: never commit credentials.

A FalkorDB backend exists only for development/testing in environments without a
Neo4j server; the application uses Neo4j.
"""
from __future__ import annotations

import datetime as _dt
import os
from pathlib import Path
from typing import Any


def _clean(value: Any) -> Any:
    """Make driver values JSON-friendly (Neo4j dates → ISO strings, nested lists/maps)."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if hasattr(value, 'iso_format'):            # neo4j.time.Date / DateTime
        return value.iso_format()
    if isinstance(value, (_dt.date, _dt.datetime)):
        return value.isoformat()
    return str(value)


def _param(value: Any) -> Any:
    """Parameters must be plain Python: the Neo4j driver rejects numpy scalars."""
    if hasattr(value, 'item') and not isinstance(value, (list, dict, str)):
        return value.item()
    if isinstance(value, (list, tuple)):
        return [_param(v) for v in value]
    return value


def read_config(path: str | Path | None = None) -> dict[str, str]:
    env = {k: os.environ.get(f'F1_NEO4J_{k}') for k in ('URI', 'USERNAME', 'PASSWORD', 'DATABASE')}
    if env['URI'] and env['USERNAME'] and env['PASSWORD']:
        return {k: v for k, v in env.items() if v}
    path = Path(path or os.environ.get('F1_NEO4J_CONFIG', 'config.txt'))
    config: dict[str, str] = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = (part.strip() for part in line.split('=', 1))
        if key in {'URI', 'USERNAME', 'PASSWORD', 'DATABASE'}:
            config[key] = value
    missing = {'URI', 'USERNAME', 'PASSWORD'} - config.keys()
    if missing:
        raise ValueError(f'{path}: missing keys ' + ', '.join(sorted(missing)))
    return config


class Neo4jGraph:
    """Thin wrapper: run(cypher, params) -> list of row dicts (read-only transactions)."""

    def __init__(self, config: dict[str, str] | None = None):
        from neo4j import GraphDatabase
        self.config = config or read_config()
        self._driver = GraphDatabase.driver(self.config['URI'],
                                            auth=(self.config['USERNAME'], self.config['PASSWORD']))
        self._session_kwargs = {'database': self.config['DATABASE']} if 'DATABASE' in self.config else {}
        import atexit
        atexit.register(self.close)            # close the driver cleanly when the program ends

    def run(self, cypher: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        clean_params = {k: _param(v) for k, v in params.items()}

        def work(tx):
            result = tx.run(cypher, clean_params)
            return [{k: _clean(v) for k, v in record.items()} for record in result]
        with self._driver.session(**self._session_kwargs) as session:
            return session.execute_read(work)

    def close(self) -> None:
        if self._driver is not None:
            self._driver.close()
            self._driver = None

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        self.close()


class FalkorGraph:
    """DEVELOPMENT ONLY: same interface on an embedded FalkorDB copy of the MS2 graph."""

    def __init__(self, db_file: str, graph: str = 'f1'):
        from redislite.falkordb_client import FalkorDB
        self._graph = FalkorDB(db_file).select_graph(graph)

    def run(self, cypher: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        res = self._graph.ro_query(cypher, {k: _param(v) for k, v in params.items()})
        names = [h[1] if isinstance(h, (list, tuple)) else h for h in res.header]
        return [{n: _clean(v) for n, v in zip(names, row)} for row in res.result_set]

    def close(self) -> None:
        pass


def connect() -> Neo4jGraph | FalkorGraph:
    """Neo4j by default; F1_GRAPH_BACKEND=falkordb + F1_FALKORDB_FILE for development."""
    if os.environ.get('F1_GRAPH_BACKEND', 'neo4j').lower() == 'falkordb':
        return FalkorGraph(os.environ['F1_FALKORDB_FILE'])
    return Neo4jGraph()
