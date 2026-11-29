"""Read-only discovery of configured publication folders. No writes or uploads."""
import io,json,os
from pathlib import Path
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
import openpyxl
from sheets_metadata import DEFAULT_DRIVE_FOLDER_ID,SHORTS_VIDEO_FOLDER_ID,DEFAULT_SHEETS_ID
creds=Credentials.from_authorized_user_info(json.loads(os.environ['GOOGLE_TOKEN_JSON']))
drive=build('drive','v3',credentials=creds,cache_discovery=False)
report={'configured':{},'queue_files':[],'table_candidates':[],'local_drive_rows':[],'publication':False,'writes':False}
try:report['account']=drive.about().get(fields='user(displayName,emailAddress)').execute()
except Exception as e:report['account_error']=str(e)[:500]
for label,fid in [('table_folder',DEFAULT_DRIVE_FOLDER_ID),('shorts_and_covers',SHORTS_VIDEO_FOLDER_ID),('fallback_workbook',DEFAULT_SHEETS_ID)]:
 try:report['configured'][label]=drive.files().get(fileId=fid,fields='id,name,mimeType,parents,trashed,capabilities(canEdit,canAddChildren),webViewLink').execute()
 except Exception as e:report['configured'][label]={'error':str(e)[:500]}
for label,fid in [('table_folder',DEFAULT_DRIVE_FOLDER_ID),('shorts_and_covers',SHORTS_VIDEO_FOLDER_ID)]:
 try:
  files=[];token=None
  while True:
   r=drive.files().list(q=f"'{fid}' in parents and trashed=false",fields='nextPageToken,files(id,name,mimeType,size,md5Checksum,modifiedTime)',pageSize=1000,pageToken=token).execute();files+=r.get('files',[]);token=r.get('nextPageToken')
   if not token:break
  report[label+'_listing']=files
 except Exception as e:report[label+'_listing_error']=str(e)[:500]
# Check exact intended preview access and any names that could collide across Drive.
for label,fid in [('preview','1QcNXKBoQyUqQIbYqemhyVQ4kajoAKC2n'),('preview_parent','1dTz6e_NVzFpZnU4rWLHnXid8QpGa1wo7')]:
 try:report['configured'][label]=drive.files().get(fileId=fid,fields='id,name,mimeType,parents,size,md5Checksum,capabilities(canDownload,canEdit)').execute()
 except Exception as e:report['configured'][label]={'error':str(e)[:500]}
report['global_names_197_230']=[]
for i in range(197,231):
 for name in [f'video_{i}.mp4',f'kapak_{i}.jpg']:
  r=drive.files().list(q=f"trashed=false and name='{name}'",fields='files(id,name,parents)',pageSize=100).execute()
  report['global_names_197_230']+=r.get('files',[])
# Include read-only local checkout rows and remote candidate rows for determining unused number.
def rows(wb):
 ws=next((x for x in wb.worksheets if x.title.strip().lower()=='drive'),wb.active)
 return [[ws.cell(r,c).value for c in range(1,11)] for r in range(2,ws.max_row+1) if any(str(ws.cell(r,2).value or '').lower()==f'video_{i}.mp4' for i in range(195,251))]
report['local_drive_rows']=rows(openpyxl.load_workbook('baslik.xlsx',data_only=True))
for f in report.get('table_folder_listing',[]):
 if f['name'] not in ['baslik.xlsx','bilgidozu_yukleme_tablosu.xlsx'] and f['mimeType']!='application/vnd.google-apps.spreadsheet':continue
 try:
  req=drive.files().export_media(fileId=f['id'],mimeType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet') if f['mimeType']=='application/vnd.google-apps.spreadsheet' else drive.files().get_media(fileId=f['id'])
  b=io.BytesIO();dl=MediaIoBaseDownload(b,req);done=False
  while not done:_,done=dl.next_chunk()
  b.seek(0);report['table_candidates'].append({'id':f['id'],'name':f['name'],'rows':rows(openpyxl.load_workbook(b,data_only=True))})
 except Exception as e:report['table_candidates'].append({'id':f['id'],'name':f['name'],'error':str(e)[:300]})
Path('yayin_yalniz_kontrol.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str))
print('Salt okunur kontrol tamamlandı. Kayıt değiştirilmedi.')
