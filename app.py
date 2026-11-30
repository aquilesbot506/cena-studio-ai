import os, json, uuid, shutil, subprocess, threading, queue, secrets, hmac, time, math, urllib.request
from pathlib import Path
from studio import register as register_studio
from intelligence import register as register_intelligence, ai_settings, chat_json, vision_plan, AIError
from sound import register as register_sound, mix_effects, scene_text_filter, master_loudness
from creative import register as register_creative, create_storyboard, ai_config_status
from intelligence import gateway
from system import register as register_system
from version import VERSION
from taskqueue import TaskQueue
from workertoken import WORKER_PATHS, valid as worker_token_valid
from pro_worker_token import PATHS as PRO_WORKER_PATHS, valid as pro_worker_valid
from gate import acquire_ffmpeg, release_ffmpeg
from auto import register as register_auto, run_auto
from flask import Flask, request, jsonify, render_template, send_from_directory, abort, Response
from werkzeug.utils import secure_filename

app = Flask(__name__)
ROOT = Path(os.environ.get("DATA_DIR", "./data")).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
USER = os.getenv("STUDIO_USER", "admin")
PASSWORD = os.getenv("STUDIO_PASSWORD", "")
if len(PASSWORD) < 12:
    raise RuntimeError("STUDIO_PASSWORD deve ter ao menos 12 caracteres")
app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("MAX_UPLOAD_GB", "10")) * 1024**3
THREADS = str(max(1, min(4, int(os.getenv("RENDER_THREADS", "2")))))
TOKEN = secrets.token_hex(32)
app.config["CSRF_TOKEN"] = TOKEN
LOCK = threading.RLock()
TASKS = TaskQueue(ROOT/"_studio"/"queue.db")
VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
FORMATS = {"9:16":(1080,1920), "16:9":(1920,1080), "1:1":(1080,1080), "4:5":(1080,1350)}
LOOKS = {"Natural":"eq=contrast=1.02:saturation=1.02", "Dark Premium":"eq=contrast=1.15:brightness=-0.035:saturation=0.85", "Cinematic Contrast":"eq=contrast=1.12:saturation=1.08:gamma=0.98", "Warm Cinema":"colorbalance=rs=.04:bs=-.04,eq=contrast=1.08", "Film Look":"eq=contrast=0.96:saturation=0.8:gamma=1.04", "Preto e branco":"hue=s=0", "Low Light Recovery":"eq=gamma=1.18:contrast=0.98:brightness=0.02:saturation=1.04,unsharp=5:5:0.25", "Neon Night":"eq=contrast=1.12:saturation=1.18:gamma=0.97,colorbalance=bs=0.05:rs=0.03:bh=-0.03,unsharp=5:5:0.3", "Teal & Orange":"colorbalance=rs=-0.05:bs=0.07:rh=0.07:bh=-0.07,eq=contrast=1.08:saturation=1.08"}
# CENA film LUT (from the approved Reel: filmic curve, lifted blacks without crushing, magenta -> carmine; keeps skin and LEDs)
LOOKS["CENA Filme"] = "lut3d=file=" + str(Path(__file__).resolve().parent / "static" / "luts" / "cena.cube")
STYLES = {"Cinematográfico":4, "High Energy":2, "Institucional premium":5, "Equipment Showcase":3, "Behind the Scenes":4, "Comercial Ads":3, "Minimalista Premium":5, "Technology Motion":3}

@app.before_request
def protect():
    if request.path == "/health": return
    bearer = request.headers.get("Authorization","")
    if bearer.startswith("Bearer "):
        # Worker credential: only the HyperFrames worker endpoints, never the dashboard or project APIs.
        # No CSRF here: bearer tokens are not sent automatically by browsers.
        if WORKER_PATHS.match(request.path) and worker_token_valid(ROOT, bearer[7:].strip()): return
        if PRO_WORKER_PATHS.fullmatch(request.path) and pro_worker_valid(ROOT, bearer[7:].strip()): return
        return Response("Credencial do worker inválida para este recurso",403)
    a = request.authorization
    if not a or not hmac.compare_digest(a.username or "", USER) or not hmac.compare_digest(a.password or "", PASSWORD):
        return Response("Autenticação necessária",401,{"WWW-Authenticate":'Basic realm="CENA Studio AI"'})
    if request.method not in ("GET","HEAD","OPTIONS") and not hmac.compare_digest(request.headers.get("X-Studio-CSRF",""),TOKEN):
        abort(403)

