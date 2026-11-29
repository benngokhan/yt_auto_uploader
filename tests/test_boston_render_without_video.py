"""Exercise real Boston rendering internals on fixtures, WITHOUT encoding a video."""
import hashlib,json,shutil,sys,tempfile,unittest,wave
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'motor'))
import boston_otomatik as auto
import voynich_boston as v
from boston_auto import boston206 as engine

class FrameWithoutVideoTest(unittest.TestCase):
 def test_real_story_frame_audio_and_subtitle_layout_without_video(self):
  # Only anonymous test fixtures and single in-memory frames are used; nothing
  # is generated for the user's production or publication queue.
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);assets=root/'assets';assets.mkdir()
   sample_rate=24000;n=int(51.751*sample_rate)
   t=np.arange(n)/sample_rate
   samples=(np.sin(2*np.pi*180*t)*2000).astype('<i2')
   with wave.open(str(assets/'narration.wav'),'wb') as f:
    f.setparams((1,2,sample_rate,0,'NONE','not compressed'));f.writeframes(samples.tobytes())
   recognized=json.loads((ROOT/'tests/fixtures/voynich_whisper_reference.json').read_text())
   alignment=v.align(v.LINES,recognized,51.751,auto.sha(assets/'narration.wav'))
   reviews=[]
   for i in range(1,9):
    src=ROOT/'motor/voynich_assets'/f'scene{i:02}.jpg';dest=assets/f'scene{i:02}.jpg';shutil.copyfile(src,dest)
    with Image.open(dest) as im:pixel=hashlib.sha256(im.convert('RGB').tobytes()).hexdigest()
    reviews.append({'scene':i,'file':dest.name,'sha256':auto.sha(dest),'pixel_sha256':pixel,
      'draft_review':'automated_visual_check_not_human_approval','vision_origin':'live_gemini_vision','vision_score':.85})
   plan={'template_version':engine.TEMPLATE_VERSION,'timeline_edges':auto.build_edges(alignment,v.LINES),
     'script_lines':v.LINES,'voice_id':'Charon','motor_integration':True,'highlight_words':[],
     'source':{'label':'Yale Beinecke','url':'https://example.org','review_status':'machine_grounded_unverified'}}
   auto.save(root/'plan.json',plan);auto.save(root/'alignment.json',alignment);auto.save(root/'asset_review.json',reviews)
   story=engine.Story(root)
   for timestamp in (2.7,26,51):
    frame=story.frame(timestamp);self.assertEqual(frame.size,(1080,1920));self.assertEqual(frame.mode,'RGB')
   self.assertTrue((root/'audio_mix.wav').is_file())
   self.assertFalse(any(root.glob('*.mp4')))

if __name__=='__main__':unittest.main()
