import hashlib
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'motor'))
import boston_arastirma as r

class BostonResearchTests(unittest.TestCase):
 def source(self):
  text=('Kaynak makalesindeki doğrulanabilir uzun bir tarihsel bilgi cümlesi. '*20).strip()
  return {'label':'Vikipedi','url':'https://tr.wikipedia.org/wiki/Voynich','title':'Voynich Yazması',
          'text':text,'text_sha256':hashlib.sha256(text.encode()).hexdigest(),'revision_id':42}
 def draft(self):
  return {'cover_title':['VOYNİCH','YAZMASI'],'cover_subtitle':'Bir kitap',
   'scenes':[{'narration':f'Sahne {i} kitabın ayrıntılı anlatımıdır.',
       'visual_query':f'Voynich manuscript page {i}','visual_alternative':f'medieval manuscript page {i}',
       'evidence_quote':'Kaynak makalesindeki doğrulanabilir uzun bir tarihsel bilgi cümlesi.'} for i in range(8)]}
 def test_research_discards_unrelated_search_results(self):
  with mock.patch.object(r,'request_json',return_value={'query':{'search':[{'pageid':1,'title':'Bal arısı'}]}}):
   with self.assertRaisesRegex(ValueError,'eşleşen kaynak'):r.wikipedia_research('Voynich Yazması')
 def test_research_reads_named_page_from_fixed_host(self):
  source=self.source()
  answers=[{'query':{'search':[{'pageid':12,'title':'Voynich Yazması'}]}},
           {'query':{'pages':[{'pageid':12,'title':'Voynich Yazması','fullurl':source['url'],
                                 'extract':source['text'],'revisions':[{'revid':42}]}]}}]
  with mock.patch.object(r,'request_json',side_effect=answers) as call:
   actual=r.wikipedia_research('Voynich Yazması')
  self.assertEqual(actual['revision_id'],42);self.assertEqual(actual['text_sha256'],source['text_sha256'])
  self.assertTrue(all(c.args[0].startswith(r.WIKIPEDIA+'?') for c in call.call_args_list))
 def test_free_model_is_explicit_and_plan_cannot_claim_human_review(self):
  response={'model':'example/model:free','choices':[{'message':{'content':json.dumps(self.draft(),ensure_ascii=False)}}]}
  with mock.patch.dict(os.environ,{'OPENROUTER_API_KEY':'test','BOSTON_OPENROUTER_MODEL':'example/model:free'}), \
       mock.patch.object(r,'request_json',return_value=response) as api:
   plan=r.plan_from_research('Voynich Yazması',self.source(),allow_provider_calls=True)
  self.assertEqual(plan['source']['reviewed_by'],'machine_grounded_unverified')
  sent=json.loads(api.call_args.kwargs['data']);self.assertEqual(sent['model'],'example/model:free')
  self.assertNotIn('models',sent);self.assertTrue(r.validate_evidence(plan))
 def test_no_permission_or_paid_model_never_calls_api(self):
  for env,allowed in [({'BOSTON_OPENROUTER_MODEL':'example/model:free','OPENROUTER_API_KEY':'x'},False),
                      ({'BOSTON_OPENROUTER_MODEL':'example/paid','OPENROUTER_API_KEY':'x'},True)]:
   with mock.patch.dict(os.environ,env),mock.patch.object(r,'request_json') as api:
    with self.assertRaises(ValueError):r.plan_from_research('Voynich',self.source(),allow_provider_calls=allowed)
    api.assert_not_called()
 def test_missing_quote_or_changed_source_fails_closed(self):
  source=self.source();draft=self.draft();response={'model':'x:free','choices':[{'message':{'content':json.dumps(draft)}}]}
  with mock.patch.dict(os.environ,{'OPENROUTER_API_KEY':'x'}),mock.patch.object(r,'request_json',return_value=response):
   plan=r.plan_from_research('Voynich',source,allow_provider_calls=True)
  plan['scenes'][0]['evidence_quote']='this quote is completely fabricated'
  with self.assertRaisesRegex(ValueError,'alıntısı'):r.validate_evidence(plan)
  plan['source']['text']='modified'
  with self.assertRaisesRegex(ValueError,'parmak izi'):r.validate_evidence(plan)
 def test_groq_is_used_only_when_explicitly_selected_and_authorized(self):
  result={'model':'llama-3.3-70b-versatile','choices':[{'message':{'content':json.dumps(self.draft())}}]}
  env={'BOSTON_PLAN_PROVIDER':'groq','GROQ_API_KEY':'x'}
  with mock.patch.dict(os.environ,env),mock.patch.object(r,'request_json',return_value=result) as api:
   with self.assertRaises(ValueError):r.plan_from_research('Voynich',self.source(),allow_provider_calls=False)
   api.assert_not_called()
   plan=r.plan_from_research('Voynich',self.source(),allow_provider_calls=True)
  self.assertEqual(api.call_count,1);self.assertEqual(api.call_args.args[0],r.GROQ)
  self.assertEqual(plan['source']['generator_provider'],'groq')
 def test_provider_serving_unknown_or_paid_model_fails_closed(self):
  result={'model':'example/paid','choices':[{'message':{'content':json.dumps(self.draft())}}]}
  with mock.patch.dict(os.environ,{'OPENROUTER_API_KEY':'x'}),mock.patch.object(r,'request_json',return_value=result):
   with self.assertRaisesRegex(ValueError,'model kimliğini'):r.plan_from_research('Voynich',self.source(),allow_provider_calls=True)

if __name__=='__main__':unittest.main()
