"""Bounded read-only first-release inventory. No video IDs, titles, descriptions or credentials logged."""
import os, json, datetime
from collections import Counter
import four_channel_oauth as auth
from four_channel_operations_audit import EXPECTED, fixed_auth, get, safe_error
def inventory(lang,raw):
    channel,token=fixed_auth(lang,raw)
    c=get("channels",token,part="id,contentDetails",mine="true")
    assert not c.get("nextPageToken") and len(c["items"])==1 and c["items"][0]["id"]==channel
    playlist=c["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids=[]; page=None; seen=set()
    for _ in range(10):
        args=dict(part="contentDetails",playlistId=playlist,maxResults=50)
        if page:args["pageToken"]=page
        r=get("playlistItems",token,**args)
        ids.extend(x["contentDetails"]["videoId"] for x in r["items"])
        page=r.get("nextPageToken")
        if not page:break
        assert page not in seen
        seen.add(page)
    assert not page and len(ids)==len(set(ids)), "incomplete or duplicate inventory"
    counts=Counter(); legacy=0; marked=0; scheduled=0; processed=0
    for i in range(0,len(ids),50):
        group=ids[i:i+50]
        r=get("videos",token,part="snippet,status,processingDetails",id=",".join(group))
        assert not r.get("nextPageToken") and {x["id"] for x in r["items"]}==set(group)
        for v in r["items"]:
            assert v["snippet"]["channelId"]==channel
            s=v["status"]; counts[s.get("privacyStatus","unknown")]+=1
            lines=v["snippet"].get("description","").splitlines()
            legacy+=int(any(x.startswith("SCIENCE-LAB-V9-coin-intuition-01-") for x in lines))
            marked+=int(any(x.startswith("SL-") and len(x)==67 for x in lines))
            scheduled+=int(bool(s.get("publishAt")))
            processed+=int(v.get("processingDetails",{}).get("processingStatus")=="succeeded")
    return dict(identity_verified=True,inventory_complete=True,total=len(ids),privacy=dict(counts),legacy_v9_markers=legacy,hash_marker_count=marked,scheduled_count=scheduled,processed_count=processed,exact_v3_asset_match_verified=False)
def main():
    result={}
    for lang in EXPECTED:
        try:result[lang]=inventory(lang,os.environ[auth.SECRET_NAMES[lang]])
        except Exception as e:result[lang]=dict(inventory_complete=False,error=safe_error(e))
    print("FIRST_RELEASE_INVENTORY_V1 "+json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),channels=result,complete=sum(x["inventory_complete"] for x in result.values()),quota_remaining=None,exact_v3_match_verified=False,writes=0,publish=False)),flush=True)
if __name__=="__main__":main()
