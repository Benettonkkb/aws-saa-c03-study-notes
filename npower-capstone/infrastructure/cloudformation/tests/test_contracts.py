"""Offline tests against actual application code, with no AWS calls."""
import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
class Contracts(unittest.TestCase):
 def test_scoring_contract(self):
  db=MagicMock(); table=db.Table.return_value
  table.get_item.return_value={'Item':{'allowedChoices':['A','B'],'correct':['A']}}
  with patch.dict(os.environ,ANSWER_TABLE='test'), patch.dict(sys.modules, boto3=MagicMock(resource=MagicMock(return_value=db))):
   spec=importlib.util.spec_from_file_location('scoring',ROOT/'scoring-api/app.py')
   module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
   client=module.app.test_client()
   self.assertEqual(client.get('/health').status_code,200)
   self.assertEqual(client.post('/api/score',json={}).status_code,400)
   self.assertTrue(client.post('/api/score',json={'setId':1,'number':1,'selected':['A']}).json['isCorrect'])
   self.assertFalse(client.post('/api/score',json={'setId':1,'number':1,'selected':['B']}).json['isCorrect'])
   self.assertEqual(client.post('/api/score',json={'setId':1,'number':1,'selected':['Z']}).status_code,400)
   table.get_item.return_value={}
   self.assertEqual(client.post('/api/score',json={'setId':1,'number':1,'selected':['A']}).status_code,404)
 def test_questions_contract(self):
  db=MagicMock(); table=db.Table.return_value
  table.query.side_effect=[{'Items':[{'setId':1,'number':1,'stem':'one'}],'LastEvaluatedKey':{'setId':1,'number':1}}, {'Items':[{'setId':1,'number':2,'stem':'two'}]}]
  modules={'boto3':MagicMock(resource=MagicMock(return_value=db)),'boto3.dynamodb':MagicMock(),'boto3.dynamodb.conditions':MagicMock()}
  with patch.dict(os.environ,QUESTIONS_TABLE='test'), patch.dict(sys.modules,modules):
   spec=importlib.util.spec_from_file_location('questions',ROOT/'questions-api/app.py')
   module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
   self.assertEqual(module.app.test_client().get('/health').status_code,200)
   rows=module.load_questions(1)
   self.assertEqual([r['number'] for r in rows],[1,2])
   self.assertNotIn('setId',rows[0])
   self.assertEqual(table.query.call_count,2)
 def test_frontend_replacements(self):
  text=(ROOT/'frontend/app.js').read_text(encoding='utf-8')
  self.assertIn('http://127.0.0.1:8083/api/quiz-data',text)
  self.assertIn('http://127.0.0.1:8082/api/score',text)
if __name__=='__main__': unittest.main()
