import hashlib, json, re
from pathlib import Path

def sha(b):
    return hashlib.sha256(b).hexdigest()

def parse(b):
    text=b.decode('utf-8-sig').replace('\r\n','\n').strip()
    rows=[x.split('\n') for x in re.split(r'\n\s*\n',text)]
    if any(len(r)<3 or not r[0].isdigit() or ' --> ' not in r[1] for r in rows):
        raise ValueError('invalid SRT')
    if len({r[0] for r in rows})!=len(rows): raise ValueError('duplicate cue')
    return rows

def repair(original, expected_sha, changes, line_limit=22):
    if sha(original)!=expected_sha: raise ValueError('source hash mismatch')
    rows=parse(original); old=[r[:] for r in rows]; seen=set()
    for p in changes:
        i=p['index']
        if i in seen or i<0 or i+1>=len(rows) or i+1 in seen: raise ValueError('overlapping patch')
        a,b=rows[i:i+2]
        if [a[2:],b[2:]]!=p['before'] or a[1].split(' --> ')[1]!=b[1].split(' --> ')[0]: raise ValueError('cue precondition')
        after=p['after']
        if len(after)!=2 or any(not x or len(x)>2 or any(not t or len(t)>line_limit for t in x) for x in after): raise ValueError('layout constraint')
        if ''.join(a[2:]+b[2:])!=''.join(after[0]+after[1]): raise ValueError('content change')
        a[2:]=after[0]; b[2:]=after[1]; seen.update([i,i+1])
    assert all(r[:2]==s[:2] for r,s in zip(rows,old))
    assert all(rows[i]==old[i] for i in range(len(rows)) if i not in seen)
    return ('\n\n'.join('\n'.join(r) for r in rows)+'\n').encode()

def decision(evidence):
    required=('media_integrity','science','caption_alignment','actual_listening','rights','channel_identity','free_quota')
    missing=[k for k in required if not isinstance(evidence.get(k),dict) or evidence[k].get('pass') is not True or not evidence[k].get('ref')]
    return {'status':'BLOCKED' if missing else 'READY_FOR_PRIVATE_UPLOAD_VERIFICATION','missing':missing,'publish':False}

if __name__=='__main__':
    import sys
    src,patch,dest=map(Path,sys.argv[1:4]); p=json.loads(patch.read_text()); data=src.read_bytes()
    out=repair(data,p['source_sha256'],p['changes'],p.get('line_limit',22))
    dest.write_bytes(out)
    print(json.dumps({'source_sha256':sha(data),'output_sha256':sha(out),'changed_cue_pairs':len(p['changes']),'alignment_verified':False,'publish':False}))
