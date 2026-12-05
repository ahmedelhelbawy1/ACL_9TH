"""Deterministic integration tests; fake services are confined to this test module."""
from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from member4.logging import append_turn, serializable
from member4.session import empty_entities, new_session, process_message, model_record, save_turn
from member4.prediction import prepare_prefill, score, update_inputs
from member4.views import graph_dot
from retrieval.retriever import RetrievalResult, _build_graph, retrieve
from retrieval.selector import select


def parsed(intent='driver_performance', fragment=False, explicit=True, **entities):
    e = empty_entities(); e.update(candidates={}, ask=None); e.update(entities)
    return dict(intent=intent, fragment=fragment, explicit_intent=explicit, entities=e)


class FakeServices:
    def __init__(self):
        self.next = parsed(drivers=[{'driverId':1,'name':'Hamilton'}],year_from=2019,year_to=2019)
        self.calls = []
        self.status = 'ok'
    def analyze(self, message):
        return self.next
    def retrieve(self, intent, entities, message, previous):
        self.calls.append(('retrieve', entities))
        plan = select(intent,entities,message,previous)
        return RetrievalResult(self.status,intent,message='no rows' if self.status=='empty' else '',
                               template_id=plan.template_id,rows=[{'Driver':'Fixture','Podiums':7}] if self.status=='ok' else [],
                               plan=plan,scope='Fixture data only.')
    def compare(self, question,intent,entities,result,models):
        self.calls.append(('compare',result))
        return [dict(model=m,ok=True,used_llm=True,answer='Fixture: 7',prompt=[{'role':'user','content':question}],input_tokens=None,output_tokens=None) for m in models]


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.state=new_session(['model/a','model/b']); self.services=FakeServices(); self.logged=[]
    def send(self,message,identity=None):
        return process_message(self.state,message,self.services,identity,logger=lambda t:self.logged.append(serializable(t)))
    def test_session_isolation(self):
        other=new_session(['model/a','model/b']); self.send('Hamilton podiums 2019')
        self.assertEqual(other['cache']['drivers'],[]); self.assertEqual(other['history'],[])
        self.assertNotEqual(other['conversation_id'],self.state['conversation_id'])
    def test_rerun_no_repeated_calls_or_logs(self):
        first=self.send('Hamilton podiums 2019','one'); calls=len(self.services.calls)
        self.assertIs(first,self.send('Hamilton podiums 2019','one'))
        self.assertEqual(len(self.services.calls),calls); self.assertEqual(len(self.logged),1)
    def test_followup_sequence_and_refusal(self):
        self.send('Hamilton podiums 2019')
        for message,slots in [('And in 2020?',dict(year_from=2020,year_to=2020)),('What about Norris?',dict(drivers=[{'driverId':846,'name':'Norris'}])),('2021?',dict(year_from=2021,year_to=2021))]:
            self.services.next=parsed('unsure',True,False,**slots); self.send(message)
        self.assertEqual(self.state['cache']['drivers'][0]['driverId'],846)
        self.assertEqual(self.state['cache']['year_to'],2021)
        before=serializable(self.state['cache']); calls=len(self.services.calls)
        self.services.next=parsed('out_of_scope'); refusal=self.send('weather')
        self.assertIsNone(refusal['retrieval']); self.assertEqual(self.state['cache'],before)
        self.assertEqual(len(self.services.calls),calls)
        self.services.next=parsed(year_from=2019,year_to=2019)
        self.send('How many points did he score in 2019?')
        self.assertEqual(self.state['cache']['drivers'][0]['driverId'],846)
    def test_explicit_intent_overrides_and(self):
        self.send('Hamilton podiums 2019')
        self.services.next=parsed('driver_profile')
        self.send('And what nationality is he?')
        self.assertEqual(self.state['intent'],'driver_profile')
        self.assertIsNone(self.state['cache']['year_to'])
    def test_new_same_intent_does_not_inherit_race(self):
        self.services.next=parsed('race_circuit_facts',races=['German Grand Prix'],year_from=2019,year_to=2019)
        self.send('Who won German GP 2019?')
        self.services.next=parsed('race_circuit_facts',year_from=2020,year_to=2020)
        self.send('Who won the races in 2020?')
        self.assertEqual(self.state['cache']['races'],[])
    def test_no_context_year_and_pronoun(self):
        self.services.next=parsed('unsure',True,False,year_from=2021,year_to=2021)
        self.assertEqual(self.send('2021?')['status'],'clarification')
        self.state['pending']=None
        self.services.next=parsed(year_from=2019,year_to=2019)
        self.assertEqual(self.send('How many points did he score in 2019?')['status'],'clarification')
        self.assertEqual(self.services.calls,[])
    def test_ambiguity_invalid_reply_and_continuation(self):
        self.send('Hamilton podiums 2019'); old=serializable(self.state['cache'])
        choices=[{'driverId':30,'name':'Michael Schumacher'},{'driverId':23,'name':'Ralf Schumacher'}]
        self.services.next=parsed('unsure',True,False,candidates={'drivers':choices})
        self.assertEqual(self.send('What about Schumacher?')['status'],'clarification')
        self.assertEqual(self.state['cache'],old)
        self.services.next=parsed('unsure',False,False)
        self.assertEqual(self.send('nobody')['status'],'clarification')
        result=self.send('Michael')
        self.assertEqual(result['status'],'ok'); self.assertEqual(self.state['cache']['drivers'][0]['driverId'],30)
        self.assertIn('Hamilton podiums',result['original_request'])
    def test_successive_missing_slots(self):
        self.services.next=parsed('head_to_head')
        self.assertEqual(self.send('Compare teammates')['status'],'clarification')
        self.services.next=parsed('unsure',True,False,drivers=[{'driverId':1,'name':'Hamilton'}])
        self.assertEqual(self.send('Hamilton')['status'],'clarification')
        self.assertEqual(self.services.calls,[])
        self.services.next=parsed('unsure',True,False,drivers=[{'driverId':822,'name':'Bottas'}])
        self.assertEqual(self.send('Bottas')['status'],'ok')
    def test_cancel_and_new_question(self):
        self.services.next=parsed('head_to_head'); self.send('Compare teammates')
        self.send('cancel'); self.assertIsNone(self.state['pending'])
        self.send('Compare teammates')
        self.services.next=parsed('driver_profile',drivers=[{'driverId':4,'name':'Alonso'}])
        self.assertEqual(self.send('What nationality is Alonso?')['status'],'ok')
        self.assertIsNone(self.state['pending'])
    def test_cancel_phrases(self):
        for phrase in ['cancel that', 'Never mind', 'nevermind!', 'forget it']:
            self.services.next=parsed('head_to_head'); self.send('Compare teammates')
            self.assertEqual(self.send(phrase)['status'],'cancelled'); self.assertIsNone(self.state['pending'])
    def test_team_only_followup_switches_to_team(self):
        self.send('Hamilton podiums 2019')
        self.services.next=parsed('unsure',True,False,constructors=[{'constructorId':6,'name':'Ferrari'}])
        turn=self.send('What about Ferrari?')
        self.assertEqual(turn['status'],'ok'); self.assertEqual(turn['intent'],'constructor_performance')
        self.assertEqual(turn['effective_entities']['drivers'],[])
        self.assertEqual(turn['effective_entities']['year_to'],2019)
    def test_unsure_intent_with_entities_asks_to_rephrase(self):
        self.services.next=parsed('unsure',False,True,drivers=[{'driverId':1,'name':'Lewis Hamilton'}])
        turn=self.send('Compare Hamilton thing')
        self.assertEqual(turn['status'],'clarification'); self.assertIn('rephrase',turn['message'])
        self.assertIn('Lewis Hamilton',turn['message']); self.assertEqual(self.services.calls,[])
    def test_retriever_clarification_is_pending_and_restores_context(self):
        self.send('Hamilton podiums 2019'); old=serializable(self.state['cache'])
        self.services.next=parsed(drivers=[{'driverId':846,'name':'Norris'}],year_from=2020,year_to=2020)
        self.services.status='clarify'
        turn=self.send('Norris podiums 2020')
        self.assertEqual(turn['status'],'clarification'); self.assertIsNotNone(self.state['pending'])
        self.assertEqual(serializable(self.state['cache']),old)
    def test_history_preserves_model_labels_and_snapshot(self):
        first=self.send('Hamilton podiums 2019'); original=serializable(first)
        self.state['models']=['model/c','model/d']; self.send('Hamilton podiums 2019')
        self.assertEqual(first,original)
        self.assertEqual([a['model'] for a in first['answers']],['model/a','model/b'])
        self.assertEqual(sum(c[0]=='retrieve' for c in self.services.calls),2)
    def test_empty_skips_answers(self):
        self.services.status='empty'; turn=self.send('Hamilton podiums 2019')
        self.assertEqual(turn['status'],'empty'); self.assertEqual(turn['answers'],[])
        self.assertEqual([c[0] for c in self.services.calls],['retrieve'])
    def test_prediction_handoff_no_inference(self):
        self.services.next=parsed('podium_prediction',drivers=[{'driverId':846,'name':'Norris'}])
        turn=self.send('Predict Norris from P5')
        self.assertEqual(turn['status'],'prediction'); self.assertEqual(self.state['view'],'Prediction')
        self.assertEqual(self.services.calls,[]); self.assertIsNone(self.state['prediction_result'])
        self.state=new_session(['a','b'])
        self.services.next=parsed('podium_prediction')
        self.assertEqual(self.send('Predict a podium')['status'],'clarification')
        self.services.next=parsed('unsure',True,False,drivers=[{'driverId':846,'name':'Norris'}])
        self.assertEqual(self.send('Norris from P5')['status'],'prediction')
        self.assertIn('from P5',self.state['prediction_prefill']['message'])
    def test_unavailable_understanding(self):
        self.services.analyze=Mock(side_effect=RuntimeError('sensitive detail'))
        turn=self.send('hello'); self.assertEqual(turn['status'],'unavailable')
        self.assertNotIn('sensitive',json.dumps(turn))


