"""Voynich-only Boston-style Charon draft. No publication/queue integrations.

The 8 scene images are reusable AI illustrations bundled with this profile,
not newly generated or human-approved. Original Boston206 remains untouched.
"""
from __future__ import annotations
import difflib, hashlib, json, re, shutil, subprocess, unicodedata, wave
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parent
CTA='Merakını besle, Bilgi Dozu’nu takip et!'
LINES=[
 'Yaklaşık altı yüz yıllık bir kitap düşün. İçindeki yazıyı bugün bile kimse çözemiyor.',
 'Adı Voynich Yazması. Sayfaları, bilinmeyen işaretlerle ve tuhaf çizimlerle dolu.',
 'Bir sayfada tanıdık gelmeyen bitkiler var. Başka sayfalarda yıldızlara benzeyen şekiller ve dairesel çizimler görülüyor.',
 'Parşömen üzerinde yapılan incelemeler, malzemeyi on beşinci yüzyılın ilk yarısına tarihlendiriyor.',
 "Kitap, adını bin dokuz yüz on ikide onu satın alan kitapçı Wilfrid Voynich'ten alıyor.",
 "Bugün Yale Üniversitesi Kütüphanesi'nde korunuyor ve sayfaları internetten incelenebiliyor.",
 'Uzmanlar yıllardır yazıyı anlamaya çalışıyor. Ortaya atılan çözümler var ama hiçbiri genel kabul görmüş değil.',
 'Peki bu sayfalar bir gün gerçekten okunabilecek mi?', CTA]

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,data):Path(p).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def normal(s):
 s=s.lower().replace('600','altı yüz').replace('15.','on beşinci').replace("1912'de",'bin dokuz yüz on ikide').replace('ı','i')
 s=unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode()
 return re.sub('[^a-z0-9]','',s)

def align(lines,recognized,duration,audio_hash):
 expected=' '.join(lines).split();a='';owner=[]
 for i,w in enumerate(expected):
  x=normal(w);a+=x;owner.extend([i]*len(x))
 b='';time=[]
 for w in recognized:
  s,e=float(w['start']),float(w['end'])
  if not 0<=s<=e<=duration:raise ValueError('Geçersiz ses zamanı')
  x=normal(w['word']);b+=x
  for j in range(len(x)):time.append((s+(e-s)*j/len(x),s+(e-s)*(j+1)/len(x)))
 matcher=difflib.SequenceMatcher(None,a,b,autojunk=False);score=matcher.ratio()
 if score<.95:raise ValueError(f'Ses ve metin uyuşmuyor: {score:.3f}')
 matched=[[] for _ in expected]
 for i,j,n in matcher.get_matching_blocks():
  for k in range(n):matched[owner[i+k]].append(time[j+k])
 if any(not x for x in matched):raise ValueError('Bazı kelimeler seste doğrulanamadı')
 words=[{'word':w,'start':round(min(p[0] for p in pts),3),'end':round(max(p[1] for p in pts),3)} for w,pts in zip(expected,matched)]
 for i in range(1,len(words)):
  if words[i]['start']<words[i-1]['end']:
   mid=round((words[i]['start']+words[i-1]['end'])/2,3);words[i-1]['end']=mid;words[i]['start']=mid
 groups=[];pos=0
 for line in lines:
  ws=words[pos:pos+len(line.split())];pos+=len(ws)
  while ws:
   n=min(6,len(ws))
   if 0<len(ws)-n<3:n=len(ws)-3
   groups.append(ws[:n]);ws=ws[n:]
 if [x['word'] for x in groups[-1]]!=CTA.split():raise ValueError('Kapanış tek parça olmalı')
 return {'audio_sha256':audio_hash,'audio_duration_seconds':duration,'asr_similarity':score,
         'method':'faster-whisper word timestamps with character alignment; requires human listening',
         'words':words,'groups':groups}

