"""Database layer: config parsing (MS2 format), value cleaning, numpy parameters."""
import os
import tempfile
import unittest

import numpy as np

from retrieval.db import _clean, _param, read_config


class DbLayer(unittest.TestCase):
    def test_config_ms2_format(self):
        with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as f:
            f.write('# comment\nURI=neo4j://localhost:7687\nUSERNAME=neo4j\nPASSWORD=p=ss=word\nDATABASE=f1\n')
        saved = {k: os.environ.pop(k, None) for k in ('F1_NEO4J_URI', 'F1_NEO4J_USERNAME', 'F1_NEO4J_PASSWORD')}
        try:
            cfg = read_config(f.name)
        finally:
            os.unlink(f.name)
            os.environ.update({k: v for k, v in saved.items() if v})
        self.assertEqual(cfg, {'URI': 'neo4j://localhost:7687', 'USERNAME': 'neo4j',
                               'PASSWORD': 'p=ss=word', 'DATABASE': 'f1'})

    def test_clean_neo4j_values(self):
        from neo4j.time import Date
        self.assertEqual(_clean(Date(2019, 7, 28)), '2019-07-28')
        self.assertEqual(_clean({'a': [Date(2020, 1, 1), 1.23456]}), {'a': ['2020-01-01', 1.2346]})

    def test_numpy_params(self):
        self.assertIsInstance(_param(np.int64(5)), int)
        self.assertEqual(_param([np.int64(1), 2]), [1, 2])
        self.assertEqual(_param('x'), 'x')


class Neo4jPath(unittest.TestCase):
    def test_run_uses_read_transaction_and_cleans(self):
        from unittest import mock

        from neo4j.time import Date

        from retrieval.db import Neo4jGraph
        seen = {}

        class Tx:
            def run(self, cypher, params):
                seen['cypher'], seen['params'] = cypher, params
                return [{'Date': Date(2019, 7, 28), 'Points': 25.0}]

        class Session:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute_read(self, work):
                seen['read'] = True
                return work(Tx())

        driver = mock.MagicMock()
        driver.session.return_value = Session()
        with mock.patch('neo4j.GraphDatabase.driver', return_value=driver):
            g = Neo4jGraph({'URI': 'neo4j://x:7687', 'USERNAME': 'u', 'PASSWORD': 'p', 'DATABASE': 'f1'})
            rows = g.run('MATCH (n) RETURN 1', {'year': np.int64(2019)})
        self.assertEqual(rows, [{'Date': '2019-07-28', 'Points': 25.0}])
        self.assertTrue(seen['read'])
        self.assertIsInstance(seen['params']['year'], int)
        driver.session.assert_called_with(database='f1')


if __name__ == '__main__':
    unittest.main()