@app.context_processor
def inject_version(): return {"version":VERSION}

@app.after_request
def headers(r):
    r.headers["X-Content-Type-Options"]="nosniff"
    r.headers["X-Frame-Options"]="DENY"
    r.headers["Referrer-Policy"]="no-referrer"
    if "Cache-Control" not in r.headers or not request.path.startswith(("/fonts/","/static/")):
        r.headers["Cache-Control"]="no-store" if not request.path.startswith(("/fonts/","/static/")) else r.headers.get("Cache-Control","public, max-age=86400")
    return r

def pid_path(pid):
    try:
        if str(uuid.UUID(pid)) != pid: raise ValueError()
    except (ValueError, AttributeError): abort(404)
    p = ROOT / pid
    if not (p / "project.json").is_file(): abort(404)
    return p

def save(p, obj):
    with LOCK:
        tmp = p / "project.tmp"
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2),encoding="utf-8")
        tmp.replace(p/"project.json")

def load(p):
    with LOCK: return json.loads((p/"project.json").read_text(encoding="utf-8"))

def change(p, **kw):
    with LOCK:
        obj=load(p); obj.update(kw); save(p,obj); return obj

from executor import run, Cancelled
import executor
import creative_engine as engine
from direction import ROLES

def probe(path):
    data=json.loads(run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],60))
    streams=data["streams"]
    v=next((s for s in streams if s["codec_type"]=="video"),None)
    dur=float(data.get("format",{}).get("duration",0))
    if not math.isfinite(dur) or dur<=0: raise ValueError("Duração inválida")
    if not v: raise ValueError("Arquivo sem vídeo")
    try:
        num,den=(v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1").split("/")
        fps=round(float(num)/float(den),2) if float(den) else 30.0
    except (ValueError,ZeroDivisionError): fps=30.0
    return {"duration":round(dur,3),"width":v["width"],"height":v["height"],"fps":fps,"audio":any(s["codec_type"]=="audio" for s in streams)}

def call_ai(project, media):
    model=ai_settings(ROOT)["director"]
    instruction=("Você é diretor audiovisual. Responda somente JSON com roteiro (string), titulo (string), "
                 "e cortes (lista de objetos contendo arquivo, inicio e duracao em segundos). "
                 "Use apenas os IDs de mídia informados. Respeite as durações e o limite total. "
                 "Não invente o conteúdo visual dos clipes: você só recebeu metadados. "
                 "Organize a narrativa em abertura, desenvolvimento e encerramento. "
                 "Em cada corte, inclua os campos opcionais intencao e texto (sugestão de texto na tela, não uma legenda transcrita). "
                 "Não invente especificações, ofertas ou provas. Para aftermovies priorize ritmo visual, não corte por silêncio. Português brasileiro.")
    payload={"model":model,"messages":[{"role":"system","content":instruction},{"role":"user","content":json.dumps({"briefing":project["prompt"],"estilo":project["style"],"tema":project["theme"],"duracao":project["duration"],"midia":media},ensure_ascii=False)}],"temperature":0.4}
    return chat_json(model,payload["messages"])

def local_plan(project, media):
    remaining=project["duration"]; cuts=[]; step=STYLES[project["style"]]
    cursors={m["id"]:0.0 for m in media}
    while remaining>=0.25 and len(cuts)<120:
        advanced=False
        for m in media:
            start=cursors[m["id"]]; dur=min(step,m["duration"]-start,remaining)
            if dur<0.25: continue
            cuts.append({"arquivo":m["id"],"inicio":round(start,3),"duracao":round(dur,3)})
            cursors[m["id"]]+=dur; remaining-=dur; advanced=True
            if remaining<0.25: break
        if not advanced: break
    return {"titulo":project["name"],"roteiro":"Montagem automática: abertura, sequência de clipes alternados e encerramento. "+project["prompt"],"cortes":cuts}

def validate_plan(plan, media, goal):
    mapping={m["id"]:m for m in media}; cuts=[]; total=0
    for c in plan.get("cortes",[])[:120]:
        if not isinstance(c,dict) or c.get("arquivo") not in mapping: continue
        try: start=float(c["inicio"]); duration=float(c["duracao"])
        except (ValueError, TypeError, KeyError): continue
        if not math.isfinite(start) or not math.isfinite(duration) or start<0: continue
        duration=min(duration,mapping[c["arquivo"]]["duration"]-start,goal-total)
        if duration<0.25: continue
        cut={"arquivo":c["arquivo"],"inicio":round(start,3),"duracao":round(duration,3),
             "intencao":str(c.get("intencao",""))[:180],"texto":str(c.get("texto",""))[:120]}
        # Creative treatment survives validation only with values from the engine's vocabulary.
        if c.get("movimento") in engine.MOTIONS: cut["movimento"]=c["movimento"]
        if c.get("transicao") in engine.TRANSITIONS: cut["transicao"]=c["transicao"]
        if c.get("texto_anim") in engine.TEXT_ANIMS: cut["texto_anim"]=c["texto_anim"]
        try:
            v=float(c.get("velocidade",1))
            if math.isfinite(v) and 0.25<=v<=1: cut["velocidade"]=round(v,3)
        except (TypeError,ValueError): pass
        if c.get("papel") in ROLES: cut["papel"]=c["papel"]
        if c.get("camera") in ("static","moving"): cut["camera"]=c["camera"]
        if isinstance(c.get("motivacao"),str) and c["motivacao"].strip(): cut["motivacao"]=c["motivacao"][:180]
        try:
            g=float((c.get("correcao") or {}).get("gamma"))
            if math.isfinite(g) and 0.8<=g<=1.4: cut["correcao"]={"gamma":round(g,3)}
        except (TypeError,ValueError,AttributeError): pass
        try:
            td=float(c.get("dur_transicao",0))
            if math.isfinite(td) and 0<=td<=1.5: cut["dur_transicao"]=round(td,3)
        except (TypeError,ValueError): pass
        if isinstance(c.get("batidas"),int) and 0<c["batidas"]<=32: cut["batidas"]=c["batidas"]
        cuts.append(cut)
        total+=duration
        if total>=goal-0.01: break
    if not cuts: raise ValueError("Plano sem cortes válidos")
    out={"titulo":str(plan.get("titulo","CENA"))[:120],"roteiro":str(plan.get("roteiro",""))[:10000],"cortes":cuts,"duracao":round(total,2)}
    if isinstance(plan.get("tratamento"),dict): out["tratamento"]=plan["tratamento"]
    if isinstance(plan.get("conceito"),str): out["conceito"]=plan["conceito"][:300]
    return out

def process(p, mode, finalize=True, candidate=False):
    if mode.startswith("motion:"):
        app.extensions["cena_motion_finalize"](p, mode.split(":",1)[1], THREADS)
        return
    if mode.startswith("motion-prep:"):
        app.extensions["cena_motion_prepare"](p, mode.split(":",1)[1])
        return
    project=change(p,status="analyzing",progress=5,error="")
    media=[]
    for item in project["media"]:
        if item["kind"]=="video":
            try: media.append({**item,**probe(p/"originals"/item["id"])})
            except Exception as e: raise RuntimeError("Não foi possível ler "+item["name"]+": "+str(e))
    if not media: raise ValueError("Envie ao menos um vídeo")
    change(p,progress=15)
    if mode=="vision":
        vision_plan(ROOT,p,project,media,run,change,validate_plan,local_plan,call_ai)
        return
    if mode=="plan":
        if project.get("plan"):
            history=p/"plan-history"; history.mkdir(exist_ok=True)
            (history/(uuid.uuid4().hex+".json")).write_text(json.dumps(project["plan"],ensure_ascii=False,indent=2),encoding="utf-8")
        warning=""
        if project["use_ai"]:
            try:
                plan=validate_plan(call_ai(project,media),media,project["duration"]); source="IA"
            except Exception as exc:
                plan=validate_plan(local_plan(project,media),media,project["duration"]); source="local"
                warning="IA indisponível. Plano local aplicado. "+(str(exc) if isinstance(exc,AIError) else "Resposta ou plano inválido.")
        else:
            plan=validate_plan(local_plan(project,media),media,project["duration"]); source="local"
        change(p,status="planned",progress=100,plan=plan,plan_source=source,warning=warning,
               media_info=media,storyboard=[],storyboard_id="",vision_report=None,preview_available=False,export_available=False)
        return
    if mode=="auto":
        run_auto(app,ROOT,p,project,media,ctx=AUTO_CTX)
        return
    plan=validate_plan(project["plan"],media,project["duration"])
    if mode=="storyboard":
        create_storyboard(p,project,plan,run,change)
        return
    change(p,status="rendering",progress=20)
    w,h=FORMATS[project["format"]]
    if mode=="preview": w,h=w//2,(h//4)*2
    work=p/("work-"+mode); shutil.rmtree(work,ignore_errors=True); work.mkdir()
    title=None
    if project["overlay"]:
        title=work/"title.txt"; title.write_text(engine.wrap(plan["titulo"],w,h,"rise"),encoding="utf-8")
    if not plan.get("tratamento"):
        # Plans made before the creative engine (or by the manual flow) get the visual grammar of their mode.
        info=project.get("music_info")
        engine.treat(plan,engine.mode_of(project),media,info if (info or {}).get("confidence",0)>=0.35 else None,out_size=(w,h))
    end_card=None
    spec=project.get("end_card")
    if spec:
        end_card={**spec,"work":work}
        if spec.get("logo") and not Path(spec["logo"]).is_file(): end_card.pop("logo")
    joined,total=engine.render(AUTO_CTX,p,{**project,"end_card":end_card},plan,media,work,w,h,mode,THREADS,title)
    music=next((m for m in project["media"] if m["kind"]=="audio"),None)
    output=p/(mode+("-candidate" if candidate else "")+".mp4"); temp=work/"result.mp4"
    if music:
        fade_out=max(0,total-1.6)
        run(["ffmpeg","-nostdin","-loglevel","error","-y","-i",str(joined),"-stream_loop","-1","-i",str(p/"originals"/music["id"]),"-filter_complex_threads",THREADS,"-filter_complex",
             f"[0:a]volume=0.22[a];[1:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.25,afade=t=out:st={fade_out:.3f}:d=1.6,volume=0.85[b];[a][b]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=false[out]",
             "-map","0:v:0","-map","[out]","-c:v","copy","-c:a","aac","-movflags","+faststart",str(temp)])
    else:
        run(["ffmpeg","-nostdin","-loglevel","error","-y","-i",str(joined),"-c","copy","-movflags","+faststart",str(temp)])
    temp=mix_effects(ROOT,project,plan,temp,work,run,THREADS)
    temp=master_loudness(temp,work,run)  # -14 LUFS, true peak -1 dBTP (Reels/Instagram), picture copied
    out_key=mode+("-candidate" if candidate else "")
    rendered={mode+"_overlay":bool(project.get("overlay")),"manifest_"+out_key:plan.get("manifest"),"version_"+out_key:uuid.uuid4().hex[:12]}
    if not candidate:
        # Manual render: same Reviewer as the automatic run (exact frames of the rendered manifest included);
        # a rejected file is never promoted and the previous version stays published.
        from auto import qc
        ok,findings=qc(temp,total,(w,h),None,(plan.get("manifest") or {}).get("frames"))
        if not ok:
            shutil.rmtree(work,ignore_errors=True)
            raise RuntimeError("Reviewer reprovou o arquivo; a versão anterior foi preservada. "+" ".join(f for f in findings if f.startswith("Falha")))
    with executor.promoting():  # never publish after a cancel; ordered against request_cancel
        temp.replace(output)
    shutil.rmtree(work,ignore_errors=True)
    if not candidate:
        # A new FFmpeg version of this output replaces whatever was delivered before for it.
        dl=dict(project.get("deliverable") or {}); dl.pop(mode,None); rendered["deliverable"]=dl
    if finalize:
        change(p,status="ready" if mode=="export" else "preview_ready",progress=100,**{mode+"_available":True},**rendered)
        pending=load(p).get("pending_motion")
        if pending and pending.get("source")==mode:
            change(p,pending_motion=None)
            try: app.extensions["cena_motion_enqueue"](pending,after_render=True)
            except Exception as e: change(p,warning="Abertura HyperFrames não enfileirada: "+str(getattr(e,"description",e))[:200])
    elif not candidate:
        change(p,progress=95,**{mode+"_available":True},**rendered)
    else:
        change(p,progress=95,**{k:v for k,v in rendered.items() if k.startswith(("manifest_","version_"))})

def worker():
    while True:
        tid,pid,mode=TASKS.get()
        p=ROOT/pid
        if not (p/"project.json").is_file():
            TASKS.failed(tid,"projeto inexistente"); continue
        executor.begin(pid)
        try:
            def waiting():
                executor.check()  # a cancel while waiting for the render slot ends the task immediately
                change(p,status="queued",error="",warning="Aguardando o worker HyperFrames liberar o processador.")
            if acquire_ffmpeg(ROOT, waiting):
                change(p,warning="")
            executor.check()
            process(p,mode)
            TASKS.done(tid)
        except Exception as e:
            if not executor.cancelled():
                app.logger.exception("Processamento falhou")
                change(p,status="error",error=str(e)[-1600:])
                TASKS.failed(tid,e)
                continue
            # Cancelled (whatever exception the cancellation surfaced as inside the pipeline).
            # Work files are discarded; originals, plan and previously delivered videos are untouched.
            for w in p.glob("work-*"): shutil.rmtree(w,ignore_errors=True)
            for c in p.glob("*-candidate.mp4"):
                if not load(p).get(c.name.split("-candidate")[0]+"_candidate"): c.unlink(missing_ok=True)
            obj=load(p); run_=obj.get("auto_run") or {}
            extra={"auto_run":{**run_,"status":"cancelled"}} if run_.get("status") in ("running","error") else {}
            job=obj.get("motion_job") or {}
            if mode.startswith("motion:") and job.get("id")==mode.split(":",1)[1] and job.get("status")=="finalizing":
                job.update(status="cancelled",note="Junção da abertura cancelada."); extra["motion_job"]=job
            change(p,status="planned" if obj.get("plan") else "uploaded",progress=0,error="",warning="Processamento cancelado.",**extra)
            TASKS.failed(tid,"cancelado")
        finally:
            executor.end()
            release_ffmpeg()

@app.get("/health")
def health(): return {"status":"ok","version":VERSION}

@app.get("/")
def home(): return render_template("index.html",csrf=TOKEN,version=VERSION,nav="home")

@app.get("/api/projects")
def projects():
    out=[]
    for p in ROOT.iterdir():
        if (p/"project.json").is_file():
            try: out.append(load(p))
            except Exception: app.logger.exception("Projeto inválido")
    return jsonify(sorted(out,key=lambda p:p["created"],reverse=True))

@app.post("/api/projects")
def create():
    f=request.form; name=f.get("name","").strip()[:120]
    if not name: abort(400,"Informe um nome")
    style=f.get("style","Cinematográfico"); look=f.get("look","Natural"); fmt=f.get("format","9:16")
    if style not in STYLES or look not in LOOKS or fmt not in FORMATS: abort(400,"Preset inválido")
    try: dur=int(f.get("duration","30"))
    except ValueError: abort(400,"Duração inválida")
    if not 5<=dur<=180: abort(400,"Duração deve ser de 5 a 180 segundos")
    uploads=request.files.getlist("videos")
    if not 1<=len(uploads)<=60: abort(400,"Envie entre 1 e 60 vídeos")
    if any(Path(u.filename or "").suffix.lower() not in VIDEO for u in uploads): abort(400,"Formato de vídeo não suportado")
    music=request.files.get("music")
    if music and music.filename:
        if Path(music.filename).suffix.lower() not in AUDIO: abort(400,"Formato de áudio não suportado")
        uploads.append(music)
    pid=str(uuid.uuid4()); p=ROOT/pid; (p/"originals").mkdir(parents=True)
    media=[]
    try:
        for u in uploads:
            ext=Path(u.filename).suffix.lower(); mid=uuid.uuid4().hex+ext
            u.save(p/"originals"/mid)
            media.append({"id":mid,"name":secure_filename(u.filename)[:200],"kind":"video" if ext in VIDEO else "audio"})
        obj={"id":pid,"name":name,"style":style,"look":look,"format":fmt,"duration":dur,"theme":f.get("theme","")[:200],"prompt":f.get("prompt","")[:6000],"use_ai":f.get("use_ai")=="on","overlay":f.get("overlay")=="on","media":media,"created":time.time(),"status":"uploaded","progress":0,"plan":None,"warning":"","error":""}
        save(p,obj)
    except Exception:
        shutil.rmtree(p,ignore_errors=True); raise
    return jsonify(obj),201

@app.post("/api/projects/<pid>/<mode>")
def submit(pid,mode):
    if mode not in ("plan","preview","export","storyboard","vision"): abort(404)  # "auto" uses /api/auto
    p=pid_path(pid)
    with LOCK:
        obj=load(p)
        if obj["status"] in ("queued","analyzing","rendering"): abort(409,"Projeto ocupado")
        if mode not in ("plan","vision") and not obj.get("plan"): abort(400,"Gere o roteiro primeiro")
        if mode=="vision" and (request.get_json(silent=True) or {}).get("consent") is not True:
            abort(400,"Autorize o envio de quadros ao provedor de IA")
        auto_run=obj.get("auto_run") or {}
        if auto_run.get("status")=="awaiting_motion":
            # Manual edits supersede a pending automatic run, exactly like a new automatic run does.
            auto_run.update(status="superseded",awaiting_motion=False)
            change(p,auto_run=auto_run)
        change(p,status="queued",progress=0,error="")
        TASKS.put((p,mode))
    return {"status":"queued"},202

@app.post("/api/projects/<pid>/cancel")
def cancel(pid):
    """Cancel this project's queued tasks and stop its running FFmpeg job, if any."""
    p=pid_path(pid)
    removed_modes=TASKS.cancel_queued(p)
    removed=len(removed_modes)
    running=executor.request_cancel(pid)
    if removed and not running:
        with LOCK:
            obj=load(p); extra={}
            job=obj.get("motion_job") or {}
            if any(m in ("motion:"+str(job.get("id")),"motion-prep:"+str(job.get("id"))) for m in removed_modes) and job.get("status") in ("finalizing","preparing"):
                job.update(status="cancelled",note="Abertura cancelada."); extra["motion_job"]=job
            if obj.get("pending_motion"): extra["pending_motion"]=None
            change(p,status="planned" if obj.get("plan") else "uploaded",progress=0,warning="Processamento cancelado.",**extra)
    if not (running or removed): abort(409,"Nada em processamento neste projeto")
    return {"cancelled_queued":removed,"stopping_running":running}

THUMBS=threading.BoundedSemaphore(1)  # one thumbnail FFmpeg at a time (it competes with renders on this CPU)

def _thumb(p, src, at, dest, width):
    """One small JPEG frame, cached on disk under a key that identifies the source version."""
    if dest.is_file(): return dest
    dest.parent.mkdir(exist_ok=True)
    if not THUMBS.acquire(timeout=20): raise RuntimeError("miniaturas ocupadas")
    try:
        if dest.is_file(): return dest
        tmp=dest.with_name(dest.stem+"."+uuid.uuid4().hex[:8]+".tmp.jpg")
        try:
            run(["nice","-n","15","ffmpeg","-nostdin","-v","error","-y","-threads","1","-ss",f"{max(0,at):.3f}","-i",str(src),"-frames:v","1",
                 "-vf",f"scale={width}:-2","-q:v","5","-threads","1",str(tmp)],30)
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)
    finally:
        THUMBS.release()
    return dest

