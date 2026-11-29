"""Exact source identity and stricter threshold in the complete selection flow."""
import json,os,sys,tempfile,unittest
from pathlib import Path
from unittest import mock
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'motor'))
import gorsel_uret as g

class VisualSelectionSecurity(unittest.TestCase):
 def test_high_threshold_tries_next_candidate_without_redownloading(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);raw=root/'photo.jpg'
   rng=np.random.default_rng(33);data=rng.integers(80,200,size=(1000,700,3),dtype=np.uint8);Image.fromarray(data).save(raw)
   hits=[{'uid':f'pexels:{i}','kaynak':'pexels','id':i,'tags':'antique manuscript archive page',
          'imageWidth':700,'imageHeight':1000,'type':'photo','avg_color':'#999999',
          'indir_url':f'https://images.pexels.com/photos/{i}/original.jpg',
          'preview_url':f'https://images.pexels.com/photos/{i}/preview.jpg',
          'source_page_url':f'https://www.pexels.com/photo/archive-{i}/'} for i in (1,2)]
   downloads=[]
   def fake_download(url,dest):downloads.append(url);dest.write_bytes(raw.read_bytes())
   def fake_judge(scene,candidates,**kw):
    self.assertEqual(len(candidates),2)
    for c in candidates:
     self.assertTrue(Path(c['local_path']).is_file());c['_score_origin']='live_gemini_vision'
    return [.7,.9]
   env={'PEXELS_API_KEY':'fixture','PIXABAY_API_KEY':'','CLOUDFLARE_ACCOUNT_ID':'',
        'CLOUDFLARE_API_TOKEN':'','POLLINATIONS_API_KEY':'','MOTOR_VISUAL_QA_PASSED':'1'}
   with mock.patch.dict(os.environ,env),mock.patch.object(g,'pexels_ara',return_value=hits), \
        mock.patch.object(g,'_yeterince_uygun',return_value=True), \
        mock.patch.object(g,'_indir',side_effect=fake_download), \
        mock.patch.object(g,'_visual_text_scores',side_effect=fake_judge), \
        mock.patch.object(g,'_ham_kusurlu_mu',return_value=(False,'ok')), \
        mock.patch.object(g,'_kontrollu_pozlama',side_effect=lambda im:(im.convert('RGB'),'ok',False)), \
        mock.patch.object(g,'sinematik_isle',side_effect=lambda im,tohum:im), \
        mock.patch.object(g,'dikey_kirp',side_effect=lambda im:im), \
        mock.patch.object(g,'average_image_brightness',return_value=128):
    paths=g.sahneler_icin_gorseller([{'konu':'Arşiv','ses':'Eski kitabı inceliyor.','gorsel':'antique manuscript'}],root/'out',min_semantic_score=.75)
   report=json.loads((root/'out/gorsel_secim_raporu.json').read_text());choice=report['scenes'][0]['selected']
   self.assertIsNotNone(paths[0]);self.assertEqual(choice['uid'],'pexels:2');self.assertEqual(len(downloads),2)
   self.assertTrue(all('original.jpg' in x for x in downloads))
   self.assertEqual(choice['render_image_sha256'],__import__('hashlib').sha256(paths[0].read_bytes()).hexdigest())
 def test_threshold_cannot_be_weakened(self):
  with tempfile.TemporaryDirectory() as d:
   with self.assertRaises(ValueError):g.sahneler_icin_gorseller([],Path(d),min_semantic_score=0.1)

if __name__=='__main__':unittest.main()
