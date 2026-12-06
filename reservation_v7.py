"""Plan V7 full video and excerpt; network submission is by the connected scheduler."""
from datetime import datetime,timedelta,time
from zoneinfo import ZoneInfo
import json,re
JST=ZoneInfo('Asia/Tokyo')
def plan(manifest,scheduled,published_keys,remaining_verified,now,main_day,short_day):
    assert type(remaining_verified) is int and remaining_verified>=2,'Two verified slots required'
    assert manifest['schema_version']==7 and manifest['technical_pass'] is True and manifest['audio_review_approved'] is True
    assert manifest['publish'] is True and manifest['episode_id']
    now=now.astimezone(JST); main=datetime.combine(main_day,time(18),JST); short=datetime.combine(short_day,time(18),JST)
    assert main>now+timedelta(minutes=15) and short>main
    assert (main.year,main.month)==(short.year,short.month)==(now.year,now.month),'Verify monthly quota separately'
    assert main.weekday() in (0,2,4),'Main must align with Instagram'
    def networks(p):return {x['network'] for x in p.get('providers',[])}
    def day(p):return p.get('publicationDate',{}).get('dateTime','')[:10]
    assert any(day(p)==str(main_day) and 'instagram' in networks(p) and p.get('autoPublish') is True for p in scheduled),'Instagram same-day reservation required'
    for dt in (main,short):
        assert not any(day(p)==str(dt.date()) and 'youtube' in networks(p) for p in scheduled),'Occupied YouTube day'
    posts=[]
    for kind,dt in [('main',main),('short',short)]:
        metric=manifest['metrics'][kind];sha=metric['sha256'];assert re.fullmatch('[a-f0-9]{64}',sha)
        assert (270<=metric['duration']<=360 if kind=='main' else 30<=metric['duration']<=60)
        key='SL-'+sha
        url=manifest['assets'][kind]
        assert re.fullmatch(r'https://github\.com/Cryptoanikiver3/science-lab-video/releases/download/[\w.-]+/'+kind+r'\.mp4',url)
        assert key not in published_keys and not any(key in p.get('text','') or url in p.get('media',[]) for p in scheduled)
        desc=manifest['description']+'\n'+key
        # Do not invent related-video URLs; a short is reserved only after
        # the real main video's public URL and publication are verified.
        info={'autoPublish':True,'draft':False,'media':[url],'providers':[{'network':'youtube'}],'publicationDate':{'dateTime':dt.strftime('%Y-%m-%dT%H:%M:%S'),'timezone':'Asia/Tokyo'},'text':desc,'youtubeData':{'title':manifest['title']+(' #Shorts' if kind=='short' else ''),'type':'video' if kind=='main' else 'short','privacy':'public','madeForKids':False,'category':'SCIENCE_TECHNOLOGY','isAiGeneratedContent':True}}
        posts.append({'kind':kind,'blogId':'8599847','date':dt.isoformat(),'info':json.dumps(info,ensure_ascii=False),'hold_until_main_public':kind=='short'})
    return posts
