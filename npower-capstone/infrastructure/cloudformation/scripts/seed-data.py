"""Seed new stack tables without editing catalog.json or uploading the private bank."""
import json
import os
import sys
from pathlib import Path
import boto3

root = Path(__file__).resolve().parents[3]
bank_path = root / 'private-data/quiz-data.js'
if not bank_path.is_file():
    bank_path = root / 'data/quiz-data.js'
source = bank_path.read_text(encoding='utf-8-sig')
assignment = source.split('window.QUIZ_DATA', 1)[1].split('=', 1)[1]
bank, _ = json.JSONDecoder().raw_decode(assignment.lstrip())
catalog = {k: v for k, v in bank.items() if k != 'sets'}
catalog['sets'] = [{**{k: v for k, v in s.items() if k != 'questions'}, 'count': len(s['questions'])} for s in bank['sets']]
existing = json.loads((root / 'questions-api/catalog.json').read_text(encoding='utf-8'))
if catalog != existing:
    raise SystemExit('Local bank and questions-api/catalog.json differ. Reconcile catalog metadata before building; no data written.')
questions, answers = [], []
for quiz_set in bank['sets']:
    for question in quiz_set['questions']:
        key = {'setId': quiz_set['id'], 'number': question['number']}
        questions.append({**{k: v for k, v in question.items() if k not in {'correct', 'explanation'}}, **key})
        answers.append({**key, 'correct': question['correct'], 'allowedChoices': [o['letter'] for o in question['options']], 'explanation': question.get('explanation', '')})
if len({(q['setId'], q['number']) for q in questions}) != len(questions):
    raise SystemExit('Duplicate question keys; no data written.')
if sys.argv[1:] == ['--check-only']:
    print(f'Quiz bank/catalog match; {len(questions)} unique questions; no AWS calls or data writes.')
    raise SystemExit(0)
if sys.argv[1:]:
    raise SystemExit('Usage: seed-data.py [--check-only]')
# Refuse unrelated tables even when environment variables are accidentally misconfigured.
session = boto3.Session()
identity = session.client('sts').get_caller_identity()
if identity['Account'] != os.environ['EXPECTED_ACCOUNT_ID']:
    raise SystemExit('AWS account mismatch')
stack = session.client('cloudformation').describe_stacks(StackName=os.environ['STACK_PREFIX'] + '-foundation')['Stacks'][0]
outputs = {o['OutputKey']: o['OutputValue'] for o in stack['Outputs']}
if (os.environ['QUESTIONS_TABLE'], os.environ['ANSWER_TABLE']) != (outputs['QuestionsTable'], outputs['AnswersTable']):
    raise SystemExit('Only tables belonging to this foundation stack may be seeded')
db = session.resource('dynamodb')
for name, items in [(outputs['QuestionsTable'], questions), (outputs['AnswersTable'], answers)]:
    table = db.Table(name)
    table.wait_until_exists()
    with table.batch_writer() as batch:
        for item in items:
            batch.put_item(Item=item)
    print(f'Imported {len(items)} items into {name}')
