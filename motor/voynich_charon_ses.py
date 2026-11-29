"""Tek seferlik, yayından bağımsız Voynich seslendirmesi: motorun Charon sesi."""
from pathlib import Path
import hashlib, json, wave
import tts

LINES = [
    "Yaklaşık altı yüz yıllık bir kitap düşün. İçindeki yazıyı bugün bile kimse çözemiyor.",
    "Adı Voynich Yazması. Sayfaları, bilinmeyen işaretlerle ve tuhaf çizimlerle dolu.",
    "Bir sayfada tanıdık gelmeyen bitkiler var. Başka sayfalarda yıldızlara benzeyen şekiller ve dairesel çizimler görülüyor.",
    "Parşömen üzerinde yapılan incelemeler, malzemeyi on beşinci yüzyılın ilk yarısına tarihlendiriyor.",
    "Kitap, adını bin dokuz yüz on ikide onu satın alan kitapçı Wilfrid Voynich'ten alıyor.",
    "Bugün Yale Üniversitesi Kütüphanesi'nde korunuyor ve sayfaları internetten incelenebiliyor.",
    "Uzmanlar yıllardır yazıyı anlamaya çalışıyor. Ortaya atılan çözümler var ama hiçbiri genel kabul görmüş değil.",
    "Peki bu sayfalar bir gün gerçekten okunabilecek mi?",
    "Merakını besle, Bilgi Dozu’nu takip et!",
]

def main():
    ayar=json.loads((Path(__file__).parent/'ayarlar.json').read_text(encoding='utf-8'))
    ses=ayar['ses']
    if ses.get('saglayici') != 'gemini_tts' or ses.get('voice_id') != 'Charon' or float(ses.get('voice_speed_factor',1)) != 1:
        raise SystemExit('Charon ve doğal hız gerekli')
    output=Path('voynich_charon_ses'); output.mkdir(exist_ok=True)
    metin=' '.join(LINES)
    (output/'senaryo.txt').write_text('\n'.join(LINES)+'\n',encoding='utf-8')
    wav=output/'charon.wav'
    tts.uret(metin,wav,ayar)
    report={'provider':'gemini.generateContent','voice_id':'Charon','model':ses['model'],'language':'tr','voice_speed_factor':1,'script_sha256':hashlib.sha256(metin.encode()).hexdigest(),'audio_sha256':hashlib.sha256(wav.read_bytes()).hexdigest(),'publication':False}
    (output/'ses_bilgisi.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Charon sesi tamamlandı; yayın yapılmadı.')

if __name__=='__main__': main()
