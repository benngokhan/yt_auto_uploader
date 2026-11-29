"""Offline orchestration tests: NO video encoding or external provider calls."""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest import mock
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'motor'))
import boston_otomatik as auto
import voynich_boston as voynich
from boston_auto import boston206 as auto_renderer
from boston_charon import boston206 as charon_renderer
import boston206 as original


def make_plan():
    return {'topic':'Voynich Yazması',
            'source':{'label':'Yale Beinecke','url':'https://beinecke.library.yale.edu/beinecke/collections/beinecke-cipher-voynich-manuscript','reviewed_by':'editor'},
            'design':{'cover_title':['VOYNİCH','YAZMASI'],'cover_category':'GİZEMLİ TARİH','cover_subtitle':'Okunamayan kitap'},
            'scenes':[{'narration':line,'visual_query':f'Voynich manuscript scene {i}',
                       'visual_alternative':f'medieval manuscript scene {i}'}
                      for i,line in enumerate(voynich.LINES[:8],1)]}


def fake_visual_generation(scenes, folder, **kwargs):
    folder=Path(folder);folder.mkdir();paths=[];rows=[]
    for i in range(1,9):
        p=folder/f'sahne_{i:02}.png';Image.new('RGB',(15,25),(i*20,30,40)).save(p);paths.append(p)
        rows.append({'selected':{'provider':'pexels','score_origin':'live_groq_qwen3.8_vision',
                 'semantic_similarity':.8,'vision_original_sha256':'a'*64,
                 'render_image_sha256':auto.sha(p),'source_page_url':'https://www.pexels.com/photo/test/'}})
    (folder/'gorsel_secim_raporu.json').write_text(json.dumps({'scenes':rows}))
    return paths

