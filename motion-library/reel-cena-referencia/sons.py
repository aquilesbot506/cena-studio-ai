"""Desenho de som do Reel: som real dos takes + efeitos casados com cortes e motions."""
import json, subprocess
P = "/Users/apple/EDIT-IA-PRO/bastidores-camara-2/reel-cena/"
def dur(f): return float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",P+f],capture_output=True,text=True).stdout)
S = "assets/sfx/"; R = "assets/somreal/"
ev = [
 # som real (ambiência de montagem), casado ao media-start de cada plano
 (R+"a9487.wav",2.0,0.45,2.0,0.0),(R+"b9487.wav",4.0,0.7,2.0,2.5),(R+"b9488.wav",6.0,0.55,2.0,2.0),
 (R+"a9488.wav",8.0,0.5,1.5,1.5),(R+"a9491.wav",9.5,0.65,2.0,2.5),(R+"c9491.wav",13.5,0.55,2.5,5.0),(R+"h9492.wav",18.0,0.3,1.9,3.6),(R+"a9504.wav",22.0,0.3,2.0,1.0),
 (R+"a9504.wav",28.0,0.3,2.0,6.5),
 # gancho
 (S+"impact-bass-1.mp3",0.0,0.85),(S+"whoosh-cinematic.mp3",0.0,0.3,1.0),(S+"glitch-2.mp3",0.82,0.4,0.3),
 (S+"rewind.wav",1.0,0.7,1.0),(S+"flash.wav",1.95,0.5),
 # antes
 (S+"deep-whoosh.wav",2.05,0.4,1.6),(S+"swish-whoosh-large.wav",3.75,0.55),(S+"snap.wav",4.2,0.35),
 (S+"fast-whoosh.wav",5.85,0.65),(S+"metal_hit.wav",6.35,0.35),(S+"glitch-2.mp3",6.3,0.18,0.25),
 # montagem
 (S+"fast-whoosh.wav",7.8,0.6),(S+"dull-thud.wav",8.05,0.6),(S+"swish-whoosh-large.wav",9.3,0.55),(S+"snap.wav",9.75,0.3),
 (S+"fast-whoosh.wav",11.3,0.6),(S+"gears.wav",11.6,0.35),(S+"charge.wav",11.65,0.3),(S+"metal_hit.wav",12.0,0.4),
 (S+"swish-whoosh-large.wav",13.3,0.55),(S+"bass-impact.wav",13.85,0.55),
 # contagem
 (S+"synth_hit.wav",16.5,0.5),(S+"synth_hit.wav",17.0,0.55),(S+"synth_hit.wav",17.5,0.6),(S+"metal_riser.wav",16.2,0.45),
 # drop
 (S+"bass-impact.wav",18.0,1.0),(S+"impact-bass-2.mp3",18.0,0.6),(S+"glitch-logo.wav",18.85,0.35),
 (S+"whoosh_ar.wav",19.6,0.55),(S+"synth_hit.wav",19.92,0.4),
 (S+"snap.wav",20.0,0.3),(S+"snap.wav",20.5,0.3),(S+"snap.wav",21.0,0.35),
 (S+"fast-whoosh.wav",21.85,0.6),(S+"fast-whoosh.wav",23.8,0.6),(S+"metal_hit.wav",24.32,0.35),(S+"glitch-2.mp3",24.3,0.18,0.25),
 (S+"whoosh_ar.wav",25.6,0.55),(S+"flash.wav",26.0,0.4),(S+"swish-whoosh-large.wav",27.8,0.55),(S+"dull-thud.wav",28.05,0.5),
 (S+"fast-whoosh.wav",29.8,0.55),(S+"synth_hit.wav",30.05,0.35),
 # assinatura
 (S+"flash.wav",31.95,0.5),(S+"impact-bass-1.mp3",32.0,0.85),(S+"glitch-logo.wav",32.05,0.4),(S+"whoosh-cinematic.mp3",32.0,0.3,3.0),
]
out = []
for e in ev:
    f, t, v = e[0], e[1], e[2]
    d = e[3] if len(e) > 3 else dur(f)
    m = e[4] if len(e) > 4 else 0
    d = round(min(d, dur(f) - m, 37.0 - t), 3)
    out.append({"src": f, "t": t, "v": v, "d": d, "m": m})
out.sort(key=lambda x: x["t"])
ends = []
for s in out:
    for i, e in enumerate(ends):
        if e <= s["t"]: s["lane"] = i; ends[i] = s["t"] + s["d"]; break
    else:
        s["lane"] = len(ends); ends.append(s["t"] + s["d"])
json.dump(out, open(P + "ferramentas/sons.json", "w"), indent=0)
print(len(out), "sons em", len(ends), "faixas")
