"""Private ZIP asset playback and deterministic FFmpeg sound/text overlays."""
import io
import json
import math
import re
import textwrap
import zipfile
from pathlib import Path
from flask import Blueprint, abort, jsonify, render_template, request, send_file

MAX_WAV = 12*1024*1024
ID = re.compile(r"^[0-9a-f]{32}$")
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
STYLES = {"minimal","impact","lower"}

def catalog(root):
    result=[]
    for path in (root/"_studio"/"kits").glob("*/kit.zip"):
        if not ID.fullmatch(path.parent.name): continue
        try:
            meta=json.loads((path.parent/"meta.json").read_text())
            with zipfile.ZipFile(path) as z:
                for info in z.infolist():
                    name=info.filename
                    if (not info.is_dir() and 44<=info.file_size<=MAX_WAV
                        and re.search(r"(?:^|/)assets/sfx/",name)
                        and name.lower().endswith(".wav") and len(name)<=500):
                        result.append({"kit":path.parent.name,"package":meta["name"],"entry":name,
                                       "name":name.split("/")[-1][:-4],"size":info.file_size})
        except (OSError, ValueError, KeyError, zipfile.BadZipFile): continue
    return result[:1000]

def wav(root,kit,entry):
    if not isinstance(kit,str) or not ID.fullmatch(kit) or not isinstance(entry,str):
        raise ValueError("Identificação inválida")
    if not re.search(r"(?:^|/)assets/sfx/",entry) or not entry.lower().endswith(".wav"):
        raise ValueError("Som inválido")
    with zipfile.ZipFile(root/"_studio"/"kits"/kit/"kit.zip") as z:
        info=z.getinfo(entry)
        if not 44<=info.file_size<=MAX_WAV: raise ValueError("Som excede limite")
        with z.open(info) as s: data=s.read(MAX_WAV+1)
    if len(data)>MAX_WAV or data[:4]!=b"RIFF" or data[8:12]!=b"WAVE":
        raise ValueError("WAV inválido")
    return data

def number(v,lo,hi):
    if isinstance(v,bool): raise ValueError("Valor inválido")
    x=float(v)
    if not math.isfinite(x) or not lo<=x<=hi: raise ValueError("Valor fora dos limites")
    return x

def validate_settings(root,data,duration):
    if not isinstance(data,dict): raise ValueError("Configuração inválida")
    style=data.get("style","minimal"); color=data.get("color","#e53945")
    if style not in STYLES or not isinstance(color,str) or not COLOR.fullmatch(color):
        raise ValueError("Estilo ou cor inválidos")
    items=data.get("effects",[])
    if not isinstance(items,list) or len(items)>12: raise ValueError("Até 12 efeitos por vídeo")
    available={(x["kit"],x["entry"]) for x in catalog(root)}
    effects=[]
    for e in items:
        if not isinstance(e,dict): raise ValueError("Efeito inválido")
        kit,entry=e.get("kit"),e.get("entry")
        if not isinstance(kit,str) or not isinstance(entry,str) or (kit,entry) not in available:
            raise ValueError("Efeito não encontrado")
        effects.append({"kit":kit,"entry":entry,"time":round(number(e.get("time"),0,max(0,duration-.01)),3),
                        "volume":round(number(e.get("volume",.35),0,1),3)})
    return {"effects":effects,"text_enabled":data.get("text_enabled") is True,"style":style,"color":color}

