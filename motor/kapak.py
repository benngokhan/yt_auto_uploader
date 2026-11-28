#!/usr/bin/env python3
"""Shorts kapak üretici — Bilgi Dozu standart dikey kapak şablonu (kapak_176..196 birebir uyumlu).

Kural: şablon kodda sabittir. Model/rastgelelik yok; sadece metin ve arka plan değişir.
Yerleşim (1080x1920):
  1) Sol üstte turkuaz çerçeveli 'B İ L G İ   D O Z U' kapsülü, sağ üstte aralıklı KATEGORİ
  2) Üstte 3 satırlı kalın Anton başlık (1-2. satır beyaz, 3. satır #FFD633 sarı)
  3) Başlığın hemen altında ortalanmış [• turkuaz] [━━ sarı çizgi ━━] [• turkuaz] ayırıcı
  4) Ortada/altta sinematik 9:16 dikey sahne görseli (yüz/konu net görünür)
  5) En altta 2 satırlı merak/mekanizma özeti (Poppins SemiBold, beyaz)
Çıktı: 1080x1920, JPEG baseline (progressive=False), kalite 90, subsampling=0, optimize=True.
"""
from __future__ import annotations

import math
import re
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

MOTOR = Path(__file__).resolve().parent
ASSETS = MOTOR / "assets"

W, H = 1080, 1920
MARGIN_X = 62
MAX_TEXT_W = 936
BLOCK_TOP = 274
BLOCK_BOTTOM = 875
CAPTION_ALT = H - 134

BEYAZ = (255, 255, 255)
SARI = (255, 214, 51)          # #FFD633
TURKUAZ = (79, 227, 208)       # #4FE3D0
PUNTO_SABIT = 144
SATIR_ORANI = 1.12
KONTUR_ORANI = 0.055

_TR_UPPER_MAP = str.maketrans({"i": "İ", "ı": "I", "ğ": "Ğ", "ü": "Ü", "ş": "Ş", "ö": "Ö", "ç": "Ç"})


def tr_upper(metin: str) -> str:
    return unicodedata.normalize("NFC", str(metin or "")).translate(_TR_UPPER_MAP).upper()


def _font(ad: str, boyut: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(ASSETS / ad), boyut)


def _smoothstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _gradyan(y0: int, y1: int, a0: float, a1: float, renk=(2, 8, 12)) -> Image.Image:
    katman = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(katman)
    h = max(1, y1 - y0)
    for y in range(y0, y1):
        a = int(round(255 * (a0 + (a1 - a0) * _smoothstep((y - y0) / h))))
        if a > 0:
            d.line([(0, y), (W, y)], fill=renk + (a,))
    return katman


def _vignette(guc: int = 108) -> Image.Image:
    kucuk = Image.new("L", (108, 192), 0)
    d = ImageDraw.Draw(kucuk)
    for y in range(192):
        for x in range(108):
            dx = (x - 54) / 54.0
            dy = (y - 96) / 96.0
            r = min(1.0, math.hypot(dx, dy))
            d.point((x, y), fill=int(guc * (r ** 2.2)))
    alfa = kucuk.resize((W, H), Image.BILINEAR)
    siyah = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    siyah.putalpha(alfa)
    return siyah


def _temiz_kelimeler(metin: str) -> list[str]:
    metin = re.sub(r"https?://\S+|#\S+", " ", str(metin or ""))
    korunan = []
    for ch in unicodedata.normalize("NFC", metin):
        kat = unicodedata.category(ch)
        if kat.startswith(("L", "N")) or ch in " ?!:'’.-%&":
            korunan.append(ch)
        else:
            korunan.append(" ")
    temiz = re.sub(r"\s+", " ", "".join(korunan)).strip()
    return tr_upper(temiz).split()


