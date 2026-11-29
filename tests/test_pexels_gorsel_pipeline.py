import atexit
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "motor"))

import gorsel_uret  # noqa: E402


def _import_uret_without_persisting_quota_counter():
    import uret
    try:
        import kota_sayac
        atexit.unregister(kota_sayac.yaz)
    except Exception:
        pass
    return uret


def _make_textured_photo(w=1200, h=1800, base_rgb=(145, 170, 190), bright_border=False) -> Image.Image:
    rng = np.random.default_rng(42)
    yy, xx = np.mgrid[0:h, 0:w]
    arr = np.zeros((h, w, 3), dtype=np.float32)
    arr[..., 0] = base_rgb[0] + 45.0 * np.sin(xx / 35.0) + rng.normal(0, 14, (h, w))
    arr[..., 1] = base_rgb[1] + 45.0 * np.cos(yy / 40.0) + rng.normal(0, 14, (h, w))
    arr[..., 2] = base_rgb[2] + 40.0 * np.sin((xx + yy) / 50.0) + rng.normal(0, 14, (h, w))
    if bright_border:
        arr[:140, :, :] = 250.0
        arr[-140:, :, :] = 250.0
        arr[:, :100, :] = 250.0
        arr[:, -100:, :] = 250.0
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.ellipse((w // 4, h // 4, 3 * w // 4, 3 * h // 4), outline=(220, 190, 110), width=6)
    return im


class PexelsGorselPipelineTests(unittest.TestCase):
    def test_vision_provider_filter_never_falls_back_to_unlisted_provider(self):
        env = {"GEMINI_API_KEY": "fixture", "GROQ_API_KEY": "fixture", "OPENROUTER_API_KEY": "fixture",
               "MOTOR_VISION_PROVIDERS": "openrouter"}
        with mock.patch.dict(os.environ, env):
            self.assertEqual([x[0] for x in gorsel_uret._vision_chain()], ["openrouter"])
        with mock.patch.dict(os.environ, {**env, "MOTOR_VISION_PROVIDERS": "unknown"}):
            self.assertEqual(gorsel_uret._vision_chain(), [])

    def test_openrouter_batches_never_invent_missing_scores(self):
        images = [{"index": i, "b64": "x"} for i in range(4)]
        def runner(_prompt, batch, *_args, **_kwargs):
            if batch[0]["index"] == 2:
                raise ValueError("invalid_score_payload")
            return {x["index"]: 0.8 for x in batch}, "test:free"
        with mock.patch.dict(os.environ, {"OPENROUTER_VISION_BATCH_SIZE": "2"}), \
             mock.patch.object(gorsel_uret, "_openai_vision_scores", side_effect=runner) as mocked:
            scores, model = gorsel_uret._openrouter_batched_scores("scene", images, ("test:free",), "fixture")
        self.assertEqual(scores, {0: 0.8, 1: 0.8})
        self.assertEqual(model, "test:free")
        self.assertEqual(mocked.call_count, 2)

    def test_controlled_exposure_keeps_all_quality_gates(self):
        im = _make_textured_photo(800, 1200, base_rgb=(83, 83, 83))
        corrected, reason, changed = gorsel_uret._kontrollu_pozlama(im)
        self.assertTrue(changed, reason)
        self.assertIsNotNone(corrected)
        self.assertEqual(gorsel_uret._ham_kusurlu_mu(corrected), (False, "ok"))
        very_dark = Image.new("RGB", (800, 1200), (20, 20, 20))
        self.assertIsNone(gorsel_uret._kontrollu_pozlama(very_dark)[0])
        cutout = _make_textured_photo(800, 1200, base_rgb=(83, 83, 83), bright_border=True)
        self.assertIsNone(gorsel_uret._kontrollu_pozlama(cutout)[0])

    def test_visual_search_prompt_keeps_topic_and_does_not_force_science(self):
        uret = _import_uret_without_persisting_quota_counter()
        with mock.patch.object(uret, "_llm_json", return_value={}) as llm:
            uret._gorsel_aramalari("Voynich Yazması", ["Yazısı bilinmeyen bir alfabedir."], {})
        prompt = llm.call_args.args[0]
        self.assertIn("Voynich Yazması", prompt)
        self.assertIn("sahne cümlesiyle doğrudan ilişkili", prompt)
        self.assertNotIn("SADECE gerçek bir fotoğrafçının kamerayla çekebileceği somut bilimsel", prompt)
        self.assertNotIn("İki sahnede aynı ana kelimeyi TEKRARLAMA", prompt)

    def test_judge_receives_topic_and_narration_not_search_query(self):
        with tempfile.TemporaryDirectory() as td, \
             mock.patch.dict(os.environ, {"MOTOR_VISUAL_QA_PASSED": "1", "PEXELS_API_KEY": "fixture",
                                          "PIXABAY_API_KEY": "", "CLOUDFLARE_API_TOKEN": "",
                                          "POLLINATIONS_API_KEY": ""}):
            hit = {"uid": "pexels:1", "id": 1, "type": "photo", "tags": "optical glass lens",
                   "indir_url": "https://images.pexels.com/photos/1/example.jpg",
                   "source_page_url": "https://www.pexels.com/photo/example-1/"}
            with mock.patch.object(gorsel_uret, "pexels_ara", return_value=[hit]), \
                 mock.patch.object(gorsel_uret, "_yeterince_uygun", return_value=True), \
                 mock.patch.object(gorsel_uret, "_indir", side_effect=self._fake_download), \
                 mock.patch.object(gorsel_uret, "_visual_text_scores", return_value=[None]) as judge:
                gorsel_uret.sahneler_icin_gorseller([{"konu": "Voynich Yazması",
                    "ses": "Bu kitap neden çözülemiyor?", "gorsel": "optical glass lens"}], Path(td))
            text = judge.call_args.args[0]
            self.assertIn("Voynich Yazması", text)
            self.assertIn("Bu kitap neden çözülemiyor?", text)
            self.assertNotIn("optical glass lens", text)

    def test_empty_visual_query_llm_uses_scene_specific_voynich_fallbacks(self):
        uret = _import_uret_without_persisting_quota_counter()
        scenes = [
            "Parşömen 1404 ile 1438 arasına tarihlendi.",
            "Kitapta bilinmeyen bir yazı sistemi var.",
            "Bitki çizimleriyle dolu sayfalar içeriyor.",
            "Gök cisimlerini gösteren şemalar bulunuyor.",
            "Yazının anlamı hâlâ çözülemedi.",
            "Eser yüzyıllardır araştırılıyor.",
            "Kitap Yale kütüphanesinde korunuyor.",
        ]
        with mock.patch.object(uret, "_llm_json", return_value={}):
            queries, fallbacks = uret._gorsel_aramalari("Voynich Yazması", scenes, {})
        self.assertEqual(len(queries), 7)
        self.assertTrue(all(q["ana"] and q["alternatif"] for q in queries))
        self.assertEqual(len({q["ana"] for q in queries}), 7)
        self.assertIn("Voynich manuscript", queries[0]["ana"])
        self.assertIn("botanical", queries[2]["ana"])
        self.assertEqual(len(fallbacks), 7)

    def test_visual_judge_retries_a_transient_timeout(self):
        import io
        import json

        response_body = {
            "candidates": [{"content": {"parts": [{"text": "{\"scores\":[0.91]}"}]}}]
        }
        response = io.BytesIO(json.dumps(response_body).encode("utf-8"))

        def fake_download(_url, path):
            Image.new("RGB", (64, 64), (35, 70, 95)).save(path, format="JPEG")

        candidate = {"preview_url": "https://images.example.test/candidate.jpg"}
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "fixture-key"}), \
             mock.patch.object(gorsel_uret, "_indir", side_effect=fake_download), \
             mock.patch("urllib.request.urlopen", side_effect=[TimeoutError("fixture timeout"), response]) as call, \
             mock.patch.object(gorsel_uret.time, "sleep") as sleep:
            scores = gorsel_uret._visual_text_scores("A pressure gauge.", [candidate])

        self.assertEqual(scores, [0.91])
        self.assertEqual(call.call_count, 2)
        sleep.assert_called_once_with(2.0)

    @staticmethod
    def _http_error(url, code, payload):
        import io
        import json
        import urllib.error
        return urllib.error.HTTPError(
            url, code, f"HTTP {code}", {}, io.BytesIO(json.dumps(payload).encode("utf-8")))

    @staticmethod
    def _fake_download(_url, path):
        Image.new("RGB", (64, 64), (35, 70, 95)).save(path, format="JPEG")

    VISION_ENV = {
        "GEMINI_API_KEY": "fixture-gemini",
        "GROQ_API_KEY": "fixture-groq",
        "OPENROUTER_API_KEY": "fixture-openrouter",
        "GEMINI_VISION_MODEL": "",
        "GROQ_VISION_MODEL": "",
        "OPENROUTER_VISION_MODEL": "",
    }

    def test_vision_chain_falls_through_429_and_403_without_retry(self):
        """Gemini 429 ve Groq 403'te aynı istek tekrarlanmaz; zincir doğrudan sıraya geçer."""
        import io
        import json

        candidate = {"preview_url": "https://images.example.test/candidate.jpg"}
        gemini_429 = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED",
                                "message": "Quota exceeded for generateContent"}}
        groq_403 = {"error": {"code": 403, "status": "FORBIDDEN",
                              "message": "model_permission_blocked_project"}}
        openrouter_ok = {"model": "google/gemma-4-26b-a4b-it:free",
                         "choices": [{"message": {"content": "{\"scores\":[0.87]}"}}]}
        responses = [
            self._http_error(
                "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent",
                429, gemini_429),
            self._http_error("https://api.groq.com/openai/v1/chat/completions", 403, groq_403),
            io.BytesIO(json.dumps(openrouter_ok).encode("utf-8")),
        ]
        attempts = []
        with mock.patch.dict(os.environ, self.VISION_ENV), \
             mock.patch.object(gorsel_uret, "_indir", side_effect=self._fake_download), \
             mock.patch("urllib.request.urlopen", side_effect=responses) as call:
            scores = gorsel_uret._visual_text_scores("A pressure gauge.", [candidate], attempts=attempts)

        self.assertEqual(scores, [0.87])
        # Sağlayıcı başına TEK deneme: 429/403 için retry yok.
        self.assertEqual(call.call_count, 3)
        self.assertEqual([a["provider"] for a in attempts], ["gemini", "groq", "openrouter"])
        self.assertEqual([a.get("http_status") for a in attempts], [429, 403, None])
        self.assertEqual([a["ok"] for a in attempts], [False, False, True])
        self.assertEqual(attempts[0]["model"], gorsel_uret.SEMANTIC_MODEL)
        self.assertEqual(attempts[1]["model"], gorsel_uret.DEFAULT_GROQ_VISION_MODEL)
        self.assertEqual(attempts[1]["image_limit"], gorsel_uret.GROQ_VISION_IMAGE_LIMIT)
        self.assertEqual(attempts[2]["model"], gorsel_uret.DEFAULT_OPENROUTER_VISION_MODEL)
        self.assertEqual(attempts[2]["scored"], 1)
        self.assertEqual(attempts[2]["served_model"], "google/gemma-4-26b-a4b-it:free")
        # Gönderilen görsel sayısı: Groq 3 ile sınırlı, OpenRouter adayın tamamı.
        self.assertLessEqual(attempts[1]["images_sent"], gorsel_uret.GROQ_VISION_IMAGE_LIMIT)
        self.assertEqual(attempts[1]["images_sent"], attempts[1]["images"])
        self.assertEqual(attempts[2]["images_sent"], 1)

        # OpenRouter isteği TÜMÜ :free model listesi taşır → ücretliye otomatik geçiş YOK.
        openrouter_body = json.loads(call.call_args_list[2].args[0].data.decode("utf-8"))
        self.assertEqual(openrouter_body["model"], gorsel_uret.DEFAULT_OPENROUTER_VISION_MODEL)
        self.assertEqual(openrouter_body["reasoning"], {"enabled": False})
        self.assertTrue(openrouter_body["models"])
        self.assertTrue(all(ad.endswith(":free") for ad in openrouter_body["models"]))
        self.assertEqual(openrouter_body["models"][0], gorsel_uret.DEFAULT_OPENROUTER_VISION_MODEL)
        # OpenRouter API üst sınırı: models dizisi en fazla 3 öğe (fazlası HTTP 400).
        self.assertLessEqual(len(openrouter_body["models"]), gorsel_uret.OPENROUTER_MODELS_MAX)
        self.assertLessEqual(gorsel_uret.OPENROUTER_MODELS_MAX, 3)
        # Groq'ta models (model fallback) yok; json modu açık.
        groq_body = json.loads(call.call_args_list[1].args[0].data.decode("utf-8"))
        self.assertNotIn("models", groq_body)
        self.assertEqual(groq_body["response_format"], {"type": "json_object"})
        # Teşhis kaydına hiçbir API anahtarı sızmaz.
        self.assertNotIn("fixture", json.dumps(attempts))

    def test_seven_scenes_run_exactly_one_batched_vision_call_each(self):
        """7 sahne x 2 sorgu x 2 sağlayıcı = 7 (sahne başına 1) Vision çağrısı."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "fixture.jpg"
            _make_textured_photo(1080, 1620).save(source, quality=90)

            hits_by_query = {}
            scene_inputs = []
            for scene_index in range(7):
                primary = f"pressure gauge dial {scene_index}"
                secondary = f"cabin window view {scene_index}"
                for query in (primary, secondary):
                    hits_by_query[query] = [{
                        "uid": f"pexels:{scene_index}:{query.replace(' ', '-')}",
                        "kaynak": "pexels", "id": scene_index,
                        "imageWidth": 1080, "imageHeight": 1620, "tags": query,
                        "type": "photo", "avg_color": "#334455",
                        "indir_url": f"https://images.pexels.com/photos/{scene_index}/original.jpg",
                        "preview_url": f"https://images.pexels.com/photos/{scene_index}/medium.jpg",
                        "source_page_url": f"https://www.pexels.com/photo/fixture-{scene_index}/",
                    }]
                scene_inputs.append({"gorsel_anahtar": primary, "gorsel": secondary,
                                     "ses": f"Sahne {scene_index} anlatımı."})

            def fake_search(query, _key, adet=8):
                return hits_by_query[query]

            staged_counts = []

            def fake_judge(_scene_text, candidates, attempts=None, **_kwargs):
                staged_counts.append(len(candidates))
                for candidate in candidates:
                    candidate["_score_origin"] = "live_gemini_vision"
                if isinstance(attempts, list):
                    attempts.append({"provider": "gemini", "model": gorsel_uret.SEMANTIC_MODEL,
                                     "images": len(candidates), "image_limit": None,
                                     "ok": True, "scored": len(candidates)})
                return [0.9] * len(candidates)

            def fake_download(_url, path):
                path.write_bytes(source.read_bytes())

            with mock.patch.dict(os.environ, {"MOTOR_VISUAL_QA_PASSED": "1", "PEXELS_API_KEY": "fixture",
                                              "PIXABAY_API_KEY": "fixture"}):
                with mock.patch.object(gorsel_uret, "pexels_ara", side_effect=fake_search), \
                     mock.patch.object(gorsel_uret, "pixabay_ara", side_effect=fake_search), \
                     mock.patch.object(gorsel_uret, "_visual_text_scores", side_effect=fake_judge) as judge, \
                     mock.patch.object(gorsel_uret, "_indir", side_effect=fake_download):
                    selected = gorsel_uret.sahneler_icin_gorseller(scene_inputs, root / "out")
                    report = __import__("json").loads(
                        (root / "out" / "gorsel_secim_raporu.json").read_text(encoding="utf-8"))

        self.assertEqual(len(selected), 7)
        self.assertEqual(judge.call_count, 7)
        # Tek çağrıya giren aday sayısı sahne bütçesini aşmaz.
        self.assertTrue(staged_counts)
        self.assertLessEqual(max(staged_counts), gorsel_uret.MAX_VISION_CANDIDATES_PER_SCENE)
        # Her sahne kendi Vision denemesini rapora yazar (sağlayıcı/model/durum).
        self.assertEqual(len(report["scenes"]), 7)
        for scene_report in report["scenes"]:
            attempts = scene_report["vision"]
            self.assertEqual(len(attempts), 1)
            self.assertEqual(attempts[0]["provider"], "gemini")
            self.assertTrue(attempts[0]["ok"])
            self.assertEqual(attempts[0]["scored"], attempts[0]["images"])
            # Tek çağrıdan çıkan skor seçime yetmeli (fail-closed değil, gerçek kazanım).
            self.assertIsNotNone(scene_report["selected"])
            self.assertEqual(scene_report["selected"]["score_origin"], "live_gemini_vision")

    def test_groq_vision_request_never_exceeds_three_images(self):
        """Groq isteği başına en fazla 3 görsel gönderilir (kod içinde uygulanır)."""
        import io
        import json

        candidates = [{"preview_url": f"https://images.example.test/{i}.jpg"} for i in range(6)]
        bodies = []

        def fake_urlopen(request, timeout=None):  # noqa: ARG001
            bodies.append(json.loads(request.data.decode("utf-8")))
            payload = {"choices": [{"message": {"content": "{\"scores\":[0.7,0.8,0.9]}"}}]}
            return io.BytesIO(json.dumps(payload).encode("utf-8"))

        attempts = []
        env = dict(self.VISION_ENV)
        env["GEMINI_API_KEY"] = ""
        env["OPENROUTER_API_KEY"] = ""
        with mock.patch.dict(os.environ, env), \
             mock.patch.object(gorsel_uret, "_indir", side_effect=self._fake_download), \
             mock.patch("urllib.request.urlopen", side_effect=fake_urlopen) as call:
            scores = gorsel_uret._visual_text_scores("A pressure gauge.", candidates, attempts=attempts)

        self.assertEqual(call.call_count, 1)
        self.assertEqual(len(bodies), 1)
        body = bodies[0]
        self.assertEqual(body["model"], gorsel_uret.DEFAULT_GROQ_VISION_MODEL)
        self.assertEqual(body["response_format"], {"type": "json_object"})
        image_parts = [part for message in body["messages"] for part in message["content"]
                       if part.get("type") == "image_url"]
        self.assertEqual(len(image_parts), 3)
        self.assertLessEqual(len(image_parts), gorsel_uret.GROQ_VISION_IMAGE_LIMIT)
        # Groq yalnızca ilk 3 adayı puanlar; kalan adaylar fail-closed None kalır.
        self.assertEqual(scores, [0.7, 0.8, 0.9, None, None, None])
        self.assertEqual(attempts[0]["provider"], "groq")
        self.assertEqual(attempts[0]["images"], 6)
        self.assertEqual(attempts[0]["images_sent"], gorsel_uret.GROQ_VISION_IMAGE_LIMIT)
        self.assertEqual(attempts[0]["image_limit"], gorsel_uret.GROQ_VISION_IMAGE_LIMIT)
        self.assertEqual(attempts[0]["scored"], 3)

    def test_openrouter_never_sends_a_paid_model_even_with_env_override(self):
        """Ücretli model verilse bile OpenRouter isteğine yalnızca :free modeller girer."""
        import io
        import json

        env = dict(self.VISION_ENV)
        env["GEMINI_API_KEY"] = ""
        env["GROQ_API_KEY"] = ""
        env["OPENROUTER_VISION_MODEL"] = "openai/gpt-4o"
        bodies = []

        def fake_urlopen(request, timeout=None):  # noqa: ARG001
            bodies.append(json.loads(request.data.decode("utf-8")))
            payload = {"model": "google/gemma-4-31b-it:free",
                       "choices": [{"message": {"content": "{\"scores\":[0.55]}"}}]}
            return io.BytesIO(json.dumps(payload).encode("utf-8"))

        with mock.patch.dict(os.environ, env), \
             mock.patch.object(gorsel_uret, "_indir", side_effect=self._fake_download), \
             mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            scores = gorsel_uret._visual_text_scores(
                "A pressure gauge.", [{"preview_url": "https://images.example.test/1.jpg"}])

        self.assertEqual(scores, [0.55])
        body = bodies[0]
        self.assertEqual(body["model"], gorsel_uret.DEFAULT_OPENROUTER_VISION_MODEL)
        self.assertNotIn("openai/gpt-4o", json.dumps(body))
        for ad in body.get("models", [body["model"]]):
            self.assertTrue(ad.endswith(":free"), ad)

    def test_openrouter_accepts_text_blocks_and_reports_empty_content_clearly(self):
        import io
        import json

        image = [{"index": 0, "b64": "ZmFrZQ=="}]
        structured = {
            "model": "google/gemma-4-31b-it:free",
            "choices": [{"finish_reason": "stop", "message": {
                "content": [{"type": "text", "text": json.dumps({"scores": [0.81]})}]
            }}],
        }
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(structured).encode())):
            scores, served = gorsel_uret._openai_vision_scores(
                "score image", image, "google/gemma-4-31b-it:free",
                "https://openrouter.ai/api/v1/chat/completions", "fixture",
                models=("google/gemma-4-31b-it:free",))
        self.assertEqual(scores, {0: 0.81})
        self.assertEqual(served, "google/gemma-4-31b-it:free")

        empty = {
            "model": "nvidia/nemotron-3.5-super-vl:free",
            "choices": [{"finish_reason": "length", "message": {
                "content": None, "reasoning": "internal reasoning must not be parsed as scores"
            }}],
        }
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(empty).encode())):
            with self.assertRaisesRegex(ValueError, "empty_model_content:no_text_content;finish_reason=length"):
                gorsel_uret._openai_vision_scores(
                    "score image", image, "nvidia/nemotron-3.5-super-vl:free",
                    "https://openrouter.ai/api/v1/chat/completions", "fixture",
                    models=("nvidia/nemotron-3.5-super-vl:free",))

    def test_scene_own_query_always_precedes_shorter_fallbacks(self):
        adaylar = gorsel_uret._sorgu_adaylari(
            {"gorsel": "retina cell microscope", "gorsel_anahtar": "retina cell microscope"},
            yedek=["mobile phone", "human eye"],
            ana_konu="smartphone glowing screen",
            sahne_sirasi=2,
        )
        self.assertEqual(adaylar, ["retina cell microscope"])
        self.assertNotIn("mobile phone", adaylar)
        self.assertNotIn("human eye", adaylar)  # unrelated supplied fallback is never used

    def test_slug_extraction_and_scoring(self):
        slug = gorsel_uret._pexels_slug_kelimeler(
            "https://www.pexels.com/photo/close-up-of-water-droplets-on-glass-1234567/"
        )
        self.assertEqual(slug, "close up of water droplets on glass")

        pexels_hit = {
            "uid": "pexels:101",
            "kaynak": "pexels",
            "id": 101,
            "imageWidth": 2000,
            "imageHeight": 3000,
            "tags": "Close up of water droplets on dark glass",
            "type": "photo",
            "avg_color": "#1E2D3B",
            "likes": 120,
            "downloads": 4000,
        }
        white_cutout = dict(
            pexels_hit,
            uid="pexels:102",
            id=102,
            tags="Water droplet isolated on white background",
            avg_color="#FAFAFA",
        )
        self.assertTrue(gorsel_uret._yeterince_uygun(pexels_hit, "water droplet", "water droplet", gevsek=False))
        self.assertFalse(gorsel_uret._yeterince_uygun(white_cutout, "water droplet", "water droplet", gevsek=False))

    def test_anti_raw_pixel_guard_filters_white_studio_dark_and_accepts_textured(self):
        clean_im = _make_textured_photo(1080, 1620, base_rgb=(150, 170, 190), bright_border=False)
        bad_im = _make_textured_photo(1080, 1620, base_rgb=(120, 120, 120), bright_border=True)
        dark_im = _make_textured_photo(1080, 1620, base_rgb=(12, 18, 25), bright_border=False)

        kusur_clean, neden_clean = gorsel_uret._ham_kusurlu_mu(clean_im)
        kusur_bad, neden_bad = gorsel_uret._ham_kusurlu_mu(bad_im)
        kusur_dark, neden_dark = gorsel_uret._ham_kusurlu_mu(dark_im)
        self.assertFalse(kusur_clean, neden_clean)
        self.assertTrue(kusur_bad)
        self.assertIn("beyaz_studyo_kesim", neden_bad)
        self.assertTrue(kusur_dark)
        self.assertIn("karanlik_gorsel", neden_dark)

    def test_live_gemini_score_gate_rejects_absent_invalid_and_wrong_origin(self):
        self.assertTrue(gorsel_uret._record_score_passes({
            "score_origin": "live_gemini_vision", "semantic_similarity": 0.62,
        }))
        self.assertTrue(gorsel_uret._record_score_passes({
            "score_origin": "live_groq_qwen3.8_vision", "semantic_similarity": 0.62,
        }))
        for record in (
            {"score_origin": "live_gemini_vision", "semantic_similarity": 0.6199},
            {"score_origin": "live_gemini_vision", "semantic_similarity": float("nan")},
            {"score_origin": "live_gemini_vision", "semantic_similarity": None},
            {"score_origin": "pexels_metadata_overlap_proxy", "semantic_similarity": 0.99},
        ):
            with self.subTest(record=record):
                self.assertFalse(gorsel_uret._record_score_passes(record))

    def test_dikey_kirp_and_sinematik_isle_tame_bright_raw_photo(self):
        # Parlak gündüz fotoğrafı bile koyu-sinematik pozlamaya çekilmeli
        bright_im = _make_textured_photo(1920, 1080, base_rgb=(175, 182, 188), bright_border=False)
        kirpilmis = gorsel_uret.dikey_kirp(bright_im)
        self.assertEqual(kirpilmis.size, gorsel_uret.HEDEF)

        islenmis = gorsel_uret.sinematik_isle(kirpilmis, tohum=20261101)
        self.assertEqual(islenmis.size, gorsel_uret.HEDEF)
        raw_luma = float(np.asarray(bright_im, dtype=np.float32).mean() / 255.0)
        out_luma = float(np.asarray(islenmis, dtype=np.float32).mean() / 255.0)
        self.assertLess(out_luma, raw_luma - 0.12)

    def test_sahneler_icin_gorseller_prefers_pexels_and_skips_raw_cutout(self):
        with tempfile.TemporaryDirectory() as td:
            hedef = Path(td)
            white_jpg = hedef / "src_white.jpg"
            clean_jpg = hedef / "src_clean.jpg"
            _make_textured_photo(1080, 1620, bright_border=True).save(white_jpg, quality=92)
            _make_textured_photo(1080, 1620, bright_border=False).save(clean_jpg, quality=92)

            sahte_pexels = [
                {
                    "uid": "pexels:1",
                    "kaynak": "pexels",
                    "id": 1,
                    "imageWidth": 1080,
                    "imageHeight": 1620,
                    "tags": "human hand fingers dark lighting",
                    "type": "photo",
                    "avg_color": "#334455",
                    "likes": 120,
                    "downloads": 4000,
                    "indir_url": "https://images.pexels.com/photos/1/white.jpg",
                    "preview_url": "https://images.pexels.com/photos/1/white.jpg",
                    "source_page_url": "https://www.pexels.com/photo/white-cutout-1/",
                },
                {
                    "uid": "pexels:2",
                    "kaynak": "pexels",
                    "id": 2,
                    "imageWidth": 1080,
                    "imageHeight": 1620,
                    "tags": "human hand palm macro photography",
                    "type": "photo",
                    "avg_color": "#223344",
                    "likes": 120,
                    "downloads": 4000,
                    "indir_url": "https://images.pexels.com/photos/2/clean.jpg",
                    "preview_url": "https://images.pexels.com/photos/2/clean.jpg",
                    "source_page_url": "https://www.pexels.com/photo/clean-photo-2/",
                },
            ]

            def sahte_indir(url: str, yol: Path):
                kaynak_dosya = white_jpg if "white" in url else clean_jpg
                yol.write_bytes(kaynak_dosya.read_bytes())

            def sahte_judge(_scene_text, adaylar, **_kwargs):
                # Fail-closed kapısı gerçek Vision kökeni ister; mock da kökeni bildirmeli.
                for aday in adaylar:
                    aday["_score_origin"] = "live_gemini_vision"
                return [0.66, 0.84]

            with mock.patch.dict(os.environ, {"PEXELS_API_KEY": "test_pexels", "PIXABAY_API_KEY": "test_pixabay",
                                              "MOTOR_VISUAL_QA_PASSED": "1"}):
                with mock.patch.object(gorsel_uret, "pexels_ara", return_value=sahte_pexels) as m_pex, \
                     mock.patch.object(gorsel_uret, "pixabay_ara", return_value=[]) as m_pix, \
                     mock.patch.object(gorsel_uret, "_visual_text_scores", side_effect=sahte_judge), \
                     mock.patch.object(gorsel_uret, "_indir", side_effect=sahte_indir):
                    cikti = gorsel_uret.sahneler_icin_gorseller(
                        [{"gorsel": "human hand", "gorsel_anahtar": "human hand", "ses": "Test"}],
                        hedef / "out",
                    )
                    self.assertEqual(len(cikti), 1)
                    self.assertTrue(cikti[0].exists())
                    # Puanlama sahne başına tek çağrıda toplanır; tüm stok sağlayıcıları
                    # aynı oturumda taranır (Pixabay dahil).
                    m_pex.assert_called()
                    m_pix.assert_called()


    def test_fixed_semantic_regressions_reject_mismatches_and_accept_gauge(self):
        # Scores stand for the deterministic vision-judge fixtures; the image bytes are
        # passed to the judge in production, while this test isolates the fixed threshold gate.
        cases = [
            ("camcı", "sifon", 0.12, False),
            ("motosiklet kadranı", "fizik kanunu", 0.09, False),
            ("sokak satıcıları", "pompa", 0.14, False),
            ("çamurlu su", "vakum hattı", 0.18, False),
            ("süt tankı", "yarım saniye", 0.11, False),
            ("manometre", "basınç", 0.76, True),
        ]
        for visual, scene, score, expected in cases:
            with self.subTest(visual=visual, scene=scene):
                self.assertEqual(gorsel_uret.semantic_score_passes(score), expected)

    def test_all_requested_bad_good_pairs_run_through_selection_gate(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "fixture.jpg"
            _make_textured_photo(1080, 1620).save(source, quality=90)
            pairs = [
                ("glassblower workshop", "toilet siphon flush", 0.08),
                ("motorcycle dashboard speedometer", "law of physics", 0.10),
                ("street vendors carrying bags", "water pump pressure", 0.13),
                ("muddy water", "vacuum line pressure", 0.16),
                ("milk tanker", "half a second flush", 0.12),
                ("pressure gauge manometer", "cabin pressure reading", 0.78),
            ]
            hits = {}
            score_by_scene = {scene: score for _, scene, score in pairs}
            for index, (tags, scene, _) in enumerate(pairs, 1):
                query = f"fixture query {index}"
                hits[query] = [{
                    "uid": f"pexels:{index}", "kaynak": "pexels", "id": index,
                    "imageWidth": 1080, "imageHeight": 1620, "tags": tags,
                    "type": "photo", "avg_color": "#334455",
                    "indir_url": f"https://images.pexels.com/photos/{index}/original.jpg",
                    "preview_url": f"https://images.pexels.com/photos/{index}/medium.jpg",
                    "source_page_url": f"https://www.pexels.com/photo/fixture-{index}/",
                }]
            def fake_search(query, key, adet=8):
                return hits[query]
            def fake_judge(scene_text, candidates, **_kwargs):
                matched_scene = next((scene for scene in score_by_scene if scene in scene_text), None)
                if matched_scene is None:
                    raise AssertionError(f"Scene text did not include any fixture narration: {scene_text!r}")
                # Fail-closed kapısı gerçek Vision kökeni ister; mock da kökeni bildirmeli.
                for candidate in candidates:
                    candidate["_score_origin"] = "live_gemini_vision"
                return [score_by_scene[matched_scene]] * len(candidates)
            def fake_download(url, path):
                path.write_bytes(source.read_bytes())
            scene_inputs = [{"gorsel": f"fixture query {i}", "ses": scene}
                            for i, (_, scene, _) in enumerate(pairs, 1)]
            with mock.patch.dict(os.environ, {"MOTOR_VISUAL_QA_PASSED": "1", "PEXELS_API_KEY": "fixture"}):
                with mock.patch.object(gorsel_uret, "pexels_ara", side_effect=fake_search), \
                     mock.patch.object(gorsel_uret, "_visual_text_scores", side_effect=fake_judge) as judge, \
                     mock.patch.object(gorsel_uret, "_indir", side_effect=fake_download):
                    selected = gorsel_uret.sahneler_icin_gorseller(scene_inputs, root / "out")
            self.assertEqual(selected[:5], [None] * 5)
            self.assertIsNotNone(selected[5])
            # Sahne başına en fazla TEK toplu Vision çağrısı (kota üst sınırı).
            self.assertLessEqual(judge.call_count, len(scene_inputs))
            # Yerel meta veri filresine takılan aday, çağrı bütçesini boşa harcamaz.
            report = __import__("json").loads(
                (root / "out" / "gorsel_secim_raporu.json").read_text(encoding="utf-8"))
            scene_two = report["scenes"][1]
            self.assertEqual(scene_two["selected"], None)
            self.assertEqual(
                scene_two["queries"][0]["provider_results"][0]["candidates"][0]["rejection_reason"],
                "provider_metadata_or_photo_quality_filter",
            )

    def test_no_scene_specific_query_produces_plain_scene_and_archived_json(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {"MOTOR_VISUAL_QA_PASSED": "1"}):
            root = Path(td)
            result = gorsel_uret.sahneler_icin_gorseller([{"ses": "Vakum hattı basıncı."}], root)
            self.assertEqual(result, [None])
            report = __import__("json").loads((root / "gorsel_secim_raporu.json").read_text(encoding="utf-8"))
            self.assertEqual(report["scenes"][0]["selected"], None)
            self.assertEqual(report["scenes"][0]["fallback"], "plain_background")
            self.assertEqual(report["scenes"][0]["queries"], [])

    def test_empty_query_plan_uses_topic_specific_fallback_not_generic_science(self):
        uret = _import_uret_without_persisting_quota_counter()
        with mock.patch.object(uret, "_llm_json", return_value={}):
            searches, backups = uret._gorsel_aramalari("uçak tuvaleti", ["Vakum hattı."], {})
        self.assertEqual(len(searches), 1)
        self.assertIn("uçak tuvaleti", searches[0]["ana"])
        self.assertIn("Vakum", searches[0]["ana"])
        self.assertNotIn("science", searches[0]["ana"].casefold())
        self.assertEqual(len(backups), 1)

    def test_visual_generation_is_locked_without_green_test_gate(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {"MOTOR_VISUAL_QA_PASSED": "0"}):
            with self.assertRaises(SystemExit):
                gorsel_uret.sahneler_icin_gorseller([{"gorsel": "pressure gauge", "ses": "pressure"}], Path(td))

    def test_every_returned_candidate_is_semantically_scored_and_full_urls_are_logged(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            img = _make_textured_photo(1080, 1620)
            source = root / "candidate.jpg"
            img.save(source, quality=90)
            hit = {
                "uid": "pexels:777", "kaynak": "pexels", "id": 777,
                "imageWidth": 1080, "imageHeight": 1620,
                "tags": "pressure gauge instrument", "type": "photo", "avg_color": "#334455",
                "indir_url": "https://images.pexels.com/photos/777/original.jpg",
                "preview_url": "https://images.pexels.com/photos/777/medium.jpg",
                "source_page_url": "https://www.pexels.com/photo/pressure-gauge-777/",
            }
            def fake_download(url, path):
                path.write_bytes(source.read_bytes())
            def fake_judge(_scene_text, candidates, **_kwargs):
                # Fail-closed kapı yalnızca canlı Vision kökenini kabul eder.
                for candidate in candidates:
                    candidate["_score_origin"] = "live_gemini_vision"
                return [0.79] * len(candidates)
            with mock.patch.dict(os.environ, {"MOTOR_VISUAL_QA_PASSED": "1", "PEXELS_API_KEY": "test"}):
                with mock.patch.object(gorsel_uret, "pexels_ara", return_value=[hit]), \
                     mock.patch.object(gorsel_uret, "_visual_text_scores", side_effect=fake_judge) as judge, \
                     mock.patch.object(gorsel_uret, "_indir", side_effect=fake_download):
                    selected = gorsel_uret.sahneler_icin_gorseller(
                        [{"gorsel": "pressure gauge", "ses": "A manometer measures pressure."}], root / "out")
            self.assertTrue(selected[0] and selected[0].exists())
            judge.assert_called_once()
            import json
            report = json.loads((root / "out" / "gorsel_secim_raporu.json").read_text(encoding="utf-8"))
            choice = report["scenes"][0]["selected"]
            self.assertEqual(choice["provider"], "pexels")
            self.assertEqual(choice["image_url"], hit["indir_url"])
            self.assertEqual(choice["source_page_url"], hit["source_page_url"])
            self.assertEqual(choice["semantic_similarity"], 0.79)

    def test_provider_source_url_must_match_provider_host(self):
        self.assertTrue(gorsel_uret._provider_page_url_ok("pexels", "https://www.pexels.com/photo/a/"))
        self.assertFalse(gorsel_uret._provider_page_url_ok("pexels", "https://notpexels.com/photo/a/"))
        self.assertTrue(gorsel_uret._provider_page_url_ok("pixabay", "https://pixabay.com/photos/a-1/"))
        self.assertFalse(gorsel_uret._provider_page_url_ok("pixabay", "http://pixabay.com/photos/a-1/"))

    def test_unverified_nasa_boeing_source_name_is_suppressed_with_warning(self):
        import uret
        from unittest import mock
        with mock.patch("builtins.print") as log:
            self.assertEqual(uret._kaynak_temizle("", kaynaksiz_etiket="NASA + Boeing Technical Reports"), "")
        self.assertTrue(any("UYARI (kaynak doğrulama)" in str(c.args[0]) for c in log.call_args_list))

    def test_reachable_allowlisted_source_url_can_be_used(self):
        uret = _import_uret_without_persisting_quota_counter()
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def geturl(self): return "https://ntrs.nasa.gov/citations/12345"
        with mock.patch("urllib.request.urlopen", return_value=Response()):
            self.assertEqual(uret._kaynak_temizle("https://ntrs.nasa.gov/citations/12345"),
                             "https://ntrs.nasa.gov/citations/12345")

    def test_source_and_visual_note_defaults_are_blank(self):
        import inspect
        import shorts_pipeline
        params = inspect.signature(shorts_pipeline.build_static_overlay).parameters
        self.assertEqual(params["note1_txt"].default, "")
        self.assertEqual(params["note2_txt"].default, "")
        self.assertEqual(shorts_pipeline._verified_source_url_format("https://ntrs.nasa.gov/citations/123"),
                         "https://ntrs.nasa.gov/citations/123")
        self.assertEqual(shorts_pipeline._verified_source_url_format("https://fake-nasa.gov/source"), "")
        self.assertEqual(shorts_pipeline._verified_source_url_format("NASA + Boeing Technical Reports"), "")


if __name__ == "__main__":
    unittest.main()
