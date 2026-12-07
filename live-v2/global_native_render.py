"""Independent native-language visual renderer for the existing scientific lesson.
Uses original scientific simulation, original per-scene audio, and native SRT.
Review only; never publishes. Japanese approved H voice and brand intro are separate gates.
"""
import argparse,copy,json,sys
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import video_engine_v7 as base
import video_engine_multilingual as ml

SCENES=("QUESTION","ANSWER","MODEL","SEQUENCES","COUNT","PAPER","BIAS","EXPERIMENT","RESULT","VARIATION","LAW","EXAMPLE","APPLICATION","LIMIT","TRY","NEXT")
TEXT={
"en":[("Will tails be next?","Five heads in a row"),("Still 50 / 50","Fair and independent tosses"),("Fairness is not independence","State the assumptions"),("Two specific sequences","Each has probability 1/64"),("Count the outcomes","20 arrangements versus one"),("Judgment under uncertainty","Tversky and Kahneman, 1974"),("Looks can deceive","Short samples vary"),("Test the mathematics","10,000 simulated groups"),("Exactly five heads","Simulation versus theory"),("Sample size matters","Standard deviation of a proportion"),("Law of large numbers","Variation shrinks with sample size"),("Five early heads","Expected total: 52.5 in 100"),("Beyond coins","Study design matters"),("Model versus measurement","Test the assumptions"),("Try it yourself","Record every outcome"),("Ask better questions","What would falsify the hypothesis?")],
"zh":[("下一次是反面吗？","连续五次正面"),("仍然是50% / 50%","公平且独立的投掷"),("公平不等于独立","明确模型假设"),("两种特定序列","概率均为1/64"),("计算可能的结果","20种排列与1种排列"),("不确定性下的判断","Tversky 与 Kahneman，1974"),("外观不等于概率","短样本存在波动"),("用计算检验理论","模拟10,000组实验"),("恰好五次正面","模拟结果与理论值"),("样本量的影响","比例的标准差"),("大数定律","样本量增大时波动减小"),("最初的五次正面","100次的期望总数为52.5"),("超越硬币实验","研究设计很重要"),("模型不等于实测","检验模型假设"),("亲自试一试","记录每一次结果"),("提出更好的问题","什么证据能够反驳假设？")],
"es":[("¿Saldrá cruz ahora?","Cinco caras consecutivas"),("Sigue siendo 50 / 50","Lanzamientos justos e independientes"),("Equilibrio no es independencia","Explicita los supuestos"),("Dos secuencias concretas","Cada una tiene probabilidad 1/64"),("Contemos los resultados","20 ordenaciones frente a una"),("Juicio bajo incertidumbre","Tversky y Kahneman, 1974"),("Las apariencias engañan","Las muestras pequeñas varían"),("Pongamos a prueba la teoría","10.000 grupos simulados"),("Exactamente cinco caras","Simulación frente a teoría"),("Importa el tamaño muestral","Desviación típica de una proporción"),("Ley de los grandes números","La variabilidad disminuye"),("Cinco caras iniciales","Total esperado: 52,5 en 100"),("Más allá de las monedas","Importa el diseño del estudio"),("Modelo frente a medición","Comprueba los supuestos"),("Pruébalo tú mismo","Registra todos los resultados"),("Haz mejores preguntas","¿Qué refutaría la hipótesis?")]
}
LABELS={
"en":{"heads":"H","tails":"T","prediction":"Your prediction?","fifty":"50% / 50%","legend":"Teal: simulation | Gold: theory","five":"Five heads","sim":"simulation","theory":"theory","sd":"Theoretical standard deviation","seq":"Both: 1 / 64","source":"COMPUTER SIMULATION / ORIGINAL GRAPHICS"},
"zh":{"heads":"正","tails":"反","prediction":"你的预测？","fifty":"50% / 50%","legend":"青色：模拟｜金色：理论","five":"五次正面","sim":"模拟","theory":"理论","sd":"理论标准差","seq":"均为 1 / 64","source":"计算机模拟 / 原创图表"},
"es":{"heads":"C","tails":"X","prediction":"¿Tu predicción?","fifty":"50% / 50%","legend":"Turquesa: simulación | Dorado: teoría","five":"Cinco caras","sim":"simulación","theory":"teoría","sd":"Desviación típica teórica","seq":"Ambas: 1 / 64","source":"SIMULACIÓN INFORMÁTICA / GRÁFICOS ORIGINALES"}}
def slide(lang,ep,i,sim,portrait=False):
    assert ep["scenes"][i][0]==SCENES[i]
    title,sub=TEXT[lang][i];q=LABELS[lang];sec=SCENES[i]
    W,H=(1080,1920) if portrait else (1920,1080)
    im=Image.new("RGB",(W,H),"#101923");d=ImageDraw.Draw(im)
    C="#3DDAC1";T="#F1F7FA";M="#B4C8D5";G="#E0A45A";P="#172B3B"
    def text(x,y,s,z=45,col=T,anchor="mt",width=None):
        f=ImageFont.truetype(base.FONT,z,index=0)
        if width:
            while z>22 and d.textlength(s,font=f)>width:
                z-=2;f=ImageFont.truetype(base.FONT,z,index=0)
            assert d.textlength(s,font=f)<=width,(lang,i,"text overflow")
        d.text((x,y),s,font=f,fill=col,anchor=anchor)
    def center(y,s,z=45,col=T):text(W//2,y,s,z,col,width=W-160)
    text(70,55,"SCIENCE LAB",46,C,"lt");text(W-70,65,f"{i+1:02d} / 16",30,M,"rt")
    d.line((70,118,W-70,118),fill=C,width=3)
    center(165,title,66,C);center(255,sub,38,M)
    top=355;bottom=1200 if portrait else 810
    d.rounded_rectangle((70,top,W-70,bottom),25,fill=P)
    if sec in ("QUESTION","ANSWER","EXAMPLE"):
        y=top+int((bottom-top)*.34);r=min(64,(W-160)/14)
        for j in range(6):
            x=W*(.13+.148*j);d.ellipse((x-r,y-r,x+r,y+r),fill=P if j==5 else "#AD8348",outline=C if j==5 else G,width=5)
            text(x,y,"?" if j==5 else q["heads"],int(r*.8),C if j==5 else T,"mm")
        center(top+int((bottom-top)*.68),q["prediction"] if sec=="QUESTION" else (q["fifty"] if sec=="ANSWER" else "5 + 47.5 = 52.5"),54,C)
    elif sec in ("RESULT","EXPERIMENT","COUNT"):
        if sec=="COUNT":
            center(top+100,"C(6,3) = 20",64,C);center(top+240,"C(6,6) = 1",64,G)
        else:
            x0=130;x1=W-130;y0=bottom-100;y1=top+80
            vals=sim["histogram"];maxv=max(max(vals)/10000,max(sim["theory"]))*1.16;bw=(x1-x0)/11
            for k in range(11):
                x=x0+k*bw;v=vals[k]/10000;th=sim["theory"][k]
                d.rectangle((x+3,y0-(y0-y1)*v/maxv,x+bw*.47,y0),fill=C)
                d.rectangle((x+bw*.50,y0-(y0-y1)*th/maxv,x+bw*.92,y0),fill=G)
                text(x+bw*.5,y0+10,str(k),24,M)
            center(top+15,q["legend"],32)
            center(bottom-48,f'{q["five"]}: {q["sim"]} {sim["exact_five_fraction"]*100:.2f}% | {q["theory"]} {sim["exact_five_theory"]*100:.2f}%',30,C)
    elif sec in ("VARIATION","LAW"):
        ns=[10,100,1000,10000];vals=[50/(n**.5) for n in ns];y0=bottom-95;bw=(W-260)/4
        for k,v in enumerate(vals):
            x=130+k*bw+bw*.18;y=y0-v/16*(y0-top-100)
            d.rectangle((x,y,x+bw*.55,y0),fill=C);text(x+bw*.275,y-38,f"{v:.2f}%",28);text(x+bw*.275,y0+15,f"n={ns[k]}",26,M)
        center(top+15,q["sd"],32)
    elif sec=="SEQUENCES":
        center(top+65," ".join([q["heads"]]*6),64,G)
        center(top+170," ".join([q["heads"],q["tails"]]*3),64,C)
        center(bottom-105,q["seq"],50)
    elif sec=="PAPER":
        center(top+75,"Tversky & Kahneman",56,C);center(top+175,"Science 185 (1974)",42);center(bottom-100,"DOI: 10.1126/science.185.4157.1124",30,M)
    else:
        center(top+int((bottom-top)*.3),title,56,C);center(top+int((bottom-top)*.57),sub,38)
    # Native time-aligned SRT is separate; reserve clean subtitle space.
    center(1320 if portrait else 865,sub,42,T)
    center(1640 if portrait else 1000,q["source"],25,M)
    return im
def main():
    p=argparse.ArgumentParser();p.add_argument("--language",choices=TEXT,required=True);p.add_argument("--output",required=True);p.add_argument("--preview-only",action="store_true");a=p.parse_args()
    ep="episodes/coin-intuition-01.json";tr="episodes/coin-intuition-01.multilingual.json";out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    e=json.loads(Path(ep).read_text());s=base.simulation()
    for i in range(16):
        for portrait in (False,True):
            im=slide(a.language,e,i,s,portrait)
            if i in (0,8,9):im.save(out/f'preview-{i}-{"short" if portrait else "main"}.png')
    if a.preview_only:return
    # Replace only visual generation in this process; original TTS and independent timing preserved.
    base.slide=lambda ep,i,sim,portrait=False:slide(a.language,ep,i,sim,portrait)
    ml.render(a.language,ep,tr,out)
    m=json.loads((out/"manifest.json").read_text());m.update(schema_version=16,embedded_subtitle=None,visual_language=a.language,review_only=True,brand_intro_integrated=False,publish=False)
    (out/"manifest.json").write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding="utf-8")
    slide(a.language,e,0,s).save(out/"thumbnail.jpg",quality=92)
if __name__=="__main__":main()
