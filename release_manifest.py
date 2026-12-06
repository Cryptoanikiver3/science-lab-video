import json,sys,re
from pathlib import Path
from quality_gate import check
p=Path(sys.argv[1]);repo,run_id,approved=sys.argv[2:]
q=check(p)
assert re.fullmatch(r'[\w.-]+/[\w.-]+',repo) and run_id.isdigit()
assert approved==q['sha256']
m=json.loads((p/'short.json').read_text());tag='short-'+approved[:16]
manifest={'schema_version':6,'release_tag':tag,'render_run_id':run_id,'sha256':approved,'technical_pass':True,'audio_review_approved':True,'approval_method':'manual workflow dispatch after listening to exact SHA256','title':m['title'],'description':m['description'],'video_url':f'https://github.com/{repo}/releases/download/{tag}/short.mp4','subtitle_url':f'https://github.com/{repo}/releases/download/{tag}/short.srt','duration':q['duration'],'youtube':{'type':'short','privacy':'public','madeForKids':False,'category':'SCIENCE_TECHNOLOGY','isAiGeneratedContent':True},'publish_target':'Metricool brand 8599847','dedupe_key':approved}
(p/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
