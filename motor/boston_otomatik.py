#!/usr/bin/env python3
"""Boston tarzı bağımsız, kaynaklı konu paketi üreticisi.

Orijinal Boston kilidine, Drive kuyruğuna ve YouTube'a dokunmaz. Sağlayıcı
çağrıları varsayılan olarak KAPALIDIR. Girdi, içerik editörünce hazırlanmış ve
kaynağı kontrol edilmiş açık JSON planıdır; JSON tek başına doğruluk kanıtı
olmadığı için çıktı önizlemedir, otomatik yayın onayı değildir.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import wave
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image
import voynich_boston as alignment_tools
from boston_auto import boston206 as renderer
from boston_auto.boston206_cover import layout_title
from boston_auto.boston206_job import run_bundle

CTA = alignment_tools.CTA
MIN_VISION_SCORE = 0.75
ALLOWED_ORIGINS = {'live_gemini_vision', 'live_groq_qwen3.8_vision', 'live_openrouter_vision'}
ALLOWED_PROVIDERS = {'pexels', 'pixabay', 'cloudflare', 'pollinations'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def validate_plan(plan):
    if not isinstance(plan, dict):
        raise ValueError('Plan JSON nesnesi olmalı')
    topic = plan.get('topic')
    if not isinstance(topic, str) or not 4 <= len(topic.strip()) <= 160:
        raise ValueError('Açık konu gerekli')
    source = plan.get('source')
    if not isinstance(source, dict):
        raise ValueError('Kaynak gerekli')
    url = str(source.get('url') or '')
    u = urlparse(url)
    if u.scheme != 'https' or not u.hostname or u.username or u.password:
        raise ValueError('Geçerli HTTPS kaynak adresi gerekli')
    if not str(source.get('label') or '').strip() or len(source['label']) > 60:
        raise ValueError('Kısa kaynak adı gerekli')
    if source.get('reviewed_by') not in {'editor', 'user', 'machine_grounded_unverified'}:
        raise ValueError('Kaynak kontrolünün insan veya otomatik olduğu açıkça belirtilmeli')
    if source['reviewed_by'] == 'machine_grounded_unverified':
        from boston_arastirma import validate_evidence
        validate_evidence(plan)
    scenes = plan.get('scenes')
    if not isinstance(scenes, list) or len(scenes) != 8:
        raise ValueError('Tam sekiz sahne gerekli')
    texts, visuals = [], []
    for n, scene in enumerate(scenes, 1):
        if not isinstance(scene, dict):
            raise ValueError(f'Sahne {n} nesne olmalı')
        text = ' '.join(str(scene.get('narration') or '').split())
        query = ' '.join(str(scene.get('visual_query') or '').split())
        alt = ' '.join(str(scene.get('visual_alternative') or '').split())
        if len(text) < 15 or len(query) < 6 or len(alt) < 6:
            raise ValueError(f'Sahne {n} için anlatım ve iki konuya özel görsel araması gerekli')
        if CTA in text or 'Merakını besle' in text:
            raise ValueError('Kapanışı motor yalnız sonda ekler')
        texts.append(text)
        visuals.append({'konu': topic.strip(), 'ses': text, 'gorsel': query,
                        'gorsel_anahtar': query, 'gorsel_alternatif': alt})
    if len(set(t.casefold() for t in texts)) != 8:
        raise ValueError('Sahne anlatımları tekrarlanamaz')
    # Short/long passages do not reliably fit natural-speed 53 second recordings.
    total = len(' '.join(texts + [CTA]))
    if not 600 <= total <= 1000:
        raise ValueError(f'Anlatım uzunluğu 600–1000 karakter olmalı: {total}')
    design = plan.get('design') or {}
    layout_title(design.get('cover_title'))
    if len(str(design.get('cover_category') or '')) > 45 or len(str(design.get('cover_subtitle') or '')) > 100:
        raise ValueError('Kapak metni çok uzun')
    return texts + [CTA], visuals


def build_edges(alignment, lines):
    words = alignment['words']
    expected = ' '.join(lines).split()
    if [w['word'] for w in words] != expected:
        raise ValueError('Hizalama ve metin farklı')
    offsets = []
    pos = 0
    for line in lines[:8]:
        offsets.append(pos)
        pos += len(line.split())
    edges = [0.0] + [float(words[i]['start']) for i in offsets[1:]] + [53.0]
    renderer.validate_edges(edges)
    if any(b-a < 1.0 for a,b in zip(edges, edges[1:])):
        raise ValueError('Bir sahne bir saniyeden kısa')
    return edges


def check_visuals(paths, report_path):
    report = json.loads(Path(report_path).read_text(encoding='utf-8'))
    rows = report.get('scenes')
    if len(paths) != 8 or not isinstance(rows, list) or len(rows) != 8:
        raise ValueError('Sekiz görselin seçim kaydı gerekli')
    reviews, seen_files, seen_pixels = [], set(), set()
    for i, (path, row) in enumerate(zip(paths, rows), 1):
        chosen = row.get('selected') or {}
        if path is None or chosen.get('provider') not in ALLOWED_PROVIDERS or chosen.get('score_origin') not in ALLOWED_ORIGINS:
            raise ValueError(f'Sahne {i} için canlı görsel değerlendirmesi yok')
        score = chosen.get('semantic_similarity')
        if isinstance(score, bool) or not isinstance(score, (int,float)) or not MIN_VISION_SCORE <= score <= 1:
            raise ValueError(f'Sahne {i} görsel uyumu yetersiz')
        p = Path(path)
        actual = sha(p)
        if chosen.get('render_image_sha256') != actual or len(str(chosen.get('vision_original_sha256') or '')) != 64:
            raise ValueError(f'Sahne {i} seçilen görsel kanıtıyla eşleşmiyor')
        with Image.open(p) as im:
            pixel = hashlib.sha256(im.convert('RGB').tobytes()).hexdigest()
        if actual in seen_files or pixel in seen_pixels:
            raise ValueError(f'Sahne {i} tekrar eden görsel')
        seen_files.add(actual); seen_pixels.add(pixel)
        reviews.append({'scene':i, 'file':f'scene{i:02}.png', 'sha256':actual,
                        'pixel_sha256':pixel, 'draft_review':'automated_visual_check_not_human_approval',
                        'vision_origin':chosen['score_origin'], 'vision_score':score,
                        'vision_original_sha256':chosen['vision_original_sha256'],
                        'provider':chosen['provider'], 'source_page_url':chosen.get('source_page_url') or ''})
    return reviews



def _safe_error(exc):
    import re
    value = str(exc)
    for name in ('GEMINI_API_KEY','OPENROUTER_API_KEY','GROQ_API_KEY','PEXELS_API_KEY',
                 'PIXABAY_API_KEY','CLOUDFLARE_API_TOKEN','POLLINATIONS_API_KEY'):
        secret = os.getenv(name, '')
        if secret:
            value = value.replace(secret, '[GİZLİ]')
    value = re.sub(r'(?i)(key|token)=([^&\s]+)', r'\1=[GİZLİ]', value)
    return value[:500]


def _preflight_speech_model(model):
    """Ensure alignment dependencies/model exist before any billable TTS call."""
    from faster_whisper import WhisperModel
    if not isinstance(model, str) or not model.strip():
        raise ValueError('Ses kontrol modeli eksik')
    instance = WhisperModel(model, device='cpu', compute_type='int8', cpu_threads=4)
    del instance

def run(plan_path, output, *, allow_provider_calls=False, whisper_model='base'):
    """Prepare a preview only. A failed stage never publishes, retries, or overwrites."""
    plan = json.loads(Path(plan_path).read_text(encoding='utf-8'))
    lines, visuals = validate_plan(plan)
    renderer.verify_template_lock()
    if not allow_provider_calls:
        raise ValueError('Sağlayıcı çağrıları kapalı: açık izin gerekli; masraf çıkabilir')
    if os.getenv('MOTOR_VISUAL_QA_PASSED') != '1':
        raise ValueError('Görsel güvenlik testleri geçmeden üretim yapılamaz')
    review_status = ('automated source quote checks; no human review or entailment verification'
                     if plan['source']['reviewed_by'] == 'machine_grounded_unverified'
                     else 'caller-attested editor review; not independently verified by software')
    target = Path(output).resolve()
    if target.exists():
        raise ValueError('Çıktı zaten var; üzerine yazılmaz')
    target.mkdir(parents=True)
    save(target/'plan_girdi.json', plan)
    save(target/'islem.json', {'state':'started', 'publication':False, 'queue_written':False,
                              'source_review':review_status,
                              'human_video_review':False})
    try:
        # Model availability is checked before visual providers or paid voice.
        _preflight_speech_model(whisper_model)
        # Do all visual work before paying for speech. Insufficient visual
        # confidence stops here; do not silently switch to generic backgrounds.
        import gorsel_uret
        visual_dir = target/'gorseller'
        paths = gorsel_uret.sahneler_icin_gorseller(visuals, visual_dir, min_semantic_score=MIN_VISION_SCORE)
        reviews = check_visuals(paths, visual_dir/'gorsel_secim_raporu.json')
        bundle = target/'paket'; assets = bundle/'assets'; assets.mkdir(parents=True)
        for p, row in zip(paths, reviews):
            shutil.copyfile(p, assets/row['file'])
            if sha(assets/row['file']) != row['sha256']:
                raise ValueError('Görsel aktarımında değişiklik')
        save(bundle/'asset_review.json', reviews)
        import tts
        settings = json.loads((Path(__file__).parent/'ayarlar.json').read_text(encoding='utf-8'))
        sound = settings['ses']
        if sound.get('saglayici') != 'gemini_tts' or sound.get('voice_id') != 'Charon' or float(sound.get('voice_speed_factor',1)) != 1:
            raise ValueError('Sabit Charon sesi ve doğal hız gerekli')
        # No silent retry of billable TTS, even on timeout.
        sound['max_attempts'] = 1
        raw = target/'charon_sesi.wav'; text = ' '.join(lines)
        tts.uret(text, raw, settings)
        import imageio_ffmpeg
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-v','error','-n','-i',str(raw),
                        '-ar','24000','-ac','1','-c:a','pcm_s16le',str(assets/'narration.wav')],check=True)
        with wave.open(str(assets/'narration.wav')) as f:
            duration = f.getnframes()/f.getframerate()
        if not 40 <= duration <= 53:
            raise ValueError(f'Ses süresi {duration:.2f} sn: kesme/hızlandırma yapılmadı')
        save(target/'ses_bilgisi.json', {'provider':'gemini.generateContent','voice_id':'Charon',
             'model':sound.get('model'),'max_attempts':1,'text_sha256':hashlib.sha256(text.encode()).hexdigest(),
             'provider_processed_audio_sha256':sha(raw),'bundle_audio_sha256':sha(assets/'narration.wav')})
        words = alignment_tools.transcribe(assets/'narration.wav', whisper_model)
        save(target/'taninan_sozler.json', words)
        aligned = alignment_tools.align(lines, words, duration, sha(assets/'narration.wav'))
        timing = alignment_tools.check_narration_timing(aligned)
        save(bundle/'alignment.json', aligned); save(target/'zamanlama_kontrolu.json', timing)
        design = plan['design']; source = plan['source']
        p = {'template_version':renderer.TEMPLATE_VERSION,'timeline_edges':build_edges(aligned,lines),
             'script_lines':lines,'voice_id':'Charon','voice_speed_factor':1,'motor_integration':True,
             'source':{'review_status':('machine_grounded_unverified' if source['reviewed_by']=='machine_grounded_unverified' else 'editor_attested'),
                       'url':source['url'], 'label':source['label'], 'review_attestation':source['reviewed_by']},
             'visual_disclosure':'Görseller: stok veya temsili canlandırma',
             'cover_disclosure':'Görsel: stok veya temsili canlandırma',
             'design':design,'highlight_words':[]}
        save(bundle/'plan.json',p)
        report = run_bundle(bundle,target/'video_cikti','render')
        final_video = target/'video_cikti'/'video.mp4'
        if not report.get('video_encoded') or not final_video.is_file() or not final_video.stat().st_size:
            raise ValueError('Video kodlayıcı çıktısı eksik')
        # Full decode catches corruption/truncation, without creating another video.
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-i',str(final_video),
                        '-f','null','-'],check=True,stdout=subprocess.DEVNULL)
        save(target/'islem.json', {'state':'preview_created','publication':False,'queue_written':False,
             'source_review':review_status,
             'visual_review':'automated only; not human approval','human_video_review':False,
             'speech_similarity':aligned['asr_similarity'],'render':report})
        return target/'video_cikti'/'video.mp4'
    except BaseException as exc:
        save(target/'islem.json', {'state':'failed','error_type':type(exc).__name__,
             'error':_safe_error(exc),'publication':False,'queue_written':False,
             'automatic_retry':False})
        raise


def main():
    import tempfile
    parser = argparse.ArgumentParser(description=__doc__)
    choice=parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--plan', help='Editör kontrollü veya makine kaynaklı plan JSON')
    choice.add_argument('--konu', help='Konu (ücretsiz modelle kaynaklı TASLAK senaryo hazırlanır)')
    parser.add_argument('--output', required=True)
    parser.add_argument('--allow-provider-calls', action='store_true', help='Ücret çıkabilecek sağlayıcı çağrılarını açıkça etkinleştirir')
    parser.add_argument('--whisper-model', default='base')
    args = parser.parse_args()
    if not args.allow_provider_calls:
        parser.error('Dış sağlayıcı çağrıları kapalı: açık izin gereklidir')
    if os.getenv('MOTOR_VISUAL_QA_PASSED') != '1':
        parser.error('Önce görsel güvenlik testleri geçmeli')
    if Path(args.output).exists():
        parser.error('Çıktı zaten var; üzerine yazılmaz')
    if args.plan:
        print(run(args.plan,args.output,allow_provider_calls=True,whisper_model=args.whisper_model))
    else:
        _preflight_speech_model(args.whisper_model)
        from boston_arastirma import wikipedia_research, plan_from_research
        source=wikipedia_research(args.konu)
        plan=plan_from_research(args.konu,source,allow_provider_calls=True)
        # Full validation happens before any image or TTS calls.
        validate_plan(plan)
        with tempfile.TemporaryDirectory(prefix='boston-plan-') as temp:
            plan_file=Path(temp)/'plan.json';save(plan_file,plan)
            print(run(plan_file,args.output,allow_provider_calls=True,whisper_model=args.whisper_model))

if __name__ == '__main__':
    main()
