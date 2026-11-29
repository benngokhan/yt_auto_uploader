"""Regression tests for visual judge -> renderer source identity; no network calls."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'motor'))
import gorsel_uret as g

class VisualSourcePinTests(unittest.TestCase):
 def test_full_original_is_pinned_once_and_thumbnail_url_is_not_used(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);payload=root/'original.jpg';Image.new('RGB',(32,48),(100,80,60)).save(payload)
   calls=[]
   def download(url,out):
    calls.append(url);out.write_bytes(payload.read_bytes())
   hit={'indir_url':'https://images.example/original.jpg','preview_url':'https://images.example/preview.jpg'}
   entry={'hit':hit,'record':{}}
   with mock.patch.object(g,'_indir',side_effect=download):result=g._freeze_visual_candidates([entry],root)
   self.assertEqual(calls,['https://images.example/original.jpg'])
   self.assertEqual(len(result),1)
   self.assertEqual(g._verify_frozen_candidate(result[0]['hit']).read_bytes(),payload.read_bytes())
   self.assertEqual(entry['record']['vision_original_sha256'],hashlib.sha256(payload.read_bytes()).hexdigest())
   # A remote file changing after evaluation cannot change the pinned source.
   payload.write_bytes(b'changed upstream')
   self.assertNotEqual(g._verify_frozen_candidate(result[0]['hit']).read_bytes(),payload.read_bytes())

 def test_mutated_staged_source_fails_closed(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);source=root/'source.jpg';Image.new('RGB',(32,48),(80,90,100)).save(source)
   e={'hit':{'local_path':str(source)},'record':{}}
   good=g._freeze_visual_candidates([e],root)
   Path(good[0]['hit']['local_path']).write_bytes(b'tampered')
   with self.assertRaisesRegex(ValueError,'changed'):g._verify_frozen_candidate(good[0]['hit'])

 def test_bad_data_is_rejected_instead_of_scored(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);source=root/'broken';source.write_bytes(b'not an image')
   e={'hit':{'local_path':str(source)},'record':{}}
   self.assertEqual(g._freeze_visual_candidates([e],root),[])
   self.assertTrue(e['record']['rejection_reason'].startswith('candidate_staging_failed'))

if __name__=='__main__':unittest.main()