def uc_satir_baslik(baslik_veya_satirlar: str | list[str]) -> list[str]:
    """Başlığı kelime bölmeden dengeli 3 büyük harf satırına ayırır (1-2 beyaz, 3 sarı)."""
    if isinstance(baslik_veya_satirlar, list):
        ham = [" ".join(_temiz_kelimeler(x)) for x in baslik_veya_satirlar if " ".join(_temiz_kelimeler(x))]
        if 2 <= len(ham) <= 3 and all(len(s) <= 18 for s in ham):
            return ham

    metin = " ".join(baslik_veya_satirlar) if isinstance(baslik_veya_satirlar, list) else str(baslik_veya_satirlar or "")
    kelimeler = _temiz_kelimeler(metin)
    if not kelimeler:
        return ["BİLGİ DOZU", "BİLİMSEL", "GERÇEK!"]
    # Çok uzun başlığı en vurucu ilk 6-7 kelimeye daralt (ör. soru kökü korunur)
    soru_mu = any("?" in k for k in kelimeler)
    if len(kelimeler) > 7:
        kelimeler = kelimeler[:7]
        if soru_mu and not kelimeler[-1].endswith("?"):
            kelimeler[-1] = kelimeler[-1].rstrip(".,!:;") + "?"
    if len(kelimeler) == 1:
        return [kelimeler[0]]
    if len(kelimeler) == 2:
        return [kelimeler[0], kelimeler[1]]

    # 3 satıra en dengeli karakter dağılımını bul (bütün kelimelerle)
    en_iyi = None
    en_skor = 1e9
    n = len(kelimeler)
    for i in range(1, n - 1):
        for j in range(i + 1, n):
            s1 = " ".join(kelimeler[:i])
            s2 = " ".join(kelimeler[i:j])
            s3 = " ".join(kelimeler[j:])
            uzunluklar = [len(s1), len(s2), len(s3)]
            en_uzun = max(uzunluklar)
            fark = max(uzunluklar) - min(uzunluklar)
            # 16 karakter üstüne ağır ceza ver ki punto büyük ve okunaklı kalsın
            ceza = max(0, en_uzun - 16) * 18 + en_uzun * 2.2 + fark * 1.4
            if ceza < en_skor:
                en_skor = ceza
                en_iyi = [s1, s2, s3]
    return en_iyi or [" ".join(kelimeler[:2]), " ".join(kelimeler[2:4]), " ".join(kelimeler[4:])]


_KATEGORI_KURALLARI = (
    ("NÖROBİLİM", ("BEYİN", "NÖRO", "ZİHİN", "UYKU", "RÜYA", "HAFIZA", "PSİKO", "GÖZ", "GÖRME", "KÖR", "RETİNA", "RODOPSİN", "SİNİR")),
    ("İNSAN & BİLİM", ("VÜCUT", "KAS", "KAN", "KALP", "MİDE", "DERİ", "PARMAK", "FİZYOLOJİ", "TIP", "İNSAN", "BAĞIŞIK")),
    ("UZAY & EVREN", ("UZAY", "EVREN", "KARA DELİK", "GEZEGEN", "GÜNEŞ", "AY", "YILDIZ", "ASTRONOMİ")),
    ("TARİH & BİLİM", ("TARİH", "ANTİK", "ROMA", "MISIR", "PİRAMİT", "ARKEOLOJİ", "HEYKEL")),
    ("DOĞA & BİLİM", ("HAYVAN", "OKYANUS", "DENİZ", "DOĞA", "BİTKİ", "AĞAÇ", "BALIK", "KUŞ")),
)
_GENEL_KATEGORILER = {"BİLİM", "BİLİM VE TEKNOLOJİ", "BİLİM & TEKNOLOJİ", "EĞİTİM", "GENEL", "KATEGORİ", "SHORTS", "BİLGİ DOZU"}
_HARF = "A-ZÇĞİIÖŞÜ"


def ozel_kategori(ham: str) -> str:
    """Yapay zekânın verdiği konuya özel etiketi ('ANATOMİ & AKUSTİK' gibi) doğrular; uygun değilse boş döner."""
    etiket = re.sub(r"\s+", " ", tr_upper(ham).replace(" VE ", " & ")).strip(" .:-")
    if not (4 <= len(etiket) <= 20) or etiket in _GENEL_KATEGORILER:
        return ""
    if not re.fullmatch(rf"[{_HARF}]+(?: [{_HARF}]+)?(?: & [{_HARF}]+(?: [{_HARF}]+)?)?", etiket):
        return ""
    return etiket


