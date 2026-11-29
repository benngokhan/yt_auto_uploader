import io
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'motor'))
import tts
try:
 import kota_sayac,atexit
 atexit.unregister(kota_sayac.yaz)
except Exception:
 pass

class TTSSpendingTest(unittest.TestCase):
 def test_one_shot_gemini_failure_does_not_retry(self):
  err=urllib.error.HTTPError('https://example.invalid',500,'fixture',{},io.BytesIO(b'error'))
  with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ,{'GEMINI_API_KEY':'fixture-secret'}), \
       mock.patch.object(tts,'_arsivle'), mock.patch('urllib.request.urlopen',side_effect=err) as request, \
       mock.patch('time.sleep') as sleep:
   with self.assertRaises(tts.SesHatasi):
    tts._gemini_tts('Deneme',Path(d)/'audio.wav',{'ses':{'max_attempts':1,'voice_id':'Charon'}})
  self.assertEqual(request.call_count,1);sleep.assert_not_called()
 def test_invalid_attempts_is_rejected_before_api_call(self):
  for count in (0,5,True,'1'):
   with self.subTest(count=count),tempfile.TemporaryDirectory() as d, \
        mock.patch.dict(os.environ,{'GEMINI_API_KEY':'fixture'}), mock.patch.object(tts,'_arsivle'), \
        mock.patch('urllib.request.urlopen') as request:
    with self.assertRaisesRegex(tts.SesHatasi,'deneme sınırı'):
     tts._gemini_tts('Deneme',Path(d)/'audio.wav',{'ses':{'max_attempts':count}})
    request.assert_not_called()

if __name__=='__main__':unittest.main()