class TestBostonAuto(unittest.TestCase):
    def test_all_three_distinct_locks_remain_intact(self):
        self.assertEqual(original.verify_template_lock()['version'],'boston-v1-206.2')
        self.assertEqual(charon_renderer.verify_template_lock()['version'],'boston-v1-206.2-charon-draft')
        self.assertEqual(auto_renderer.verify_template_lock()['version'],'boston-v1-206.2-auto-draft')

    def test_plan_is_topic_specific_and_cta_appended_once(self):
        lines,visuals=auto.validate_plan(make_plan())
        self.assertEqual(len(lines),9);self.assertEqual(lines[-1],auto.CTA)
        self.assertEqual(sum(auto.CTA in x for x in lines),1)
        self.assertTrue(all('Voynich' in x['konu'] for x in visuals))
        self.assertTrue(all(s['ses']==line for s,line in zip(visuals,lines)))

    def test_broken_plan_fails_before_provider_call(self):
        for mutate in [lambda x:x.update(scenes=x['scenes'][:7]),
                       lambda x:x['source'].update(reviewed_by='ai'),
                       lambda x:x['source'].update(url='http://invalid'),
                       lambda x:x['scenes'][0].update(narration=auto.CTA),
                       lambda x:x['scenes'][1].update(narration=x['scenes'][0]['narration'])]:
            p=make_plan();mutate(p)
            with self.subTest(p=p),self.assertRaises(ValueError):auto.validate_plan(p)

    def test_opt_in_is_required_before_directory_and_network(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'plan.json';p.write_text(json.dumps(make_plan()),encoding='utf8');out=Path(d)/'out'
            with mock.patch('urllib.request.urlopen',side_effect=AssertionError('unexpected network')):
                with self.assertRaisesRegex(ValueError,'çağrıları kapalı'):auto.run(p,out)
            self.assertFalse(out.exists())

    def test_qc_gate_cannot_be_self_approved(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'plan.json';p.write_text(json.dumps(make_plan()),encoding='utf8');out=Path(d)/'out'
            with mock.patch.dict(os.environ,{'MOTOR_VISUAL_QA_PASSED':'0'}):
                with self.assertRaisesRegex(ValueError,'testleri geçmeden'):auto.run(p,out,allow_provider_calls=True)
            self.assertFalse(out.exists())

    def test_visual_failure_never_calls_tts(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'plan.json';p.write_text(json.dumps(make_plan()),encoding='utf8');out=Path(d)/'out'
            def bad_visuals(scenes,folder,**kwargs):
                folder.mkdir(); (folder/'gorsel_secim_raporu.json').write_text(json.dumps({'scenes':[{}]*8}));return [None]*8
            tts=types.SimpleNamespace(uret=mock.Mock(side_effect=AssertionError('paid call')))
            with mock.patch.dict(os.environ,{'MOTOR_VISUAL_QA_PASSED':'1'}), \
                 mock.patch.dict(sys.modules,{'gorsel_uret':types.SimpleNamespace(sahneler_icin_gorseller=bad_visuals),'tts':tts}), \
                 mock.patch.object(auto,'_preflight_speech_model'):
                with self.assertRaisesRegex(ValueError,'değerlendirmesi yok'):auto.run(p,out,allow_provider_calls=True)
            tts.uret.assert_not_called()
            self.assertEqual(json.loads((out/'islem.json').read_text())['state'],'failed')
            self.assertFalse((out/'video_cikti').exists())

    def test_unavailable_speech_checker_fails_before_any_provider(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'plan.json';p.write_text(json.dumps(make_plan()),encoding='utf8');out=Path(d)/'out'
            fake_vis=types.SimpleNamespace(sahneler_icin_gorseller=mock.Mock())
            with mock.patch.dict(os.environ,{'MOTOR_VISUAL_QA_PASSED':'1'}), \
                 mock.patch.dict(sys.modules,{'gorsel_uret':fake_vis}), \
                 mock.patch.object(auto,'_preflight_speech_model',side_effect=RuntimeError('model offline')):
                with self.assertRaisesRegex(RuntimeError,'model offline'):auto.run(p,out,allow_provider_calls=True)
            fake_vis.sahneler_icin_gorseller.assert_not_called()
            self.assertEqual(json.loads((out/'islem.json').read_text())['state'],'failed')

    def test_visual_hashes_and_duplicates_are_checked(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);paths=fake_visual_generation([{}]*8,root/'gorsel');report=root/'gorsel/gorsel_secim_raporu.json'
            self.assertEqual(len(auto.check_visuals(paths,report)),8)
            paths[1].write_bytes(paths[0].read_bytes())
            with self.assertRaisesRegex(ValueError,'eşleşmiyor'):auto.check_visuals(paths,report)

    def test_eight_scene_cut_points_derived_from_speech(self):
        recognized=json.loads((ROOT/'tests/fixtures/voynich_whisper_reference.json').read_text())
        aligned=voynich.align(voynich.LINES,recognized,51.751,'fake')
        edges=auto.build_edges(aligned,voynich.LINES)
        self.assertEqual(len(edges),9);self.assertEqual(edges[0],0);self.assertEqual(edges[-1],53)
        self.assertTrue(all(a<b for a,b in zip(edges,edges[1:])))

    def test_mocked_complete_orchestration_does_not_encode_video_or_hit_network(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'plan.json';p.write_text(json.dumps(make_plan()),encoding='utf8');out=root/'out'
            recognized=json.loads((ROOT/'tests/fixtures/voynich_whisper_reference.json').read_text())
            def fake_voice(text,path,settings):
                self.assertEqual(settings['ses']['voice_id'],'Charon');self.assertEqual(settings['ses']['max_attempts'],1)
                with wave.open(str(path),'wb') as w:
                    w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(b'\0\0'*int(51.751*24000))
            def fake_convert(args,check):
                self.assertTrue(check);shutil.copyfile(args[args.index('-i')+1],args[-1])
            def fake_handoff(bundle,dest,mode):
                self.assertEqual(mode,'render'); data=json.loads((bundle/'plan.json').read_text())
                self.assertEqual(data['voice_id'],'Charon');self.assertEqual(len(data['timeline_edges']),9)
                # Intentionally no video is created by this test double.
                return {'video_encoded':False,'test_double':True}
            fake_tts=types.SimpleNamespace(uret=mock.Mock(side_effect=fake_voice))
            fake_vis=types.SimpleNamespace(sahneler_icin_gorseller=fake_visual_generation)
            with mock.patch.dict(os.environ,{'MOTOR_VISUAL_QA_PASSED':'1'}), \
                 mock.patch.dict(sys.modules,{'tts':fake_tts,'gorsel_uret':fake_vis}), \
                 mock.patch('urllib.request.urlopen',side_effect=AssertionError('network prohibited')), \
                 mock.patch.object(auto.subprocess,'run',side_effect=fake_convert), \
                 mock.patch.object(auto.alignment_tools,'transcribe',return_value=recognized), \
                 mock.patch.object(auto,'run_bundle',side_effect=fake_handoff), \
                 mock.patch.object(auto,'_preflight_speech_model'):
                with self.assertRaisesRegex(ValueError,'kodlayıcı çıktısı eksik'):
                    auto.run(p,out,allow_provider_calls=True)
            fake_tts.uret.assert_called_once();self.assertFalse((out/'video_cikti/video.mp4').exists())
            r=json.loads((out/'islem.json').read_text());self.assertFalse(r['publication']);self.assertEqual(r['state'],'failed')

if __name__=='__main__':unittest.main()