def _kelime_var(metin: str, anahtar: str) -> bool:
    # Kısa anahtarlar (KAN, KAS, AY, TIP…) yalnız tam kelime olarak sayılır:
    # 'yaKAN', 'KANıt', 'KASım' gibi kelimeler yanlış kategoriye götürmesin.
    if len(anahtar) <= 3:
        return re.search(rf"(?<![{_HARF}]){re.escape(anahtar)}(?![{_HARF}])", metin) is not None
    return re.search(rf"(?<![{_HARF}]){re.escape(anahtar)}", metin) is not None


def kategori_etiketi_sec(konu: str, ham_kategori: str = "") -> str:
    """Sağ üst köşe etiketi: önce konuya özel etiket, yoksa konudan standart Bilgi Dozu etiketi."""
    ozel = ozel_kategori(ham_kategori)
    if ozel:
        return ozel
    metin = tr_upper(konu)
    for etiket, anahtarlar in _KATEGORI_KURALLARI:
        if any(_kelime_var(metin, k) for k in anahtarlar):
            return etiket
    return "FİZİK & BİLİM"


def baslik_tek_cumle_mi(satirlar: list) -> bool:
    """Kapak başlığı birlikte okununca TEK cümle/soru mu? (Ara satırda '?', '!' veya '.' varsa iki ayrı söz demektir.)"""
    temiz = [str(x or "").strip() for x in satirlar if str(x or "").strip()]
    if not (2 <= len(temiz) <= 3) or any(len(x) > 18 for x in temiz):
        return False
    return not any(re.search(r"[?!.:]", x) for x in temiz[:-1])


def alt_aciklama_hazirla(konu_ozeti: str = "", aciklama: str = "") -> str:
    """Alt bant için fiili kesmeden tam cümle halinde 2-3 satırlık özet hazırlar."""
    aday = str(konu_ozeti or "").strip() or str(aciklama or "").split("\n")[0].strip()
    aday = re.sub(r"https?://\S+|#\S+", "", aday)
    aday = re.sub(r"\s+", " ", aday).strip()
    if not aday:
        return ""
    if len(aday) > 165:
        cumleler = [c.strip() for c in re.split(r"(?<=[.!?])\s+", aday) if c.strip()]
        if cumleler and len(cumleler[0]) <= 165:
            aday = cumleler[0]
        elif "," in aday:
            parca = aday.split(",", 1)[1].strip()
            if 30 <= len(parca) <= 165:
                aday = parca[0].upper() + parca[1:]
    return aday


def kapak_metni_hazirla(konu: str, sahneler: list[dict] | None = None, metadata: dict | None = None) -> dict:
    """Motor çıktısından standart kapak alanlarını (3 satır başlık, kategori, alt açıklama) üretir."""
    md = metadata or {}
    ham_satirlar = md.get("kapak_satirlari")
    yz_basligi = isinstance(ham_satirlar, list) and baslik_tek_cumle_mi(ham_satirlar)
    # İki ayrı söz ("YAKIT MIDIR? / ALEV İNİYOR") kabul edilmez: konu sorusunun kendisi 3 satıra bölünür.
    satirlar = uc_satir_baslik(ham_satirlar if yz_basligi else konu)
    # Sarı satır: anahtar kavramı taşıyan satır (yapay zekâ 1-3 arası numara verir); yoksa son satır.
    vurgu = None
    if yz_basligi:
        try:
            v = int(md.get("kapak_vurgu")) - 1
            if 0 <= v < len(satirlar):
                vurgu = v
        except (TypeError, ValueError):
            vurgu = None
    kategori = kategori_etiketi_sec(konu, str(md.get("kapak_kategori") or ""))
    alt = alt_aciklama_hazirla(
        str(md.get("kapak_alt") or md.get("konu_ozeti") or ""),
        str(md.get("aciklama") or ""),
    )
    if not alt and sahneler and len(sahneler) >= 2:
        alt = alt_aciklama_hazirla(str(sahneler[1].get("ses") or ""))
    return {"satirlar": satirlar, "kategori": kategori, "alt_aciklama": alt, "vurgu": vurgu}


