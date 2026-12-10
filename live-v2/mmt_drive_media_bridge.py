"""Read-only MMT private media bridge. No YouTube calls or artifact uploads."""
import hashlib,json,os,re,sys,urllib.parse,urllib.request
from pathlib import Path
LANGS={'ja','en','zh','es'}
KINDS={'main','short'}
MAX_MANIFEST=128*1024
MAX_MEDIA=64*1024*1024
MAX_TOTAL=160*1024*1024
EXPECTED={'ja':'UCinr8S7D1m0nYoUAnCxj13A','en':'UCCIFt0I1Qe_IQsYiYEdbq6Q','zh':'UC4l6zxQjxeaKNjY9hc7iQ4w','es':'UCimncleoYLdhHPcEa_OtkrQ'}
def need(ok,code):
    if not ok: raise ValueError(code)
def valid_id(s): return isinstance(s,str) and re.fullmatch(r'[A-Za-z0-9_-]{10,160}',s) is not None
def valid_hash(s): return isinstance(s,str) and re.fullmatch(r'[0-9a-f]{64}',s) is not None
def validate(m):
    need(m.get('schema')=='science-lab-media-bridge-v1' and m.get('episode')=='MMT_EP01' and m.get('publish') is False,'manifest_gate')
    rows=m['files']
    need(len(rows)==8 and {(x['language'],x['kind']) for x in rows}=={(l,k) for l in LANGS for k in KINDS},'matrix_gate')
    for x in rows:
        need(x['expected_channel_id']==EXPECTED[x['language']],'channel_gate')
        need(valid_id(x['drive_file_id']) and valid_hash(x['media_sha256']),'id_gate')
        need(Path(x['media_file']).name==x['media_file'] and x['media_file'].endswith('.mp4') and 0<x['size_bytes']<=MAX_MEDIA,'media_gate')
        need(x.get('publish') is False and x.get('privacy_initial')=='private','publish_gate')
    need(len({x['drive_file_id'] for x in rows})==8 and len({x['media_file'] for x in rows})==8 and sum(x['size_bytes'] for x in rows)<=MAX_TOTAL,'size_gate')
    return rows
def hashstream(f,limit):
    h=hashlib.sha256();n=0
    while True:
        b=f.read(1024*1024)
        if not b:break
        n+=len(b)
        need(n<=limit,'stream_size_gate')
        h.update(b)
    return n,h.hexdigest()
def verify(rows,opener):
    checks=[]
    for x in rows:
        with opener(x) as f:n,h=hashstream(f,x['size_bytes'])
        need(n==x['size_bytes'] and h==x['media_sha256'],'hash_gate')
        checks.append({'language':x['language'],'kind':x['kind'],'verified':True})
    return checks
def local(manifest,root):
    return verify(validate(json.loads(Path(manifest).read_text())),lambda x:(Path(root)/x['media_file']).open('rb'))
def remote():
    raw=os.environ.get('SCIENCE_LAB_DRIVE_READ_JSON','')
    need(bool(raw),'missing_secret')
    cfg=json.loads(raw)
    need(valid_id(cfg.get('manifest_id')) and valid_hash(cfg.get('manifest_sha256')),'config_gate')
    fields=('client_id','client_secret','refresh_token')
    need(all(isinstance(cfg.get(k),str) and cfg[k] for k in fields),'config_gate')
    data={k:cfg[k] for k in fields};data['grant_type']='refresh_token'
    with urllib.request.urlopen(urllib.request.Request('https://oauth2.googleapis.com/token',data=urllib.parse.urlencode(data).encode()),timeout=20) as f:t=json.load(f)
    scopes=set(t.get('scope','').split())
    need(bool(scopes&{'https://www.googleapis.com/auth/drive.readonly','https://www.googleapis.com/auth/drive.file'}),'scope_gate')
    need('https://www.googleapis.com/auth/drive' not in scopes,'excessive_scope_gate')
    headers={'Authorization':'Bearer '+t['access_token']}
    def get(id,params):
        need(valid_id(id),'id_gate')
        return urllib.request.urlopen(urllib.request.Request('https://www.googleapis.com/drive/v3/files/'+id+'?'+urllib.parse.urlencode(params),headers=headers),timeout=45)
    with get(cfg['manifest_id'],{'fields':'id,trashed,shared,sha256Checksum'}) as f:mm=json.load(f)
    need(mm.get('trashed') is False and mm.get('shared') is False and mm.get('sha256Checksum')==cfg['manifest_sha256'],'manifest_metadata_gate')
    with get(cfg['manifest_id'],{'alt':'media'}) as f:b=f.read(MAX_MANIFEST+1)
    need(len(b)<=MAX_MANIFEST and hashlib.sha256(b).hexdigest()==cfg['manifest_sha256'],'manifest_hash_gate')
    rows=validate(json.loads(b))
    def opener(x):
        with get(x['drive_file_id'],{'fields':'id,mimeType,size,sha256Checksum,trashed,shared'}) as f:m=json.load(f)
        need(m.get('id')==x['drive_file_id'] and m.get('trashed') is False and m.get('shared') is False and m.get('mimeType')=='video/mp4' and int(m.get('size',-1))==x['size_bytes'] and m.get('sha256Checksum')==x['media_sha256'],'drive_metadata_gate')
        return get(x['drive_file_id'],{'alt':'media'})
    return verify(rows,opener)
if __name__=='__main__':
    try:
        if len(sys.argv)==4 and sys.argv[1]=='local':rows=local(sys.argv[2],sys.argv[3])
        elif len(sys.argv)==2 and sys.argv[1]=='remote':rows=remote()
        else:raise ValueError('mode_gate')
        print(json.dumps({'verified':len(rows),'files':rows,'publish':False,'youtube_writes':0}))
    except Exception as e:
        allowed={'missing_secret','scope_gate','excessive_scope_gate','config_gate','manifest_metadata_gate','manifest_hash_gate','manifest_gate','channel_gate','matrix_gate','id_gate','media_gate','publish_gate','size_gate','drive_metadata_gate','stream_size_gate','hash_gate','mode_gate'}
        reason=str(e) if isinstance(e,ValueError) and str(e) in allowed else type(e).__name__
        print(json.dumps({'verified':0,'reason':reason,'publish':False,'youtube_writes':0}));sys.exit(1)
