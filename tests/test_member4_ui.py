"""Streamlit AppTest: real widgets, saved model; fake chat services only in tests."""
from __future__ import annotations

from pathlib import Path
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from tests.test_member4 import FakeServices, parsed
from member4.prediction import prepare_prefill
from prediction import load_model


class StreamlitTests(unittest.TestCase):
    def setUp(self):
        self.log_patch=patch('member4.session.append_turn')
        self.log_patch.start(); self.addCleanup(self.log_patch.stop)
        self.app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py')).run(timeout=60)
        self.assertEqual(list(self.app.exception),[])
    def test_prediction_widgets_edits_navigation_and_reset(self):
        self.app.radio[0].set_value('Prediction').run(timeout=60)
        self.assertEqual(len(self.app.text_input),11)
        self.assertTrue(any('Default:' in m.value for m in self.app.markdown))
        self.app.text_input(key='m4_feature_quali_gap_pct').set_value('2.5').run()
        self.app.radio[0].set_value('Chat').run()
        self.app.radio[0].set_value('Prediction').run()
        self.assertEqual(self.app.text_input(key='m4_feature_quali_gap_pct').value,'2.5')
        self.assertIsNone(self.app.session_state.m4_session['prediction_result'])
        old=self.app.session_state.m4_session['conversation_id']
        next(b for b in self.app.button if b.label=='New conversation').click().run()
        self.assertEqual(self.app.session_state.m4_session['history'],[])
        self.assertNotEqual(old,self.app.session_state.m4_session['conversation_id'])
        self.assertEqual(list(self.app.exception),[])
    def test_invalid_input_does_not_predict(self):
        self.app.radio[0].set_value('Prediction').run(timeout=60)
        self.app.text_input(key='m4_feature_grid_pos').set_value('bad').run()
        with patch('prediction.predictor.PodiumModel.predict') as predict:
            next(b for b in self.app.button if b.label=='Predict').click().run(timeout=60)
        predict.assert_not_called()
        self.assertTrue(any('must be a number' in e.value for e in self.app.error))
        self.assertEqual(len(self.app.metric),0)
        self.assertEqual(list(self.app.exception),[])
    def test_chat_rerun_model_labels_and_handoff(self):
        services=FakeServices()
        with patch('member4.services.Services',return_value=services):
            self.app.chat_input[0].set_value('Hamilton podiums 2019').run(timeout=60)
            history=self.app.session_state.m4_session['history']
            labels=[a['model'] for a in history[0]['answers']]
            calls=len(services.calls)
            self.app.run()
            self.assertEqual(len(services.calls),calls)
            self.app.selectbox(key='m4_model_a').set_value('ollama/llama3.2:3b').run()
            self.assertEqual([a['model'] for a in history[0]['answers']],labels)
            services.next=parsed('podium_prediction',drivers=[{'driverId':846,'name':'Norris'}])
            pre=prepare_prefill(load_model().meta)
            pre.driver_name='Fixture Norris'
            with patch('member4.prediction.prepare_prefill',return_value=pre),patch('prediction.predictor.PodiumModel.predict') as predict:
                self.app.chat_input[0].set_value('Predict Norris from P5').run(timeout=60)
            predict.assert_not_called()
        self.assertEqual(self.app.radio[0].value,'Prediction')
        self.assertEqual(list(self.app.exception),[])

    def test_real_saved_prediction_and_stale_result(self):
        self.app.radio[0].set_value('Prediction').run(timeout=60)
        with patch.dict('os.environ', {'GROQ_API_KEY': ''}):
            next(b for b in self.app.button if b.label=='Predict').click().run(timeout=60)
        self.assertEqual(list(self.app.exception),[])
        self.assertEqual(len(self.app.metric),1)
        self.assertEqual(self.app.session_state.m4_session['prediction_result']['prediction'].threshold,.79)
        self.assertTrue(any(e.value=='API connection error' for e in self.app.error))
        self.app.text_input(key='m4_feature_quali_gap_pct').set_value('invalid').run()
        self.assertEqual(len(self.app.metric),0)
        self.assertIsNone(self.app.session_state.m4_session['prediction_result'])

    def test_graph_trace_renders_drawing_and_tables(self):
        services=FakeServices()
        original=services.retrieve
        def graphical(*args):
            from retrieval.retriever import _build_graph
            result=original(*args)
            result.result_type='graph'
            result.graph=_build_graph([{'_edges':[dict(s_id=1,s_label='Result',s_name='Entry',t_id=1,t_label='Driver',t_name='Fixture',rel='BY_DRIVER')]}])
            return result
        services.retrieve=graphical
        with patch('member4.services.Services',return_value=services):
            self.app.chat_input[0].set_value('Fixture graph question').run(timeout=60)
        self.assertEqual(list(self.app.exception),[])
        self.assertEqual(len(self.app.get('graphviz_chart')),1)
        self.assertEqual(len(self.app.dataframe),2)
        self.assertTrue(any('[:BY_DRIVER]' in c.value for c in self.app.code))


if __name__=='__main__': unittest.main()
