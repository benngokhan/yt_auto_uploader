"""Read-only/free provider preflight. Never creates media or calls paid APIs."""
import json,os,sys,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'motor'))
import boston_arastirma as r

MODEL='google/gemma-4-31b-it:free'
failures=[]
try:
 source=r.wikipedia_research('Voynich Yazması')
 print('Wikipedia source OK:',source['title'],len(source['text']))
except Exception as exc:
 print('Wikipedia source FAILED:',type(exc).__name__,str(exc)[:160]);failures.append('source')
try:
 with urllib.request.urlopen(urllib.request.Request('https://openrouter.ai/api/v1/models',headers={'User-Agent':r.UA}),timeout=30) as f:
  models=json.load(f)['data']
 model=next((m for m in models if m.get('id')==MODEL),None)
 if not model or model['pricing']['prompt']!='0' or model['pricing']['completion']!='0':
  raise RuntimeError('selected model is not listed with zero token pricing')
 key=os.getenv('OPENROUTER_API_KEY','').strip()
 if not key:raise RuntimeError('OPENROUTER_API_KEY missing')
 body={'model':MODEL,'messages':[{'role':'user','content':'Reply with exactly the word OK.'}],
       'max_tokens':16,'temperature':0}
 result=r.request_json(r.OPENROUTER,data=json.dumps(body).encode(),headers={
     'Authorization':'Bearer '+key,'Content-Type':'application/json'})
 served=str(result.get('model') or '')
 content=(((result.get('choices') or [{}])[0].get('message') or {}).get('content'))
 if served!=MODEL or not isinstance(content,str) or not content.strip():
  raise RuntimeError('free model returned no valid text or different model')
 print('OpenRouter free model OK:',served)
except urllib.error.HTTPError as exc:
 print('OpenRouter free model FAILED: HTTP',exc.code);failures.append('free_model')
except Exception as exc:
 # Never print the exception: it may include credential-bearing URL/header data.
 print('OpenRouter free model FAILED:',type(exc).__name__);failures.append('free_model')
if failures:raise SystemExit('Preflight failed: '+', '.join(failures))
