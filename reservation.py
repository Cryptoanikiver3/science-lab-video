"""Prepare Metricool arguments only; no posting or credential storage."""
from datetime import datetime,time,timedelta
from zoneinfo import ZoneInfo
import json,re
JST=ZoneInfo('Asia/Tokyo')
def prepare(manifest,scheduled,published_keys,remaining_verified,now):
    if type(remaining_verified) is not int or remaining_verified<=0:raise ValueError('Quota unverified or exhausted')
    sha=manifest['sha256']
    if not re.fullmatch(r'[0-9a-f]{64}',sha) or manifest.get('audio_review_approved') is not True or manifest.get('technical_pass') is not True:raise ValueError('Reviewed asset unavailable')
    if not 30<=manifest['duration']<=60:raise ValueError('Invalid duration')
    url=manifest['video_url'];tag='short-'+sha[:16]
    if not re.fullmatch(r'https://github\.com/[\w.-]+/[\w.-]+/releases/download/'+tag+r'/short\.mp4',url):raise ValueError('Unexpected release URL')
    key='SL-'+sha
    if key in published_keys or any(key in p.get('text','') or url in p.get('media',[]) for p in scheduled):raise ValueError('Duplicate')
    now=now.astimezone(JST);date=datetime.combine(now.date(),time(19),JST)
    if date<=now+timedelta(minutes=15):date+=timedelta(days=1)
    while any(p.get('publicationDate',{}).get('dateTime','').startswith(date.date().isoformat()) and any(x.get('network')=='youtube' for x in p.get('providers',[])) for p in scheduled):date+=timedelta(days=1)
    if (date.year,date.month)!=(now.year,now.month):raise ValueError('Next month quota requires verification')
    info={'autoPublish':True,'draft':False,'media':[url],'providers':[{'network':'youtube'}],'publicationDate':{'dateTime':date.strftime('%Y-%m-%dT%H:%M:%S'),'timezone':'Asia/Tokyo'},'text':manifest['description']+'\n\n'+key,'youtubeData':{'title':manifest['title'],'type':'short','privacy':'public','madeForKids':False,'category':'SCIENCE_TECHNOLOGY','isAiGeneratedContent':True}}
    return {'blogId':'8599847','date':date.isoformat(),'info':json.dumps(info,ensure_ascii=False)}
