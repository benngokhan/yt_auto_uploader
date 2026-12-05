"""Read-only audit: inspect YouTube channel, upcoming schedules and next queue candidate.
Never creates, updates, publishes or deletes videos, claims or files.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from uploader import get_google_clients, load_config, load_uploaded_ids
from sheets_metadata import get_next_scheduled_video
from quality_guard import held_names, require_quality_cleared


def main():
    youtube, drive = get_google_clients()
    channels = youtube.channels().list(part='snippet', mine=True).execute().get('items', [])
    if len(channels)!=1:
        raise RuntimeError('Kanal tekil değil')
    channel=channels[0]
    print('KANAL:', channel['snippet']['title'])
    video191=youtube.videos().list(part='snippet,status',id='kV84BCq3uQs').execute().get('items',[])
    if len(video191)!=1 or video191[0]['snippet']['channelId']!=channel['id']:
        raise RuntimeError('Önceki kayıt kanalda doğrulanamadı')
    print('SON BİLİNEN VİDEO:',json.dumps({'id':video191[0]['id'],'durum':video191[0]['status']['privacyStatus']},ensure_ascii=False))
    ids=[];page=None
    for _ in range(10):
        response=youtube.search().list(part='id',forMine=True,type='video',maxResults=50,order='date',pageToken=page).execute()
        ids.extend(x['id']['videoId'] for x in response.get('items',[]));page=response.get('nextPageToken')
        if not page:break
    if page:raise RuntimeError('Kanal listesi tamamlanamadı')
    ids=list(dict.fromkeys(ids)); scheduled=[]
    for i in range(0,len(ids),50):
        chunk=ids[i:i+50]; items=youtube.videos().list(part='snippet,status',id=','.join(chunk)).execute().get('items',[])
        if set(x['id'] for x in items)!=set(chunk):raise RuntimeError('Kanal video listesi eksik')
        for v in items:
            if v['snippet']['channelId']!=channel['id']:raise RuntimeError('Kanal uyuşmazlığı')
            when=v.get('status',{}).get('publishAt')
            if when:scheduled.append({'id':v['id'],'title':v['snippet']['title'],'publishAt':when,'status':v['status'].get('privacyStatus')})
    print('TARANAN VİDEO:',len(ids))
    print('PLANLI VİDEOLAR:',json.dumps(scheduled,ensure_ascii=False))
    query = "name = 'video_192.mp4' or name = 'video_193.mp4' or name = 'video_194.mp4'"
    token=None; originals=[]
    while True:
        listing=drive.files().list(q=query,fields='nextPageToken,files(id,name,parents,trashed,webViewLink,size)',pageSize=100,pageToken=token).execute()
        originals.extend(listing.get('files',[]));token=listing.get('nextPageToken')
        if not token:break
    print('192-194 DRIVE DOSYALARI:',json.dumps(originals,ensure_ascii=False))
    token=None; matches=[]
    while True:
        listing=drive.files().list(q="name contains '194'",fields='nextPageToken,files(id,name,parents,trashed,webViewLink,mimeType)',pageSize=100,pageToken=token).execute()
        matches.extend(listing.get('files',[]));token=listing.get('nextPageToken')
        if not token:break
    print('194 ARAMA SONUÇLARI:',json.dumps(matches,ensure_ascii=False))

    candidate=get_next_scheduled_video(drive,load_config()['drive_queue_folder_id'],skip_ids=load_uploaded_ids(Path('uploaded.txt')) | held_names(),video_type='short',require_cover=True)
    if not candidate:
        print('SIRADAKİ: bulunamadı');return
    require_quality_cleared(candidate['name'],candidate['id'])
    print('SIRADAKİ:',json.dumps({'name':candidate['name'],'title':candidate['title'],'file_id':candidate['id']},ensure_ascii=False))
    print('NOT: Kimlik eşleşmesi içerik kalite kontrolü değildir. Bu işlem salt okunurdur.')

if __name__=='__main__':main()