def _version_key(path):
    st=path.stat(); return f"{path.name[:24]}-{st.st_size}-{int(st.st_mtime_ns)}"

@app.get("/api/projects/<pid>/thumb.jpg")
def project_thumb(pid):
    """Poster: the delivered/preview/export video at 1.5 s, else the first clip."""
    p=pid_path(pid); obj=load(p)
    src=None
    for kind in ("export","preview"):
        item=(obj.get("deliverable") or {}).get(kind)
        if item and (p/item["artifact"]).is_file(): src=p/item["artifact"]; break
        if obj.get(kind+"_available") and (p/(kind+".mp4")).is_file(): src=p/(kind+".mp4"); break
    if src is None:
        first=next((m for m in obj["media"] if m["kind"]=="video"),None)
        if not first: abort(404)
        src=p/"originals"/first["id"]
    try: dest=_thumb(p,src,1.5,p/"thumbs"/("poster-"+_version_key(src)+".jpg"),480)
    except Exception: abort(404)
    return send_from_directory(dest.parent,dest.name,mimetype="image/jpeg",max_age=0)

@app.get("/api/projects/<pid>/cut/<int:index>.jpg")
def cut_thumb(pid,index):
    """Source frame from the middle of cut `index`: of the rendered timeline (?v=preview|export, manifest)
    when given, else of the current plan. Slow motion is mapped back to source time."""
    p=pid_path(pid); obj=load(p)
    man=obj.get("manifest_"+request.args.get("v","")) if request.args.get("v") in ("preview","export") else None
    if man and 0<=index<len(man.get("cortes") or []):
        c=man["cortes"][index]; fps=man.get("fps",30)
        start=c["inicio"]; span=c["frames"]/fps*(c.get("velocidade") or 1)
    else:
        cuts=(obj.get("plan") or {}).get("cortes") or []
        if not 0<=index<len(cuts): abort(404)
        c=cuts[index]; start=c["inicio"]; span=c["duracao"]*(c.get("velocidade") or 1)
    src=p/"originals"/c["arquivo"]
    if not src.is_file(): abort(404)
    key=f'{c["arquivo"][:12]}-{int(start*1000)}-{int(span*1000)}.jpg'
    try: dest=_thumb(p,src,start+span/2,p/"thumbs"/key,220)
    except Exception: abort(404)
    return send_from_directory(dest.parent,dest.name,mimetype="image/jpeg",max_age=3600)