def scene_text_filter(project,cut,index,w,h,work):
    settings=project.get("sound_text",{})
    content=str(cut.get("texto","")).strip()
    if not settings.get("text_enabled") or not content or (index==0 and project.get("overlay")):
        return ""
    style=settings.get("style","minimal"); color=settings.get("color","#e53945")
    if style not in STYLES or not COLOR.fullmatch(color): return ""
    content="\n".join(textwrap.wrap(" ".join(content.split()),width=25 if w<h else 38)[:4])
    path=work/f"scene-{index:03d}.txt"
    path.write_text(content,encoding="utf-8")
    size=max(14,w//(24 if style=="impact" else 34))
    y="(h-th)/2" if style=="impact" else "h*0.72-th/2"
    x="(w-tw)/2" if style!="lower" else "w*0.07"
    d=float(cut["duracao"])
    fade=max(.05,min(.25,d/3))
    a=f"min(1,min(t/{fade},max(0,({d}-t)/{fade})))"
    return (f",drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:textfile={path}:"
            f"expansion=none:fontcolor=white:fontsize={size}:x={x}:y={y}:"
            f"box=1:boxcolor=0x{color[1:]}@0.78:boxborderw={max(4,w//80)}:alpha='{a}'")

def resolve_effects(effects,manifest):
    """SFX bound to a cut boundary ('cut': i, set by the automatic Sound Designer) follow the timeline that was
    actually rendered (render manifest, integer frames); one that accented a transition the resolver dropped
    is removed. Effects placed by hand keep their time. Without a manifest the times are used as they are."""
    if not manifest: return list(effects)
    fps=manifest["fps"]; cortes=manifest["cortes"]; total=manifest["frames"]/fps
    out=[]
    for e in effects:
        if "cut" in e:
            i=e["cut"]
            if not isinstance(i,int) or not 0<=i<len(cortes)-1: continue
            c=cortes[i]
            if e.get("needs_transition") and c["transicao"]=="cut": continue
            e={**e,"time":round(max(0.0,(c["start_frame"]+c["frames"])/fps-0.2),3)}
        if e["time"]<total: out.append(e)
    return out

def mix_effects(root,project,plan,base,work,run,threads):
    settings=project.get("sound_text",{})
    man=plan.get("manifest")
    effects=resolve_effects(settings.get("effects",[]),man) if man else [e for e in settings.get("effects",[]) if e["time"]<plan["duracao"]]
    if man is not None:
        # The manifest also records the audio events, so UI, Reviewer and mix read the same timeline.
        man["audio"]=[{k:e[k] for k in ("kit","entry","time","volume","cut") if k in e} for e in effects]
        try: (work/"render_manifest.json").write_text(json.dumps(man,ensure_ascii=False,indent=1),encoding="utf-8")
        except OSError: pass
    if not effects: return base
    args=["ffmpeg","-nostdin","-v","error","-y","-i",str(base)]
    filters=["[0:a]aresample=48000,volume=0.85[a0]"]
    labels=["[a0]"]
    for i,e in enumerate(effects,1):
        path=work/f"sfx-{i:02d}.wav"
        path.write_bytes(wav(root,e["kit"],e["entry"]))
        args+=["-i",str(path)]
        ms=round(e["time"]*1000)
        filters.append(f"[{i}:a]atrim=duration=15,aresample=48000,aformat=channel_layouts=stereo,volume={e['volume']},adelay={ms}:all=1[a{i}]")
        labels.append(f"[a{i}]")
    filters.append("".join(labels)+f"amix=inputs={len(labels)}:duration=first:normalize=0,alimiter=limit=0.95:level=false[out]")
    output=work/"sound-result.mp4"
    args+=["-filter_complex_threads",threads,"-filter_complex",";".join(filters),
           "-map","0:v:0","-map","[out]","-c:v","copy","-c:a","aac","-movflags","+faststart",str(output)]
    run(args)
    return output

def register(app,root,lock,pid_path,load,change,csrf):
    bp=Blueprint("sound",__name__)
    @bp.get("/sound")
    def page():
        return render_template("sound.html",csrf=csrf)
    @bp.get("/api/sound/catalog")
    def library():
        return jsonify(catalog(root))
    @bp.get("/api/sound/preview")
    def preview():
        try: data=wav(root,request.args.get("kit"),request.args.get("entry"))
        except (ValueError,KeyError,OSError,zipfile.BadZipFile): abort(404)
        return send_file(io.BytesIO(data),mimetype="audio/wav",download_name="preview.wav")
    @bp.post("/api/sound/<pid>")
    def settings(pid):
        p=pid_path(pid)
        with lock:
            obj=load(p)
            if obj["status"] in ("queued","analyzing","rendering"): abort(409,"Aguarde processamento")
            if not obj.get("plan"): abort(400,"Gere um roteiro primeiro")
            data=request.get_json(silent=True)
            try: result=validate_settings(root,data,obj["plan"]["duracao"])
            except (ValueError,TypeError,KeyError): abort(400,"Configuração de áudio ou texto inválida")
            change(p,sound_text=result,preview_available=False,export_available=False,status="planned",progress=100)
        return jsonify(result)
    app.register_blueprint(bp)


def master_loudness(path,work,run,target=-14.0,peak=-1.5):
    """Two-pass EBU R128 normalisation of the final mix to the Reels target (editor-video quality gate: -14 LUFS,
    true peak under -1 dBTP). The picture is copied; a file without audio is returned as is."""
    import json as _json, subprocess as _sp
    probe=_sp.run(["ffmpeg","-nostdin","-hide_banner","-i",str(path),"-map","0:a:0?","-af",
                   f"loudnorm=I={target}:TP={peak}:LRA=11:print_format=json","-f","null","-"],capture_output=True,timeout=900)
    err=probe.stderr.decode(errors="replace")
    k=err.rfind("{")
    if k<0 or "input_i" not in err[k:]: return path
    m=_json.loads(err[k:err.rfind("}")+1])
    if m.get("input_i") in (None,"-inf") or float(m["input_i"])<-70: return path   # silence: nothing to normalise
    out=Path(work)/"mastered.mp4"
    run(["ffmpeg","-nostdin","-loglevel","error","-y","-i",str(path),"-map","0:v:0","-map","0:a:0","-c:v","copy",
         "-af",f"loudnorm=I={target}:TP={peak}:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
               f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,"
               "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo","-c:a","aac","-b:a","192k","-ac","2","-movflags","+faststart",str(out)])
    return out
