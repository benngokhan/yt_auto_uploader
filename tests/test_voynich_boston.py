import json, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'motor'))
import voynich_boston as v
from boston_charon.boston206 import verify_template_lock

class VoynichTests(unittest.TestCase):
 def test_original_and_separate_locks_intact(self):
  import boston206
  self.assertEqual(boston206.verify_template_lock()['version'],'boston-v1-206.2')
  self.assertEqual(verify_template_lock()['version'],'boston-v1-206.2-charon-draft')
 def test_reference_speech_alignment_and_scene_boundaries(self):
  words=json.loads((ROOT/'tests/fixtures/voynich_whisper_reference.json').read_text())
  out=v.align(v.LINES,words,51.751,'sample-hash')
  self.assertGreater(out['asr_similarity'],.95)
  self.assertEqual([w['word'] for w in out['groups'][-1]],v.CTA.split())
  edges=v.edges_from(out['words'])
  self.assertEqual(len(edges),9);self.assertEqual(edges[0],0);self.assertEqual(edges[-1],53)
  self.assertTrue(all(a<b for a,b in zip(edges,edges[1:])))
 def test_bad_speech_must_fail(self):
  with self.assertRaises(ValueError):v.align(v.LINES,[{'word':'alakasız','start':0,'end':1}],50,'hash')
 def test_cli_never_publishes_or_accepts_legacy_mixed_args(self):
  for args in [ ['--voynich-charon','--voynich-output','/tmp/example-no-write','--onay-verildi'],
                ['--voynich-charon','--voynich-output','/tmp/example-no-write','--konu','Arılar'],
                ['--voynich-charon','--voynich-output','/tmp/example-no-write','--boston-bundle','x'] ]:
   r=subprocess.run([sys.executable,str(ROOT/'motor/uret.py'),*args],capture_output=True,text=True)
   self.assertNotEqual(r.returncode,0);self.assertIn('birleştirilemez',r.stderr)
 def test_existing_output_rejected_without_touching(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'untouched';p.write_text('untouched')
   with self.assertRaises(ValueError):v.run(d)
   self.assertEqual(p.read_text(),'untouched')
 def test_assets_are_distinct_and_manifest_matches(self):
  m=json.loads((ROOT/'motor/voynich_assets/manifest.json').read_text())['sha256']
  self.assertEqual(len(m),8);self.assertEqual(len(set(m.values())),8)
  for n,h in m.items():self.assertEqual(v.sha(ROOT/'motor/voynich_assets'/n),h)

if __name__=='__main__':unittest.main()