@app.get("/project/<pid>")
def project_page(pid):
    pid_path(pid)
    return render_template("project.html",csrf=TOKEN,version=VERSION,pid=pid,nav="home")

@app.get("/api/projects/<pid>/plan.json")
def download_plan(pid):
    obj=load(pid_path(pid))
    if not obj.get("plan"): abort(404)
    return Response(json.dumps(obj["plan"],ensure_ascii=False,indent=2),mimetype="application/json",headers={"Content-Disposition":"attachment; filename=plano.json"})

@app.get("/api/projects/<pid>/media/<kind>")
def media_file(pid,kind):
    if kind not in ("preview","export","preview-candidate","export-candidate"): abort(404)
    p=pid_path(pid)
    item=(load(p).get("deliverable") or {}).get(kind)
    if item and request.args.get("raw")!="1":
        # The approved final artifact (e.g. with the HyperFrames opening) is what the user downloads and watches.
        art=(p/item["artifact"]).resolve()
        if art.is_file() and p.resolve() in art.parents:
            return send_from_directory(art.parent,art.name,as_attachment=(kind=="export"),conditional=True,
                                       download_name=f"{kind}.mp4")
    return send_from_directory(p,kind+".mp4",as_attachment=(kind=="export"),conditional=True)

register_studio(app, ROOT, LOCK, pid_path, load, change, probe, run, TOKEN)
app.extensions["cena_ffmpeg_queue"]=TASKS.qsize
app.extensions["cena_tasks"]=TASKS
register_creative(app, ROOT, LOCK, pid_path, load, change, validate_plan, probe, TOKEN)
register_sound(app, ROOT, LOCK, pid_path, load, change, TOKEN)
register_intelligence(app,ROOT,LOCK,pid_path,load,TOKEN)
register_system(app,ROOT,TASKS,ai_settings,gateway)
AUTO_CTX={"run":run,"change":change,"load":load,"process":process,"validate":validate_plan,"looks":LOOKS,"formats":FORMATS}
register_auto(app,ROOT,LOCK,pid_path,load,change,TASKS,TOKEN)
from pro_editor import register as register_pro_editor
register_pro_editor(app,ROOT,pid_path,load,probe,TOKEN)