class LoggingTests(unittest.TestCase):
    def test_deduplicates_and_preserves_sessions(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'turns.jsonl'
            a={'conversation_id':'a','turn_id':'1','error_detail':'secret','number':float('nan')}
            append_turn(a,path); append_turn(a,path); append_turn(dict(a,conversation_id='b'),path)
            rows=[json.loads(l) for l in path.read_text().splitlines()]
            self.assertEqual(len(rows),2); self.assertNotIn('error_detail',rows[0]); self.assertIsNone(rows[0]['number'])
    def test_failure_visible(self):
        turn={}; save_turn(turn,Mock(side_effect=OSError('disk full')))
        self.assertEqual(turn['logging_status'],'failed')
    def test_failure_tokens_and_provider_details(self):
        record=model_record(dict(ok=False,used_llm=True,input_tokens=0,output_tokens=0,error_detail='secret'))
        self.assertIsNone(record['input_tokens']); self.assertTrue(record['fallback_used'])
        self.assertNotIn('error_detail',record)


class BackendTests(unittest.TestCase):
    def test_two_failures_same_grounding_and_scope(self):
        m=importlib.import_module('llm_layer.answer')
        from llm_layer.client import LLMError
        result=RetrievalResult('ok','driver_performance',rows=[{'Driver':'Fixture','Podiums':7}],scope='Fixture only.')
        with patch.object(m,'chat',side_effect=LLMError('secret')) as call:
            records=m.compare_answers('question','driver_performance',{},result,['ollama/a','ollama/b'])
        self.assertEqual(call.call_count,2)
        self.assertEqual(call.call_args_list[0].args[1],call.call_args_list[1].args[1])
        for r in records:
            self.assertEqual(r['error'],'API connection error'); self.assertIn('Fixture only.',r['answer'])
            self.assertIsNone(r['input_tokens'])
    def test_graph_ids_and_directions(self):
        graph=_build_graph([{'_edges':[dict(s_id=1,s_label='Result',s_name='Same',t_id=1,t_label='Driver',t_name='Same',rel='BY_DRIVER')]}])
        dot=graph_dot(graph)
        self.assertEqual(len(graph['nodes']),2)
        self.assertIn('"Result:1" -> "Driver:1"',dot)
        self.assertIn('[:BY_DRIVER]',graph['statements'][0])
    def test_empty_error_distinction(self):
        e=dict(empty_entities(),drivers=[{'driverId':1}])
        for expected,response in [('empty',[]),('error',RuntimeError('private'))]:
            graph=SimpleNamespace(run=Mock(side_effect=response if isinstance(response,Exception) else None,return_value=response))
            self.assertEqual(retrieve(graph,'driver_performance',e,'podiums').status,expected)
    def test_error_trace_is_not_shown_as_zero_rows(self):
        from member4.views import render_trace
        e=dict(empty_entities(),drivers=[{'driverId':1}])
        graph=SimpleNamespace(run=Mock(side_effect=RuntimeError('private')))
        trace=serializable(retrieve(graph,'driver_performance',e,'podiums').trace())
        st=Mock(); st.expander.return_value.__enter__=Mock(); st.expander.return_value.__exit__=Mock(return_value=False)
        render_trace(st,trace)
        st.error.assert_called_once()
        self.assertNotIn('Raw named results',[c.args[0] for c in st.caption.call_args_list])
        st.json.assert_called_once()  # parameters only; no empty row list


class PredictionTests(unittest.TestCase):
    def setUp(self):
        from prediction.features import form_spec
        self.meta=json.loads(Path('prediction/artifacts/model_meta.json').read_text())
        self.specs=form_spec(self.meta); self.pre=prepare_prefill(self.meta)
        self.values=dict(self.pre.values); self.state=new_session(['a','b'])
    def test_all_invalid_inputs_never_reach_model(self):
        model=SimpleNamespace(meta=self.meta,predict=Mock())
        for spec in self.specs:
            f=spec['feature']
            invalid=[None,'',float('nan'),float('inf'),-float('inf'),'bad',spec['min']-1,spec['max']+1]
            if spec['kind'] in {'int','bool'}: invalid.append(1.5)
            for value in invalid:
                with self.subTest(feature=f,value=value):
                    self.state['prediction_result']={'old':'probability'}
                    turn=score(self.state,model,dict(self.values,**{f:value}),{},self.pre,'a',logger=lambda _:None)
                    self.assertEqual(turn['status'],'validation_error')
                    self.assertIsNone(self.state['prediction_result'])
        model.predict.assert_not_called()
    def test_infinite_values_get_a_finite_number_message(self):
        from prediction import validate
        for text in ('inf','-inf',float('inf')):
            errors=validate(dict(self.values,quali_position=text),self.meta)
            self.assertIn('finite',errors['quali_position'])
    def test_valid_boundary_values(self):
        from prediction import validate
        for spec in self.specs:
            for value in (spec['min'],spec['max']):
                row=dict(self.values,**{spec['feature']:value})
                if spec['feature']=='grid_penalty':
                    row['quali_position'],row['grid_pos']=(1-value,1) if value<0 else (1,1+value)
                elif spec['feature'] in {'grid_pos','quali_position'}:
                    row['grid_pos']=row['quali_position']=value
                    row['grid_penalty']=0
                self.assertEqual(validate(row,self.meta),{},(spec,value))
    def test_changed_input_clears_prediction(self):
        update_inputs(self.state,self.values,{})
        self.state['prediction_result']={'old':True}
        update_inputs(self.state,dict(self.values,grid_pos=99),{})
        self.assertIsNone(self.state['prediction_result'])
    def test_explicit_invalid_grid_is_not_defaulted(self):
        from prediction.features import parse_message_features
        for value in (40,100,-1):
            self.assertEqual(parse_message_features(f'from P{value}')['grid_pos'],value)
    def test_explicit_schema_features_preserve_values_and_errors(self):
        from prediction.features import parse_message_features, prefill
        parsed_features=parse_message_features('Predict Norris quali_gap_pct=2.5 driver_podium_rate_5=0.4 rank_before=bad grid_penalty=99')
        self.assertEqual(parsed_features,{'quali_gap_pct':2.5,'driver_podium_rate_5':.4,'rank_before':'bad','grid_penalty':99.0})
        from prediction import validate
        errors=validate(dict(self.values,**parsed_features),self.meta)
        self.assertIn('rank_before',errors); self.assertIn('grid_penalty',errors)

    def test_unverified_race_discards_unsafe_history(self):
        pre=prepare_prefill(self.meta); pre.race_id=None; pre.race_date='2024-12-09'
        pre.values['driver_avg_finish_3']=1
        request={'entities':dict(empty_entities(),drivers=[{'driverId':1}]),'message':'Predict Hamilton from P5'}
        with patch('prediction.features.prefill',return_value=pre):
            result=prepare_prefill(self.meta,request)
        self.assertIsNone(result.race_date)
        self.assertEqual(result.source['driver_avg_finish_3'],'default')
        self.assertEqual(result.source['grid_pos'],'message')
    def test_prediction_call_schema_cutoff_and_deduplication(self):
        from prediction.predictor import Prediction
        model=SimpleNamespace(meta=self.meta,predict=Mock(return_value=Prediction(True,probability=.8,threshold=.79,predicted_class='Podium',base_value=.2,record=self.values)))
        self.pre.race_id=100; self.pre.race_date='2023-05-01'; self.pre.driver_id=1
        explain=Mock(return_value={'model':'a','ok':True,'used_llm':True,'answer':'test','input_tokens':None})
        with patch('prediction.actual_finish',return_value={'finish':1}),patch('prediction.build_context',return_value={}) as context:
            turn=score(self.state,model,self.values,self.pre.source,self.pre,'a',explainer=explain,submission_id='id',logger=lambda _:None)
            score(self.state,model,self.values,self.pre.source,self.pre,'a',explainer=explain,submission_id='id',logger=lambda _:None)
        model.predict.assert_called_once(); self.assertEqual(set(model.predict.call_args.args[0]),set(self.meta['features']))
        self.assertEqual(context.call_args.args[2].race_date,'2023-05-01')
        self.assertEqual(turn['prediction']['result']['threshold'],.79)
        self.assertNotIn('finish',model.predict.call_args.args[0])


@unittest.skipUnless(os.environ.get('F1_RUN_NLP_TESTS') == '1', 'Opt in with F1_RUN_NLP_TESTS=1; requires CSVs and MiniLM weights')
class RealNLPTests(unittest.TestCase):
    def test_real_followups_and_candidates(self):
        import intent_entities as ie
        state=new_session(['a','b']); services=FakeServices(); services.analyze=ie.analyze_message
        sequence=[('How many podiums did Hamilton get in 2019?','ok',1,2019),
                  ('And in 2020?','ok',1,2020),('What about Norris?','ok',846,2020),
                  ('2021?','ok',846,2021),('How many points did he score in 2019?','ok',846,2019),
                  ('weather tomorrow','refusal',846,2019),('2020?','ok',846,2020),
                  ('What about Schumacher?','clarification',846,2020),
                  ('nobody','clarification',846,2020),('Michael','ok',30,2020)]
        for question,status,driver,year in sequence:
            with self.subTest(question=question):
                turn=process_message(state,question,services,logger=lambda _:None)
                self.assertEqual(turn['status'],status)
                self.assertEqual(state['cache']['drivers'][0]['driverId'],driver)
                self.assertEqual(state['cache']['year_to'],year)
        for question,driver in [('Lewis Hamilton',1),('George Russell',847)]:
            self.assertEqual([d['driverId'] for d in ie.extract_entities(question)['drivers']],[driver])
        # A season constraint limits clarification choices to namesakes who raced then.
        names={c['name'] for c in ie.extract_entities('How many wins did Schumacher get in 2004?')['candidates']['drivers']}
        self.assertEqual(names,{'Michael Schumacher','Ralf Schumacher'})
        # Dominant namesakes resolve without a question (Member 1's 5x rule): Lewis vs Duncan Hamilton.
        self.assertEqual([d['driverId'] for d in ie.extract_entities('How many podiums did Hamilton get?')['drivers']],[1])
        # Comparable careers still ask (Schumacher; Max vs Jos Verstappen) unless a season narrows it.
        for question in ('How many wins did Schumacher get?','How many wins did Verstappen get?'):
            self.assertTrue(ie.extract_entities(question)['candidates'])
        self.assertEqual([d['driverId'] for d in ie.extract_entities('How many wins did Verstappen get in 2021?')['drivers']],[830])

    def test_classifier_fixes(self):
        import intent_entities as ie
        # Comparison keyword + two named drivers -> head_to_head when the embedding is unsure.
        for question in ('Compare Hamilton and Verstappen in 2021','Hamilton vs Verstappen 2021','Leclerc versus Sainz in 2022'):
            self.assertEqual(ie.analyze_message(question)['intent'],'head_to_head',question)
        # The app path drops first names before Member 1's hide_names, so they no longer leak in.
        self.assertEqual(ie.hide_names(ie.drop_first_names('Tell me about Fernando Alonso')),'Tell me about the driver')
        self.assertEqual(ie.analyze_message('Tell me about Fernando Alonso')['intent'],'driver_profile')
        # A misspelled surname is suggested, never silently resolved; ordinary words are not names.
        typo=ie.analyze_message('How many wins did Hamiltn get in 2019?')
        self.assertEqual(typo['intent'],'driver_performance'); self.assertEqual(typo['entities']['drivers'],[])
        self.assertEqual([c['driverId'] for c in typo['entities']['candidates']['drivers']],[1])
        self.assertEqual(ie.analyze_message('Total points for Renault in 2018, please.')['intent'],'constructor_performance')

    def test_never_out_of_scope_by_similarity_alone(self):
        import intent_entities as ie
        # Embedding says out_of_scope, but an F1 driver is named and the rules see an F1 topic -> rephrase.
        q='How many wins did Hamilton get in 2019?'
        with patch.object(ie,'embedding_intent',return_value=('out_of_scope',0.9)):
            self.assertEqual(ie.analyze_message(q)['intent'],'unsure')
            self.assertEqual(ie.understand(q,ie.new_cache())['status'],'rephrase')
        # No F1 entity named: the second signal agrees, so a non-F1 question is refused.
        self.assertEqual(ie.analyze_message('Who won the 2018 FIFA World Cup?')['intent'],'out_of_scope')
        self.assertEqual(ie.understand('Who won the 2018 FIFA World Cup?',ie.new_cache())['status'],'refuse')

    def test_typo_confirmation_dialogue(self):
        import intent_entities as ie
        services=FakeServices(); services.analyze=ie.analyze_message
        state=new_session(['a','b'])
        ask=process_message(state,'How many wins did Hamiltn get in 2019?',services,logger=lambda _:None)
        self.assertEqual(ask['status'],'clarification'); self.assertIn('Did you mean Lewis Hamilton',ask['message'])
        self.assertEqual(services.calls,[])
        done=process_message(state,'yes',services,logger=lambda _:None)
        self.assertEqual(done['status'],'ok'); self.assertEqual(state['cache']['drivers'][0]['driverId'],1)
        self.assertEqual(state['cache']['year_to'],2019)
        # Answering the suggestion with another, fully named driver uses that driver instead.
        process_message(state,'How many wins did Hamiltn get in 2019?',services,logger=lambda _:None)
        other=process_message(state,'Lando Norris',services,logger=lambda _:None)
        self.assertEqual(other['status'],'ok'); self.assertEqual(state['cache']['drivers'][0]['driverId'],846)


class SavedModelTests(unittest.TestCase):
    def test_concurrent_explanations_are_identical(self):
        try:
            from prediction import load_model
            model=load_model()
        except Exception as exc:  # artifacts/dependencies missing: blocked, not passed
            self.skipTest(f'saved model unavailable: {type(exc).__name__}')
        from concurrent.futures import ThreadPoolExecutor
        row={s['feature']:s['default'] for s in __import__('prediction').form_spec(model.meta)}
        row['grid_penalty']=row['grid_pos']-row['quali_position']
        explain=lambda _: tuple(round(c.shap,9) for c in model.predict(row).contributions)
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(len(set(pool.map(explain,range(8)))),1)

    def test_fallback_explanation_units_are_not_pts(self):
        from prediction import fallback_explanation
        context={'driver':'Fixture','race':'Fixture race','predicted_podium_probability_percent':50.0,
                 'decision_threshold_percent':79.0,'predicted_class':'No podium',
                 'pushed_probability_up':[{'feature':'Grid','value':1,'effect_percentage_points':5.0}],
                 'pushed_probability_down':[{'feature':'Form','value':0,'effect_percentage_points':-2.0}],
                 'values_not_supplied_defaults_used':[],'values_not_available_before_race':[],
                 'graph_facts_before_race':[],'actual_result_if_known':None}
        try:
            text=fallback_explanation(context)
        except KeyError as exc:
            self.fail(f'fixture missing context key {exc}')
        self.assertIn('percentage points of probability',text); self.assertNotIn(' pts)',text)


if __name__=='__main__': unittest.main()
