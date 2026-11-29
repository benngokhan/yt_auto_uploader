"""Tek sahnenin Vision zincirini (Gemini -> Groq -> OpenRouter) GERÇEK API ile sınar.

Bu betik yalnızca GÖRSEL adımını çalıştırır:
    * Charon seslendirmesi (motor/tts.py) ÇAĞRILMAZ,
    * video montajı / render (motor/render_engine.py, build_shorts_video.py) ÇAĞRILMAZ,
    * kapak, YouTube/Drive/Telegram yüklemesi YOKTUR.

Çıktı: konsol tablosu + kanıt JSON. Hiçbir API anahtarı/secret değeri yazılmaz; yalnızca
secret'ın ADI (var/yok), sağlayıcı, model, HTTP durumu ve skorlanan aday sayısı görünür.

Çıkış kodları:
    0 = görsel seçildi (Vision + piksel kapıları geçti)
    1 = fail-closed: görsel SEÇİLEMEDİ (üretim de bu durumda düz zemine düşerdi)
    2 = yapılandırma hatası (kapı anahtarı yok / secret eksik)
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOTOR = ROOT / "motor"
if str(MOTOR) not in sys.path:
    sys.path.insert(0, str(MOTOR))

import gorsel_uret as visual  # noqa: E402

# Sırlar yalnızca ADI ile raporlanır; değerleri hiçbir yerde yazılmaz.
SECRET_ADLARI = (
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "OPENROUTER_API_KEY",
    "CLOUDFLARE_ACCOUNT_ID",
    "CLOUDFLARE_API_TOKEN",
    "POLLINATIONS_API_KEY",
    "PEXELS_API_KEY",
    "PIXABAY_API_KEY",
)

SAHNE_VARSAYILAN = {
    "gorsel_anahtar": "pressure gauge cockpit instrument",
    "gorsel": "aircraft cabin window clouds above the wing",
    "ses": ("Kabin gösterge panelindeki basınç göstergesi, kabine giren havanın "
            "dengesini saniyeler içinde ölçer."),
}


def _secret_var_mi(ad: str) -> bool:
    return bool((os.getenv(ad) or "").strip())


def _satir(hucreler: list[str], genislikler: list[int]) -> str:
    return " | ".join(str(h).ljust(g)[:g] for h, g in zip(hucreler, genislikler))


def _zincir_ozeti() -> str:
    """Kurulu Vision zincirini (sağlayıcı/model) anahtar değeri olmadan yazar."""
    parcalar = []
    for ad, model, _runner in visual._vision_chain():
        if ad == "groq":
            ek = f" (<= {visual.GROQ_VISION_IMAGE_LIMIT} gorsel)"
        elif ad == "openrouter":
            ek = f" (+{max(len(visual.OPENROUTER_VISION_MODELS) - 1, 0)} ucretsiz yedek)"
        else:
            ek = ""
        parcalar.append(f"{ad}/{model}{ek}")
    return " -> ".join(parcalar) or "KURULU VISION SAGLAYICISI YOK"


def _sahne_kur(env_ad: str, varsayilan: str) -> str:
    deger = " ".join(str(os.getenv(env_ad) or "").split())
    return deger or varsayilan


def main() -> int:
    if os.getenv("MOTOR_VISUAL_QA_PASSED") != "1":
        print("[vision-kontrol] MOTOR_VISUAL_QA_PASSED=1 DEGIL.")
        print("[vision-kontrol] Once tests/test_pexels_gorsel_pipeline.py regresyon kapisini gecirin.")
        return 2

    saglayicilar = {ad: _secret_var_mi(ad) for ad in SECRET_ADLARI}
    print("[vision-kontrol] secret varligi (yalnizca ad):")
    for ad, var in saglayicilar.items():
        print(f"  {'VAR ' if var else 'YOK '} {ad}")

    if not saglayicilar["PEXELS_API_KEY"] and not saglayicilar["PIXABAY_API_KEY"]:
        print("[vision-kontrol] stok saglayici secret'i yok; yalnizca AI adaylari denenir.")

    print(f"[vision-kontrol] zincir: {_zincir_ozeti()}")

    sahne = {
        "gorsel_anahtar": _sahne_kur("SAHNE_GORSEL_ANAHTAR", SAHNE_VARSAYILAN["gorsel_anahtar"]),
        "gorsel": _sahne_kur("SAHNE_GORSEL", SAHNE_VARSAYILAN["gorsel"]),
        "ses": _sahne_kur("SAHNE_METNI", SAHNE_VARSAYILAN["ses"]),
        "konu": str(os.getenv("SAHNE_KONU") or "").strip(),
    }
    print(f"[vision-kontrol] sorgular: {sahne['gorsel_anahtar']!r} + {sahne['gorsel']!r}")

    klasor = Path(os.getenv("VISION_KONTROL_DIR") or (ROOT / "motor" / "cikti_vision_kontrol" / "sahne_01"))
    klasor.mkdir(parents=True, exist_ok=True)

    yollar = visual.sahneler_icin_gorseller([sahne], klasor)
    secilen = yollar[0] if yollar else None

    rapor_yolu = klasor / "gorsel_secim_raporu.json"
    rapor = json.loads(rapor_yolu.read_text(encoding="utf-8")) if rapor_yolu.exists() else {"scenes": []}
    sahne_rapor = (rapor.get("scenes") or [{}])[0]

    # --- Vision deneme tablosu: saglayici / model / HTTP durumu / skorlanan aday --------
    denemeler = sahne_rapor.get("vision") or []
    print("\n[vision] denemeler (sahne basina tek toplu cagri)")
    if not denemeler:
        print("  (kayit yok: aday toplanamadi ya da Vision cagrisi yapilmadi)")
    else:
        genislikler = [3, 46, 6, 6, 9, 9, 30]
        print("  " + _satir(["#", "saglayici/model", "http", "aday", "gonderilen", "skorlanan", "sonuc"], genislikler))
        print("  " + "-" * (sum(genislikler) + 3 * (len(genislikler) - 1)))
        for i, deneme in enumerate(denemeler, start=1):
            sonuc = "OK" if deneme.get("ok") else str(deneme.get("error") or deneme.get("limit_source")
                                                      or deneme.get("status") or "HATA")
            model_etiketi = f"{deneme.get('provider', '?')}/{deneme.get('model', '?')}"
            if deneme.get("served_model"):
                model_etiketi += f"->{deneme['served_model']}"
            print("  " + _satir([
                str(i),
                model_etiketi,
                str(deneme.get("http_status") or "-"),
                str(deneme.get("images") or 0),
                str(deneme.get("images_sent") or deneme.get("images") or 0),
                str(deneme.get("scored") or 0),
                sonuc,
            ], genislikler))
            if deneme.get("rate_limit"):
                print("      rate-limit: " + json.dumps(deneme["rate_limit"], ensure_ascii=False))

    # --- Aday tablosu: ret nedenleri + skor + koken ------------------------------------
    adaylar = [kayit for sorgu in sahne_rapor.get("queries", [])
               for sonuc in sorgu.get("provider_results", [])
               for kayit in sonuc.get("candidates", [])]
    print(f"\n[adaylar] toplam {len(adaylar)} aday toplandi")
    if adaylar:
        genislikler = [10, 44, 8, 7, 44, 8]
        print("  " + _satir(["saglayici", "sorgu", "skor", "koken", "ret_nedeni", "secildi"], genislikler))
        print("  " + "-" * (sum(genislikler) + 3 * (len(genislikler) - 1)))
        for kayit in adaylar:
            print("  " + _satir([
                str(kayit.get("provider") or "-"),
                str(kayit.get("search_query") or "-"),
                "-" if kayit.get("semantic_similarity") is None else str(kayit.get("semantic_similarity")),
                str(kayit.get("score_origin") or "-"),
                str(kayit.get("rejection_reason") or "-"),
                "EVET" if kayit.get("selected") else "hayir",
            ], genislikler))

    ret_nedenleri: dict[str, int] = {}
    for kayit in adaylar:
        neden = str(kayit.get("rejection_reason") or "secildi_veya_uygun")
        ret_nedenleri[neden] = ret_nedenleri.get(neden, 0) + 1
    print("\n[ozet] ret nedenleri: " + json.dumps(ret_nedenleri, ensure_ascii=False, sort_keys=True))

    secim = sahne_rapor.get("selected")
    if secim:
        print("\n[sonuc] SECILDI")
        print(f"  saglayici : {secim.get('provider')}")
        print(f"  koken     : {secim.get('score_origin')}")
        print(f"  skor      : {secim.get('semantic_similarity')} (esik {visual.SEMANTIC_THRESHOLD})")
        print(f"  parlaklik : {secim.get('average_brightness')}")
        print(f"  kaynak    : {secim.get('source_page_url')}")
        print(f"  dosya     : {secim.get('local_path') or (str(secilen) if secilen else '-')}")
        hedef = secim.get("local_path") or ""
        if hedef and Path(hedef).exists():
            boyut = Path(hedef).stat().st_size
            print(f"  boyut     : {boyut} bayt")
    else:
        print("\n[sonuc] SECILEMEDI (fail-closed): " + str(sahne_rapor.get("fallback_reason") or "-"))

    sonuc = {
        "vision_chain": _zincir_ozeti(),
        "secret_varligi": saglayicilar,
        "sahne": {k: sahne[k] for k in ("gorsel_anahtar", "gorsel")},
        "vision_denemeleri": denemeler,
        "aday_sayisi": len(adaylar),
        "ret_nedenleri": ret_nedenleri,
        "secildi": bool(secim),
        "secim": secim,
    }
    metin = json.dumps(sonuc, ensure_ascii=False, indent=2)
    (klasor / "vision_kontrol_sonucu.json").write_text(metin + "\n", encoding="utf-8")
    dis = Path(os.getenv("GITHUB_WORKSPACE", ".")) / "vision_kontrol_sonucu.json"
    try:
        dis.write_text(metin + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"[vision-kontrol] kopya JSON yazilamadi: {type(exc).__name__}")

    return 0 if secim else 1


if __name__ == "__main__":
    raise SystemExit(main())