def kill_orphans():
    """FFmpeg processes left by a crashed Studio process in this container (same PID namespace) would compete
    for the CPU and write into work folders: stop any ffmpeg/ffprobe whose command line points at our data."""
    me=os.getpid(); killed=0
    for cmd in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            pid=int(cmd.parent.name)
            if pid==me: continue
            parts=cmd.read_bytes().split(b"\0")
            if parts and Path(parts[0].decode(errors="ignore")).name in ("ffmpeg","ffprobe") and str(ROOT).encode() in b" ".join(parts):
                os.kill(pid,9); killed+=1
        except (OSError,ValueError): pass
    return killed

def reconcile():
    """Startup reconciliation between the task queue (SQLite) and project.json (P0-02)."""
    for folder in ROOT.iterdir():
        f=folder/"project.json"
        if not f.is_file(): continue
        try:
            obj=load(folder); pending=TASKS.pending_for(folder); extra={}
            job=obj.get("motion_job") or {}
            if job.get("status")=="preparing" and "motion-prep:"+job["id"] not in pending:
                # Crash between writing the job and queueing its preparation (A01).
                if (folder/"motion"/job["id"]/"base.mp4").is_file():
                    TASKS.put((folder,"motion-prep:"+job["id"])); pending.append("motion-prep:"+job["id"])
                else:
                    job.update(status="error",error="Preparação da abertura interrompida sem snapshot."); extra["motion_job"]=job
            if job.get("status")=="finalizing" and "motion:"+job["id"] not in pending:
                if (folder/"motion"/job["id"]/"motion.mp4").is_file():
                    TASKS.put((folder,"motion:"+job["id"])); pending.append("motion:"+job["id"])
                else:
                    job.update(status="error",error="Abertura entregue não encontrada após reinício."); extra["motion_job"]=job
            if obj["status"] in ("queued","analyzing","rendering"):
                if pending:
                    extra.update(status="queued",progress=0,warning="Retomado automaticamente após reinício do Studio.")
                else:
                    extra.update(status="error",error="Processamento interrompido sem tarefa pendente. Execute novamente.")
            if extra: change(folder,**extra)
        except Exception: app.logger.exception("Falha na reconciliação")

# Start-up order matters (P0-01): every extension and context is registered above; only now recover the
# queue and start consuming it.
kill_orphans()
_requeued,_failed=TASKS.recover()
reconcile()
threading.Thread(target=worker,daemon=True,name="render-worker").start()

if __name__=="__main__":
    app.run(host="127.0.0.1",port=8080,threaded=True)
