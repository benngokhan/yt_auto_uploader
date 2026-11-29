"""One-time queue insertion of the assistant's first Voynich preview. No YouTube calls."""
import copy,hashlib,io,json,os
from pathlib import Path
import openpyxl
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload,MediaFileUpload,MediaIoBaseUpload

TABLE='13skSKKlIo1-cBJhNxqFuWD3WyN9iV_IO'
PARENT='1ttP8K3VHtqaNtdSlWjqIFza8Kzf0wxpC'
FOLDER='1GK-yImpb09445uXfTUbIl7l6AfNM4BOb'
SOURCE='1QcNXKBoQyUqQIbYqemhyVQ4kajoAKC2n'
VIDEO='video_197.mp4';COVER='kapak_197.jpg'
EXPECTED='8b2817281b44e4a64b8c881fa443c267'; COVER_MD5='34954745c67c50016ca4857705f6d74c'
cred=Credentials.from_authorized_user_info(json.loads(os.environ['GOOGLE_TOKEN_JSON']))
drive=build('drive','v3',credentials=cred,cache_discovery=False)
def info(fid):return drive.files().get(fileId=fid,fields='id,name,parents,trashed,modifiedTime,md5Checksum,size,mimeType').execute()
def matching(name):
 out=[];page=None
 while True:
  r=drive.files().list(q="trashed=false and name='"+name+"'",pageSize=1000,pageToken=page,fields='nextPageToken,files(id,name,parents,md5Checksum,size)').execute();out+=r.get('files',[]);page=r.get('nextPageToken')
  if not page:return out
def download(fid):
 b=io.BytesIO();d=MediaIoBaseDownload(b,drive.files().get_media(fileId=fid));done=False
 while not done:_,done=d.next_chunk()
 return b.getvalue()
report={'video':None,'cover':None,'table':None,'youtube_operation':False}
try:
 table=info(TABLE);folder=info(FOLDER);source=info(SOURCE)
 if table['name']!='baslik.xlsx' or table.get('parents')!=[PARENT] or table.get('trashed'):raise RuntimeError('Canlı başlık dosyası doğrulanamadı')
 if folder.get('parents')!=[PARENT] or folder.get('trashed'):raise RuntimeError('Yayın klasörü doğrulanamadı')
 if source.get('md5Checksum')!=EXPECTED:raise RuntimeError('İlk videonun içeriği eşleşmiyor')
 if hashlib.md5(Path('motor/voynich_kuyruk_kapagi.jpg').read_bytes()).hexdigest()!=COVER_MD5:raise RuntimeError('Kapak eşleşmiyor')
 if matching(VIDEO) or matching(COVER):raise RuntimeError('197 dosya adı kullanımda; mükerrer eklenmedi')
 raw=download(TABLE);Path('baslik_islem_oncesi.xlsx').write_bytes(raw)
 wb=openpyxl.load_workbook(io.BytesIO(raw));matches=[s for s in wb if s.title.strip().casefold()=='drive']
 if len(matches)!=1:raise RuntimeError('DRIVE sekmesi belirsiz')
 ws=matches[0];rows=[r for r in range(2,ws.max_row+1) if str(ws.cell(r,2).value or '').strip().casefold()==VIDEO.casefold()]
 if rows:raise RuntimeError('197 numarası tabloda zaten var')
 row=ws.max_row+1
 for c in range(1,15):
  if ws.cell(row-1,c).has_style:ws.cell(row,c)._style=copy.copy(ws.cell(row-1,c)._style)
  ws.cell(row,c).hyperlink=None
 data=['BEKLEMEDE',VIDEO,'600 Yıllık Kitap Neden Hâlâ Okunamıyor? | Voynich Yazması #shorts',
 'Yaklaşık 600 yıllık Voynich Yazması’nın yazısı hâlâ çözülemedi. Gizemli bitki çizimleri ve bilinmeyen işaretlerle dolu bu kitap bugün Yale Üniversitesi’nde korunuyor.\n\nGörseller gerçek el yazması sayfaları değil, yapay zekâ ile hazırlanmış temsili canlandırmalardır.\n\nKaynak: Yale Beinecke Kütüphanesi — https://beinecke.library.yale.edu/beinecke/collections/beinecke-cipher-voynich-manuscript',
 '#bilgidozu #shorts #voynich #tarih #gizem',
 'bilgi dozu, Voynich Yazması, Voynich manuscript, çözülemeyen kitap, gizemli tarih, Yale, şifreli yazma, Orta Çağ',
 'Sence Voynich Yazması bir gün çözülebilecek mi? Görseller yapay zekâ ile hazırlanmış temsili canlandırmalardır.',
 'Tarih ve Arkeoloji','Yale Beinecke Kütüphanesi — https://beinecke.library.yale.edu/beinecke/collections/beinecke-cipher-voynich-manuscript',None,None,None,None,None]
 for c,v in enumerate(data,1):ws.cell(row,c).value=v
 output=io.BytesIO();wb.save(output);wb.close();output.seek(0)
 if info(TABLE).get('modifiedTime')!=table.get('modifiedTime'):raise RuntimeError('Tablo kontrol sırasında değişti; işlem durduruldu')
 v=drive.files().copy(fileId=SOURCE,body={'name':VIDEO,'parents':[FOLDER]},fields='id,name,parents,md5Checksum,size,webViewLink').execute();report['video']=v
 if v.get('md5Checksum')!=EXPECTED or v.get('parents')!=[FOLDER]:raise RuntimeError('Kopyalanan video doğrulanamadı; tabloya yazılmadı')
 cover=drive.files().create(body={'name':COVER,'parents':[FOLDER]},media_body=MediaFileUpload('motor/voynich_kuyruk_kapagi.jpg',mimetype='image/jpeg',resumable=True),fields='id,name,parents,md5Checksum,size,webViewLink').execute();report['cover']=cover
 if cover.get('md5Checksum')!=COVER_MD5 or cover.get('parents')!=[FOLDER]:raise RuntimeError('Kapak doğrulanamadı; tabloya yazılmadı')
 if len(matching(VIDEO))!=1 or len(matching(COVER))!=1:raise RuntimeError('İşlem sırasında isim çakışması; tabloya yazılmadı')
 if info(TABLE).get('modifiedTime')!=table.get('modifiedTime'):raise RuntimeError('Tablo eşzamanlı değişti; üzerine yazılmadı')
 media=MediaIoBaseUpload(output,mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',resumable=False)
 t=drive.files().update(fileId=TABLE,media_body=media,fields='id,name,parents,modifiedTime,md5Checksum,webViewLink').execute()
 verify=openpyxl.load_workbook(io.BytesIO(download(TABLE)),data_only=True);vs=verify['DRIVE'];vrows=[[vs.cell(r,c).value for c in range(1,10)] for r in range(2,vs.max_row+1) if str(vs.cell(r,2).value or '').strip().lower()==VIDEO]
 if len(vrows)!=1 or vrows[0][0]!='BEKLEMEDE' or vrows[0][2]!=data[2]:raise RuntimeError('Tablo doğrulaması başarısız')
 report['table']={'id':t['id'],'row':row,'name':t['name'],'url':t.get('webViewLink'),'title':vrows[0][2],'status':vrows[0][0]}
 print('İlk Voynich videosu, eşleşen kapak ve tablo satırı doğrulandı. YouTube işlemi yapılmadı.')
except Exception as e:
 report['error']=str(e)
 print('İşlem tam bitmedi:',str(e))
 raise
finally:
 Path('voynich_kuyruk_sonuc.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
