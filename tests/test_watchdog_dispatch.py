import io
import json
import os
import tempfile
import textwrap
import unittest
import urllib.request
from pathlib import Path
from datetime import datetime as RealDateTime, timezone
from unittest.mock import patch

import slot_guard

ROOT = Path(__file__).resolve().parent.parent

def watchdog_script():
    text=(ROOT/'.github/workflows/slot-watchdog.yml').read_text(encoding='utf-8')
    step=text.split('      - name: Video yayina cikti mi?',1)[1].split('      - name: Telegram alarmi',1)[0]
    source=step.split("python - <<'PY'\n",1)[1].split('\n          PY',1)[0]
    return textwrap.dedent(source)

class Reply:
    def __init__(self, body=None, status=200):
        self.body=json.dumps(body or {}).encode();self.status=status
    def read(self,*args): return self.body

class WatchdogDispatchTests(unittest.TestCase):
    def run_script(self, *, info, existing_log='', claims='', runs=(), fail_get=False,
                   now='2026-10-30T09:37:00+00:00'):
        calls=[]
        frozen_now=RealDateTime.fromisoformat(now)
        class FrozenDateTime(RealDateTime):
            @classmethod
            def now(cls, tz=None):
                return frozen_now.astimezone(tz) if tz else frozen_now.replace(tzinfo=None)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); (p/'uploaded.txt').write_text(existing_log,encoding='utf-8')
            (p/'slot_claims.txt').write_text(claims,encoding='utf-8')
            out=p/'github_output';out.write_text('')
            def fake_urlopen(req,timeout=0):
                if req.get_method()=='POST':
                    calls.append(json.loads(req.data.decode()))
                    return Reply(status=204)
                if fail_get: raise OSError('simulated GitHub outage')
                return Reply({'workflow_runs':list(runs)})
            env={'GITHUB_EVENT_SCHEDULE':'7 16 * * *','GH_TOKEN':'not-a-real-token',
                 'REPO':'example/repo','GITHUB_OUTPUT':str(out)}
            old=os.getcwd()
            try:
                os.chdir(tmp)
                with patch.dict(os.environ,env,clear=False), \
                     patch.object(slot_guard,'watchdog_slot',return_value=info), \
                     patch.object(urllib.request,'urlopen',side_effect=fake_urlopen), \
                     patch('datetime.datetime',FrozenDateTime), \
                     patch('sys.stdout',new_callable=io.StringIO):
                    try: exec(compile(watchdog_script(),'<watchdog>','exec'),{})
                    except SystemExit as exc:
                        self.assertEqual(exc.code,0)
                output=out.read_text()
            finally: os.chdir(old)
        return calls,output

    def test_long_rescue_has_exact_slot_and_type(self):
        key='2026-10-30T09:30Z'
        calls,output=self.run_script(info=(key,'long','tescil'))
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0]['inputs']['video_type'],'long')
        self.assertEqual(calls[0]['inputs']['recovery_slot'],key)
        self.assertIn('alert=true',output)

    def test_completed_slot_prevents_dispatch(self):
        key='2026-10-30T09:30Z'
        row=f'f | uzun_video_8.mp4 | https://youtu.be/abc | 2026-10-30 09:35 | title | SLOT={key}\n'
        calls,output=self.run_script(info=(key,'long','tescil'),existing_log=row)
        self.assertEqual(calls,[])
        self.assertIn('recorded=true',output)
        self.assertIn('slot_key='+key,output)

    def test_claim_without_completion_alerts_without_another_upload(self):
        key='2026-10-30T09:30Z'
        calls,output=self.run_script(info=(key,'long','tescil'),claims=key+'\n')
        self.assertEqual(calls,[])
        self.assertIn('alert=true',output)
        self.assertIn('otomatik tekrar durduruldu',output)

    def test_push_validation_run_does_not_mask_missing_schedule(self):
        key='2026-10-30T09:30Z'
        run={'name':'YouTube Drive Uploader','event':'push','status':'completed','created_at':'2026-10-30T09:32:00Z'}
        calls,_=self.run_script(info=(key,'long','tescil'),runs=[run])
        self.assertEqual(len(calls),1)

    def test_unavailable_github_api_alerts_but_never_blindly_dispatches(self):
        key='2026-10-30T09:30Z'
        calls,output=self.run_script(info=(key,'long','tescil'),fail_get=True)
        self.assertEqual(calls,[])
        self.assertIn('alert=true',output)
        self.assertIn('doğrulanamadı',output)

    def test_completed_failed_run_before_reservation_is_rescued_within_window(self):
        key='2026-10-30T09:30Z'
        run={'name':'YouTube Drive Uploader','event':'schedule','status':'completed',
             'conclusion':'failure','created_at':'2026-10-30T09:31:00Z'}
        calls,output=self.run_script(info=(key,'short','tescil'),runs=[run])
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0]['inputs']['recovery_slot'],key)
        self.assertIn('failure',output)
        self.assertIn('alert=true',output)

    def test_rescue_is_blocked_after_ten_minute_cutoff(self):
        key='2026-10-30T09:30Z'
        calls,output=self.run_script(info=(key,'short','tescil'),
                                     now='2026-10-30T16:00:00+00:00')
        self.assertEqual(calls,[])
        self.assertIn('10 dakikalık yayın sınırı aşıldı',output)
        self.assertIn('alert=true',output)

    def test_started_scheduled_run_blocks_rescue(self):
        key='2026-10-30T09:30Z'
        run={'name':'YouTube Drive Uploader','event':'schedule','status':'in_progress','created_at':'2026-10-30T09:31:00Z'}
        calls,output=self.run_script(info=(key,'long','tescil'),runs=[run])
        self.assertEqual(calls,[])
        self.assertIn('alert=true',output)

if __name__=='__main__':
    unittest.main()
