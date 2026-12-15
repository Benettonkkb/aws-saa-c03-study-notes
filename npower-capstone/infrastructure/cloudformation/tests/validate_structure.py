"""Offline cross-stack contract and parameter checks; no AWS API calls."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
templates={x:json.loads((ROOT/(x+'.json')).read_text()) for x in ['foundation','application','cicd']}
def walk(value):
 if isinstance(value,dict):
  yield value
  for child in value.values(): yield from walk(child)
 elif isinstance(value,list):
  for child in value:yield from walk(child)
for name,t in templates.items():
 known=set(t['Resources'])|set(t['Parameters'])|{'AWS::AccountId','AWS::Region','AWS::Partition','AWS::StackName','AWS::StackId','AWS::NoValue'}
 for node in walk(t):
  if 'Ref' in node: assert node['Ref'] in known,(name,node)
  if 'Fn::GetAtt' in node:assert node['Fn::GetAtt'][0] in t['Resources'],(name,node)
  if 'Fn::ImportValue' in node:
   text=node['Fn::ImportValue']['Fn::Sub']; prefix,suffix=text.split('}-',1)
   source='foundation' if prefix=='${FoundationStack' else 'application'
   assert suffix in templates[source]['Outputs'],(name,text)
   assert 'Export' in templates[source]['Outputs'][suffix]
 for resource in t['Resources'].values():
  depends=resource.get('DependsOn',[])
  for dep in ([depends] if isinstance(depends,str) else depends):assert dep in t['Resources']
 for node in walk(t):
  if 'Fn::If' in node:assert node['Fn::If'][0] in t.get('Conditions',{})
 assert len(json.dumps(t).encode())<51200
 print(name+': references, exports/imports, dependencies, conditions and template size passed')
assert templates['application']['Parameters']['ImageTag'].get('Default') is None
for service in ['Questions', 'Scoring', 'Frontend']:
 resources=templates['application']['Resources']
 props=resources[service+'Service']['Properties']
 assert props['DeploymentConfiguration']['Strategy']=='BLUE_GREEN'
 config=props['LoadBalancers'][0]['AdvancedConfiguration']
 rule=resources[config['ProductionListenerRule']['Ref']]
 groups=rule['Properties']['Actions'][0]['ForwardConfig']['TargetGroups']
 assert [g['Weight'] for g in groups]==[100,0]
 assert groups[1]['TargetGroupArn']==config['AlternateTargetGroupArn']
print('Blue/green target pairs and production rules passed')
