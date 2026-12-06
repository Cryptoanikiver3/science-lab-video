"""Context-specific Japanese pronunciation rules; original captions stay intact."""
import re
RULE_VERSION="coin-ja-v1"
# Match longest phrases first; do not rewrite unrelated compounds (表示, 発表, 表面).
RULES=(("表と裏","おもてとうら"),("表が","おもてが"),("表だ","おもてだ"),("表で","おもてで"),("表に","おもてに"),("表の","おもての"),("表を","おもてを"),("裏が","うらが"),("裏だ","うらだ"),("裏で","うらで"),("裏に","うらに"),("裏の","うらの"),("裏を","うらを"))
PATTERN=re.compile(r"(?<![一-龯])(?:"+"|".join(re.escape(a) for a,b in RULES)+r")")
# In this lesson every occurrence of 表/裏 is a coin face. Review unknown contexts.
def spoken(text):
    result=text
    for a,b in RULES:
        result=re.sub(r"(?<![発公代投指目図一覧代表])"+re.escape(a),b,result)
    if re.search(r"[表裏]",result):
        raise ValueError("Unreviewed coin face reading: "+result)
    return result
def verify_query(q,text):
    """Inspect the engine's actual synthesis mora sequence, not ASR kanji."""
    mora="".join(m["text"] for p in q["accent_phrases"] for m in p["moras"])
    expected=re.findall(r"おもてとうら|おもて|うら",text)
    observed=re.findall(r"オモテトウラ|オモテ|ウラ",mora)
    wanted=[x.translate(str.maketrans("おもてとうら","オモテトウラ")) for x in expected]
    assert observed==wanted,(wanted,observed,mora)
    return {"rule_version":RULE_VERSION,"expected":wanted,"engine_moras":mora,"passed":True}
if __name__=="__main__":
    assert spoken("全部表だったら、次は裏が出やすい。次も表と裏は半分ずつ。")=="全部おもてだったら、次はうらが出やすい。次もおもてとうらは半分ずつ。"
    assert spoken("表の割合、裏を選ぶ。")=="おもての割合、うらを選ぶ。"
    for s in ["発表する","表面を測る","表"]:
        try:spoken(s)
        except ValueError:pass
        else:raise AssertionError("unreviewed term accepted: "+s)
    from pathlib import Path
    import json
    cfg=json.loads(Path("episodes/coin-intuition-01.v10-audio.json").read_text())
    for i,s in enumerate(cfg["japanese_narration"]):
        print(i,spoken(s))
