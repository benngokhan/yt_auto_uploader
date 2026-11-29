"""İzole Boston şablon denemesi için, motorun Gemini Charon akışıyla tek ses.
Dışa yayın, Drive, kuyruk veya Gemini dışı ses sağlayıcısı yoktur.
"""
import hashlib
import json
from pathlib import Path
import tts

LINES = [
    "Bir kavanoz balın yolculuğu bir çiçekten başlar. Ama arılar nektarı doğrudan bala çevirmiyor.",
    "İşçi arılar çiçeklerden nektar toplar; bunu özel bir kesede kovana taşır.",
    "Kovana dönünce sıvıyı diğer arılara aktarırlar. Bu sırada enzimler nektardaki şekerleri dönüştürmeye başlar.",
    "Arılar nektarı petek gözelerine yerleştirir. Fakat sıvıda hâlâ çok fazla su vardır.",
    "Kanatlarını çırparak hava akımı oluşturur, suyun bir bölümünü buharlaştırırlar. Karışım giderek koyulaşır ve olgunlaşır.",
    "Sonunda bal dolu gözeleri balmumuyla kapatırlar. Böylece koloninin yiyeceği korunur.",
    "Soframızdaki bal, arıların birlikte yürüttüğü bu dönüşümün sonucudur.",
    "Merakını besle, Bilgi Dozu’nu takip et!",
]

def main():
    settings = json.loads((Path(__file__).parent / 'ayarlar.json').read_text(encoding='utf-8'))
    ses = settings.get('ses', {})
    if ses.get('saglayici') not in {'gemini', 'gemini_tts', 'gemini_natural'} or ses.get('voice_id') != 'Charon' or float(ses.get('voice_speed_factor', 1)) != 1:
        raise SystemExit('Ses Gemini Charon ve 1.00x olmalı; fallback yasak.')
    output = Path('boston_charon_ses')
    output.mkdir(exist_ok=True)
    narration = ' '.join(LINES)
    (output / 'script.txt').write_text('\n'.join(LINES) + '\n', encoding='utf-8')
    tts.uret(narration, output / 'voice_48khz.wav', settings)
    metadata = {'provider':'gemini.generateContent', 'voice_id':'Charon',
                'model':ses.get('model'), 'language':ses.get('dil'), 'voice_speed_factor':1,
                'text_sha256':hashlib.sha256(narration.encode()).hexdigest(),
                'audio_sha256':hashlib.sha256((output / 'voice_48khz.wav').read_bytes()).hexdigest(),
                'publication':False}
    (output / 'voice_provenance.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Gemini Charon sesi hazır; yalnız ses artifacti, yayın yok.')
if __name__=='__main__':main()