def transcribe(wav,model):
 import numpy as np
 from faster_whisper import WhisperModel
 import imageio_ffmpeg
 raw=subprocess.check_output([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-i',str(wav),'-ar','16000','-ac','1','-f','f32le','-'])
 audio=np.frombuffer(raw,dtype='<f4')
 m=WhisperModel(model,device='cpu',compute_type='int8',cpu_threads=4)
 segs,_=m.transcribe(audio,language='tr',beam_size=5,word_timestamps=True,vad_filter=False)
 return [{'word':w.word.strip(),'start':float(w.start),'end':float(w.end)} for seg in segs for w in seg.words]

def edges_from(words):
 # Scene transitions follow actual speech rather than fixed times.
 keys=['Adı','Bir','Başka','Parşömen','Kitap,','Bugün','Ortaya']
 starts=[];begin=0
 for key in keys:
  i=next((i for i in range(begin,len(words)) if words[i]['word']==key),None)
  if i is None:raise ValueError('Sahne zamanı bulunamadı: '+key)
  starts.append(words[i]['start']);begin=i+1
 result=[0.0]+starts+[53.0]
 if not all(x<y for x,y in zip(result,result[1:])):raise ValueError('Geçersiz sahne zamanları')
 return result

def check_narration_timing(alignment, max_tail_seconds=2.5):
 # This is a quality gate, not a promise that the source will always speak at
 # the same tempo. Do not stretch, pitch-shift, pad with fake speech or retry a
 # billable provider silently; preserve the source for an informed review.
 words=alignment.get('words') or []
 if not words:raise ValueError('Konuşma bitişi bulunamadı')
 last_end=float(words[-1]['end']);tail=53.0-last_end
 if not 0<=last_end<=float(alignment['audio_duration_seconds'])<=53.0:
  raise ValueError('Ses veya son kelime süresi geçersiz')
 if tail>max_tail_seconds:
  raise ValueError(f'Son sözcükten sonra {tail:.2f} sn anlatımsız bölüm var; video oluşturulmadı, yeni ücretli deneme otomatik başlatılmadı')
 return {'last_spoken_word_end_seconds':round(last_end,3),'unspoken_tail_seconds':round(tail,3),
         'max_unspoken_tail_seconds':max_tail_seconds,'timing_source':'automatic word alignment; human listening still required'}

def processed_pitch_report(wav):
 # The owner's existing pitch rule is warning-only, and is based on raw audio.
 # This measurement is on processed, voice-only audio, so label it accordingly.
 import ses_olcum
 measurement=ses_olcum.olc(wav);f0=measurement.get('f0_medyan_hz')
 result={'basis':'processed voice-only audio; raw-provider measurement unavailable here',
         'measurement':measurement,'warning_only':True,'automatic_voice_change':False}
 if f0 is not None:
  compared=ses_olcum.perde_sapmasi(f0)
  # The legacy formatter says "ham" even when its input is processed. Avoid
  # reporting that as a raw-provider measurement.
  result['reference_comparison']={'sapma_yuzde':compared['sapma_yuzde'], 'uyari':compared['uyari'],
       'reference_hz':ses_olcum.TABAN_F0_HZ, 'measured_audio':'processed voice-only'}
 return result

def run(output,model='base'):
 # A fresh work/output path prevents overwriting any user files.
 target=Path(output).resolve()
 if target.exists():raise ValueError('Çıktı klasörü zaten var; yeni klasör seç')
 target.mkdir(parents=True)
 bundle=target/'paket';assets=bundle/'assets';assets.mkdir(parents=True)
 ayar=json.loads((ROOT/'ayarlar.json').read_text(encoding='utf-8'));settings=ayar['ses']
 if settings.get('saglayici')!='gemini_tts' or settings.get('voice_id')!='Charon' or float(settings.get('voice_speed_factor',1))!=1:
  raise ValueError('Yalnız doğal hızda Charon kullanılabilir')
 from boston_charon.boston206 import verify_template_lock
 verify_template_lock()  # Stop before any billable call if adaptation was modified.
 manifest=json.loads((ROOT/'voynich_assets'/'manifest.json').read_text(encoding='utf-8'))['sha256']
 if sorted(manifest)!=[f'scene{i:02}.jpg' for i in range(1,9)]:raise ValueError('Görsel listesi eksik')
 for name,expected_hash in manifest.items():
  image=ROOT/'voynich_assets'/name
  if image.is_symlink() or not image.is_file() or sha(image)!=expected_hash:raise ValueError('Görsel değişmiş veya eksik: '+name)
 import tts
 text=' '.join(LINES);original=target/'charon_orijinal.wav'
 print('Motor Charon sesi üretiyor...',flush=True)
 tts.uret(text,original,ayar)
 if not original.is_file():raise ValueError('Charon ses üretimi başarısız')
 import imageio_ffmpeg
 subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-n','-i',str(original),'-ar','24000','-ac','1','-c:a','pcm_s16le',str(assets/'narration.wav')],check=True)
 with wave.open(str(assets/'narration.wav')) as f:duration=f.getnframes()/f.getframerate()
 provenance={'provider':'gemini.generateContent','voice_id':'Charon','model':settings['model'],'voice_speed_factor':1,
             'text_sha256':hashlib.sha256(text.encode()).hexdigest(),'original_audio_sha256':sha(original),
             'motor_audio_processing':'silence shortening and EQ per tts.py settings', 'publication':False}
 save(target/'ses_bilgisi.json',provenance)
 if not 40<=duration<=53:raise ValueError(f'Ses süresi {duration:.2f} saniye; kesme/hızlandırma yapılmadı')
 print('Ses ve yazı kontrolü...',flush=True)
 recognized=transcribe(assets/'narration.wav',model);save(target/'taninan_sozler.json',recognized)
 alignment=align(LINES,recognized,duration,sha(assets/'narration.wav'));save(bundle/'alignment.json',alignment)
 pitch=processed_pitch_report(assets/'narration.wav');save(target/'ses_perde_kontrolu.json',pitch)
 if pitch.get('reference_comparison',{}).get('uyari'):
  print('UYARI: işlenmiş konuşmanın yaklaşık perdesi referanstan sapıyor; otomatik değiştirilmedi.',flush=True)
 try:
  timing=check_narration_timing(alignment)
 except ValueError as exc:
  save(target/'zamanlama_uyarisi.json',{'error':str(exc),'new_provider_retry':False,'publication':False})
  raise
 save(target/'zamanlama_kontrolu.json',timing)
 reviews=[]
 for i in range(1,9):
  name=f'scene{i:02}.jpg';src=ROOT/'voynich_assets'/name;dst=assets/name
  if not src.is_file() or src.is_symlink():raise ValueError('Görsel eksik')
  shutil.copyfile(src,dst)
  with Image.open(dst) as im:pixel=hashlib.sha256(im.convert('RGB').tobytes()).hexdigest()
  reviews.append({'scene':i,'file':name,'sha256':sha(dst),'pixel_sha256':pixel,
                  'draft_review':'assistant_visual_check_not_human_approval','source':'reused AI-generated representative illustration'})
 save(bundle/'asset_review.json',reviews)
 plan={'template_version':'boston-v1-206.2-charon-draft','timeline_edges':edges_from(alignment['words']),
       'script_lines':LINES,'voice_id':'Charon','voice_speed_factor':1,'motor_integration':True,
       'source':{'reviewed':True,'url':'https://beinecke.library.yale.edu/beinecke/collections/beinecke-cipher-voynich-manuscript','label':'Yale Beinecke Kütüphanesi'},
       'visual_disclosure':'Yapay zekâ ile temsili canlandırma',
       'design':{'cover_title':['VOYNİCH','YAZMASI'],'cover_category':'GİZEMLİ TARİH','cover_subtitle':'Voynich Yazması hâlâ çözülemedi'},'highlight_words':[]}
 save(bundle/'plan.json',plan)
 from boston_charon.boston206_job import run_bundle
 print('Video hazırlanıyor...',flush=True)
 report=run_bundle(bundle,target/'video_cikti','render')
 save(target/'genel_bilgi.json',{'topic':'Voynich Yazması','narration':'Gemini Charon','voice_was_generated_by_motor':True,
      'illustrations':'8 previously generated AI illustrative images reused; human review still required',
      'original_boston_lock':'unchanged','adaptation':'separate Charon draft',
      'speech_similarity':alignment['asr_similarity'],'voice_tail_check':timing,'processed_pitch_check':pitch,
      'video_sha256':sha(target/'video_cikti'/'video.mp4'),
      'publication':False,'queue_written':False,'render':report})
 print('Tamamlandı. Bu önizlemedir; insan onayı ve yayın yok.',flush=True)
 return target/'video_cikti'/'video.mp4'
