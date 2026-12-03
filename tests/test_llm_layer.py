"""Offline tests for the LLM layer (Member 3). No API key, no Neo4j, no internet needed:
a tiny fake OpenAI-compatible server runs on localhost.

    python -m unittest tests.test_llm_layer -v
"""
from __future__ import annotations

import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

os.environ['OLLAMA_URL'] = 'http://127.0.0.1:8765'          # point the "ollama" provider at the fake server

import llm_layer as ans  # noqa: E402
from llm_layer.client import LLMError, chat  # noqa: E402
from llm_layer.prompts import FEW_SHOT_EXAMPLES, build_grounded_prompt  # noqa: E402

RECEIVED: list[dict] = []
FAKE_REPLY = {'text': 'Max Verstappen won the 2019 German Grand Prix for Red Bull.'}


class FakeLLM(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        RECEIVED.append(body)
        if body['model'] == 'broken':
            self.send_response(500)
            self.end_headers()
            return
        out = {'choices': [{'message': {'content': '<think>internal</think>' + FAKE_REPLY['text']}}],
               'usage': {'prompt_tokens': 321, 'completion_tokens': 17}}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def fake_result(status='ok', rows=None):
    rows = rows if rows is not None else [{'Race': 'German Grand Prix', 'Year': 2019, 'Position': 1,
                                          'Driver': 'Max Verstappen', 'Constructor': 'Red Bull'}]
    return SimpleNamespace(
        status=status, message={'empty': 'The knowledge graph has no data for that question.',
                                'out_of_scope': "Sorry, I don't have the knowledge to answer that question."}.get(status, ''),
        template_id='race_podium', cypher='MATCH ... LIMIT 3', params=[{'year': 2019}], rows=rows,
        to_context=lambda: {'template': 'race_podium', 'template_description': 'Podium of a race.',
                            'scope_of_figures': 'Classified results only.', 'status': status, 'results': rows},
        direct_reading=lambda: 'Podium of a race.\n- Driver: Max Verstappen; Constructor: Red Bull')


class LLMLayerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(('127.0.0.1', 8765), FakeLLM)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        RECEIVED.clear()

    def test_prompt_has_persona_context_task(self):
        msgs = build_grounded_prompt('Who won the 2019 German Grand Prix?', 'race_circuit_facts',
                                     {'races': ['German Grand Prix'], 'year_from': 2019}, fake_result(),
                                     style='zero_shot', version='v1')
        self.assertEqual([m['role'] for m in msgs], ['system', 'user'])
        self.assertIn('PitWall', msgs[0]['content'])
        for part in ('CONTEXT (JSON)', 'QUESTION:', 'TASK:', 'scope_of_figures', 'Max Verstappen', 'race_circuit_facts'):
            self.assertIn(part, msgs[1]['content'])

    def test_few_shot_adds_worked_examples_before_the_question(self):
        msgs = build_grounded_prompt('Q?', 'x', {}, fake_result(), style='few_shot', version='v2')
        self.assertEqual(len(msgs), 2 + 2 * len(FEW_SHOT_EXAMPLES))
        self.assertEqual(msgs[2]['role'], 'assistant')
        self.assertTrue(msgs[-1]['content'].startswith('CONTEXT'))

    def test_few_shot_examples_are_not_test_questions(self):
        test_qs = {i['question'] for i in json.loads(Path('evaluation/qa_test_set.json').read_text(encoding='utf-8'))['items']}
        for ex in FEW_SHOT_EXAMPLES:
            self.assertNotIn(ex['question'], test_qs)

    def test_chat_returns_text_tokens_latency_and_strips_reasoning(self):
        r = chat('ollama/fake', [{'role': 'user', 'content': 'hi'}])
        self.assertEqual(r['text'], FAKE_REPLY['text'])
        self.assertEqual((r['input_tokens'], r['output_tokens']), (321, 17))
        self.assertGreaterEqual(r['latency_s'], 0)
        self.assertEqual(RECEIVED[0]['temperature'], 0.0)

    def test_answer_ok_calls_the_model(self):
        rec = ans.generate_answer('Who won?', 'race_circuit_facts', {}, fake_result(), model_id='ollama/fake')
        self.assertTrue(rec['used_llm'] and rec['ok'])
        self.assertEqual(rec['answer'], FAKE_REPLY['text'])
        self.assertEqual(len(RECEIVED), 1)

    def test_empty_and_out_of_scope_never_reach_the_model(self):
        for status in ('empty', 'out_of_scope', 'clarify'):
            rec = ans.generate_answer('Q?', 'x', {}, fake_result(status, rows=[]), model_id='ollama/fake')
            self.assertFalse(rec['used_llm'])
        self.assertEqual(RECEIVED, [])

    def test_failure_shows_only_api_connection_error_and_falls_back_to_rows(self):
        rec = ans.generate_answer('Who won?', 'race_circuit_facts', {}, fake_result(), model_id='ollama/broken')
        self.assertFalse(rec['ok'])
        self.assertEqual(rec['error'], 'API connection error')
        self.assertIn('Max Verstappen', rec['answer'])           # the facts are still shown

    def test_missing_key_is_an_api_error(self):
        saved = os.environ.pop('GROQ_API_KEY', None)
        try:
            with self.assertRaises(LLMError):
                chat('groq/openai/gpt-oss-20b', [{'role': 'user', 'content': 'hi'}])
            rec = ans.generate_answer('Who won?', 'x', {}, fake_result(), model_id='groq/openai/gpt-oss-20b')
            self.assertEqual(rec['error'], 'API connection error')
        finally:
            if saved:
                os.environ['GROQ_API_KEY'] = saved

    def test_compare_two_models_side_by_side(self):
        recs = ans.compare_answers('Who won?', 'x', {}, fake_result(), ['ollama/fake', 'ollama/broken'])
        self.assertEqual([r['model'] for r in recs], ['ollama/fake', 'ollama/broken'])
        self.assertEqual([r['ok'] for r in recs], [True, False])
        # both columns still show the facts
        self.assertTrue(all('Verstappen' in r['answer'] for r in recs))

    def test_log_entry_has_every_required_field(self):
        rec = ans.generate_answer('Who won?', 'race_circuit_facts', {'races': ['x']}, fake_result(), model_id='ollama/fake')
        entry = ans.log_entry('Who won?', 'race_circuit_facts', {'races': ['x']}, fake_result(), rec)
        for k in ('user_message', 'intent', 'entities', 'template', 'cypher', 'retrieved_results', 'prompt',
                  'answer', 'model', 'latency_s', 'input_tokens', 'output_tokens'):
            self.assertIn(k, entry)
        self.assertEqual(entry['input_tokens'], 321)


if __name__ == '__main__':
    unittest.main()
