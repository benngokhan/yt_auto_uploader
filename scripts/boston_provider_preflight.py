"""Read-only/free provider preflight. Never creates media or calls paid APIs."""
import json,os,sys,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'motor'))
import boston_arastirma as r

MODELS=('google/gemma-4-31b-it:free','google/gemma-4-26b-a4b-it:free','baidu/ernie-5.5-flash-preview:free')
failures=[]
try:
 source=r.wikipedia_research('Voynich Yazması')
 print('Wikipedia source OK:',source['title'],len(source['text']))
except Exception as exc:
 print('Wikipedia source FAILED:',type(exc).__name__);failures.append('source')
try:
 with urllib.request.urlopen(urllib.request.Request('https://openrouter.ai/api/v1/models',headers={'User-Agent':r.UA}),timeout=30) as f:
  models=json.load(f)['data']
 models={m.get('id'):m for m in models}
 key=os.getenv('OPENROUTER_API_KEY','').strip()
 if not key:raise RuntimeError('OPENROUTER_API_KEY missing')
 success=False
 for model_id in MODELS:
  model=models.get(model_id)
  if not model or model['pricing']['prompt']!='0' or model['pricing']['completion']!='0':
   print('Model unavailable or not zero price:',model_id);continue
  body={'model':model_id,'messages':[{'role':'user','content':'Reply with exactly the word OK.'}],
        'max_tokens':24,'temperature':0,'reasoning':{'enabled':False}}
  try:
   result=r.request_json(r.OPENROUTER,data=json.dumps(body).encode(),headers={
     'Authorization':'Bearer '+key,'Content-Type':'application/json'})
   served=str(result.get('model') or '')
   content=(((result.get('choices') or [{}])[0].get('message') or {}).get('content'))
   if served!=model_id or not isinstance(content,str) or not content.strip():
    print('Unexpected response:',model_id);continue
   print('OpenRouter free model OK:',served);success=True;break
  except urllib.error.HTTPError as exc:
   try:
    message=exc.read(3000).decode(errors='replace').lower()
   except Exception:message=''
   daily=any(x in message for x in ('per day','daily limit','free-models-per-day'))
   upstream='provider returned error' in message
   print('OpenRouter free model HTTP',exc.code,'for',model_id,'daily_limit=',daily,'upstream=',upstream)
   if exc.code in (401,402,403) or daily:break
  except Exception as exc:
   print('OpenRouter free model error:',type(exc).__name__);break
 if not success:failures.append('free_model')
except Exception as exc:
 print('OpenRouter model catalogue FAILED:',type(exc).__name__);failures.append('free_model')
if failures:raise SystemExit('Preflight failed: '+', '.join(failures))
