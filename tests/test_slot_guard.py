import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import slot_guard as g
import uploader

UTC = timezone.utc


class SlotGuardTests(unittest.TestCase):
    def test_new_daily_1900_crons_and_watchdog(self):
        now=datetime(2026,12,2,15,44,tzinfo=UTC)
        for cron in ('42 15 * * *', '0 16 * * *', '2 16 * * *'):
            self.assertEqual(g.scheduled_slot(cron,now),('2026-12-02T16:00Z','short'))
        self.assertEqual(g.watchdog_slot('7 16 * * *',datetime(2026,12,2,16,7,tzinfo=UTC)),('2026-12-02T16:00Z','short','tescil'))
        self.assertEqual(g.watchdog_slot('20 16 * * *',datetime(2026,12,2,16,20,tzinfo=UTC)),('2026-12-02T16:00Z','short','tescil'))

    def test_early_crons_target_same_day_and_never_expand_publish_window(self):
        for cron, hour in [('0 13 * * *',13), ('0 14 * * *',14), ('0 15 * * *',15)]:
            now=datetime(2026,12,4,hour,2,tzinfo=UTC)
            self.assertEqual(g.scheduled_slot(cron,now),('2026-12-04T16:00Z','short'))
        self.assertEqual(g.scheduled_slot('0 13 * * *',datetime(2026,12,4,0,30,tzinfo=UTC)),('2026-12-03T16:00Z','short'))
        with self.assertRaises(RuntimeError):
            g.require_publication_window('2026-12-04T16:00Z',datetime(2026,12,4,13,5,tzinfo=UTC))
        with self.assertRaises(RuntimeError):
            g.require_publication_window('2026-12-04T16:00Z',datetime(2026,12,4,17,30,tzinfo=UTC))

    def test_early_wait_precedes_reservation_and_refreshes_claims(self):
        text=(Path(__file__).resolve().parent.parent/'.github/workflows/youtube-drive-uploader.yml').read_text()
        self.assertLess(text.index('Wait until the daily publication window'),text.index('Reserve the publication slot'))
        self.assertIn('git show FETCH_HEAD:slot_claims.txt > slot_claims.txt',text)
        self.assertIn('steps.window.outputs.should_run',text)
        self.assertIn('timeout-minutes: 300',text)

    def test_new_slot_never_duplicates_legacy_evening_claim_or_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            claims=Path(tmp)/'claims'; log=Path(tmp)/'uploaded'; key='2026-12-02T16:00Z'; other='2026-12-02T16:30Z'
            claims.write_text(other+'\n')
            self.assertFalse(g.reserve_slot(claims,log,key))
            claims.unlink()
            log.write_text('f | video_199.mp4 | https://youtu.be/abcdefghijk | 2026-12-02 16:30 | title | SLOT='+other+'\n')
            self.assertFalse(g.reserve_slot(claims,log,key))
            self.assertFalse(claims.exists())

    def test_stale_scheduled_events_are_rejected_before_reservation(self):
        with patch.dict(os.environ,{'EVENT_NAME':'schedule','EVENT_SCHEDULE':'30 16 * * *'},clear=False):
            with self.assertRaisesRegex(ValueError,'Eski'): g.main()

    def test_new_publication_window(self):
        key='2026-12-02T16:00Z'
        self.assertTrue(g.require_publication_window(key,datetime(2026,12,2,16,0,tzinfo=UTC)))
        self.assertTrue(g.require_publication_window(key,datetime(2026,12,2,16,10,tzinfo=UTC)))
        with self.assertRaises(RuntimeError): g.require_publication_window(key,datetime(2026,12,2,16,11,tzinfo=UTC))

    def test_daily_slots_and_friday_1230_long(self):
        now_fri=datetime(2026,10,30,10,5,tzinfo=UTC)
        now_fri_eve=datetime(2026,10,30,16,45,tzinfo=UTC)
        now_thu=datetime(2026,10,29,10,5,tzinfo=UTC)
        self.assertEqual(g.scheduled_slot('30 9 * * *',now_fri),('2026-10-30T09:30Z','long'))
        self.assertEqual(g.scheduled_slot('12 9 * * *',now_fri),('2026-10-30T09:30Z','long'))
        self.assertEqual(g.scheduled_slot('30 9 * * *',now_thu),('2026-10-29T09:30Z','short'))
        self.assertEqual(g.scheduled_slot('30 16 * * *',now_fri_eve),('2026-10-30T16:30Z','long'))
        self.assertEqual(g.watchdog_slot('0 10 * * *',now_fri),('2026-10-30T09:30Z','long','tescil'))
        self.assertEqual(g.watchdog_slot('0 10 * * *',now_thu),('2026-10-29T09:30Z','short','tescil'))

    def test_friday_after_shorts_only_cutover_publishes_short(self):
        now_fri_new=datetime(2026,11,13,16,40,tzinfo=UTC)
        self.assertEqual(g.scheduled_slot('30 16 * * *',now_fri_new),('2026-11-13T16:30Z','short'))
        self.assertEqual(g.watchdog_slot('0 17 * * *',now_fri_new),('2026-11-13T16:30Z','short','tescil'))

    def test_late_run_after_midnight_retains_previous_day_slot(self):
        now=datetime(2026,10,31,0,15,tzinfo=UTC)
        self.assertEqual(g.scheduled_slot('30 16 * * *',now),('2026-10-30T16:30Z','long'))

    def test_slot_age_and_weekday_are_validated(self):
        now=datetime(2026,10,30,10,15,tzinfo=UTC)
        g.parse_slot('2026-10-30T09:30Z',now,recovery=True)
        with self.assertRaises(ValueError): g.parse_slot('2026-10-30T13:00Z',now,recovery=True)
        with self.assertRaises(ValueError): g.parse_slot('2026-10-30T16:30Z',now,recovery=True)
        with self.assertRaises(ValueError): g.parse_slot('2026-10-23T09:30Z',now,recovery=True)

    def test_new_publication_is_blocked_at_night_but_allowed_near_slot(self):
        key='2026-11-29T16:30Z'
        g.require_publication_window(key,datetime(2026,11,29,16,30,tzinfo=UTC))
        g.require_publication_window(key,datetime(2026,11,29,16,39,tzinfo=UTC))
        g.require_publication_window(key,datetime(2026,11,29,16,12,tzinfo=UTC),allow_early=True)
        with self.assertRaisesRegex(RuntimeError,'geç yayın yapılmadı'):
            g.require_publication_window(key,datetime(2026,11,29,22,39,tzinfo=UTC))
        with self.assertRaises(RuntimeError):
            g.require_publication_window(key,datetime(2026,11,29,16,12,tzinfo=UTC))

    def test_slot_marker_is_matched_by_slot_and_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'uploaded.txt'
            p.write_text('f | video_155.mp4 | https://youtu.be/abc | 2026-10-29 09:35 | title | SLOT=2026-10-29T09:30Z\n')
            now=datetime(2026,10,29,10,15,tzinfo=UTC)
            self.assertTrue(g.slot_completed(p,'2026-10-29T09:30Z',now))
            self.assertFalse(g.slot_completed(p,'2026-10-29T16:30Z',now))

    def test_legacy_record_matches_only_appropriate_type_and_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'uploaded.txt'
            p.write_text('f | uzun_video_8.mp4 | https://youtu.be/abc | 2026-10-30 09:40 | title\n')
            now=datetime(2026,10,30,10,15,tzinfo=UTC)
            self.assertTrue(g.slot_completed(p,'2026-10-30T09:30Z',now))
            self.assertFalse(g.slot_completed(p,'2026-10-30T16:30Z',now))

    def test_tagged_other_slot_is_not_counted_as_legacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'uploaded.txt'
            p.write_text('f | video_155.mp4 | https://youtu.be/abc | 2026-10-29 16:20 | title | SLOT=2026-10-29T09:30Z\n')
            self.assertFalse(g.slot_completed(p,'2026-10-29T16:30Z',datetime(2026,10,29,17,0,tzinfo=UTC)))

    def test_record_includes_slot_and_is_compatible_with_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'uploaded.txt'
            uploader.mark_as_uploaded(p,'drive-id','video_155.mp4','https://youtu.be/abc','title',
                                      slot_key='2026-10-29T09:30Z')
            self.assertTrue(g.slot_completed(p,'2026-10-29T09:30Z'))
            self.assertTrue({'drive-id','video_155.mp4'}.issubset(uploader.load_uploaded_ids(p)))

    def test_duplicate_slot_exits_before_google_clients(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'uploaded.txt'
            p.write_text('f | video_155.mp4 | https://youtu.be/abc | 2026-10-29 09:31 | title | SLOT=2026-10-29T09:30Z\n')
            cfg={'drive_queue_folder_id':'queue','uploaded_list':str(p)}
            with patch.dict(os.environ,{'BILGI_SLOT_KEY':'2026-10-29T09:30Z'},clear=False), \
                 patch.object(uploader,'get_google_clients') as clients:
                self.assertIsNone(uploader.upload_job(channel_config=cfg,video_type='short'))
                clients.assert_not_called()

    def test_wrong_video_type_rejected_before_google_clients(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg={'drive_queue_folder_id':'queue','uploaded_list':str(Path(tmp)/'uploaded.txt')}
            with patch.dict(os.environ,{'BILGI_SLOT_KEY':'2026-10-30T09:30Z'},clear=False), \
                 patch.object(uploader,'get_google_clients') as clients:
                with self.assertRaisesRegex(RuntimeError,'uyuşmuyor'):
                    uploader.upload_job(channel_config=cfg,video_type='short')
                clients.assert_not_called()

    def test_reservation_blocks_a_second_attempt_even_without_publish_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            claims=Path(tmp)/'slot_claims.txt';log=Path(tmp)/'uploaded.txt'
            key='2026-10-29T09:30Z'
            self.assertTrue(g.reserve_slot(claims,log,key))
            self.assertTrue(g.slot_claimed(claims,key))
            self.assertFalse(g.reserve_slot(claims,log,key))
            self.assertEqual(claims.read_text().splitlines(),[key])

    def test_reservation_also_refuses_already_published_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            claims=Path(tmp)/'slot_claims.txt';log=Path(tmp)/'uploaded.txt'
            key='2026-10-29T09:30Z'
            log.write_text(f'f | video_155.mp4 | https://youtu.be/abc | 2026-10-29 09:31 | title | SLOT={key}\n')
            self.assertFalse(g.reserve_slot(claims,log,key))
            self.assertFalse(claims.exists())

    def test_credential_files_are_ignored_and_keys_remain_environment_only(self):
        root=Path(__file__).resolve().parent.parent
        self.assertIn('token.json', (root/'.gitignore').read_text().splitlines())
        workflow=(root/'.github/workflows/youtube-drive-uploader.yml').read_text()
        self.assertNotIn('cfg["gemini_api_key"] = os.environ',workflow)
        self.assertNotIn('cfg["groq_api_key"] = os.environ',workflow)
        for name in ('GOOGLE_TOKEN_JSON','GOOGLE_CLIENT_SECRETS_JSON','GEMINI_API_KEY','GROQ_API_KEY','TELEGRAM_BOT_TOKEN'):
            self.assertNotIn(f'vars.{name}',workflow)
        with patch.dict(os.environ,{'GEMINI_API_KEY':'test-gemini','GROQ_API_KEY':'test-groq'}):
            cfg=uploader.load_config()
            self.assertEqual(cfg['gemini_api_key'],'test-gemini')
            self.assertEqual(cfg['groq_api_key'],'test-groq')

    def test_configuration_validation_never_writes_or_moves_drive_files(self):
        drive=MagicMock()
        drive.files.return_value.get.return_value.execute.return_value={'name':'Queue'}
        drive.files.return_value.list.return_value.execute.return_value={'files':[]}
        recs={'video_150.mp4':{'is_ready':True,'is_long':False}}
        stats={'unique_videos':1,'duplicate_videos':0,'published_videos':0,'ready_videos':1}
        with patch.object(uploader,'sync_cloud_deliveries_to_drive') as sync, \
             patch.object(uploader,'drain_lobi_to_queue') as move, \
             patch.object(uploader,'load_table_from_drive_or_local',return_value=recs), \
             patch('sheets_metadata.list_drive_videos',return_value=[]), \
             patch('sheets_metadata.compute_queue_stats',return_value=stats):
            uploader.validate_metadata_workbook(drive,'queue')
            sync.assert_not_called();move.assert_not_called()
            drive.files.return_value.update.assert_not_called()

    def test_log_persisted_even_if_later_upload_step_fails(self):
        workflow=(Path(__file__).resolve().parent.parent/'.github/workflows/youtube-drive-uploader.yml').read_text()
        self.assertLess(workflow.index('Reserve the publication slot'),workflow.index('Upload one queued video'))
        self.assertIn("if: ${{ steps.reserve.outputs.allow == 'true' }}",workflow)
        self.assertIn('git push origin HEAD:main',workflow)
        self.assertIn("always() && steps.publish.outcome != 'skipped'",workflow)
        source=(Path(__file__).resolve().parent.parent/'uploader.py').read_text()
        start=source.index('yt_url = f"https://youtu.be/{vid_id}"')
        self.assertLess(source.index('mark_as_uploaded(',start),source.index('upload_thumbnail_if_exists(',start))


if __name__=='__main__':
    unittest.main()