def _satirlar(draw, satirlar, punto, ust, alt) -> list[tuple[ImageFont.FreeTypeFont, str, tuple, int]]:
    """Satırları sığacak puntoya indirip ortalanmış yerleşim üretir."""
    satirlar = [tr_upper(s) for s in satirlar if str(s or "").strip()]
    while punto > 48:
        f = _font("Anton-Regular.ttf", punto)
        genislikler = [draw.textbbox((0, 0), s, font=f)[2] - draw.textbbox((0, 0), s, font=f)[0] for s in satirlar]
        satir_h = int(punto * SATIR_ORANI)
        toplam_h = satir_h * len(satirlar)
        if max(genislikler) <= MAX_TEXT_W and (ust + toplam_h) <= alt:
            break
        punto -= 4
    f = _font("Anton-Regular.ttf", punto)
    satir_h = int(punto * SATIR_ORANI)
    yerlesim = []
    for i, s in enumerate(satirlar):
        bb = draw.textbbox((0, 0), s, font=f)
        w = bb[2] - bb[0]
        yerlesim.append((f, s, (W // 2 - w // 2 - bb[0], ust + i * satir_h), punto))
    return yerlesim


def kapak_uret(arka_plan: str | Path, cikti: str | Path, *,
               satirlar: list[str], vurgu_satiri: int | None = None,
               kategori: str = "FİZİK & BİLİM", alt_aciklama: str = "") -> Path:
    """Bilgi Dozu branded poster cover: bulb logo, bold central title, yellow hook ribbon."""
    cikti = Path(cikti)
    cikti.parent.mkdir(parents=True, exist_ok=True)

    bg = Image.open(arka_plan).convert("RGB")
    bg = ImageOps.fit(bg, (W, H), Image.LANCZOS, centering=(0.5, 0.5))
    bg = ImageEnhance.Color(bg).enhance(1.10)
    bg = ImageEnhance.Contrast(bg).enhance(1.12)
    tuval = bg.convert("RGBA")

    # Readable cinematic poster treatment: retain the source art, darken only behind text.
    tuval.alpha_composite(_gradyan(0, 690, 0.62, 0.08, renk=(12, 7, 3)))
    tuval.alpha_composite(_gradyan(760, 1320, 0.12, 0.58, renk=(12, 7, 3)))
    tuval.alpha_composite(_gradyan(1580, H, 0.30, 0.76, renk=(12, 7, 3)))
    tuval.alpha_composite(_vignette(58))
    d = ImageDraw.Draw(tuval)

    # Top-left bulb mark and wordmark.
    gold = (255, 198, 0, 255)
    d.ellipse((38, 52, 126, 140), outline=gold, width=7)
    d.arc((55, 68, 109, 123), 195, 345, fill=gold, width=5)
    d.line((62, 124, 102, 124), fill=gold, width=6)
    d.line((66, 135, 98, 135), fill=gold, width=6)
    d.line((72, 145, 92, 145), fill=gold, width=5)
    for x1,y1,x2,y2 in [(82,24,82,8),(42,48,29,36),(122,48,136,36),(31,91,14,91),(133,91,150,91)]:
        d.line((x1,y1,x2,y2),fill=gold,width=6)
    logo_font = _font("Poppins-SemiBold.ttf", 48)
    d.text((158, 53), "BİLGİ", font=logo_font, fill=BEYAZ, stroke_width=2, stroke_fill=(0,0,0,190))
    d.text((158, 105), "DOZU", font=logo_font, fill=gold, stroke_width=2, stroke_fill=(0,0,0,190))

    # Category is a small supporting label, not a competing headline.
    if kategori:
        kf = _font("Poppins-Medium.ttf", 25)
        kat = tr_upper(kategori)
        kw = d.textbbox((0,0), kat, font=kf)[2]
        d.text((W-48-kw, 84), kat, font=kf, fill=(255,255,255,225))

    # Large centered headline, with strong white/yellow hierarchy.
    lines = [tr_upper(x) for x in satirlar if str(x or "").strip()][:3]
    if not lines:
        lines = ["GİZEMLİ", "BİR", "KEŞİF!"]
    vurgu = vurgu_satiri if vurgu_satiri is not None and 0 <= vurgu_satiri < len(lines) else len(lines)-1
    title_top, title_bottom = 500, 1040
    punto = 190
    while punto >= 88:
        fnt = _font("Anton-Regular.ttf", punto)
        boxes = [d.textbbox((0,0), line, font=fnt) for line in lines]
        heights = [bb[3]-bb[1] for bb in boxes]
        widths = [bb[2]-bb[0] for bb in boxes]
        if max(widths) <= 970 and sum(heights)+18*(len(lines)-1) <= title_bottom-title_top:
            break
        punto -= 4
    fnt = _font("Anton-Regular.ttf", punto)
    boxes = [d.textbbox((0,0), line, font=fnt) for line in lines]
    heights = [bb[3]-bb[1] for bb in boxes]
    total_h = sum(heights)+18*(len(lines)-1)
    y = title_top + max(0,(title_bottom-title_top-total_h)//2)
    for i,(line,bb,h) in enumerate(zip(lines,boxes,heights)):
        x = (W-(bb[2]-bb[0]))//2-bb[0]
        color = gold if i == vurgu else BEYAZ
        d.text((x+5,y+9),line,font=fnt,fill=(0,0,0,220),stroke_width=8,stroke_fill=(0,0,0,210))
        d.text((x,y),line,font=fnt,fill=color,stroke_width=3,stroke_fill=(0,0,0,230))
        y += h+18

    # Yellow hook ribbon uses the existing concise cover summary.
    hook = alt_aciklama_hazirla(alt_aciklama)
    if hook:
        ribbon_y = 1110
        ribbon = (52, ribbon_y, W-52, ribbon_y+164)
        d.rounded_rectangle(ribbon, radius=24, fill=(255,198,0,245), outline=(255,225,90,255), width=3)
        hook_font = _font("Poppins-SemiBold.ttf", 43)
        hook_lines = _sar(d, hook, hook_font, W-140)
        while len(hook_lines) > 2 and hook_font.size > 28:
            hook_font = _font("Poppins-SemiBold.ttf", hook_font.size-2)
            hook_lines = _sar(d, hook, hook_font, W-140)
        if len(hook_lines) > 2:
            hook_lines = hook_lines[:2]
            hook_lines[-1] = hook_lines[-1].rstrip(" .,!?:;") + "…"
        line_h = int(hook_font.size*1.28)
        total = line_h*len(hook_lines)
        yy = ribbon_y+(164-total)//2
        for line in hook_lines:
            bb=d.textbbox((0,0),line,font=hook_font)
            xx=(W-(bb[2]-bb[0]))//2
            d.text((xx,yy),line,font=hook_font,fill=(20,15,5,255))
            yy += line_h

    # Footer topic label, clear of the hook ribbon.
    footer_font = _font("Poppins-SemiBold.ttf", 38)
    footer = "BİLGİ DOZU  •  " + (tr_upper(kategori) if kategori else "GİZEMLİ TARİH")
    bb=d.textbbox((0,0),footer,font=footer_font)
    d.text(((W-(bb[2]-bb[0]))//2, H-112), footer, font=footer_font,
           fill=(255,255,255,245), stroke_width=2, stroke_fill=(0,0,0,210))

    tuval.convert("RGB").save(cikti, "JPEG", quality=92, subsampling=0, optimize=True, progressive=False)
    return cikti


def _sar(draw, metin: str, font, azami: int) -> list[str]:
    kelimeler = str(metin or "").split()
    satirlar, mevcut = [], ""
    for k in kelimeler:
        deneme = (mevcut + " " + k).strip()
        if draw.textbbox((0, 0), deneme, font=font)[2] <= azami or not mevcut:
            mevcut = deneme
        else:
            satirlar.append(mevcut)
            mevcut = k
    if mevcut:
        satirlar.append(mevcut)
    return satirlar


if __name__ == "__main__":
    import sys
    arka = sys.argv[1]
    cikti = sys.argv[2]
    kapak_uret(arka, cikti,
               satirlar=["PARMAK UCUN", "SUDA NEDEN", "BURUŞUR?"],
               kategori="İNSAN & BİLİM",
               alt_aciklama="Su emmiyoruz: sinir sistemin su altında tutuşu otomatik artırıyor.")
    print(cikti)
